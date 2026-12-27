"""Separate R4 audit of released CPU forecasts. Only the final pass reads revision results."""
import csv
import hashlib
import json
import os
import struct
from collections import Counter, defaultdict
from decimal import Decimal as D, getcontext
from itertools import product
from pathlib import Path

B = Path(__file__).resolve().parents[1]
O = Path(os.getenv("REV_OUT", B)).resolve()
S = Path(os.getenv("REV_LOCAL", B.parent)).resolve()
P = Path(os.getenv("REV_BASE", S / ".runtime/publish5/readback/Training/step5")).resolve()
A = (O / "audit/independent").resolve()
if not __debug__ or not (O == B or O.is_relative_to(B / ".runtime")) or not A.is_relative_to(O):
    raise RuntimeError("Use assertions and an isolated output directory inside revision")
getcontext().prec = 40
EPS = D("1e-9")
SCHEMES = ("prior", "prior_disjoint")
POLICIES = ("C1", "C3B300", "LoRA_only")
VIEWS = ("native", "service")
PERIODS = ("q15", "first", "later")
PIN = "fc94a8bcd6b06682e19f02cb17dc4049c96f18454510dc3dd222eb929e0f6ab9"
sources = {}


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def rows(file):
    with file.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def save(name, records):
    A.mkdir(exist_ok=True, parents=True)
    path = A / name
    assert path.resolve().parent == A
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0]))
        w.writeheader()
        w.writerows(records)


def index(it, key):
    out = {}
    for r in it:
        i = key(r)
        assert i not in out, i
        out[i] = r
    return out


def source(name):
    path = P / name
    digest = sha(path)
    assert digest == manifest[name], name
    sources[name] = digest
    return path


def original(name):
    return rows(source(name))


def select():
    """Select one locked branch per run without reading evaluation data."""
    global manifest
    assert sha(P / "PUBLIC_MANIFEST.csv") == PIN
    manifest = {x["path"]: x["sha256"] for x in rows(P / "PUBLIC_MANIFEST.csv")}
    locked = json.loads(source("audit/forecast_lock.json").read_bytes())
    assert len(locked["sha256"]) == 6
    for name, digest in locked["sha256"].items():
        source(name)
        assert sources[name] == digest
    requests = index(original("audit/requests.csv"), lambda r: r["run_id"])
    folds = index(original("audit/folds.csv"), lambda r: (r["scheme"], r["run_id"]))
    forecast = index(original("results/locked.csv"),
                     lambda r: (r["scheme"], r["fold"], r["run_id"], r["method"]))
    assert len(requests) == 46 and len(forecast) == locked["requests"] == 4784
    params = defaultdict(list)
    for param in original("registry/folds.csv"):
        params[param["params_id"]].append(param)
    chosen = []
    for s, run in product(SCHEMES, sorted(requests)):
        req, fold = requests[run], folds[s, run]
        business = req["business"]
        mixed = {"SD": "C1", "LoRA": "C3B300"}[business]
        for policy in POLICIES:
            name = mixed if policy == "LoRA_only" else policy
            f = forecast[s, fold["fold"], run, name]
            assert f["start_s"] == req["origin_s"] == "0" and f["end_s"] == req["horizon_s"]
            history = set(filter(None, fold["history"].split("|")))
            same = {r for r in history if requests[r]["business"] == business}
            assert run not in history and len(history) == int(f["history_n"])
            assert int(f["same_business_n"]) == len(same)
            branch, model, reason = (("direct", name, "") if same else
                                     ("fallback", "C0", "business_missing") if history else
                                     ("unknown", "unknown", "no_history"))
            assert (f["branch"], f["executed_method"], f["fallback_reason"]) == (branch, model, reason)
            assert (int(f["native"]), int(f["service"])) == (bool(same), bool(history))
            wanted = {}
            if model == "C3B300":
                assert f["boundary_s"] == "300"
                wanted.update(start300_W=f["head_W"], body300_W=f["run_W"])
            else:
                assert not f["head_W"] and not f["boundary_s"]
                if history:
                    wanted["full_W"] = f["run_W"]
                else:
                    assert not f["run_W"] and not f["params_id"]
            values = {}
            for par in params.get(f["params_id"], []):
                assert par["fold"] == f["fold"] and par["model"] == model and par["use_stage"] == "fold"
                assert par["platform"] == req["platform"] and par["cpu_scope"] == req["domain"]
                assert par["business"] == (business if same else "pooled")
                assert set(par["used"].split("|")) == (same or history)
                assert par["parameter"] not in values
                values[par["parameter"]] = par["value"]
            assert values == wanted
            chosen.append(dict(scheme=s, policy=policy, run_id=run, business=business,
                               node_count=int(req["nodes"]), fold=f["fold"], requested=name,
                               executed=model, branch=branch, params_id=f["params_id"],
                               reason=reason, head_W=f["head_W"], run_W=f["run_W"],
                               history_n=len(history), same_business_n=len(same),
                               parameter_jobs=len(same or history)))
    save("selection.csv", chosen)
    return index(chosen, lambda x: (x["scheme"], x["policy"], x["run_id"]))


