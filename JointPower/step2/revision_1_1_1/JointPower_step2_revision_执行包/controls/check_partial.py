"""R4 independent arithmetic guard for C. Python 3.12 standard library only.

python -I -S -B -X utf8 check_partial.py --self-test
python -I -S -B -X utf8 check_partial.py /path/to/audit/partial_windows.json

Read partial_contract.md for the case definitions and export mapping. This is a
read-only external checker. It never imports the candidate or generates run files.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import math
import sys
from pathlib import Path

CASES = ("control", "unknown_count", "zero_count", "mixed",
         "aux_zero", "aux_unknown", "thermal_prefix")
NAMES = ("server", "shared", "it", "cooling", "aux", "loss", "center")
# Fixed C 750 W case at 00:00 +08:00, 2027-01-01. The server load is constant
# for this hour. Reference cooling and prefix taken from standalone JP132 traces.
SERVER = 11.600229788408623
OTHER_SHARED = 0.6966
NETWORK = 1.06373
AUX = 0.226
ETA_IT, ETA_OTHER = 0.95, 0.98
PREFIX_S = 423.7087326169067
PREFIX_COOL = 0.011769687017136297


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(pairs) == len(obj), "duplicate JSON key")
    return obj


def reject_literal(value):
    raise ValueError("invalid JSON number: " + value)


def numeric(v):
    return type(v) in (int, float) and math.isfinite(v) and v >= 0


def check_num(v, ref, label, exact=False):
    require(numeric(v) and (v == ref if exact else
            math.isclose(v, ref, rel_tol=1e-9, abs_tol=1e-6)),
            f"{label}: got {v!r}, expected {ref!r}")


def expected(case, index):
    """Per component return (complete component seconds, known energy)."""
    missing = (case in ("unknown_count", "aux_zero")
               or case == "mixed" and index >= 2)
    zero = case == "zero_count"
    shared = OTHER_SHARED + (0.0 if missing or zero else NETWORK)
    it = SERVER + shared
    aux = 0.0 if case == "aux_zero" else AUX
    aux_missing = case == "aux_unknown"
    it_s = 0 if missing else 900
    thermal_s = it_s
    if case == "thermal_prefix":
        thermal_s = PREFIX_S if index == 0 else 0
        cooling = PREFIX_COOL if index == 0 else 0.0
    elif missing:
        cooling = 0.0
    else:
        cooling = 0.15976653666470503 if zero else 0.17417172206921477
    valid = 0 if aux_missing else thermal_s
    # Loss and meter refer only to the interval with all electrical inputs.
    e_it = it * valid / 3600
    e_other = aux * valid / 3600 + (cooling if valid else 0.0)
    center = e_it / ETA_IT + e_other / ETA_OTHER
    return {"server": (900, SERVER / 4), "shared": (it_s, shared / 4),
            "it": (it_s, it / 4), "cooling": (thermal_s, cooling),
            "aux": (0, 0.0) if aux_missing else (900, aux / 4),
            "loss": (valid, center - e_it - e_other), "center": (valid, center)}


def check_row(row, target, i, span, label):
    require(type(row) is dict, label + ": row required")
    require(row.get("start") == f"2027-01-01T00:{15*i:02d}:00+08:00",
            label + ": wrong time, ordering or offset")
    check_num(row.get("duration_s"), span, label + "/duration_s", True)
    observed = {}
    for name in NAMES:
        sec, known = target[name]
        sk, kk, ek = name + "_valid_s", "known_" + name + "_kWh", name + "_kWh"
        for k in (sk, kk, ek):
            require(k in row, label + ": missing " + k)
        check_num(row[sk], sec, label + "/" + sk, sec in (0, 900, 1800, 3600))
        require(row[sk] <= span, label + "/" + sk + ": exceeds duration")
        if not (sec == known == 0 and row[kk] is None):
            check_num(row[kk], known, label + "/" + kk, known == 0)
        if sec < span:
            require(row[ek] is None, label + "/" + ek + ": incomplete must be null")
        else:
            check_num(row[ek], known, label + "/" + ek, known == 0)
            check_num(row[ek], row[kk], label + ": inconsistent complete vs known " + name)
        observed[name] = (row[sk], 0.0 if row[kk] is None else row[kk])
    reason = row.get("reason")
    if any(s < span for s, _ in target.values()):
        require(type(reason) is str and reason.strip().lower() not in
                ("", "none", "null", "n/a", "ok", "pass", "-"), label + ": missing reason")
    else:
        require(reason in (None, ""), label + ": unexpected missing-data reason")
    return observed


def totals(q):
    return {name: (math.fsum(r[name][0] for r in q),
                   math.fsum(r[name][1] for r in q)) for name in NAMES}


def verify(obj):
    require(type(obj) is dict and type(obj.get("cases")) is dict, "cases object required")
    cases = obj["cases"]
    require(set(cases) == set(CASES), "wrong case names or coverage")
    for case in CASES:
        item = cases[case]
        require(type(item) is dict and type(item.get("quarters")) is list
                and len(item["quarters"]) == 4, case + ": four quarters required")
        targets = [expected(case, i) for i in range(4)]
        actual = [check_row(item["quarters"][i], targets[i], i, 900, f"{case}/Q{i}")
                  for i in range(4)]
        check_row(item.get("hour"), totals(targets), 0, 3600, case + "/hour")
        check_row(item.get("hour"), totals(actual), 0, 3600, case + "/hour-from-quarters")


def self_test():
    # In-memory unit checks of this reader only. No run results are exported.
    def check_failure(fn):
        try:
            fn()
        except ValueError:
            return
        raise RuntimeError("negative control unexpectedly accepted")

    def row(t, minute, span):
        r = {"start": f"2027-01-01T00:{minute:02d}:00+08:00", "duration_s": span}
        for k, (s, v) in t.items():
            r[k + "_valid_s"] = s
            r["known_" + k + "_kWh"] = v
            r[k + "_kWh"] = v if s == span else None
            if s < span:
                r["reason"] = "reader-test"
        return r

    d = {"cases": {}}
    for case in CASES:
        q = [expected(case, i) for i in range(4)]
        d["cases"][case] = {"quarters": [row(t, i*15, 900) for i, t in enumerate(q)],
                            "hour": row(totals(q), 0, 3600)}
    verify(d)
    for c, name, val in (("control", "center", 15.005264378628858),
                         ("zero_count", "center", 13.826751914034727),
                         ("unknown_count", "it", 12.296829788408623),
                         ("mixed", "center", 7.502632189314429),
                         ("thermal_prefix", "center", 1.6944112460885845)):
        check_num(d["cases"][c]["hour"]["known_" + name + "_kWh"], val, c)
    changes = [
        ("unknown_count", None, "it_kWh", 0.0),
        ("unknown_count", 1, "known_shared_kWh", None),
        ("unknown_count", 2, "reason", ""),
        ("zero_count", 0, "shared_kWh", None),
        ("control", None, "duration_s", 900),
        ("control", 3, "start", "2027-01-01T00:00:00+08:00"),
        ("mixed", None, "it_valid_s", 3600),
        ("mixed", 1, "center_kWh", float("nan")),
        ("aux_zero", 1, "aux_valid_s", 0),
        ("aux_zero", None, "aux_kWh", False),
        ("aux_unknown", None, "aux_kWh", 0.0),
        ("thermal_prefix", None, "center_valid_s", 424),
        ("thermal_prefix", 0, "known_loss_kWh", 0.0)]
    for c, i, k, v in changes:
        bad = copy.deepcopy(d)
        entry = bad["cases"][c]
        (entry["hour"] if i is None else entry["quarters"][i])[k] = v
        check_failure(lambda: verify(bad))
    check_failure(lambda: verify({"cases": {}}))
    check_failure(lambda: unique([("x", 1), ("x", 2)]))
    return {"mode": "reader_self_test", "rejected_controls": len(changes) + 2}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if bool(args.file) == args.self_test:
        parser.error("use either --self-test or one input path")
    if args.self_test:
        result = self_test()
    else:
        raw = args.file.read_bytes()
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                          parse_constant=reject_literal)
        verify(data)
        result = {"mode": "check_export", "input_sha256": hashlib.sha256(raw).hexdigest(),
                  "cases": len(CASES), "windows": 5*len(CASES), "components": len(NAMES)}
    print(json.dumps(dict(status="PASS", **result), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OverflowError, OSError, RecursionError) as e:
        print(json.dumps({"status": "FAIL", "error": str(e)}, ensure_ascii=False))
        sys.exit(1)
