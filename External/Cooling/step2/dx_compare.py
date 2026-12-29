"""Step 2 DX-only regression, against a separately executed Step 1 replay and archive."""
import csv
from datetime import datetime, timedelta
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path
import sys
import traceback

from cooling2 import Config, VERSION, step


HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "step1" / "revision"
BASE = HERE / "review" / "legacy_01"
CASE = HERE / "data" / "year_2026_01" / "annual_case.json"
ABS, REL = 1e-6, 1e-9


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def need(ok, *details):
    if not ok:
        raise ValueError(details)


def inputs(cfg):
    origin = read(OLD / "examples/day.json")
    for new, old in (("room", "room"), ("mass", "mass"), ("dx", "plant"), ("control", "control")):
        need(cfg[new] == origin[old], "parameter mismatch", old)
    it = list(rows(OLD / origin["it"]))
    met = list(rows(OLD / origin["weather"]))
    need(len(it) == len(met) == 96, "input rows")
    cfg.update(site_id=it[0]["site"], start=it[0]["start"])
    cfg["fc"]["enabled"] = False
    start = datetime.fromisoformat(cfg["start"])
    result = []
    for i, (a, b) in enumerate(zip(it, met)):
        need(all(a[k] == b[k] for k in ("site", "series", "start", "duration_s")) and
             a["site"] == cfg["site_id"] and int(a["slot"]) == i and float(a["duration_s"]) == 900
             and a["start"] == (start + timedelta(seconds=i * 900)).isoformat(), "clock", i)
        need(a["boundary"] == "AC_input" and a["spatial_level"] == "site" and
             a["combined_it_status"] == a["shared_status"] == "scenario" and
             a["external_formal"] == "false" and b["evidence"] == "synthetic_scenario", "status", i)
        it_kw = float(a["it_kW"])
        need(abs(it_kw - float(a["server_kW"]) - float(a["shared_kW"])) <= ABS
             and abs(it_kw/4 - float(a["it_kWh"])) <= ABS, "IT balance", i)
        result.append(dict(site_id=a["site"], start=a["start"], duration_s=900,
                           boundary="site_IT_AC_input", it_kW=it_kw, source=b["evidence"],
                           T_out_C=float(b["T_out_C"]), solar_W_m2=float(b["solar_W_m2"])))
    return result, read(OLD / origin["schedule"])


def compare(checks, record, ref, mode, t):
    checks["rows"] += 1
    for k, value in record.items():
        before = ref[k]
        if type(value) in (float, int):
            a = float(before)
            diff = abs(value - a)
            maxima = checks["max_abs"]
            maxima[k] = max(diff, maxima.get(k, 0.))
            equal = diff == 0
            ok = equal if k in ("t_s", "slot", "dt_s", "duration_s") else isclose(
                value, a, abs_tol=ABS, rel_tol=REL)
        else:
            cell = "" if value is None else str(value).lower() if isinstance(value, bool) else value
            equal = ok = cell == before
        if not equal:
            evidence = dict(mode=mode, t_s=t, field=k, old=before, new=value)
            checks["first_difference"] = checks["first_difference"] or evidence
            if not ok:
                checks["failures"] += 1
                if len(checks["examples"]) < 10:
                    checks["examples"].append(evidence)