# No relative tolerance. Missing strings, IDs and metadata must match literally.
checks = {}


def compare(route, key, actual, expected):
    for field, value in expected.items():
        found = actual[field]
        identity = (route, field)
        row = checks.setdefault(identity, dict(route=route, field=field, count=0, blank=0,
                                               numeric=0, max_abs_diff="", at="", status="PASS"))
        row["count"] += 1
        if isinstance(value, (D, int)):
            diff = abs(D(found) - value)
            assert diff.is_finite() and diff <= EPS, (route, key, field, found, value)
            if not row["numeric"] or diff > row["max_abs_diff"]:
                row.update(max_abs_diff=diff, at="|".join(map(str, key)))
            row["numeric"] += 1
        else:
            assert value == found, (route, key, field, found, value)
            row["blank"] += value == ""


def clipped_quarters():
    """Intersect actual microsecond blocks and reproduce original ordered <i8 endpoint bytes."""
    masks = defaultdict(list)
    for r in original("results/meter/masks.csv"):
        if r["mask"] == "joint":
            a, b = int(r["start_us"]), int(r["end_us"])
            seq = masks[r["run_id"]]
            assert b > a >= 0 and (not seq or seq[-1][1] <= a)
            seq.append((a, b))
    obs = {}
    for r in original("results/windows.csv"):
        if (r["scale_s"], r["eligible"], r["is_tail"]) != ("900", "1", "0"):
            continue
        run, start, end = r["run_id"], D(r["start_s"]), D(r["end_s"])
        assert end - start == 900 and start % 900 == 0
        lo, hi = int(1000000 * start), int(1000000 * end)
        clips = [(max(lo, a), min(hi, b)) for a, b in masks[run] if lo < b and a < hi]
        seconds = D(sum(b - a for a, b in clips)) / 1000000
        head = D(sum(max(0, min(300000000, b) - a) for a, b in clips)) / 1000000
        code = hashlib.sha256(b"".join(struct.pack("<qq", *c) for c in clips)).hexdigest()
        assert (run, start) not in obs and 0 <= head <= seconds <= 900 and D(r["cpu_W"]) > 0
        compare("mask_to_window", (run, start), r, dict(valid_s=seconds, support_sha256=code))
        obs[run, start] = dict(run_id=run, business=r["business"], start_s=start, end_s=end,
                               valid_s=seconds, node_count=int(r["nodes"]), support_sha256=code,
                               observed_W=D(r["cpu_W"]), h=head, joint_fragments=len(clips))
    assert len(obs) == 334
    return obs


def scope(r):
    return (r["scheme"] in SCHEMES and r["method"] in POLICIES[:2] and r["scale_s"] == "900")


