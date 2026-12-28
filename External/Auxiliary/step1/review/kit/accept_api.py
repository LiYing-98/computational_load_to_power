"""Black-box contract checks for External_Auxiliary_step1. Python 3.10+."""
import argparse
import copy
import hashlib
import importlib.util
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
import sys


def check(got, expected, path="result"):
    """Compare required fields only. Never coerce strings or bools to numbers."""
    if isinstance(expected, dict):
        if isinstance(got, dict) and got.keys() >= expected.keys():
            for k, v in expected.items():
                check(got[k], v, path + "." + k)
            return
    elif isinstance(expected, list):
        if isinstance(got, list) and len(got) == len(expected):
            for i, v in enumerate(expected):
                check(got[i], v, f"{path}[{i}]")
            return
    elif type(expected) in (int, float):
        if type(got) in (int, float) and math.isclose(got, expected, rel_tol=1e-10, abs_tol=1e-8):
            return
    elif type(got) is type(expected) and got == expected:
        return
    raise AssertionError(f"{path}: expected {repr(expected)[:250]}, got {repr(got)[:250]}")


def run(model, records):
    def case(name, kwargs, mode=None, power=None, windows=None):
        method = "point" if windows is None else "series"
        args = () if windows is None else (windows,)
        a, k = copy.deepcopy((args, kwargs))
        row = dict(name=name, group=method + ("_reject" if mode is None else "_valid"), ok=False)
        records.append(row)
        try:
            func = getattr(model, method)
            try:
                result = func(*a, **k)
            except (ValueError, TypeError):
                if mode is not None:
                    raise
            else:
                if mode is None:
                    raise AssertionError("invalid input accepted")
                status = "partial" if power is None else "complete"
                point = dict(mode=mode, status=status, other_aux_kW=power)
                if method == "point":
                    check(result, point)
                else:
                    def energy(seconds):
                        return None if power is None else power * seconds / 3600
                    rows = [dict(w, **point, other_aux_kWh=energy(w["duration_s"])) for w in windows]
                    seconds = sum(w["duration_s"] for w in windows)
                    summary = dict(status=status, duration_s=seconds, other_aux_kWh=energy(seconds))
                    check(result, dict(rows=rows, summary=summary))
            row["ok"] = True
        except (Exception, SystemExit) as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
        if repr((a, k)) != repr((args, kwargs)):
            row.update(ok=False, error="input changed; " + row.get("error", ""))

    area = dict(area_m2=1234, q_W_m2=2.5)
    for name, kw, mode, power in [
        ("fixed", dict(fixed_kW=3.25), "fixed", 3.25),
        ("zero", dict(fixed_kW=0), "fixed", 0),
        ("priority", dict(area, fixed_kW=4), "fixed", 4),
        ("priority_zero", dict(area, fixed_kW=0), "fixed", 0),
        ("fixed_area_only", dict(fixed_kW=1, area_m2=8), "fixed", 1),
        ("density", area, "area", 3.085),
        ("density_float", dict(fixed_kW=None, area_m2=12.5, q_W_m2=7), "area", 0.0875),
        ("density_zero", dict(area, q_W_m2=0), "area", 0),
        ("unknown", {}, "unknown", None),
        ("nulls", dict(fixed_kW=None, area_m2=None, q_W_m2=None), "unknown", None),
        ("area_only", dict(area_m2=1234), "unknown", None),
        ("q_only", dict(q_W_m2=2), "unknown", None),
        ("zero_q_only", dict(q_W_m2=0), "unknown", None),
    ]:
        case(name, kw, mode, power)

    start = "2026-01-01T00:00:00+08:00"
    def window(t=start, n=900):
        return dict(start=t, duration_s=n)
    day = [window((datetime.fromisoformat(start) + timedelta(minutes=15*i)).isoformat()) for i in range(96)]
    mixed = [window("2024-02-29T23:58:00+08:00", 120), window("2024-03-01T00:00:00+08:00", 300),
             window("2024-02-29T16:05:00Z", 17)]
    case("day_area", area, "area", 3.085, day)
    case("day_fixed", dict(fixed_kW=7.125), "fixed", 7.125, day)
    case("cross_day_mixed", dict(area, fixed_kW=4), "fixed", 4, mixed)
    case("series_unknown", dict(area_m2=123), "unknown", None, mixed)
    case("series_priority_zero", dict(area, fixed_kW=0), "fixed", 0, mixed)
    case("series_zero_density", dict(area, q_W_m2=0), "area", 0, [window()])
    case("series_missing", {}, "unknown", None, [window()])

    for key in ("fixed_kW", "area_m2", "q_W_m2"):
        for v in [-1, False, True, "5", "", math.nan, math.inf, -math.inf] + ([0] if key == "area_m2" else []):
            case(f"invalid_{key}_{v!r}", {key: v})
        bad = dict(area, fixed_kW=0)
        bad[key] = -1
        case("invalid_with_priority_" + key, bad)
        case("series_invalid_" + key, bad, windows=[window()])
    case("extra_it", dict(area, it_kW=100))
    case("series_extra_it", dict(area, it_kW=100), windows=[window()])
    for name, ws in [
        ("empty", []), ("tuple", (window(),)), ("not_row", [0]),
        ("missing_start", [dict(duration_s=900)]), ("missing_length", [dict(start=start)]),
        ("extra_key", [dict(window(), it_kW=0)]), ("duplicate", [window(), window()]),
        ("reverse", [day[1], day[0]]), ("overlap", [window(n=901), day[1]]),
        ("gap", [window(n=899), day[1]]), ("gap_unknown", [day[0], day[2]]),
    ]:
        case(name, {} if name == "gap_unknown" else area, windows=ws)
    for n in [0, -1, True, 900.0, "900", None]:
        case(f"duration_{n!r}", area, windows=[window(n=n)])
    for t in [start[:19], start[:16]+"Z", start[:19]+".1Z", start[:19]+"+24:00",
              "2026-02-29T00:00:00Z", "", None]:
        case(f"timestamp_{t!r}", area, windows=[window(t)])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--step", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    path = (args.step / "auxiliary.py").resolve()
    records = []
    report = dict(model_path=str(path), model_sha256=None, checks=records)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as f:
        try:
            source = path.read_bytes()
            report["model_sha256"] = hashlib.sha256(source).hexdigest()
            spec = importlib.util.spec_from_file_location("auxiliary", path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            exec(compile(source, str(path), "exec"), module.__dict__)
            run(module, records)
            if source != path.read_bytes():
                raise RuntimeError("model changed during checks")
        except (Exception, SystemExit) as exc:
            report["error"] = f"{type(exc).__name__}: {exc}"
        report["total"] = len(records)
        report["passed"] = sum(r["ok"] for r in records)
        report["counts"] = {}
        for group in ("point_valid", "point_reject", "series_valid", "series_reject"):
            subset = [r for r in records if r["group"] == group]
            report["counts"][group] = dict(total=len(subset), passed=sum(r["ok"] for r in subset))
        report["ok"] = "error" not in report and all(v["total"] == v["passed"] > 0 for v in report["counts"].values())
        json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    print(f"{report['passed']}/{report['total']} ok={report['ok']} {args.out}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
