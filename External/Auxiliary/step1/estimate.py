"""Evidence calculations. The hypothetical equipment mix never configures the model."""
import argparse
import csv
import json
import math
from pathlib import Path

import auxiliary


def lighting(cases, eta):
    g, r, s = (cases[k] for k in ("D01", "D02", "D03"))
    p = g["installed_kW"] * g["demand_factor"] * g["load_factor"]
    rh = 24 * r["days"]
    sh = s["days_high"] * s["hours_high_per_day"]
    kw = s["tubes_per_fixture"] * s["tube_incl_ballast_W"] / 1000
    records = {}
    for k, h, e in [
        ("D01_unrounded", g["hours"], p * g["hours"]),
        ("D01_table", g["hours"], g["table_kWh"]),
        ("D02_all_on", rh, r["installed_kW"] * r["baseline_h_per_day"] * r["days"]),
        ("D02_controlled", rh, r["installed_kW"] * r["controlled_h_per_day"] * r["days"]),
        ("D03_ordinary_week", s["week_h"], kw * (
            s["fixtures_high"] * sh + s["fixtures_low"] * (s["week_h"] - sh))),
    ]:
        records[k] = dict(coverage_h=h, terminal_kWh=e, mean_kW=e/h, inlet_contribution_kW=e/h/eta,
                          inlet_contribution_kWh=e/eta)
    return records


def estimate(data):
    cfg = json.loads((data / "engineering.json").read_text(encoding="utf-8"))
    with (data / "evidence.csv").open(encoding="utf-8-sig", newline="") as f:
        evidence = list(csv.DictReader(f, strict=True))
    with (data / "parameters.csv").open(encoding="utf-8-sig", newline="") as f:
        params = list(csv.DictReader(f, strict=True))
    ids = {row["evidence_id"] for row in evidence}
    if (len(evidence) != len(ids) or not ids or not params or
            any(not row["locator"] or not row["reason"] or not row["url_or_path"] for row in evidence)):
        raise ValueError("incomplete evidence register")
    if any(not set(p["evidence_ids"].split(",")) <= ids or p["usage"] not in
           {"scenario", "excluded", "scoped"} for p in params):
        raise ValueError("invalid parameter linkage")
    x = cfg["assumptions"]
    light, cam, det = [cfg["components"][k] for k in ("C01", "C02", "C03")]
    eta = x["eta_nonIT"]
    no_aux = x["it_kW"]/x["eta_IT"] + x["cooling_kW"]/eta
    h, area = x["hours"], x["main_room_m2"]
    scenarios = []
    for d in x["bright_fractions"]:
        watts = dict(
            lights=x["lights"]*(light["standby_W"] + d*(light["bright_W"]-light["standby_W"])),
            cameras=x["cameras"]*cam["typical_poe_W"]/x["camera_ac_to_device"],
            detection=x["detectors"]*det["quiescent_24V_W"]/x["detector_ac_to_device"],
            controls=x["one_shared_controls_AC_W"],
            drainage=x["drain_idle_AC_W"]+x["drain_duty"]*(x["drain_on_AC_W"]-x["drain_idle_AC_W"]))
        b = math.fsum(watts.values()) / 1000
        q = 1000*b/area
        fixed = auxiliary.point(fixed_kW=b)["other_aux_kW"]
        back = auxiliary.point(area_m2=area, q_W_m2=q)["other_aux_kW"]
        center = no_aux + fixed/eta
        scenarios.append(dict(bright_fraction=d, AC_W=watts, mean_kW=b, terminal_kWh=b*h,
                              q_W_m2=q, same_case_backcalc_kW=back, center_kW=center,
                              center_kWh=center*h, inlet_increment_kW=center-no_aux,
                              inlet_increment_kWh=(center-no_aux)*h, terminal_share=b/center,
                              inlet_share=(center-no_aux)/center, design_ratio=b/x["it_design_kW"]))
    ref = next(row for row in scenarios if row["bright_fraction"] == x["reference_fraction"])
    for row in scenarios:
        row["delta_inlet_kW"] = row["center_kW"] - ref["center_kW"]
        row["delta_inlet_kWh"] = row["delta_inlet_kW"]*h
    site = lighting(cfg["lighting_only"], eta)
    # Independent hand anchors, not parameter estimates or defaults.
    near = lambda a, b: math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-8)
    checks = [near(site["D01_unrounded"]["terminal_kWh"], 32180.736),
              near(site["D02_controlled"]["terminal_kWh"], 473040),
              near(site["D02_all_on"]["terminal_kWh"], 1261440),
              near(site["D03_ordinary_week"]["mean_kW"], .882),
              near(ref["mean_kW"], 1.39), near(ref["center_kW"], 1001.4183673469388)]
    for row in scenarios:
        checks += [near(row["mean_kW"], row["same_case_backcalc_kW"]),
                   near(row["inlet_increment_kWh"]*eta, row["terminal_kWh"])]
    return dict(ok=all(checks), checks=len(checks), evidence_count=len(ids),
                parameter_count=len(params), lighting_only=site, hypothetical=scenarios,
                field_validation=False, default_area_coefficient=None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = estimate(args.data)
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print("Engineering arithmetic:", result["checks"], "ok =", result["ok"])
    raise SystemExit(0 if result["ok"] else 1)