def validate_windows(sel, obs):
    """Use released point forecasts after a separate integral and support check."""
    web = index(original("web/quarters.csv"), lambda w: (w["run_id"], D(w["start_s"])))
    assert web.keys() == obs.keys()
    pred = index((r for r in original("results/predictions.csv") if scope(r)),
                 lambda w: (w["scheme"], w["method"], w["run_id"], D(w["start_s"])))
    assert len(pred) == len(obs) * 4
    acc = {}
    for (run, t), o in sorted(obs.items()):
        shared = {k: v for k, v in o.items() if k not in ("business", "h", "joint_fragments")}
        compare("web_support", (run, t), web[run, t], dict(shared, business=o["business"]))
        for s, method in product(SCHEMES, POLICIES[:2]):
            key = (s, method, run, t)
            r, f = pred[key], sel[s, method, run]
            assert f["business"] == o["business"] and f["node_count"] == o["node_count"]
            h = o["h"] if f["executed"] == "C3B300" else ""
            est = err = net = absolute = ""
            if f["branch"] != "unknown":
                est = D(f["run_W"])
                if h != "":
                    est = (est * (o["valid_s"] - h) + D(f["head_W"]) * h) / o["valid_s"]
                err = est - o["observed_W"]
                net = err * o["valid_s"] * o["node_count"] / 3600000
                absolute = abs(net)
            compare("published_predictions", key, r, dict(
                shared, fold=f["fold"], params_id=f["params_id"], host_scope="mean_node",
                eligible="1", is_tail="0", executed_method=f["executed"], support=f["branch"],
                fallback_reason=f["reason"], predicted_W=est, error_W=err, group_net_kWh=net,
                abs_group_kWh=absolute, head_valid_s=h))
            if s == "prior":
                compare("web_method", key, web[run, t],
                        {method + "_" + k: v for k, v in dict(
                            W=est, support=f["branch"], executed=f["executed"],
                            error_W=err, group_net_kWh=net).items()})
            # From here on use the original, unrounded published forecast, not the recomputation.
            if r["predicted_W"]:
                est = D(r["predicted_W"])
                err = est - o["observed_W"]
                net = err * o["valid_s"] * o["node_count"] / 3600000
                absolute = abs(net)
            acc[key] = dict(shared, business=o["business"], fold=f["fold"], branch=r["support"],
                            requested=method, executed=r["executed_method"], params_id=r["params_id"],
                            predicted_W=est, error_W=err, net_kWh=net, abs_kWh=absolute,
                            head_valid_s=h)
    return acc


def by_job(points):
    t = sum(x["valid_s"] for x in points)
    def weighted(fn):
        return sum(x["valid_s"] * fn(x) for x in points) / t
    return dict(windows=len(points), valid_s=t, node_h=t * points[0]["node_count"] / 3600,
                MAE_W=weighted(lambda x: abs(x["error_W"])), bias_W=weighted(lambda x: x["error_W"]),
                MAPE_pct=weighted(lambda x: 100 * abs(x["error_W"]) / x["observed_W"]),
                group_net_kWh=sum(x["net_kWh"] for x in points),
                group_abs_kWh=sum(x["abs_kWh"] for x in points),
                max_abs_W=max(abs(x["error_W"]) for x in points))


def validate_jobs(sel, acc):
    scores = index((r for r in original("results/job_scores.csv") if scope(r)
                    and r["period"] in PERIODS and r["comparison"] == "single"),
                   lambda r: (r["scheme"], r["method"], r["run_id"], r["period"]))
    assert len(scores) == 552
    parts = defaultdict(list)
    for (s, m, run, t), x in sorted(acc.items()):
        for period in ("q15", "first" if t == 0 else "later"):
            parts[s, m, run, period].append(x)
    for key, r in scores.items():
        s, m, run, period = key
        f = sel[s, m, run]
        data = parts[key]
        scored = bool(data) and f["branch"] != "unknown"
        code = json.dumps([(float(x["start_s"]), x["support_sha256"]) for x in data],
                          separators=(",", ":")).encode()
        attrs = dict(fold=f["fold"], business=f["business"], nodes=f["node_count"],
                     branch=f["branch"], executed_method=f["executed"], params_id=f["params_id"],
                     support_key=hashlib.sha256(code).hexdigest(), windows=len(data),
                     valid_s=sum(x["valid_s"] for x in data), scored=int(scored),
                     native_scored=int(scored and f["branch"] == "direct"),
                     reason=f["reason"] if data else "no_complete_window")
        vals = by_job(data) if scored else {}
        for k in ("MAE_W", "bias_W", "MAPE_pct", "group_net_kWh", "group_abs_kWh", "max_abs_W"):
            attrs[k] = vals.get(k, "")
        compare("published_job_scores", key, r, attrs)
    return scores


