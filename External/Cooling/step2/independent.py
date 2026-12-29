"""Independent replay of the prescribed synthetic 2026 cooling year (stdlib).

Scope: positive load, balanced initialization, control A, 5 s, hourly holds.
The replay consumes only the input JSON and two driver CSVs. Comparison reads
the other trajectory separately. Equal runs are compared by interval overlap,
so a different lossless run-length partition changes no comparison.
"""

import argparse
import csv
import gzip
import hashlib
import json
import math
import platform
from contextlib import ExitStack
from datetime import datetime, timedelta
from pathlib import Path


DT = 5
FIELDS = "T0_C T1_C Q_load_kW Q_req_kW Q_act_kW Q_FC_max_kW COP P_cool_kW mode protection switched".split()
EXACT_NUM = set("duration_s valid_s DX_s FC_s switches protections out_band_s protection switched start_s".split())
ADDITIVE = "E_cool_kWh E_DX_kWh E_FC_kWh Q_cool_kWh DX_s FC_s switches protections shortfall_kWh out_band_s valid_s".split()


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def finite(value):
    if isinstance(value, bool):
        raise ValueError("Boolean in numeric column")
    x = float(value)
    require(math.isfinite(x), "Nonfinite numeric field")
    return x


class Evidence:
    def __init__(self, strategy):
        self.report = dict(
            ok=False, strategy=strategy, python=platform.python_version(),
            scope="C2_AIR_2026_V1 / synthetic / control A / positive request / 5 s",
            tolerance=dict(absolute=1e-6, relative=1e-9, heat_absolute_kWh=1e-5,
                           rule="max(abs_tol, rel_tol*max(abs(x),abs(y)))",
                           heat_rule="max(1e-5,1e-9*sum(abs(load_kWh)+abs(removed_kWh)))",
                           exact="mode, time, counts, flags, coverage"),
            max_abs={}, comparisons={}, first_difference=None, first_difference_by_group={}, first_failure=None,
            failure_samples=[], failed_comparisons=0, counts=dict(steps=0, quarters=0, hours=0,
                                                               switch_log_rows=0, compressed_rows=0))
        self.at = 0

    def fail(self, sample, count=1):
        r = self.report
        r["failed_comparisons"] += count
        if r["first_failure"] is None:
            r["first_failure"] = sample
        if len(r["failure_samples"]) < 20:
            r["failure_samples"].append(sample)

    def compare(self, group, t, ref, actual, count=1, heat_scale=None):
        r = self.report
        r["comparisons"][group] = r["comparisons"].get(group, 0) + count
        maxima = r["max_abs"].setdefault(group, {})
        for key, x in ref.items():
            y = actual[key]
            diff = None
            tol = 0.0
            if type(x) in (float, int):
                y = finite(y)
                diff = abs(x - y)
                if heat_scale is not None:
                    tol = max(1e-5, 1e-9 * heat_scale)
                elif key not in EXACT_NUM:
                    tol = max(1e-6, 1e-9 * max(abs(x), abs(y)))
                if key not in maxima or maxima[key]["abs"] < diff:
                    maxima[key] = dict(abs=diff, at_s=t, tolerance=tol)
                failed = diff > tol
            else:
                failed = type(y) != type(x) or x != y
            if failed or (diff and group not in r["first_difference_by_group"]):
                sample = dict(group=group, start_s=t, field=key, independent=x,
                              observed=y, abs=diff, tolerance=tol)
                if r["first_difference"] is None:
                    r["first_difference"] = sample
                r["first_difference_by_group"].setdefault(group, sample)
                if failed:
                    self.fail(sample, count)

    def closure(self, group, t, incoming, removed, storage, scale, count=1):
        residual = math.fsum((incoming, -removed, -storage))
        self.compare(group, t, {"residual_kWh": 0.0}, {"residual_kWh": residual}, count, scale)
        return dict(load_kWh=incoming, removed_kWh=removed, storage_kWh=storage,
                    residual_kWh=residual, absolute_throughput_kWh=scale,
                    tolerance_kWh=max(1e-5, scale * 1e-9))


