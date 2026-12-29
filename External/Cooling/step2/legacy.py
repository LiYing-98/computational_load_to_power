"""Read-only Step 1 v1.0.2 replay. Run as a separate interpreter, never as a model dependency."""
import csv
import hashlib
import json
import math
from itertools import zip_longest
from pathlib import Path
import subprocess
import sys
import traceback


HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "step1" / "revision"
REF = OLD / "results" / "run_04"
ABS, REL, DISPLAY = 1e-6, 1e-9, 1e-5
SHOWN_A = dict(it_kWh=13151.139919, E_cool_kWh=2992.580776, E_pair_kWh=16143.720695)


def require(ok, context):
    if not ok:
        raise ValueError(context)


def upstream_hashes():
    paths = list((OLD / "cooling").glob("*.py"))
    paths.extend(OLD / s for s in (
        "configs/demo.json", "examples/day.json", "examples/modes.json",
        "data/it_day.csv", "data/weather.csv", "tests/test_real_edges.py"))
    paths.extend(REF / s for s in ("windows.csv", "trace.csv", "metrics.csv"))
    return {p.relative_to(OLD).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths)}


def compare(file, records, count):
    """Stream old CSV in its native order. Preserve first deviation and first failed check."""
    maxima, failures, first = {}, [], None
    checked = 0
    with (REF / file).open(encoding="utf-8-sig", newline="") as stream:
        saved = (row for row in csv.DictReader(stream) if row["mode"] in ("A", "B", "C"))
        for i, (a, b) in enumerate(zip_longest(saved, records), 1):
            require(a is not None and b is not None, (file, "length", i))
            require(a.keys() == b.keys(), (file, "schema", i, a.keys() ^ b.keys()))
            checked = i
            for k, v in b.items():
                if type(v) in (int, float):
                    ref = float(a[k])
                    diff = abs(ref - v)
                    maxima[k] = max(maxima.get(k, 0.), diff)
                    equal = diff == 0
                    ok = equal if k == "slot" or k.endswith("_s") else math.isclose(
                        ref, v, abs_tol=ABS, rel_tol=REL)
                else:
                    cell = "" if v is None else str(v).lower() if isinstance(v, bool) else str(v)
                    ok = equal = cell == a[k]
                if not equal and (first is None or not ok):
                    detail = dict(row=i, mode=b["mode"], slot=b.get("slot"), t_s=b.get("t_s"),
                                  field=k, reference=a[k], replay=v)
                    first = first or detail
                    if not ok and len(failures) < 10:
                        failures.append(detail)
    require(checked == count, (file, "expected", count, "got", checked))
    return dict(rows=checked, max_abs=maxima, first_difference=first, failure_samples=failures)


def same_history(a, b, end_us):
    """Compare common history by intersecting integer clocks without the old alignment helper."""
    i = j = t = 0
    maxima = dict(power_kW=0., removal_kWth=0., load_kWth=0., temperature_K=0.,
                  electricity_kWh=0., cooling_kWhth=0.)
    e = q = 0.
    while t < end_us:
        left, right = a.grid.ticks[i], b.grid.ticks[j]
        x, y = a.points[i], b.points[j]
        stop = min(left.right, right.right, end_us)
        require(t == max(left.left, right.left) and t < stop, ("clock", t, stop))
        dp, dq = x.P_cool_kW - y.P_cool_kW, x.Q_cool_kW - y.Q_cool_kW
        e += dp * (stop - t) / 3.6e9
        q += dq * (stop - t) / 3.6e9

        def temp(tick, row, at):
            return row.T0_C + (row.T1_C - row.T0_C) * ((at - tick.left) / (tick.right - tick.left))

        dt = max(abs(temp(left, x, at) - temp(right, y, at)) for at in (t, stop))
        diffs = (abs(dp), abs(dq), abs(x.Q_load_kW - y.Q_load_kW), dt, abs(e), abs(q))
        require(max(diffs) <= ABS, ("prefix ends at us", stop, diffs))
        for key, val in zip(maxima, diffs):
            maxima[key] = max(maxima[key], val)
        t = stop
        i += stop == left.right
        j += stop == right.right
    return maxima