def paired(sel, obs, acc):
    coverage, windows, jobs, support = [], [], [], []
    for (run, t), o in sorted(obs.items()):
        details = {k: v for k, v in o.items() if k != "h"}
        support.append(dict(details, valid_us=o["valid_s"] * 1000000, head_valid_s=o["h"]))
    parts = defaultdict(list)
    for s, run in product(SCHEMES, sorted({x[0] for x in obs})):
        times = sorted(t for r, t in obs if r == run)
        f = {p: sel[s, p, run] for p in POLICIES}
        w = {(p, t): acc[s, f[p]["requested"], run, t] for p, t in product(POLICIES, times)}
        served = {p: {t for t in times if w[p, t]["predicted_W"] != ""} for p in POLICIES}
        direct = {p: {t for t in served[p] if w[p, t]["branch"] == "direct"} for p in POLICIES}
        common = dict(native=set.intersection(*direct.values()), service=set.intersection(*served.values()))
        for p in POLICIES:
            meta = {k: v for k, v in f[p].items() if k not in ("head_W", "run_W")}
            coverage.append(dict(meta, observed_windows=len(times), eligible_seconds=sum(
                obs[run, t]["valid_s"] for t in times), served_windows=len(served[p]),
                native_windows=len(direct[p]), paired_native=len(common["native"]),
                paired_service=len(common["service"])))
            for v in VIEWS:
                for t in sorted(common[v]):
                    x, o = w[p, t], obs[run, t]
                    windows.append(dict(x, scheme=s, policy=p, view=v, reason=f[p]["reason"],
                                        run_W=D(f[p]["run_W"]), head_W=D(f[p]["head_W"]) if f[p]["head_W"] else "",
                                        head_valid_s=o["h"], used_head_s=x["head_valid_s"] or 0,
                                        valid_us=o["valid_s"] * 1000000, joint_fragments=o["joint_fragments"]))
                    for period in ("q15", "first" if t == 0 else "later"):
                        parts[s, v, period, p, run].append(x)
    for (s, v, period, p, run), data in sorted(parts.items()):
        row = data[0]
        j = by_job(data)
        base = by_job(parts[s, v, period, "C1", run])
        delta = j["MAE_W"] - base["MAE_W"]
        outcome = "loss" if delta > EPS else "win" if delta < -EPS else "tie"
        jobs.append(dict(scheme=s, view=v, period=period, policy=p, run_id=run,
                         business=row["business"], fold=row["fold"], node_count=row["node_count"],
                         jobs=1, windows=j["windows"], valid_s=j["valid_s"], node_h=j["node_h"],
                         MAE_job_W=j["MAE_W"], MAPE_job_pct=j["MAPE_pct"], bias_job_W=j["bias_W"],
                         MAE_time_W=j["MAE_W"], MAE_node_time_W=j["MAE_W"], bias_time_W=j["bias_W"],
                         bias_node_time_W=j["bias_W"], net_group_kWh=j["group_net_kWh"],
                         abs_group_kWh=j["group_abs_kWh"], observed_group_kWh=sum(
                             x["observed_W"] * x["valid_s"] * x["node_count"] for x in data) / 3600000,
                         C1_MAE_W=base["MAE_W"], delta_MAE_W=delta, vs_C1=outcome,
                         delta_abs_kWh=j["group_abs_kWh"] - base["group_abs_kWh"],
                         delta_net_kWh=j["group_net_kWh"] - base["group_net_kWh"],
                         delta_bias_W=j["bias_W"] - base["bias_W"], branch=row["branch"],
                         executed=row["executed"], params_id=row["params_id"], max_window_abs_W=j["max_abs_W"]))
    return support, coverage, windows, jobs


