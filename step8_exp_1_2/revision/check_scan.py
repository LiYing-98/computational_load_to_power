"""Cross-check the public API for every registered reference, including exact float boundaries."""

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd

sys.dont_write_bytecode = True
import planning as api

OUT = Path(__file__).resolve().parent / "evidence/scan"
FEATURE_SHA = "c58ef613f1a82d33b84511c9be1f5a34e849ba955d5f225f687fd85ac8d89281"
FIXED = {0.99: "99", 0.999: "99p9", 0.9999: "99p99", 1.: "100"}
TAIL = "high_endpoint_interpolation"


def check(condition, ref, x, detail):
    if not condition:
        raise ValueError(f"{ref} rho={x!r} {detail}")


def neighbors(value):
    return {value, math.nextafter(value, -math.inf), math.nextafter(value, math.inf)}


def scan(ref, split, feature, native, model):
    from ratio_methods import predict
    domain = model["domain"]
    ok = native in {api.SEEN, api.SPARSE, api.OUTSIDE}
    bounds = api.get_bounds(feature)
    check(bounds["bounds_available"] == ok and bounds["policy_version"] == api.POLICY, ref, None, bounds)
    key = tuple(feature[c] for c in domain.keys)
    probes = set(FIXED) | neighbors(1.) | {0., math.nextafter(0., 1.)}
    lo = hi = end = None
    if ok:
        seq = domain.ranges[key]
        lo, hi = float(seq[0]), float(seq[-1])
        check(0 < lo <= hi < 1, ref, None, "invalid stored range")
        probes.update(map(float, np.linspace(lo, 1., 101)))
        probes.update(neighbors(lo) | neighbors(hi) | {lo/2, hi + (1-hi)/2})
        # Verify old gap transitions on both sides of the original 5 pp cut.
        for left, right in zip(seq, seq[1:]):
            if right-left > 0.1:
                probes.update(neighbors(float(left)+.05) | neighbors(float(right)-.05))
                probes.add(float((left+right)/2))
        internal = sorted(x for x in probes if lo <= x <= hi)
        frame = pd.DataFrame({api.RHO: internal, **feature}, columns=model["spec"]["columns"])
        direct = dict(zip(internal, map(float, predict(model, frame)), strict=True))
        end = direct[hi]
    else:
        probes.update(map(float, np.linspace(0., 1., 101)))
        check(bounds["unavailable_reason"] == native, ref, None, bounds)
    check((bounds["rho_min"], bounds["rho_max"]) == (lo, hi), ref, None, bounds)
    xs = sorted(probes)
    output = api.predict_many(xs, feature)
    detail = dict(paper_row_id=ref, split=split, cap=key[0], gpu=key[1], cards=key[2],
                  variable_domain="supported" if ok else native, rho_min=lo, rho_max=hi,
                  k_end=end, n_probes=len(xs), singleton=bool(ok and lo == hi))
    counts, worst = Counter(), 0.
    for x, result in zip(xs, output, strict=True):
        k = result["predicted_power_ratio"]
        desired, reason, status, method = None, None, None, "not_available"
        if x == 1:
            desired, status, method = 1., api.ANCHOR, "reference_anchor"
        elif x == 0 or x > 1:
            status = "outside_study_load_definition"
            reason = "zero_demand" if x == 0 else "overload"
        elif not ok:
            status = reason = native
        else:
            nearest = float(np.abs(seq-x).min())
            check(result["nearest_training_distance"] == nearest, ref, x, "nearest training distance")
            check((result["rho_min"], result["rho_max"]) == (lo, hi), ref, x, "range mismatch")
            if x < lo:
                status, reason = api.OUTSIDE, "below_minimum_load"
            elif x <= hi:
                desired, method = direct[x], "direct"
                status = api.SPARSE if nearest > .05 else api.SEEN
            else:
                method, status = TAIL, api.OUTSIDE
                check(result["k_end"] == end, ref, x, "endpoint differs from original tree")
                desired = end + (x-hi)/(1-hi) * (1-end)
        check(result["prediction_available"] == (desired is not None) and
              result["prediction_method"] == method and result["unavailable_reason"] == reason and
              result["original_support_status"] == result["support_status"] == status and
              result["policy_version"] == api.POLICY and result["predicted_power_W"] is None and
              result["transfer_validation_status"] == "not_yet_validated", ref, x, result)
        if desired is None:
            check(k is None, ref, x, result)
        else:
            check(math.isfinite(k) and k > 0, ref, x, result)
            err = abs(k-desired)
            check(err <= (1e-14 if method == TAIL else 0), ref, x, result)
            worst = max(worst, err)
        counts[method] += 1
        counts["sparse_direct"] += int(status == api.SPARSE)
        if x in FIXED:
            detail[f"method_{FIXED[x]}"] = method
            detail[f"k_{FIXED[x]}"] = k
    for name in ("direct", "sparse_direct", TAIL, "reference_anchor", "not_available"):
        detail["n_"+name] = counts[name]
    detail["max_abs_k_error"] = worst
    return detail


def main():
    source = api.BASE / "01_data/reference_features.parquet"
    check(hashlib.sha256(source.read_bytes()).hexdigest() == FEATURE_SHA, None, None, "feature table changed")
    refs = pd.read_parquet(source, columns=["paper_row_id", "split", *api.FIELDS])
    check(len(refs) == 565 and refs.paper_row_id.is_unique, None, None, "incomplete reference list")
    model = api.load_model()
    # The archived classifier at 0.5 independently tests the marginal and joint feature envelopes.
    probe = refs[list(api.FIELDS)].assign(rho_request=.5)
    statuses = model["domain"].assess(probe)
    rows = []
    for row, status in zip(refs.to_dict("records"), statuses, strict=True):
        ref, split = row.pop("paper_row_id"), row.pop("split")
        rows.append(scan(ref, split, row, status, model))
    table = pd.DataFrame(rows)
    covered = table[table.variable_domain == "supported"]
    summary = dict(result="PASS", policy_version=api.POLICY, registered=len(table),
                   variable_support=len(covered), no_variable_support=len(table)-len(covered),
                   variable_domain=table.variable_domain.value_counts().to_dict(),
                   supported_by_split=covered.split.value_counts().to_dict(),
                   singleton_ranges=int(table.singleton.sum()), uniform_probes=101,
                   totals={name: int(table[name].sum()) for name in table if name.startswith("n_")},
                   in_range_checks=int(covered.n_direct.sum() + covered["n_"+TAIL].sum() + len(covered)),
                   max_abs_k_error=float(table.max_abs_k_error.max()),
                   notes="API ratios only. The 100% identity does not certify a Step8 absolute prediction.")
    OUT.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUT / "deployments.csv", index=False, lineterminator="\n")
    report = json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False)
    (OUT / "summary.json").write_text(report+"\n", encoding="utf-8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
