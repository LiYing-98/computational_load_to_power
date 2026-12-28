"""Independent rational checks. No import of the submitted study or model."""
import argparse
import csv
import hashlib
import json
import re
from datetime import datetime, timedelta
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = ("windows.csv", "summary.csv", "load.csv")
R = F(1, 10**10)
A = F(1, 10**8)


def require(cond, note):
    if not cond:
        raise ValueError(note)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def integrity():
    seen = set()
    for line in (ROOT / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        p = ROOT / name
        require(not p.is_symlink() and p.resolve().is_relative_to(ROOT), "unsafe path")
        require(name not in seen and digest(p) == expected, "file mismatch: " + name)
        seen.add(name)
    require({"data/day.csv", "data/cases.csv", "data/load.csv", "accept_api.py",
             "check_study.py", "check_psd.py", "START_HERE.md"} <= seen, "incomplete manifest")
    return len(seen)


def read(p):
    with p.open(encoding="utf-8-sig", newline="") as h:
        rd = csv.DictReader(h, strict=True)
        keys = rd.fieldnames
        require(keys and len(set(keys)) == len(keys) and all(keys), f"{p}: header")
        out = list(rd)
    require(out and all(None not in x and None not in x.values() for x in out), f"{p}: width")
    return out


def decimal(s):
    require(isinstance(s, str) and len(s) < 80 and
            re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,3})?", s),
            f"not a finite decimal: {s!r}")
    return F(s)


def demand(i, c, b):
    # Independent check by adding allocated losses rather than dividing gross totals.
    loss = i / 19 + (c + b) / 49
    return i + c + b + loss, loss


def reference():
    d = ROOT / "data"
    day, cases, load = [read(d / n) for n in ("day.csv", "cases.csv", "load.csv")]
    require(len(day) == 96 and len(cases) == 6 and len(load) == 5, "unexpected input lengths")
    start = datetime.fromisoformat("2026-01-01T00:00:00+08:00")
    for j, row in enumerate(day):
        require(row["start"] == (start + timedelta(minutes=15*j)).isoformat()
                and row["duration_s"] == "900", f"day window {j}")
    hour = [F(x["duration_s"]) / 3600 for x in day]
    profile = [F(x["profile_only_kW"]) for x in day]
    average = sum(x*y for x, y in zip(profile, hour)) / sum(hour)
    require(average == F(37, 3) and sum(hour) == 24, "input control totals")
    require([(x["scenario"], x["scale"]) for x in cases] ==
            list(zip(("omit", "half", "base", "high", "double", "profile"),
                     ("0", "0.5", "1", "1.5", "2", ""))), "scenario order")
    ref_windows, summaries, loads = [], [], []
    for case in cases:
        name = case["scenario"]
        rows = []
        for j, rec in enumerate(day):
            i, c = F(rec["it_kW"]), F(rec["cooling_kW"])
            b = profile[j] if name == "profile" else average * F(case["scale"])
            power, loss = demand(i, c, b)
            delta = (b - average)*50/49
            rows.append(dict(scenario=name, start=rec["start"], duration_s=rec["duration_s"],
                             it_kW=i, cooling_kW=c, other_aux_kW=b, other_aux_kWh=b*hour[j],
                             center_kW=power, supply_loss_kW=loss, center_kWh=power*hour[j],
                             delta_kW=delta, relative_delta=delta/(power-delta)))
        ref_windows.extend(rows)
        peak = max(rows, key=lambda x: x["center_kW"])
        energy = sum(x["center_kWh"] for x in rows)
        aux = sum(x["other_aux_kWh"] for x in rows)
        diff = (aux-296)*50/49
        summaries.append(dict(scenario=name, other_aux_kWh=aux, center_kWh=energy,
                             supply_loss_kWh=sum(x["supply_loss_kW"]*h for x, h in zip(rows, hour)),
                             peak_kW=peak["center_kW"], peak_start=peak["start"],
                             max_abs_delta_kW=max(abs(x["delta_kW"]) for x in rows),
                             max_abs_relative_delta=max(abs(x["relative_delta"]) for x in rows),
                             delta_kWh=diff, relative_delta=diff/(energy-diff)))
    for r in load:
        f = F(r["load_fraction"])
        i, c = F(r["it_design_kW"])*f, F(r["cooling_kW"])
        b = F(r["area_m2"])*F(r["q_W_m2"])/1000
        power, loss = demand(i, c, b)
        gross = power-demand(i, c, F(0))[0]
        loads.append(dict(load_fraction=f, it_kW=i, cooling_kW=c, other_aux_kW=b, center_kW=power,
                          supply_loss_kW=loss, aux_inlet_kW=gross, terminal_share=b/power,
                          inlet_share=gross/power))
    require(loads[0]["center_kW"] == 105 and loads[-1]["center_kW"] == 1105, "load anchors")
    require(summaries[2]["center_kWh"] == summaries[-1]["center_kWh"]
            and summaries[-1]["max_abs_delta_kW"] > 0, "energy matching")
    return dict(zip(FILES, (ref_windows, summaries, loads)))


def compare(dirname, ref):
    result = {}
    for name, expected in ref.items():
        path = dirname / name
        got = read(path)
        require(len(got) == len(expected), f"{path}: wrong row count")
        max_error = F(0)
        for line, (r, e) in enumerate(zip(got, expected), 2):
            for key, target in e.items():
                label = f"{path}:{line} {key}"
                require(key in r, label + " missing")
                if isinstance(target, str):
                    require(target == r[key], label + " label/time mismatch")
                else:
                    value = decimal(r[key])
                    err = abs(value - target)
                    require(err <= max(A, R * max(abs(value), abs(target))), label + " value mismatch")
                    max_error = max(err, max_error)
        result[name] = {"rows": len(got), "sha256": digest(path), "max_abs_numeric_diff": float(max_error)}
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ("run", "repeat", "out"):
        ap.add_argument("--" + k, type=Path)
    a = ap.parse_args()
    if bool(a.run) != bool(a.repeat) or (a.run and not a.out):
        ap.error("use no arguments for kit_only, or --run DIR --repeat DIR --out NEW.json")
    result = {"mode": "study" if a.run else "kit_only", "ok": False}
    try:
        result["verified_files"] = integrity()
        ref = reference()
        result["expected_rows"] = {k: len(v) for k, v in ref.items()}
        if a.run:
            require(not a.run.samefile(a.repeat), "distinct run directories required")
            for name in FILES:
                require(not (a.run/name).samefile(a.repeat/name), "shared result file: "+name)
            result["first"] = compare(a.run, ref)
            result["second"] = compare(a.repeat, ref)
            require(result["first"] == result["second"], "two outputs not byte-identical")
        result["ok"] = True
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        with a.out.open("x", encoding="utf-8") as h:
            h.write(text + "\n")
    print(text)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

