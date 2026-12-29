"""Independent 5 s replay of the six 72 h tests. No production module imports."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path

from independent import Evidence, derive, finite, read_json, require


SEASONS = ("winter", "transition", "summer")
LENGTH = 72 * 3600


def outside_seconds(t0, t1, band):
    lo, hi = sorted((t0, t1))
    if lo == hi:
        return 0.0 if band[0] <= lo <= band[1] else 5.0
    overlap = max(0., min(hi, band[1]) - max(lo, band[0]))
    return 5 * (1 - overlap / (hi - lo))


def simulate(cfg, p, drivers, kind):
    """The internal state below never uses a trace value."""
    ctrl, dx, fc = cfg["control"], cfg["dx"], cfg["fc"]
    fixed = cfg["strategies"]["fixed"]
    H = cfg["strategies"]["capacity"]["entry_margin_K"]
    C, K = p["C_kJ_K"], p["K_kW_K"]
    UA = p["H_air_kW_K"] + p["H_wall_roof_kW_K"]
    slew = ctrl["ramp_kWth_s"] * 5
    ti, previous = ctrl["initial_C"], None
    last, started, running = cfg["initial_preference"], False, False
    clock = 0
    for row in drivers:
        dt = int(row["duration_s"])
        require(int(row["start_s"]) == clock and dt > 0 and dt % 5 == 0, f"Invalid driver at {clock}")
        it, to, sun, avail, target = map(finite, (row[k] for k in
            ("it_kW", "T_out_C", "solar_W_m2", "available_kW", "set_C")))
        limit = finite(row["cap_kW"]) if row["cap_kW"] else math.inf
        require(min(it, sun, avail, limit) >= 0 and row["control_mode"] in ("A", "B", "C"),
                f"Bad input at {clock}")
        avail = min(avail, cfg["shared_capacity_kWth"])
        dxmax = min(avail, dx["available_cooling_kW"], dx["n_enabled"] * dx["q_rated_per_unit_kW"])
        dxok = dx["outside_domain_C"][0] <= to <= dx["outside_domain_C"][1]
        fcok = fc["outside_domain_C"][0] <= to <= fc["outside_domain_C"][1]
        base = it * cfg["room"]["it_heat_fraction"] + sun * p["solar_kW_per_W_m2"] + p["internal_kW"]
        for _ in range(dt // 5):
            require(dx["room_domain_C"][0] <= ti <= dx["room_domain_C"][1], f"Room gap at {clock}")
            delta = ti - to
            load = base - UA * delta
            need = max(0., load + C * (ti - target) / ctrl["restore_tau_s"])
            if previous is None:
                previous = min(avail, max(0., load))
            fcmax = min(avail, fc["Q_limit_kWth"], K * max(delta, 0.)) if fcok else 0.
            if kind == "fixed":
                prefer = (to < fixed["center_C"] + fixed["half_band_K"] if last == "FC"
                          else to <= fixed["center_C"] - fixed["half_band_K"])
            else:
                prefer = last == "FC" or to <= ti - need / K - H
            floor = max(previous - slew, 0.)
            mode, cop, output = "", "", 0.
            if avail > 0 and (need or floor):
                if fcmax > 0 and fcmax >= need and (prefer or not dxok or dxmax < need):
                    mode, ceiling = "FC", fcmax
                    cop = p["a_per_K"] * delta
                elif dxok:
                    mode, ceiling = "DX", dxmax
                    lift = dx["evap_gap_K"] + dx["cond_gap_K"] - delta
                    cop = (p["DX_COP_r"] * p["DX_lift_r_K"] / lift *
                           (273.15 + ti - dx["evap_gap_K"]) / p["DX_evap_r_K"])
                else:
                    raise ValueError(f"No applicable source at {clock}")
                # Capacity has priority over ramp, then the electrical cap.
                output = min(ceiling, previous + slew, max(floor, min(need, limit * cop)))
                if not output:
                    mode, cop = "", ""
            end = ti + (load - output) * 5 / C
            switched = int(bool(mode) and started and mode != last)
            protection = int(mode == "FC" and not prefer and (not running or switched))
            yield clock, dict(T0_C=ti, T1_C=end, Q_load_kW=load, Q_req_kW=need,
                              Q_act_kW=output, Q_FC_max_kW=fcmax, COP=cop,
                              P_cool_kW=output / cop if output else 0., mode=mode,
                              switched=switched, protection=protection, short_kW=max(0., need - output))
            last, running = mode or last, bool(mode)
            started = started or running
            ti, previous, clock = end, output, clock + 5
    require(clock == LENGTH, f"Only {clock} seconds")


def audit_one(ev, cfg, p, rows, trace, season, strategy):
    band, C = cfg["control"]["scenario_band_C"], p["C_kJ_K"]
    first = cfg["control"]["initial_C"]
    count = remaining = 0
    loads, removals, power, shortage, outside, actual_outside = [], [], [], [], [], []
    events, seconds = [], {"DX": 0, "FC": 0, "off": 0}
    actual_last, prior_mode = first, None
    minimum = maximum = first
    for t, ref in simulate(cfg, p, rows, strategy):
        ev.at = t
        if not remaining:
            obs = next(trace, None)
            require(obs and (obs["season"], obs["strategy"]) == (season, strategy)
                    and int(obs["start_s"]) == t, f"Missing or misaligned trace at {t}")
            remaining = int(obs["repeat"])
            require(remaining > 0, "Invalid run length")
            count += 1
            out_sum = 0.
        ev.compare("steps", t, ref, obs)
        ev.compare("continuity", t, {"T0_C": actual_last}, obs)
        actual_last = finite(obs["T1_C"])
        load, q = ref["Q_load_kW"] / 720, finite(obs["Q_act_kW"]) / 720
        store = C * (actual_last - finite(obs["T0_C"])) / 3600
        ev.closure("step_heat", t, load, q, store, abs(load) + abs(q))
        seconds[ref["mode"] or "off"] += 5
        if prior_mode != ref["mode"] or ref["protection"]:
            events.append(dict(start_s=t, mode=ref["mode"] or "off",
                               switched=ref["switched"], protection=ref["protection"]))
        prior_mode = ref["mode"]
        minimum, maximum = min(minimum, ref["T1_C"]), max(maximum, ref["T1_C"])
        loads.append(load)
        removals.append(q)
        power.append(ref["P_cool_kW"] / 720)
        shortage.append(ref["short_kW"] / 720)
        outside.append(outside_seconds(ref["T0_C"], ref["T1_C"], band))
        out_sum += outside[-1]
        remaining -= 1
        if not remaining:
            actual_outside.append(finite(obs["out_band_s"]))
            ev.compare("band", int(obs["start_s"]), {"outside_seconds": out_sum},
                       {"outside_seconds": actual_outside[-1]})
    require(remaining == 0, "Overlong compressed trace")
    heat = ev.closure("trajectory_heat", 0, math.fsum(loads), math.fsum(removals),
                      C * (actual_last - first) / 3600, math.fsum(map(abs, loads)) + math.fsum(map(abs, removals)))
    ev.compare("total_band", 0, {"outside_seconds": math.fsum(outside)},
               {"outside_seconds": math.fsum(actual_outside)})
    ev.report.update(counts=dict(steps=len(loads), compressed_rows=count), heat=heat, events=events,
                     replayed=dict(E_cool_kWh=math.fsum(power), shortfall_kWh=math.fsum(shortage),
                                   mode_seconds=seconds, out_band_s=math.fsum(outside),
                                   T_min_C=minimum, T_max_C=maximum, T1_C=ref["T1_C"],
                                   switches=sum(e["switched"] for e in events),
                                   protections=sum(e["protection"] for e in events)))
    ev.report["ok"] = not ev.report["failed_comparisons"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("data", "run", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    report = dict(ok=False, scenarios={})
    try:
        cfg = read_json(args.data / "annual_case.json")
        p = derive(cfg)
        with (args.run / "drivers.csv").open(encoding="utf-8-sig", newline="") as f:
            drivers = list(csv.DictReader(f))
        require({r["season"] for r in drivers} == set(SEASONS), "Unexpected season list")
        with gzip.open(args.run / "trace.csv.gz", "rt", encoding="utf-8-sig", newline="") as f:
            trace = csv.DictReader(f)
            for season in SEASONS:
                rows = [r for r in drivers if r["season"] == season]
                for strategy in ("fixed", "capacity"):
                    ev = Evidence(strategy)
                    ev.report["scope"] = f"{season} synthetic 72 h / 5 s / held inputs"
                    report["scenarios"][season + "_" + strategy] = ev.report
                    audit_one(ev, cfg, p, rows, trace, season, strategy)
            require(next(trace, None) is None, "Extra trace rows")
        report["steps"] = sum(s["counts"]["steps"] for s in report["scenarios"].values())
        report["ok"] = all(s["ok"] for s in report["scenarios"].values())
    except (ValueError, TypeError, KeyError, OSError, csv.Error, EOFError, ArithmeticError) as exc:
        report["error"] = str(exc)
    args.out.parent.mkdir(exist_ok=True, parents=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(report["ok"], report.get("steps"), report.get("error"))
    return int(not report["ok"])


if __name__ == "__main__":
    raise SystemExit(main())