def check_day(c, drivers, schedule, reference, result, writer):
    def audit():
        return dict(rows=0, max_abs={}, first_difference=None, failures=0, examples=[])
    result.update(steps=audit(), windows=audit(), days={})
    trace = (x for x in rows(OLD / "results/run_04/trace.csv") if x["mode"] in ("A", "B", "C"))
    archived = iter(reference)
    normal = []
    start, stop = schedule["event_s"]
    prep, end = schedule["pre_s"]
    need(start == end and all(t % 900 == 0 for t in (prep, start, stop)), "unaligned action")
    for mode in "ABC":
        state, day = None, []
        for i, u in enumerate(drivers):
            left = 900*i
            action = dict(control_mode=mode)
            spec = schedule["modes"][mode]
            if mode == "C" and prep <= left < start:
                action["set_C"] = spec["pre_target_C"]
            if mode != "A" and start <= left < stop:
                # A is independently generated here. No reference result enters the action.
                need(len(normal[i]) == 1, mode, "A varies within the event window", i)
                action["cap_kW"] = next(iter(normal[i]))*(1 - spec["reduce_fraction"])
            w = step(state, u, action, 900, c)
            need(w["complete"] and w["valid_s"] == 900 and w["mode_end"] == "DX"
                 and w["DX_s"] == 900 and not w["switches"] and not w["protections"],
                 mode, i, w["reason"])
            state = w["next_state"]
            need(state["mode"] == "DX" and state["T_C"] == w["T1_C"]
                 and state["Q_prev_kW"] == w["segments"][-1]["Q_act_kW"], "state", mode, i)
            if mode == "A":
                normal.append({x["P_cool_kW"] for x in w["segments"]})
            seconds = 0
            for x in w["segments"]:
                n = x["repeat"]
                need(x["mode"] == "DX" and x["control_mode"] == mode and x["start_s"] == seconds
                     and n > 0 and x["duration_s"] == 5*n, "native clock", mode, i)
                need(n == 1 or x["T0_C"] == x["T1_C"] and x["Q_load_kW"] == x["Q_act_kW"],
                     "invalid fixed-point expansion", mode, i)
                part = dict(mode=mode, slot=i, dt_s=5, it_kW=u["it_kW"], T0_C=x["T0_C"],
                            T1_C=x["T1_C"], set_C=x["set_C"], cap_kW=x["cap_kW"], cop=x["COP"],
                            Q_cool_kW=x["Q_act_kW"], Q_load_kW=x["Q_load_kW"], Q_req_kW=x["Q_req_kW"],
                            P_cool_kW=x["P_cool_kW"], P_pair_kW=x["P_cool_kW"] + u["it_kW"],
                            forced_jump=x["forced_jump"], cap_active=x["cap_active"],
                            cap_missed=x["cap_missed"], ramp_limited=x["ramp_limited"],
                            in_band=x["first_out_s"] is None)
                for _ in range(n):
                    part["t_s"] = left + seconds
                    compare(result["steps"], part, next(trace), mode, left + seconds)
                    seconds += 5
            need(seconds == 900, "substep duration", mode, i)
            it_kw = u["it_kW"]
            row = dict(mode=mode, slot=i, start=u["start"], duration_s=w["duration_s"], it_kW=it_kw,
                       P_cool_kW=w["P_cool_kW"], P_pair_kW=it_kw+w["P_cool_kW"], it_kWh=it_kw/4,
                       E_cool_kWh=w["E_cool_kWh"], E_pair_kWh=it_kw/4+w["E_cool_kWh"],
                       T_end_C=w["T1_C"], T_min_C=w["T_min_C"], T_max_C=w["T_max_C"],
                       Q_cool_kWhth=w["Q_cool_kWh"], in_band=w["in_band"])
            ref = next(archived)
            compare(result["windows"], row, ref, mode, left)
            day.append(row)
            writer.writerow(dict(strategy=c.strategy, **row,
                                 delta_P_cool_kW=row["P_cool_kW"]-float(ref["P_cool_kW"]),
                                 delta_T_end_C=row["T_end_C"]-float(ref["T_end_C"])))
        amounts = {k: fsum(r[k] for r in day) for k in ("it_kWh", "E_cool_kWh", "E_pair_kWh")}
        result["days"][mode] = dict(**amounts, end_C=state["T_C"], windows=len(day))
    need(next(trace, None) is None and next(archived, None) is None, "reference tail")
    need(result["steps"]["rows"] == 51840 and result["windows"]["rows"] == 288, "coverage")


def run(out, report):
    prior = read(BASE / "summary.json")
    need(prior["passed"] and prior["version"] == "1.0.2", "run legacy.py first")
    cfg = read(CASE)
    drivers, schedule = inputs(cfg)
    reference = list(rows(BASE / "windows.csv"))
    report.update(site_id=cfg["site_id"], fc_enabled=cfg["fc"]["enabled"], start=cfg["start"],
                  archive="step1/revision/results/run_04/trace.csv", windows="review/legacy_01/windows.csv",
                  sha256={p.relative_to(HERE.parent).as_posix(): sha256(p.read_bytes()).hexdigest()
                          for p in (CASE, BASE/"windows.csv", HERE/"settings2.py", HERE/"cooling2.py",
                                    OLD/"data/it_day.csv", OLD/"data/weather.csv", OLD/"examples/day.json",
                                    OLD/"examples/modes.json", OLD/"results/run_04/trace.csv")})
    fields = ("strategy mode slot start duration_s it_kW P_cool_kW P_pair_kW it_kWh E_cool_kWh "
              "E_pair_kWh T_end_C T_min_C T_max_C Q_cool_kWhth in_band delta_P_cool_kW delta_T_end_C")
    with (out / "windows.csv").open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fields.split(), lineterminator="\n")
        writer.writeheader()
        for strategy in ("fixed", "capacity"):
            check_day(Config(cfg, strategy), drivers, schedule, reference,
                      report.setdefault(strategy, {}), writer)
    need(not any(report[p][s]["failures"] for p in ("fixed", "capacity")
                 for s in ("steps", "windows")), "see examples")


if __name__ == "__main__":
    out = HERE / "review" / "dx_01"
    if sys.argv[1:] == ["--repeat"]:
        out = next(out / f"repeat_{i:02d}" for i in range(1, 10000)
                   if not (out / f"repeat_{i:02d}").exists())
    else:
        need(len(sys.argv) == 1, "use --repeat for a new run")
    out.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, python=sys.version, version=VERSION, absolute=ABS, relative=REL)
    try:
        run(out, report)
        report["passed"] = True
    except Exception:
        report["error"] = traceback.format_exc()
        raise
    finally:
        with (out / "summary.json").open("x", encoding="utf8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False, allow_nan=False)
            f.write("\n")
    print(out.relative_to(HERE), report["passed"])