def statistics(block, ties):
    n = len(block)
    def total(key):
        return sum(j[key] for j in block)
    def weighted(key):
        return sum(j[key] * j["valid_s"] for j in block) / total("valid_s")
    worst = max(block, key=lambda j: j["MAE_job_W"])
    largest = max(block, key=lambda j: j["abs_group_kWh"])
    harm = max(block, key=lambda j: j["delta_MAE_W"])
    benefit = min(block, key=lambda j: j["delta_MAE_W"])
    counts = Counter(j["vs_C1"] for j in block)
    sets = {}
    for label, score, k, sign in (
            ("worst_MAE_W", worst["MAE_job_W"], "MAE_job_W", 1),
            ("worst_abs_kWh", largest["abs_group_kWh"], "abs_group_kWh", 1),
            ("max_loss_W", harm["delta_MAE_W"], "delta_MAE_W", 1),
            ("max_gain_W", -benefit["delta_MAE_W"], "delta_MAE_W", -1)):
        tied = sorted(j["run_id"] for j in block if abs(j[k] * sign - score) <= EPS and score > EPS)
        sets[label] = "|".join(tied)
        if len(tied) > 1:
            ties.append(dict(field=label, extreme=score, ids="|".join(tied), count=len(tied)))
    return dict(jobs=n, windows=total("windows"), valid_s=total("valid_s"), node_h=total("node_h"),
                MAE_job_W=total("MAE_job_W") / n, bias_job_W=total("bias_job_W") / n,
                MAPE_job_pct=total("MAPE_job_pct") / n, MAE_time_W=weighted("MAE_job_W"),
                bias_time_W=weighted("bias_job_W"), MAE_node_time_W=total("abs_group_kWh") * 1000 / total("node_h"),
                bias_node_time_W=total("net_group_kWh") * 1000 / total("node_h"),
                net_group_kWh=total("net_group_kWh"), abs_group_kWh=total("abs_group_kWh"),
                observed_group_kWh=total("observed_group_kWh"), win=counts["win"], tie=counts["tie"],
                loss=counts["loss"], worst_job=worst["run_id"], worst_MAE_W=worst["MAE_job_W"],
                worst_abs_energy_job=largest["run_id"], worst_abs_kWh=largest["abs_group_kWh"],
                most_harmed_job=harm["run_id"] if counts["loss"] else "",
                max_loss_W=harm["delta_MAE_W"] if counts["loss"] else "",
                most_improved_job=benefit["run_id"] if counts["win"] else "",
                max_gain_W=-benefit["delta_MAE_W"] if counts["win"] else "",
                fallback_jobs=sum(j["branch"] == "fallback" for j in block),
                worst_ids=sets["worst_MAE_W"], worst_energy_ids=sets["worst_abs_kWh"],
                harmed_ids=sets["max_loss_W"], improved_ids=sets["max_gain_W"],
                duration_longest_s=max(j["valid_s"] for j in block))


def aggregate(jobs, scores):
    by_group = defaultdict(list)
    for j in jobs:
        for business in ("ALL", j["business"]):
            by_group[j["scheme"], j["view"], j["period"], j["policy"], business].append(j)
    metrics = {}
    extrema = []
    for (s, v, period, p, b), block in sorted(by_group.items()):
        key = (s, v, period, p, b)
        ties = []
        labels = dict(scheme=s, view=v, period=period, policy=p, business=b)
        metrics[key] = dict(labels, **statistics(block, ties))
        extrema.extend(dict(labels, **tie) for tie in ties)
        # strata.csv carries counts. Independently reconstruct each contributing ID set from job_scores.
        source_ids = {r["run_id"] for r in scores.values() if r["scheme"] == s and r["period"] == period
                      and b in ("ALL", r["business"]) and r["scored"] == "1"
                      and (v == "service" or r["native_scored"] == "1")
                      and r["method"] == (p if p != "LoRA_only" else
                                         "C1" if r["business"] == "SD" else "C3B300")}
        ids = {j["run_id"] for j in block}
        assert ids == source_ids and len(ids) == len(block)
        compare("source_ids", key, {"matched": len(ids)}, {"matched": len(source_ids)})
    assert len(metrics) == 108
    strata = index((r for r in original("results/strata.csv") if scope(r) and r["comparison"] == "single"
                    and r["axis"] == "business" and r["period"] in PERIODS and r["support_set"] in VIEWS),
                   lambda r: (r["scheme"], r["support_set"], r["period"], r["method"], r["level"]))
    assert len(strata) == 48
    for key, ref in strata.items():
        m = metrics[key]
        compare("strata", key, ref, dict(
            paired_jobs=m["jobs"], windows=m["windows"], valid_s=m["valid_s"], MAE_W=m["MAE_job_W"],
            bias_W=m["bias_job_W"], MAPE_pct=m["MAPE_job_pct"], duration_MAE_W=m["MAE_time_W"],
            worst_job=m["worst_job"], worst_MAE_W=m["worst_MAE_W"], group_net_kWh=m["net_group_kWh"],
            group_abs_kWh=m["abs_group_kWh"], direct_jobs=m["jobs"] - m["fallback_jobs"],
            fallback_jobs=m["fallback_jobs"], observed_group_kWh=m["observed_group_kWh"]))
    synthesis = []
    for s, v, period, p in product(SCHEMES, VIEWS, PERIODS, POLICIES):
        key = (s, v, period, p, "ALL")
        lora, sd = ("C3B300", "C1") if p == "LoRA_only" else (p, p)
        pair = [strata[s, v, period, lora, "LoRA"], strata[s, v, period, sd, "SD"]]
        def add(field):
            return sum(D(ref[field]) for ref in pair)
        def weighted(field, weight="paired_jobs"):
            return sum(D(ref[field]) * D(ref[weight]) for ref in pair) / add(weight)
        calc = dict(jobs=add("paired_jobs"), windows=add("windows"), valid_s=add("valid_s"),
                    MAE_job_W=weighted("MAE_W"), bias_job_W=weighted("bias_W"), MAPE_job_pct=weighted("MAPE_pct"),
                    MAE_time_W=weighted("duration_MAE_W", "valid_s"),
                    net_group_kWh=add("group_net_kWh"), abs_group_kWh=add("group_abs_kWh"),
                    observed_group_kWh=add("observed_group_kWh"), fallback_jobs=add("fallback_jobs"))
        compare("strata_blend", key, metrics[key], calc)
        synthesis.append(dict(scheme=s, view=v, period=period, policy=p, LoRA_method=lora, SD_method=sd,
                              LoRA_jobs=pair[0]["paired_jobs"], SD_jobs=pair[1]["paired_jobs"],
                              diff_MAE_W=calc["MAE_job_W"] - metrics[key]["MAE_job_W"], **calc))
    save("extreme_ties.csv", extrema)
    save("strata_blend.csv", synthesis)
    save("metrics.csv", list(metrics.values()))
    return list(metrics.values())