def inputs(cfg, weather, it, evidence):
    """Regenerate the prescribed drivers for QC; use the CSV precision in replay."""
    epoch = datetime.fromisoformat(cfg["start"])
    require(cfg["start"] == "2026-01-01T00:00:00+08:00" and
            cfg["end_exclusive"] == "2027-01-01T00:00:00+08:00" and
            cfg["timezone"] == "+08:00", "Wrong year or time zone")
    for h in range(8760):
        evidence.at = h * 3600
        w, p = next(weather, None), next(it, None)
        require(w and p, "Missing weather or IT hour")
        stamp = (epoch + timedelta(hours=h)).isoformat()
        day, hour = divmod(h, 24)
        phase = math.cos(math.pi * (hour - 15) / 12)
        demand = 450 + 50 * phase
        temp = 15 + 4 * phase + 19 * math.cos(2 * math.pi * (day - 200) / 365)
        g = 600 * max(0, math.sin(math.pi * (hour - 6) / 12))
        evidence.compare("weather", h * 3600, dict(start=stamp, duration_s=3600,
                         T_out_C=temp, solar_W_m2=g, source=cfg["weather_source"]), w)
        evidence.compare("it", h * 3600, dict(start=stamp, duration_s=3600, site_id=cfg["site_id"],
                         it_kW=demand, it_kWh=demand, boundary=cfg["it_boundary"], evidence=cfg["evidence"]), p)
        yield h, finite(p["it_kW"]), finite(w["T_out_C"]), finite(w["solar_W_m2"])
    require(next(weather, None) is None and next(it, None) is None, "Extra input hour")


def derive(cfg):
    room, dx, fc, mass, ctrl = (cfg[k] for k in ("room", "dx", "fc", "mass", "control"))
    pt = fc["design_point_unclipped"]
    require(cfg["case_id"] == "C2_AIR_2026_V1" and mass["mode"] == "C1" and
            cfg["control_mode"] == "A" and ctrl["q_initial"] == "balanced" and
            ctrl["dt_s"] == DT and fc["enabled"] and pt["full_airflow"] and
            cfg["initial_preference"] == "DX" and dx["part_load_factor"] == 1,
            "Unsupported independent replay scenario")
    area = room["length_m"] * room["width_m"]
    volume = area * room["height_m"]
    require(room["air_volume_m3"] == volume, "Inconsistent room dimensions")
    air = volume * room["cp_kJ_kgK"] * room["rho_kg_m3"]
    dt_r = pt["T_in_C"] - pt["T_out_C"]
    delta_r = dx["t_out_rated_C"] + dx["cond_gap_K"] - dx["t_in_rated_C"] + dx["evap_gap_K"]
    return dict(
        C_kJ_K=mass["k_C"] * air, H_air_kW_K=air * room["ach_per_h"] / 3600,
        H_wall_roof_kW_K=sum(room[s + "_U_W_m2K"] * room[s + "_exposed_m2"]
                             for s in ("wall", "roof")) / 1000,
        internal_kW=area * room["light_W_m2"] / 1000 + room["other_sensible_kW"],
        solar_kW_per_W_m2=room["solar_area_m2"] * room["solar_effective_fraction"] / 1000,
        K_kW_K=pt["Q_net_kWth"] / dt_r, a_per_K=pt["Q_net_kWth"] / (dt_r * pt["P_total_kWe"]),
        DX_COP_r=dx["q_rated_per_unit_kW"] / dx["p_rated_per_unit_kW"], DX_lift_r_K=delta_r,
        DX_evap_r_K=273.15 + dx["t_in_rated_C"] - dx["evap_gap_K"])


