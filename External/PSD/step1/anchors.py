"""Run manual anchors and signed changes separately from the synthetic-day study."""
import argparse
import json
from math import fsum, isclose
from pathlib import Path

import psd


def anchors():
    base = psd.point(950, 180, 16)
    sample = dict(it_kW=950, cooling_kW=180, other_aux_kW=16,
                  start="2026-01-01T14:00:00+08:00", duration_s=900)
    window = psd.series([sample])["rows"][0]
    unknown = psd.point(950, 180, None)
    zero = psd.point(950, 180, 0)
    checks = []

    def record(key, actual, expected):
        numeric = type(expected) in (int, float)
        match = (type(actual) in (int, float) and isclose(actual, expected, abs_tol=1e-8, rel_tol=1e-10)
                 if numeric else actual == expected)
        checks.append(dict(key=key, observed=actual, expected=expected, ok=match))

    for k, v in dict(center_kW=1200, supply_loss_kW=54, supply_efficiency=0.955,
                     it_supply_loss_kW=50, cooling_supply_loss_kW=180/49,
                     aux_supply_loss_kW=16/49, center_kWh=300, supply_loss_kWh=13.5).items():
        record(k, window[k], v)
    record("loss_from_inlet_minus_terminals_kW", base["center_kW"] - 1146, 54)
    record("loss_from_components_kW", fsum(base[k] for k in
           ("it_supply_loss_kW", "cooling_supply_loss_kW", "aux_supply_loss_kW")), 54)
    record("it_path_kW", 950 + base["it_supply_loss_kW"], 1000)
    record("nonIT_path_kW", 196 + base["cooling_supply_loss_kW"] + base["aux_supply_loss_kW"], 200)
    record("missing_aux", unknown["missing_fields"], ["other_aux_kW"])
    for k in ("center_kW", "supply_loss_kW", "supply_efficiency"):
        record("missing_" + k, unknown[k], None)
    record("known_subtotal_kW", unknown["known_center_kW"], 1183.673469387755)
    record("zero_aux_kW", zero["center_kW"], 1183.673469387755)
    record("zero_aux_status", zero["status"], "complete")
    changes = []
    # Exact fractions from the hand calculation. Sign is new minus old.
    for name, loads, expected in [
        ("reduce_IT", (940, 180, 16), -200/19),
        ("reduce_cooling", (950, 170, 16), -500/49),
        ("reduce_aux", (950, 180, 6), -500/49),
        ("transfer_IT_to_cooling", (940, 190, 16), -300/931),
    ]:
        p = psd.point(*loads)
        change = p["center_kW"] - base["center_kW"]
        record(name + "_delta_kW", change, expected)
        record(name + "_loss_delta_kW", p["supply_loss_kW"] - base["supply_loss_kW"],
               expected - (sum(loads) - 1146))
        changes.append(dict(case=name, loads_kW=loads, center_kW=p["center_kW"],
                            loss_kW=p["supply_loss_kW"], delta_kW=change, expected_kW=expected,
                            terminal_delta_kW=sum(loads) - 1146, residual_kW=change - expected))
    return dict(ok=all(c["ok"] for c in checks), checks=checks, window=window,
                unknown_aux=unknown, zero_aux=zero, changes=changes,
                incorrect_double_count_kW=1254, correct_inlet_kW=1200)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out
    result = anchors()
    with out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, allow_nan=False, indent=2)
        f.write("\n")
    print(len(result["checks"]), "checks, ok =", result["ok"])
    raise SystemExit(0 if result["ok"] else 1)