def match_revision(file, expected, fields):
    def key(r):
        return tuple(D(r[k]) if k == "start_s" else r[k] for k in fields.split())
    predicted = index(expected, key)
    actual = index(rows(O / file), key)
    assert actual.keys() == predicted.keys(), (file, actual.keys() ^ predicted.keys())
    for i, e in predicted.items():
        assert actual[i].keys() == e.keys(), (file, actual[i].keys() ^ e.keys())
        compare(file, i, actual[i], e)
    return dict(file=file, key=fields, matched_rows=len(actual), matched_columns=len(expected[0]),
                missing_keys=0, extra_keys=0, duplicate_keys=0, status="PASS")


def main():
    sel = select()
    saved = sha(A / "selection.csv")
    obs = clipped_quarters()
    acc = validate_windows(sel, obs)
    scores = validate_jobs(sel, acc)
    support, coverage, windows, jobs = paired(sel, obs, acc)
    metrics = aggregate(jobs, scores)
    assert sha(A / "selection.csv") == saved
    locks = index(original("results/locked.csv"),
                  lambda x: (x["scheme"], x["fold"], x["run_id"], x["method"]))
    selections = [dict(locks[s, f["fold"], run, f["requested"]], policy=p, business=f["business"],
                       nodes=f["node_count"]) for (s, p, run), f in sel.items()]
    tables = [
        match_revision("results/selection.csv", selections, "scheme policy run_id"),
        match_revision("audit/support.csv", support, "run_id start_s"),
        match_revision("results/coverage.csv", coverage, "scheme policy run_id"),
        match_revision("results/windows.csv", windows, "scheme view policy run_id start_s"),
        match_revision("results/job_scores.csv", jobs, "scheme view period policy run_id"),
        match_revision("results/metrics.csv", metrics, "scheme view period policy business"),
    ]
    save("tables.csv", tables)
    save("checks.csv", [checks[k] for k in sorted(checks)])
    hashes = [dict(path=k, sha256=v) for k, v in sorted(sources.items())]
    save("source_sha256.csv", hashes)
    print(f"PASS. Locked choices {len(sel)}, SHA256 {saved}.")
    for row in tables:
        print(row["file"], row["matched_rows"], "rows x", row["matched_columns"], "columns")
    print("Worst absolute difference by field is in audit/independent/checks.csv.")


if __name__ == "__main__":
    main()