def replay(cfg, drivers, strategy, d):
    """Advance every 5 s without reading any predicted state or model output."""
    dx, fc, ctrl = cfg["dx"], cfg["fc"], cfg["control"]
    fixed = strategy == "fixed"
    policy = cfg["strategies"][strategy]
    if fixed:
        enter = policy["center_C"] - policy["half_band_K"]
        leave = policy["center_C"] + policy["half_band_K"]
        require(enter < leave, "This check requires the prescribed nonzero fixed margin")
    else:
        margin = policy["entry_margin_K"]
    dxlo, dxhi = dx["room_domain_C"]
    fclo, fchi = fc["room_domain_C"]
    dmin, dmax = dx["outside_domain_C"]
    fmin, fmax = fc["outside_domain_C"]
    dx_limit = min(dx["q_rated_per_unit_kW"] * dx["n_enabled"],
                   dx["available_cooling_kW"], cfg["shared_capacity_kWth"])
    fc_limit = min(fc["Q_limit_kWth"], cfg["shared_capacity_kWth"])
    K, slope = d["K_kW_K"], d["a_per_K"]
    H = d["H_wall_roof_kW_K"] + d["H_air_kW_K"]
    C, target = d["C_kJ_K"], ctrl["normal_target_C"]
    restore, ramp = C / ctrl["restore_tau_s"], DT * ctrl["ramp_kWth_s"]
    rated = d["DX_COP_r"] * d["DX_lift_r_K"] / d["DX_evap_r_K"]
    tin, prev, old = ctrl["initial_C"], None, cfg["initial_preference"]
    for hour, it, outside, solar in drivers:
        base = (it * cfg["room"]["it_heat_fraction"] + d["internal_kW"] +
                solar * d["solar_kW_per_W_m2"])
        dx_weather = dmin <= outside <= dmax
        fc_weather = fmin <= outside <= fmax
        for quarter in range(4):
            start = hour * 3600 + quarter * 900
            blocks = []
            prior = None
            for t in range(start, start + 900, DT):
                delta = tin - outside
                load = base - H * delta
                need = max(0.0, load + restore * (tin - target))
                if need == 0:
                    raise ValueError(f"Outside positive-request annual scope at {t} s")
                if prev is None:
                    prev = load
                dx_ok = dx_weather and dxlo <= tin <= dxhi
                fc_max = min(fc_limit, K * delta) if fc_weather and fclo <= tin <= fchi and delta > 0 else 0.0
                if old == "FC":
                    prefer_fc = not fixed or outside < leave
                else:
                    prefer_fc = outside <= enter if fixed else outside <= tin - need / K - margin
                only_fc = not dx_ok or need > dx_limit
                if fc_max >= need and (prefer_fc or only_fc):
                    mode, limit = "FC", fc_max
                    cop = slope * delta
                elif dx_ok:
                    mode, limit = "DX", dx_limit
                    lift = dx["evap_gap_K"] + dx["cond_gap_K"] - delta
                    if lift <= 0:
                        raise ValueError(f"Nonpositive refrigerant lift at {t} s")
                    cop = rated * (273.15 + tin - dx["evap_gap_K"]) / lift
                else:
                    raise ValueError(f"No legal mode at {t} s")
                protected = int(mode == "FC" and old == "DX" and not prefer_fc)
                changed = int(t != 0 and old != mode)
                actual = min(limit, prev + ramp, max(need, prev - ramp))
                end = tin + DT * (load - actual) / C
                values = (tin, end, load, need, actual, fc_max, cop, actual / cop, mode, protected, changed)
                if prior == values:
                    blocks[-1]["repeat"] += 1
                else:
                    blocks.append(dict(zip(FIELDS, values), start_s=t, repeat=1))
                    prior = values
                tin, prev, old = end, actual, mode
            yield start, dict(it_kW=it, T_out_C=outside, solar_W_m2=solar), blocks


def read_blocks(rows, start):
    blocks = []
    t = start
    while t < start + 900:
        row = next(rows, None)
        require(row is not None, f"Missing compressed step at {t} s")
        n = int(row["repeat"])
        require(int(row["start_s"]) == t and n > 0 and t + DT * n <= start + 900,
                f"Noncontiguous or misaligned run at {t} s")
        values = {k: finite(row[k]) if k != "mode" else row[k] for k in FIELDS}
        blocks.append(dict(values, start_s=t, repeat=n))
        t += DT * n
    return blocks


def compare_runs(ev, ref, obs, C):
    i = j = 0
    t = ref[0]["start_s"]
    while i < len(ref):
        a, b = ref[i], obs[j]
        left = a["start_s"] + DT * a["repeat"]
        right = b["start_s"] + DT * b["repeat"]
        stop = min(left, right)
        n = (stop - t) // DT
        ev.compare("steps", t, {k: a[k] for k in FIELDS}, b, n)
        load = a["Q_load_kW"] * DT / 3600
        removed = b["Q_act_kW"] * DT / 3600
        storage = C * (b["T1_C"] - b["T0_C"]) / 3600
        ev.closure("independent_step_heat", t, load, removed, storage, abs(load) + abs(removed), n)
        t = stop
        i += int(t == left)
        j += int(t == right)