def boundaries(cooling, demo, cfg, evidence):
    # Step at 60 s follows the v1.0.2 edge regression. This is distinct from data/step.csv.
    rows = [dict(start_s=t, duration_s=d, it_kW=p, T_out_C=35, solar_W_m2=0,
                 available_kW=800, evidence="synthetic_scenario")
            for t, d, p in [(0, 60, 500), (60, 3600, 700)]]
    step = cooling.declared_total(rows, site="test", series="switch",
                                  start="2026-01-01T00:00:00+08:00", duration_s=3660,
                                  boundary="site_IT_AC_input", complete=True,
                                  evidence="synthetic_scenario")
    step_base = cooling.simulate(step, cfg)
    for name, base, onset, length, ratio, fail in (
        ("day_delayed", demo, 50400.1, 900, .1, ""),
        ("step_delayed", step_base, 61, 900, .1, "ramp_cap_conflict"),
        ("zero_shed", step_base, 60, 3, 0., "no_sustained_shed"),
        ("zero_pre", step_base, 61, 3, None, "no_sustained_uplift"),
        ("positive", step_base, 60, 3, .05, ""),
    ):
        if ratio is None:
            p = cooling.Policy("PRE", onset, onset, onset+length, event_target_C=24, direction="up")
        else:
            p = cooling.Policy("B", onset, onset, onset+length, reduce_fraction=ratio, direction="down")
        run, z = cooling.replay(base, p)
        start = round(onset * 1e6)
        sample = [dict(begin_s=t.left/1e6, end_s=t.right/1e6, cap_kW=x.cap_kW, T1_C=x.T1_C,
                       P_cool_kW=x.P_cool_kW, Q_cool_kW=x.Q_cool_kW, cap_missed=x.cap_missed)
                  for t, x in run.pairs() if t.left < start+5000000 and t.right >= start]
        data = evidence[name] = dict(action=vars(p), outcome=z, near_event=sample)
        require(base.complete and run.complete and z["first_limit"] == fail and
                z["feasible"] == (not fail), (name, z))
        require(any(t.left == start for t, x in run.pairs()), (name, onset))
        if ratio is not None:
            require(next(t.left for t, x in run.pairs() if x.cap_kW is not None) == start, name)
        data["before_max_abs"] = same_history(base, run, start)
        if fail:
            require(z["qualified_min_kW"] is None and z["duration_bound_s"] == 0 and
                    z["failure_s"] == onset, (name, z))
            if ratio in (None, 0.):
                data["full_max_abs"] = same_history(base, run, base.end_us)
                require(abs(z["actual_event_delta_kWh"]) <= ABS, (name, z))
            else:
                require(z["release_s"] == 65, (name, z))
        else:
            require(z["duration_bound_s"] == length and z["qualified_min_kW"] > 0, (name, z))
            if name == "positive":
                require(abs(z["qualified_min_kW"] - 8.3379375) <= ABS, (name, z))


def execute(out, report):
    sys.path.insert(0, str(OLD))
    import cooling
    from cooling.batch import load_case
    from cooling.engine import trace
    from cooling.flex import primary_policies
    from cooling.export import table
    require(Path(cooling.__file__).resolve() == OLD / "cooling" / "__init__.py", "wrong module")
    report["version"] = cooling.__version__
    require(cooling.__version__ == "1.0.2", "wrong Step 1 version")
    series, cfg, schedule, meta = load_case(template="demo")
    require(meta["formal"] is False and cfg["control"]["dt_s"] == 5, "demo controls")
    report.update(clock=meta["clock"], formal=meta["formal"], source=meta["origin"])
    policies = primary_policies(schedule)[:2]
    runs = cooling.paired(series, cfg, policies)
    require(list(runs) == list("ABC"), "missing strategy")
    window_rows, metric_rows, totals = [], [], {}
    for name, run in runs.items():
        require(run.complete and len(run.points) == 17280, (name, run.reason, len(run.points)))
        rows = list(cooling.windows(run))
        require(len(rows) == 96 and all(row["duration_s"] == 900 for row in rows), name)
        window_rows.extend(rows)
        metric_rows.append(cooling.metrics(runs["A"], run, policies[0]))
        totals[name] = {k: math.fsum(row[k] for row in rows) for k in SHOWN_A}
        totals[name].update(T_end_C=rows[-1]["T_end_C"], windows=len(rows), steps=len(run.points))
    report["day"] = totals
    table(out / "windows.csv", window_rows)
    table(out / "metrics.csv", metric_rows)
    checks = report["vs_run_04"] = {}
    checks["windows"] = compare("windows.csv", window_rows, 288)
    checks["metrics"] = compare("metrics.csv", metric_rows, 3)
    checks["trace"] = compare("trace.csv", (x for r in runs.values() for x in trace(r)), 51840)
    report["A_display_abs_kWh"] = {k: abs(totals["A"][k] - v) for k, v in SHOWN_A.items()}
    boundaries(cooling, runs["A"], cfg, report.setdefault("boundaries", {}))
    require(max(report["A_display_abs_kWh"].values()) <= DISPLAY, "A day energy")
    require(not any(c["failure_samples"] for c in checks.values()), "see failure_samples")


def main():
    if not (sys.flags.isolated and sys.dont_write_bytecode and sys.flags.utf8_mode):
        return subprocess.call([sys.executable, "-I", "-B", "-X", "utf8", __file__, *sys.argv[1:]])
    out = HERE / "review" / "legacy_01"
    if len(sys.argv) == 2 and sys.argv[1] == "--repeat":
        out = next(out / f"repeat_{i:02d}" for i in range(1, 10000)
                   if not (out / f"repeat_{i:02d}").exists())
    else:
        require(len(sys.argv) == 1, "use --repeat for another run")
    out.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, python=sys.version, platform=sys.platform,
                  command="python -I -B -X utf8 legacy.py" + (" --repeat" if len(sys.argv) > 1 else ""),
                  input_root="../step1/revision", reference="results/run_04",
                  tolerances=dict(absolute=ABS, relative=REL, A_display_kWh=DISPLAY))
    try:
        report["sha256"] = upstream_hashes()
        execute(out, report)
        report["upstream_unchanged"] = report["sha256"] == upstream_hashes()
        require(report["upstream_unchanged"], "upstream changed during replay")
        report["passed"] = True
    except Exception:
        report["error"] = traceback.format_exc()
        raise
    finally:
        with (out / "summary.json").open("x", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
    print(out.relative_to(HERE).as_posix(), report["passed"], report["day"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
