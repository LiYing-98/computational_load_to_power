"""Predict 1.3.2 metering changes from the 98 fixed 1.3.1 archives only.

No project imports, fitted-model calls, or use of per-host AC totals as inputs.
Checks pre-cap output, physical limits, and cluster addends from archived records.
This is an old-output impact assessment, not verification of the new program.
"""
from pathlib import Path
from collections import Counter
from math import fsum, isclose
import argparse
import hashlib
import json

BASE = Path("JointPower/step1/revision_1_3_1")
# Sorted by case ID. Per case: input, segments, summary. CRLF normalized to LF.
SUBSET = "5f8f9e773afcd55e2485186386a5cbcabfa04fd04523a195707eb4855f9790a7"


def total(xs):
    terms = list(xs)
    return None if None in terms else fsum(terms)


def cap(hw, slot):
    x = hw.get("limit_W")
    if isinstance(x, list):
        x = x[slot]
    if x is not None:
        return [x, "actual_limit"]
    x = hw.get("gpu_tdp_W")
    return [x, "TDP" if x is not None else "unresolved"]


def clipped(w, ceiling):
    return None if w is None or ceiling is None else min(w, ceiling)


def same(x, y):
    if x is None or y is None:
        return x is y
    return isclose(x, y, rel_tol=1e-9, abs_tol=1e-6)  # W


def require(value, message):
    if not value:
        raise ValueError(message)


def scan(repo):
    root = repo / BASE
    files = sorted((root / "cases").glob("*.json"), key=lambda p: p.name)
    targets = {p.name for p in (root / "results").iterdir() if p.is_dir()}
    require(len(files) == 98 and {p.stem for p in files} == targets, "Incorrect 1.3.1 case set")
    hash_all = hashlib.sha256()

    def read(p):
        data = p.read_bytes().replace(b"\r\n", b"\n")
        hash_all.update(p.relative_to(root).as_posix().encode() + b"\0" + hashlib.sha256(data).digest())
        return json.loads(data)

    totals = Counter(cases=98, unequal_known_limits=0, explicit_weights=0,
                     changed_instances=0, changed_server_segments=0)
    cases, examples, changes = {}, [], []
    worst = 0.
    for path in files:
        case = path.stem
        cfg = read(path)["config"]
        hw = cfg["hosts"]
        results = root / "results" / case
        segments = read(results / "segments.json")
        summary = read(results / "summary.json")
        n = Counter(segments=len(segments))
        n["complete_center_cases" if summary["center_kWh"] is not None else "partial_center_cases"] = 1
        for seg in segments:
            now = seg["start"]
            tag = f"{case} {now}"
            watts = seg["power_kW"]
            inf, train, other = [], [], []
            for a in seg["inference"]:
                key = a["instance_id"]
                slots = a["slots"]
                m = len(slots)
                n["inference_instances"] += 1
                n["inference_slots"] += m
                pairs = [cap(hw[h], i) for h, i in slots]
                require(pairs == a["limits"] and m > 0, tag + " limits")
                limits = [x[0] for x in pairs]
                cross = len({h for h, i in slots}) > 1
                unequal = len(set(limits) - {None}) > 1
                explicit = key in cfg["deployments"][a["group"]].get("slot_weights", {})
                if cross:
                    n["cross_host_instances"] += 1
                if unequal:
                    n["unequal_known_limits"] += 1
                if explicit:
                    n["explicit_weights"] += 1
                if None in limits:
                    n["limit_unavailable"] += 1
                if "error" in a:
                    pre = None
                    n["prediction_unavailable"] += 1
                else:
                    pre = a["ref_W"] * (1 if a["rho"] == 1 else a["k_raw"])
                    require(same(pre, a["precap_W"]), tag + " endpoint")
                old = clipped(pre, total(limits))
                require(same(old, a["used_W"]), tag + " archived W")
                mean = None if pre is None else pre / m
                cards = [clipped(mean, x) for x in limits]
                new = total(cards)
                if new is None:
                    n["unresolved_instances"] += 1
                else:
                    n["resolved_instances"] += 1
                    if any(x < mean for x in cards):
                        n["capped_instances"] += 1
                row = dict(case=case, start=now, instance_id=key, slots=slots,
                           limits_W=limits, precap_W=pre, old_W=old,
                           new_cards_W=cards, new_W=new)
                if cross or unequal or explicit or new is None or case == "varied":
                    examples.append(row)
                if not same(old, new):
                    n["changed_instances"] += 1
                    changes.append(row)
                inf.append(new)
            for job in seg["training"]:
                n["training_jobs_by_segment"] += 1
                cards = []
                for h, rec in job["hosts"].items():
                    for item in rec["cards"]:
                        x = clipped(item["precap_W"], cap(hw[h], item["slot"])[0])
                        require(same(x, item["used_W"]), tag + " training card W")
                        cards.append(x)
                require(len(cards) == job["N"] and same(total(cards), job["job_gpu_W"]),
                        tag + " training job W")
                train.append(total(cards))
            # Only CPU / residual / direct-B values adopted by 1.3.1 are reused.
            # Whole-host state and bare-card terms are reconstructed from configuration.
            hosts = seg["hosts"]
            require(len(hosts) == len(hw) and {h["host_id"] for h in hosts} == hw.keys(),
                    tag + " host identities")
            for rec in hosts:
                states = hw[rec["host_id"]]["states_W"]
                if rec["path"] == "whole":
                    other.append(states.get(rec["state"]))
                    continue
                other.extend(states.get(mode) for _, mode in rec["bare_slots"])
                if rec["path"] == "direct":
                    other.append(rec["B_W"])
                elif rec["path"] == "split":
                    other.extend([rec["C_W"], rec["R_W"]])
                else:
                    require(rec["path"] is None and rec["B_W"] is None, tag + " profile")
                    other.append(None)
            old = None if watts["server"] is None else watts["server"] * 1000
            new = total(inf + train + other)
            if new is None:
                n["unresolved_server_segments"] += 1
            if old is not None and new is not None:
                worst = max(worst, abs(old-new))
            if not same(old, new):
                n["changed_server_segments"] += 1
                changes.append(dict(case=case, start=now, old_server_W=old, new_server_W=new))
        totals.update(n)
        cases[case] = dict(n)
    require(hash_all.hexdigest() == SUBSET, "1.3.1 data drift: inspect reference and line endings")
    keys = ("cross_host_instances", "unequal_known_limits", "explicit_weights", "capped_instances",
            "prediction_unavailable", "limit_unavailable", "unresolved_server_segments",
            "partial_center_cases", "changed_instances", "changed_server_segments")
    return dict(scope="1.3.1 archive only; no new version, L/B, or facility solver executed",
                normalized_files_sha256=SUBSET, counts=dict(totals), max_server_abs_delta_W=worst,
                cases_by_condition={k: [c for c in cases if cases[c].get(k)] for k in keys},
                examples=examples, differences=changes, cases=cases)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    dest = args.out.resolve()
    root = args.repo.resolve()
    if dest.is_relative_to(root / BASE):
        p.error("keep the baseline read-only")
    report = scan(root)
    dest.parent.mkdir(exist_ok=True, parents=True)
    with dest.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps(report["counts"], sort_keys=True))
    if report["differences"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