def summarize(blocks, band):
    seconds = sum(b["repeat"] * DT for b in blocks)
    def integral(key, mode=None):
        return math.fsum(b[key] * b["repeat"] for b in blocks if mode is None or b["mode"] == mode) * DT / 3600
    def duration(mode):
        return sum(b["repeat"] * DT for b in blocks if b["mode"] == mode)
    temperatures = [b[k] for b in blocks for k in ("T0_C", "T1_C")]
    energy, cooling = integral("P_cool_kW"), integral("Q_act_kW")
    return dict(duration_s=seconds, valid_s=seconds, P_cool_kW=energy * 3600 / seconds,
                Q_cool_kW=cooling * 3600 / seconds, E_cool_kWh=energy, Q_cool_kWh=cooling,
                E_DX_kWh=integral("P_cool_kW", "DX"), E_FC_kWh=integral("P_cool_kW", "FC"),
                DX_s=duration("DX"), FC_s=duration("FC"),
                T0_C=temperatures[0], T1_C=temperatures[-1], T_min_C=min(temperatures),
                T_max_C=max(temperatures), mode_end=blocks[-1]["mode"],
                switches=sum(b["switched"] * b["repeat"] for b in blocks),
                protections=sum(b["protection"] * b["repeat"] for b in blocks),
                shortfall_kWh=math.fsum(max(0, b["Q_req_kW"] - b["Q_act_kW"]) * b["repeat"]
                                        for b in blocks) * DT / 3600,
                out_band_s=sum(b["repeat"] * DT for b in blocks if not band[0] <= b["T1_C"] <= band[1]))


def add_rows(rows):
    return {k: math.fsum(finite(row[k]) for row in rows) for k in ADDITIVE}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def audit(args, ev):
    data, run = args.data, args.run
    strategy = ev.report["strategy"]
    cfg = read_json(data / "annual_case.json")
    summary = read_json(run / "summary.json")
    epoch = datetime.fromisoformat(cfg["start"])
    params = ev.report["derived"] = derive(cfg)
    counts = ev.report["counts"]
    band, C = cfg["control"]["scenario_band_C"], params["C_kJ_K"]
    last_temp = cfg["control"]["initial_C"]
    last_mode = cfg["initial_preference"]
    ref_hours, obs_hours, actual_hours, inputs_it = [], [], [], []
    thermal = {"replay": [], "segments": []}
    with ExitStack() as files:
        def reader(path):
            opener = gzip.open if path.suffix == ".gz" else open
            return csv.DictReader(files.enter_context(opener(path, "rt", encoding="utf-8-sig", newline="")))
        drivers = inputs(cfg, reader(data / "site/weather.csv"), reader(data / "it_hourly.csv"), ev)
        steps, hours, quarters, events = (reader(run / path) for path in
                                         ("segments.csv.gz", "hourly.csv", "quarter.csv", "switches.csv"))
        for start, raw, ref in replay(cfg, drivers, strategy, params):
            ev.at = start
            if start % 3600 == 0:
                ref_h, obs_h, quarters_h = [], [], []
                inputs_it.append(raw["it_kW"])
            obs = read_blocks(steps, start)
            compare_runs(ev, ref, obs, C)
            counts["compressed_rows"] += len(obs)
            counts["steps"] += sum(b["repeat"] for b in obs)
            for name, runs in (("replay", ref), ("segments", obs)):
                for b in runs:
                    t, n = b["start_s"], b["repeat"]
                    incoming, removed = b["Q_load_kW"] * DT / 3600, b["Q_act_kW"] * DT / 3600
                    storage = C * (b["T1_C"] - b["T0_C"]) / 3600
                    scale = abs(incoming) + abs(removed)
                    ev.closure(name + "_step_heat", t, incoming, removed, storage, scale, n)
                    thermal[name].append((incoming * n, removed * n, scale * n))
                    if name == "segments":
                        ev.compare("carry", t, {"T0_C": last_temp}, b)
                        if n > 1:
                            ev.compare("carry", t + DT, {"T0_C": b["T1_C"]}, b, n - 1)
                        last_temp = b["T1_C"]
                    else:
                        if b["switched"] or b["protection"]:
                            event = next(events, None)
                            require(event is not None, f"Missing event at {t} s")
                            ev.compare("switches", t, dict(start_s=t, previous_mode=last_mode,
                                                         mode=b["mode"], protection=b["protection"]), event)
                            counts["switch_log_rows"] += 1
                        last_mode = b["mode"]
            ref_h.extend(ref)
            obs_h.extend(obs)
            q = next(quarters, None)
            require(q is not None, "Missing quarter")
            quarters_h.append(q)
            ev.compare("quarter", start, dict(summarize(ref, band), **raw,
                       start=(epoch + timedelta(seconds=start)).isoformat()), q)
            ev.compare("segments_to_quarter", start, summarize(obs, band), q)
            counts["quarters"] += 1
            if start % 3600 == 2700:
                h = next(hours, None)
                require(h is not None, "Missing hour")
                t = start - 2700
                r, o = summarize(ref_h, band), summarize(obs_h, band)
                ev.compare("hour", t, dict(r, **raw, start=(epoch + timedelta(seconds=t)).isoformat()), h)
                ev.compare("segments_to_hour", t, o, h)
                ev.compare("quarters_to_hour", t, add_rows(quarters_h), h)
                ref_hours.append(r)
                obs_hours.append(o)
                actual_hours.append(h)
                counts["hours"] += 1
        for label, rows in (("segments", steps), ("hourly", hours), ("quarter", quarters), ("switches", events)):
            require(next(rows, None) is None, "Extra row in " + label)
    require((counts["hours"], counts["quarters"], counts["steps"]) == (8760, 35040, 6307200),
            "Incomplete year")
    totals = add_rows(ref_hours)
    require(totals["out_band_s"] == 0, "Unexpected out-of-band interval in prescribed year")
    totals.update(strategy=strategy, complete=True, IT_kWh=math.fsum(inputs_it), first_out_s=None, stop_s=None,
                  T0_C=ref_hours[0]["T0_C"], T1_C=ref_hours[-1]["T1_C"],
                  T_min_C=min(h["T_min_C"] for h in ref_hours), T_max_C=max(h["T_max_C"] for h in ref_hours))
    ev.report["replayed"] = totals
    ev.compare("input_total", 0, {"IT_kWh": 3942000.0}, totals)
    ev.compare("annual", 0, totals, summary)
    ev.compare("segments_to_annual", 0, add_rows(obs_hours), summary)
    ev.compare("hours_to_annual", 0, add_rows(actual_hours), summary)
    ev.report["heat"] = {}
    for name, end in (("replay", totals["T1_C"]), ("segments", last_temp)):
        load, removal, scale = (math.fsum(column) for column in zip(*thermal[name]))
        storage = C * (end - totals["T0_C"]) / 3600
        ev.report["heat"][name] = ev.closure(name + "_annual_heat", 0, load, removal, storage, scale)
    ev.report["heat"]["independent_load_vs_reported_removal"] = ev.closure(
        "independent_heat", 0, ev.report["heat"]["replay"]["load_kWh"], finite(summary["Q_cool_kWh"]),
        C * (finite(summary["T1_C"]) - totals["T0_C"]) / 3600, ev.report["heat"]["replay"]["absolute_throughput_kWh"])
    ev.report["input_sha256"] = {p: hashlib.sha256((data / p).read_bytes()).hexdigest()
                                 for p in ("annual_case.json", "site/weather.csv", "it_hourly.csv")}
    ev.report["ok"] = not ev.report["failed_comparisons"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "run", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--strategy", choices=("fixed", "capacity"), help="defaults to run folder name")
    args = parser.parse_args()
    ev = Evidence(args.strategy or args.run.name)
    try:
        require(ev.report["strategy"] in ("fixed", "capacity"), "Specify --strategy fixed or capacity")
        audit(args, ev)
    except (ValueError, TypeError, KeyError, OSError, csv.Error, EOFError, ArithmeticError) as exc:
        ev.fail(dict(group="structure", start_s=ev.at, error=f"{type(exc).__name__}: {exc}"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(ev.report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({k: ev.report[k] for k in ("strategy", "ok", "counts", "first_failure")}, ensure_ascii=False))
    return 0 if ev.report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
