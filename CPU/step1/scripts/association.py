"""CPU_step1 B/C. Subject to the A gate and the pre-registered analysis protocol."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "00_protocol/analysis_protocol.json"
B = ROOT / "02_cpu_contribution"
C = ROOT / "03_cpu_gpu_association"
DATA = ROOT / "01_data"
LOCK = ROOT / "04_mapping_modeling/candidate_lock.json"
SCORED = ROOT / "05_evaluation/scored_predictions.parquet"
EDGES = C / "development/bin_edges.json"
FROZEN = "68fb6b481226d6979117143b2b757c057467e9880cae39d2fc2b61ac9610b362"
G, Y = "P_GPU_W", "P_proxy_W"
RATIO, SHARE = "proxy_to_gpu", "proxy_share"
GROUP, MODEL, REPEAT, SEQ = "scan_group_id", "model_id", "num_request_repeats", "max_num_seqs"
NA = np.nan
PERCENTILES = [0.10, 0.25, 0.5, 0.75, 0.90]


def protocol():
    registered = PROTOCOL.read_text(encoding="utf-8")
    if hashlib.sha256(registered.encode()).hexdigest() != FROZEN:
        raise ValueError("B/C analysis protocol changed. Review before proceeding.")
    return json.loads(registered)


P = protocol()
METRICS = list(P["metrics"])
PREDICTORS = P["association"]["predictors"]
RULE = P["group"]
BOOT = P["association"]["bootstrap"]
DIMENSIONS = P["grouping"]["categorical"] + list(P["grouping"]["fixed_upper_bounds"]) + P["grouping"]["development_quantiles"]
STATUS = "proxy_only"


def validate_stable(d):
    if d.empty or not d.eligible_proxy.eq(True).all() or not d.is_stable.eq(True).all():
        raise ValueError("No eligible support or stable cohort is contaminated")
    if any(d[k].isna().any() or not d[k].is_unique for k in ("run_id", "run_key")):
        raise ValueError("Missing or repeated run key")
    if d[[GROUP, MODEL, SEQ, REPEAT, "split", "num_gpus"]].isna().any().any():
        raise ValueError("Incomplete identity")
    if not d.split.isin(["development", "confirmatory"]).all():
        raise ValueError("Unexpected split")
    if d.groupby(MODEL).split.nunique().max() != 1 or (d.groupby(GROUP)[[MODEL, "num_gpus", "task"]].nunique() != 1).any().any():
        raise ValueError("Cross-split model or inconsistent scan identity")
    if not np.isfinite(d[[G, Y, "num_gpus"]].to_numpy(float)).all() or (d[Y] < 0).any() or (d[[G, "num_gpus"]] <= 0).any().any():
        raise ValueError("Invalid power or denominator")
    np.testing.assert_allclose(d[RATIO], d[Y]/d[G], rtol=1e-8, atol=1e-10)
    np.testing.assert_allclose(d[SHARE], d[Y]/(d[G]+d[Y]), rtol=1e-8, atol=1e-10)


def read_eligible(mode):
    if mode not in ("development","full"):
        raise ValueError("Unsupported analysis phase")
    gate = json.loads((DATA/"measurement_gate.json").read_text(encoding="utf-8-sig"))
    if gate.get("proxy_status") != STATUS:
        raise ValueError("No proxy-only gate. Do not estimate.")
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()
    if gate["data_sha256"] != digest(DATA/"paired_run_master.parquet"):
        raise ValueError("The measurement ledger changed after gating")
    full = mode == "full"
    if full and not all(f.exists() and f.stat().st_size for f in (LOCK, SCORED, EDGES)):
        raise ValueError("Full B/C requires D lock, scoring and frozen development cuts")
    if full:
        prediction = LOCK.with_name("confirmatory_prediction_receipt.json")
        receipt = json.loads(prediction.read_text(encoding="utf-8-sig"))
        scoring = json.loads(SCORED.with_name("scoring_receipt.json").read_text(encoding="utf-8-sig"))
        if (receipt["lock_sha256"] != digest(LOCK) or scoring["prediction_receipt_sha256"] != digest(prediction)
                or scoring["scored_sha256"] != digest(SCORED) or scoring["source_sha256"] != gate["data_sha256"]):
            raise ValueError("Candidate lock, scoring or measurement ledger hash mismatch")
    where = [("eligible_proxy", "==", True)]
    if not full:
        where += [("split", "==", "development")]
    d = pd.read_parquet(DATA/"paired_run_master.parquet", filters=where).copy()
    if not full and not d.split.eq("development").all():
        raise ValueError("Development isolation failed")
    validate_stable(d)
    if not set(d.run_id).issubset(gate["eligible_run_ids"]) or (full and set(d.run_id)!=set(gate["eligible_run_ids"])):
        raise ValueError("Run IDs disagree with the measurement gate")
    d["per_gpu_W"] = d[G] / d.num_gpus
    d["parallel_mode"] = ("TP=" + d.tensor_parallel.astype(str) + ",DP=" + d.data_parallel.astype(str)
                          + ",EP=" + d.expert_parallel.astype(str))
    return d.sort_values([GROUP, SEQ, REPEAT, "run_id"]).reset_index(drop=True)


def bin_edges(dev):
    if not dev.split.eq("development").all():
        raise ValueError("Only eligible development data may set descriptive quantiles")
    edges = P["grouping"]["fixed_upper_bounds"].copy()
    for k in P["grouping"]["development_quantiles"]:
        a = dev[k].to_numpy(float)
        a = a[np.isfinite(a)]
        edges[k] = np.unique(np.quantile(a, [0.25, 0.5, 0.75])).tolist() if len(a) else []
    return edges


def group_values(d, k, edges):
    if k not in edges:
        return d[k].astype("string").fillna("unknown")
    values = d[SEQ if k == "C_band" else k].to_numpy(float)
    cuts = edges[k]
    text = ["-∞", *(f"{v:.10g}" for v in cuts), "+∞"]
    labels = [f"({a}, {b}]" for a, b in zip(text[:-1], text[1:])]
    return pd.Series([labels[idx] if np.isfinite(v) else "unknown"
                      for idx, v in zip(np.searchsorted(cuts, values), values)], index=d.index)


def counts(d):
    return {"n_runs": len(d), "n_models": d[MODEL].nunique(), "n_scan_groups": d[GROUP].nunique()}


def distribution(a, models, weighting):
    """Windows with finite ratios only. Each model has unit total mass if model_equal."""
    a = np.asarray(a, float)
    ok = np.isfinite(a)
    info = {"n_valid": int(ok.sum()), "coverage": ok.mean() if len(a) else NA}
    if not ok.any():
        return dict(info, reason="no_valid_values")
    x, m = a[ok], np.asarray(models)[ok]
    if weighting == "run_equal":
        w = np.full(len(x), 1/len(x))
        q = np.quantile(x, PERCENTILES)
    elif weighting == "model_equal":
        _, inv, n = np.unique(m, return_counts=True, return_inverse=True)
        w = 1/(len(n)*n[inv])
        index = np.argsort(x, kind="stable")
        q = x[index][np.searchsorted(np.cumsum(w[index]), np.asarray(PERCENTILES)-1e-14)]
    else:
        raise ValueError("Unknown weighting")
    mu = w @ x
    sd = np.sqrt((w @ (x - mu)**2)/(1-w@w)) if len(x) >= 2 else NA
    return dict(info, mean=mu, sd=sd, min=x.min(), p10=q[0], p25=q[1], median=q[2], p75=q[3], p90=q[4],
                max=x.max(), iqr=q[3]-q[1], cv=sd/mu if mu > 0 else NA, reason="ok" if len(x)>1 else "singleton_sd_na")


def summaries(d, keys, weights=("run_equal", "model_equal")):
    base = dict(keys, **counts(d), sparse=(d[MODEL].nunique() < 8 or len(d) < 3))
    for w in weights:
        for metric in METRICS:
            yield dict(base, weighting=w, metric=metric, unit="W" if metric.endswith("_W") else "fraction",
                       **distribution(d[metric], d[MODEL], w))


def variance_partition(d):
    for k in METRICS:
        x = d[k].to_numpy(float)
        means = d.groupby(GROUP)[k].transform("mean").to_numpy(float)
        total = np.sum((x-x.mean())**2)
        between, within = np.sum((means-x.mean())**2), np.sum((x-means)**2)
        np.testing.assert_allclose(total, within + between, atol=1e-9)
        yield dict(metric=k, **counts(d), total_ss=total, between_ss=between, within_ss=within,
                   between_fraction=between/total if total > 0 else NA, within_fraction=within/total if total > 0 else NA,
                   pooled_median=np.median(x), mean_abs_deviation=np.mean(abs(x-np.median(x))),
                   p90_abs_deviation=np.quantile(abs(x-np.median(x)), .9),
                   mean_proxy_sum_error_fraction=np.mean(abs(x-np.median(x))/(d[G]+d[Y])) if k==Y else NA)


def threshold(a, is_power=True):
    return max(RULE["min_W"] if is_power else 1e-12, RULE["min_span_fraction"]*abs(np.median(a)))


def fit_pair(x, y, *, power=True, raw_x=None, raw_y=None, origin=False, blocked=None):
    """Use raw scales for the near-constant screen when the vectors are centered."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    valid = np.isfinite(x) & np.isfinite(y)
    x, y = x[valid], y[valid]
    rx = x if raw_x is None else np.asarray(raw_x, float)[valid]
    ry = y if raw_y is None else np.asarray(raw_y, float)[valid]
    out = {k: NA for k in ("pearson","spearman","slope","intercept_W","ols_mae_W","ols_rmse_W",
                             "origin_slope","origin_mae_W","x_span","proxy_span_W","x_min_span","proxy_min_span_W")}
    out.update(n_valid=len(x), n_missing=int((~valid).sum()), coverage=valid.mean() if len(valid) else NA)
    if len(x):
        out.update(x_span=np.ptp(x), proxy_span_W=np.ptp(y), x_min_span=threshold(rx, power), proxy_min_span_W=threshold(ry))
    if blocked:
        return dict(out, reason=blocked)
    if len(x) < 3:
        return dict(out, reason="fewer_than_three_complete_points")
    if np.ptp(x) < out["x_min_span"]:
        return dict(out, reason="insufficient_x_range")
    if np.ptp(y) < out["proxy_min_span_W"]:
        return dict(out, reason="insufficient_proxy_range")
    dx, dy = x-x.mean(), y-y.mean()
    b = dx@dy/(dx@dx)
    e = dy-b*dx
    out.update(reason="ok", pearson=np.corrcoef(x,y)[0,1], spearman=np.corrcoef(rankdata(x),rankdata(y))[0,1],
               slope=b, intercept_W=y.mean()-b*x.mean(), ols_mae_W=np.mean(abs(e)), ols_rmse_W=np.sqrt(np.mean(e**2)))
    if origin:
        a = x@y/(x@x)
        out.update(origin_slope=a, origin_mae_W=np.mean(abs(y-a*x)))
    return out


def variability(a, medians, prefix):
    a = np.asarray(a, float)
    span, median = np.ptp(a), np.median(a)
    sd = np.std(a, ddof=1) if len(a)>1 else NA
    eps = threshold(a)
    delta = medians[-1]-medians[0] if len(medians)>1 else NA
    diffs = np.diff(medians)
    if len(medians) < 2:
        direction = "single_point"
    elif np.ptp(medians) < eps:
        direction = "near_constant"
    elif (np.any(diffs >= eps) and np.any(diffs <= -eps)) or abs(delta) < eps:
        direction = "mixed"
    else:
        direction = "up" if delta > 0 else "down"
    stats = dict(range_W=span, relative_range=span/median if median>0 else NA, median_W=median, mean_W=a.mean(),
                 sd_W=sd, cv=sd/a.mean() if a.mean()>0 else NA, iqr_W=np.subtract(*np.quantile(a, [.75,.25])),
                 endpoint_delta_W=delta, direction=direction)
    return {f"{prefix}_{k}": v for k, v in stats.items()}


def scan_tier(n_C, gpu):
    if n_C < RULE["exploratory_min_C"]:
        return "two_points" if n_C == 2 else "single_point"
    if np.ptp(gpu) < threshold(gpu):
        return "insufficient_gpu_range"
    return "primary" if n_C >= RULE["primary_min_C"] else "exploratory"


def scan_statistics(d):
    medians = d.groupby(SEQ, sort=True)[[G,Y]].median()
    n_C = len(medians)
    v = dict(n_C=n_C, C_min=d[SEQ].min(), C_max=d[SEQ].max(), n_extra_runs=len(d)-n_C,
             **variability(d[G], medians[G].to_numpy(), "gpu"),
             **variability(d[Y], medians[Y].to_numpy(), "proxy"))
    a,b = v["gpu_direction"], v["proxy_direction"]
    if {a,b}.issubset({"up","down"}):
        sign = "same" if a == b else "opposite"
    elif "single_point" in (a,b):
        sign = "single_point"
    elif "near_constant" in (a,b):
        sign = "near_constant"
    else:
        sign = "mixed"
    tier = scan_tier(n_C, d[G].to_numpy())
    return dict(v, tier=tier, direction=sign)


def scan_outputs(d):
    groups, variation = [], []
    for gid, t in d.groupby(GROUP):
        v = scan_statistics(t)
        key = dict(scan_group_id=gid, model_id=t[MODEL].iloc[0], num_gpus=t.num_gpus.iloc[0], task=t.task.iloc[0],
                   split=t.split.iloc[0], n_runs=len(t), n_models=1, n_scan_groups=1, n_C=v["n_C"], tier=v["tier"],
                   direction=v["direction"], n_repeat_strategies=t[REPEAT].nunique(),
                   repeat_strategies="|".join(map(str,sorted(t[REPEAT].unique()))),
                   comparison_quality="|".join(sorted(t.comparison_quality.astype(str).unique())))
        reason = None if v["tier"] in ("primary","exploratory") else v["tier"]
        assoc = fit_pair(t[G], t[Y], origin=True, blocked=reason)
        groups.append(dict(key, **assoc, gpu_endpoint_delta_W=v["gpu_endpoint_delta_W"],
                           proxy_endpoint_delta_W=v["proxy_endpoint_delta_W"]))
        variation.append({**key, **v, "proxy_to_gpu_min": t[RATIO].min(), "proxy_to_gpu_max": t[RATIO].max(),
                          "proxy_share_min": t[SHARE].min(), "proxy_share_max": t[SHARE].max()})
    pts = d[["run_id","paper_row_id",GROUP,MODEL,"split","task","num_gpus",SEQ,REPEAT,"comparison_quality",
             G,Y,RATIO,SHARE,"Q","Q_tok","per_gpu_W"]].copy()
    pts["tier"] = pts[GROUP].map({s[GROUP]:s["tier"] for s in groups})
    for k,name in [(G,"gpu"), (Y,"proxy")]:
        pts[name+"_mean_W"] = pts.groupby(GROUP)[k].transform("mean")
        pts[name+"_delta_W"] = pts[k]-pts[name+"_mean_W"]
    pts["n_same_C"] = pts.groupby([GROUP, SEQ]).run_id.transform("size")
    return pd.DataFrame(groups), pd.DataFrame(variation), pts


def pair_vectors(d, predictor, level, group=GROUP):
    """Return x,y plus model identities and raw scales for the selected estimand."""
    x, y = d[predictor].to_numpy(float), d[Y].to_numpy(float)
    if level == "between":
        agg = d.groupby(group).agg({predictor:"mean", Y:"mean", MODEL:"first"})
        return agg[predictor].to_numpy(float), agg[Y].to_numpy(float), agg[MODEL].to_numpy(), {}
    if level == "within":
        mu = d.groupby(group)[[predictor,Y]].transform("mean")
        return x-mu[predictor].to_numpy(float), y-mu[Y].to_numpy(float), d[MODEL].to_numpy(), dict(raw_x=x,raw_y=y)
    if level not in ("global","matched_pooled"):
        raise ValueError(f"Unknown level {level}")
    return x, y, d[MODEL].to_numpy(), {}


def relation(d, predictor, level, group=GROUP):
    mask = np.isfinite(d[predictor].to_numpy(float)) & np.isfinite(d[Y].to_numpy(float))
    valid = d.loc[mask]
    x, y, _, raw = pair_vectors(valid, predictor, level, group)
    stats = fit_pair(x,y,power=predictor.endswith("_W"),origin=level!="within" and predictor.endswith("_W"),**raw)
    source = dict(**counts(d), n_complete_runs=len(valid), n_complete_models=valid[MODEL].nunique(),
                  n_complete_groups=valid[group].nunique(), run_coverage=mask.mean() if len(d) else NA)
    return dict(source, level=level, predictor=predictor, **stats)


def association_tables(d, primary, edges, split):
    overall, subgroups, global_assoc, within = [], [], [], []
    keys = dict(cohort="stable", split=split)
    overall.extend(summaries(d, keys))
    for dim in ["overall",*DIMENSIONS]:
        parts = [("all", d)] if dim=="overall" else d.groupby(group_values(d,dim,edges))
        for category,t in parts:
            key = dict(keys, dimension=dim, category=category)
            if dim != "overall":
                subgroups.extend(summaries(t, key))
            if dim in ("P_GPU_W","P_proxy_W","proxy_to_gpu","Q","Q_tok"):
                continue  # Descriptive distributions only, no conditioning a fit on observed powers.
            ratio = distribution(t[RATIO],t[MODEL],"run_equal")
            for predictor in (PREDICTORS if dim in ("overall","num_gpus","task","architecture","model_id") else [G]):
                global_assoc.append(dict(key, **relation(t, predictor, "global"), proxy_to_gpu_sd=ratio["sd"],
                                     proxy_to_gpu_iqr=ratio["iqr"], proxy_to_gpu_cv=ratio["cv"]))
            if dim in ("overall","num_gpus","task","model_id"):
                m = t[t[GROUP].isin(primary)]
                for predictor in PREDICTORS:
                    for level in ["matched_pooled","between","within"]:
                        within.append(dict(key, **relation(m,predictor,level), total_candidate_runs=len(t)))
    return tuple(map(pd.DataFrame, (overall, subgroups, global_assoc, within)))


def repeat_sensitivity(d, split):
    """Re-estimate centered trends under different repeat treatments without changing canonical observations."""
    scans, diagnostics = [], []
    for scenario in ("as_observed","C_medians","fixed_repeats","include_exploratory"):
        if scenario=="C_medians":
            t = d.groupby([MODEL,GROUP,SEQ], as_index=False).agg({Y:"median",G:"median","num_gpus":"first"})
        else:
            t = d.copy()
        keys = [GROUP,REPEAT] if scenario=="fixed_repeats" else [GROUP]
        t["_unit"] = t.groupby(keys).ngroup()
        entries = []
        for u,z in t.groupby("_unit"):
            v = scan_statistics(z)
            gid = z[GROUP].iat[0]
            repeat = z[REPEAT].iat[0] if scenario=="fixed_repeats" else "all"
            allowed = (v["tier"]=="primary" or scenario=="include_exploratory" and v["tier"]=="exploratory")
            if allowed:
                entries.append(u)
            original = d[d[GROUP]==gid]
            if scenario=="fixed_repeats":
                original = original[original[REPEAT]==repeat]
            key = dict(scenario=scenario, split=split, scan_group_id=gid, model_id=z[MODEL].iat[0],
                       num_gpus=z.num_gpus.iat[0], repeats=repeat, n_source_runs=len(original),
                       n_points=len(z), n_models=1, included=allowed)
            a = fit_pair(z[G],z[Y],blocked=None if v["tier"] in ("primary","exploratory") else v["tier"])
            scans.append(dict(key, **v, **a))
        td = t[t._unit.isin(entries)]
        variants = ("matched_pooled","between","within")
        for level in variants:
            a = relation(td,G,level,group="_unit")
            a["n_points"] = a.pop("n_runs")
            a["n_complete_points"] = a.pop("n_complete_runs")
            a["n_units"] = a.pop("n_complete_groups")
            a["n_source_runs"] = sum(s["n_source_runs"] for s in scans if s["scenario"]==scenario and s["included"])
            diagnostics.append(dict(scenario=scenario,split=split,**a))
    return pd.DataFrame(scans), pd.DataFrame(diagnostics)


def bootstrap_dataset(d, is_primary, split):
    """Resample whole models. A repeated cluster keeps all its scans and all its runs."""
    codes = sorted(d[MODEL].unique())
    m = len(codes)
    rng = np.random.default_rng(BOOT["seed"])
    draws = rng.integers(0, m, (BOOT["replicates"],m)) if m>=BOOT["min_models"] else []
    out, simulated, values = [], {}, {}
    levels = ["matched_pooled","between","within"] if is_primary else ["global"]
    for level in levels:
        x,y,ids,raw = pair_vectors(d, G, level)
        stat = fit_pair(x,y,**raw)
        for k in ("pearson","slope"):
            values[level,k] = stat[k]
        if not is_primary:
            for k in [Y,RATIO,SHARE]:
                values[level,"median_"+k] = np.median(d[k])
                values[level,"mean_"+k] = np.mean(d[k])
        if m < BOOT["min_models"]:
            continue
        by_model = [np.flatnonzero(ids==mid) for mid in codes]
        generated = {k:[] for l,k in values if l==level}
        metrics = {k:d[k].to_numpy(float) for k in [Y,RATIO,SHARE]} if not is_primary else {}
        for draw in draws:
            idx = np.concatenate([by_model[i] for i in draw])
            xx, yy = x[idx], y[idx]
            rx = raw["raw_x"][idx] if raw else xx
            ry = raw["raw_y"][idx] if raw else yy
            if len(idx)<3 or np.ptp(xx)<threshold(rx) or np.ptp(yy)<threshold(ry):
                r = b = NA
            else:
                dx, dy = xx-xx.mean(), yy-yy.mean()
                r, b = dx@dy/np.sqrt((dx@dx)*(dy@dy)), dx@dy/(dx@dx)
            generated["pearson"].append(r)
            generated["slope"].append(b)
            for k, arr in metrics.items():
                generated["median_"+k].append(np.median(arr[idx]))
                generated["mean_"+k].append(np.mean(arr[idx]))
        for k, series in generated.items():
            simulated[level,k] = np.array(series)
    if is_primary:
        name = ("within_minus_between","pearson")
        values[name] = values["within","pearson"] - values["between","pearson"]
        if m >= BOOT["min_models"]:
            simulated[name] = simulated["within","pearson"]-simulated["between","pearson"]
    for (level,k), value in values.items():
        series = simulated.get((level,k), np.array([]))
        valid = series[np.isfinite(series)]
        if m<BOOT["min_models"]:
            status = "insufficient_models"
        elif len(valid) < BOOT["replicates"]*BOOT["min_valid_fraction"] or not np.isfinite(value):
            status = "insufficient_valid_draws_or_unidentified"
        else:
            status = "descriptive"
        lo,hi = np.quantile(valid, BOOT["interval"]) if status=="descriptive" else (NA,NA)
        out.append(dict(split=split,level=level,metric=k,estimate=value,**counts(d),n_draws=len(series),
                        n_valid_draws=len(valid),seed=BOOT["seed"],p025=lo,p975=hi,status=status))
    return pd.DataFrame(out)


def supplements(stable):
    nonstable = pd.read_parquet(DATA/"paired_run_master.parquet",filters=[("supplemental_proxy","==",True)])
    if not nonstable.empty and (nonstable.is_stable.any() or nonstable.eligible_proxy.any()):
        raise ValueError("Supplemental support overlaps stable")
    rows = []
    for d,stable_flag in [(stable,True),(nonstable,False)]:
        for window in (["entire"] if stable_flag else ["steady","entire"]):
            t = d.copy()
            if window == "entire":
                t[G] = t["entire_P_GPU_W"]
                t[Y] = t["entire_P_proxy_W"]
            legal = np.isfinite(t[G]) & np.isfinite(t[Y]) & (t[G]>0) & (t[Y]>=0)
            t.loc[~legal,[G,Y]] = NA
            t[RATIO] = t[Y]/t[G]
            t[SHARE] = t[Y]/(t[Y] + t[G])
            t["per_gpu_W"] = t[G]/t.num_gpus
            sections = [("all",t)]
            if not stable_flag:
                # Source strings combine the categorical reason and a measured value.
                # Keep the source string in the ledger and pool only by reason code here.
                reason_code = t.unstable_reason.astype("string").str.split(":",n=1).str[0]
                sections += list(t.groupby(reason_code,dropna=False))
            for reason,part in sections:
                key = dict(cohort="stable" if stable_flag else "nonstable", window=window, unstable_reason=reason)
                rows.extend(summaries(part, key))
    return pd.DataFrame(rows)


def write_table(path, frame):
    out = frame.copy()
    out.insert(0,"label_status",STATUS)
    out.to_csv(path,index=False,encoding="utf-8-sig",lineterminator="\n")


def compute(mode):
    dev = mode == "development"
    d = read_eligible(mode)
    b,c = (B/"development",C/"development") if dev else (B,C)
    for folder in (b,c):
        folder.mkdir(exist_ok=True)
    if dev:
        edges = bin_edges(d)
        EDGES.write_text(json.dumps(edges,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    else:
        edges = json.loads(EDGES.read_text(encoding="utf-8"))
        if edges!=bin_edges(d[d.split=="development"]):
            raise ValueError("Development cutpoints changed")
    per_scan,variation,points = scan_outputs(d)
    primary = per_scan.loc[per_scan.tier=="primary", GROUP]
    write_table(c/"per_scan_group_association.csv",per_scan)
    write_table(b/"scan_group_variation.csv",variation)
    write_table(c/"scan_points.csv",points)
    sections = [("development",d)] if dev else [("all",d),*d.groupby("split")]
    tables = {}
    for split,t in sections:
        dist, sub, assoc, wb = association_tables(t,primary,edges,split)
        scans,sensitivity = repeat_sensitivity(t,split)
        partition = pd.DataFrame(variance_partition(t)).assign(split=split)
        boot = pd.concat([bootstrap_dataset(t,False,split),bootstrap_dataset(t[t[GROUP].isin(primary)],True,split)])
        for path,frame in [(b/"distribution_summary.csv",dist),(b/"subgroup_summary.csv",sub),
                           (b/"variance_decomposition.csv",partition),(b/"repetition_sensitivity.csv",scans),
                           (c/"global_and_stratified_association.csv",assoc),(c/"within_between_association.csv",wb),
                           (c/"sensitivity_summary.csv",sensitivity),(c/"model_cluster_bootstrap.csv",boot)]:
            tables.setdefault(path,[]).append(frame)
        print(split,counts(t),flush=True)
        print(dist[["weighting","metric","median","mean","sd","p10","p90"]].to_string(index=False),flush=True)
        a = pd.concat([assoc,wb])
        print(a[a.dimension=="overall"][["predictor","level","n_runs","n_models","n_scan_groups","pearson","spearman","slope"]].to_string(index=False),flush=True)
    for path,frames in tables.items():
        write_table(path,pd.concat(frames,ignore_index=True))
    if not dev:
        write_table(b/"supplemental_summary.csv",supplements(d))
        write_reports()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=["protocol","development","full"])
    phase = parser.parse_args().phase
    if phase == "protocol":
        print(json.dumps({"protocol":P["protocol"],"normalized_sha256":FROZEN,"group":RULE},indent=2))
    else:
        compute(phase)


def metric_dictionary():
    definitions = [
        ("cohort, split","类别","稳定合规样本为主。all 是汇总，development 与 confirmatory 为互斥子集。非稳定与全程窗口单列。"),
        ("label_status","类别","proxy_only 仅指同一窗口顶层 zone 0 与 2 之和，整机和完整 CPU 边界均未确认。"),
        ("P_proxy_W","W","(E_zone0+E_zone2)/T。无 zone 1、无单列 DRAM 加和。"),
        ("P_GPU_W","W","同次运行同一窗口内所有已配对 GPU 的总能量除以时长。"),
        ("per_gpu_W","W","P_GPU_W/num_gpus，归一化聚合量。"),
        ("proxy_to_gpu","小数","逐运行代理功率/GPU 总功率，可超过 1。"),
        ("proxy_share","小数","逐运行代理功率/(代理功率+GPU 总功率)，不代表整机占比。"),
        ("Q, Q_tok","估计请求/s，输出 token/s","Q=Q_tok/全程实际平均每请求输出长度，不能视作实测外部到达率。"),
        ("max_num_seqs, n_C","条，个","C 为并发上限，n_C 为不同 C 数。"),
        ("n_runs, n_models, n_scan_groups","个","原始运行数、不同具体模型数及扫描组数。"),
        ("n_valid, coverage","个，小数","分布用有限观测数及占比。相关表为参与运算的完整点数及其在输入向量中的占比，between 每组一个点。"),
        ("n_complete_runs, run_coverage","个，小数","关联分析原始有效运行数及占候选运行之比。"),
        ("weighting","类别","run_equal 逐运行等权。model_equal 先使模型等权，再在各模型内逐运行等权。"),
        ("mean, sd, cv","同指标，同指标，小数","归一化权重 w 下的均值、样本标准差（方差分母 1−Σw²）及标准差/正均值。"),
        ("min, p10, p25, median, p75, p90, max, iqr","同指标","两端、10/25/50/75/90 分位与四分位距。逐运行线性插值，模型等权取累计质量首次达标的值。"),
        ("sparse","布尔","模型少于 8 或运行少于 3 时标注，仅供描述。"),
        ("within_ss, between_ss, total_ss","同指标平方","组内离均差平方和、按组运行数加权的组均值离差平方和及二者之和。"),
        ("mean_abs_deviation, p90_abs_deviation","同指标","相对当前切片逐运行中位数的绝对偏差均值与 P90，仅作描述。"),
        ("mean_proxy_sum_error_fraction","小数","|代理功率−本切片中位数|/(代理功率+GPU 实测总功率) 的逐运行均值。"),
        ("*_range_W, *_relative_range","W，小数","跨运行极差及其除以正中位数。*_iqr_W 为四分位距，*_cv 为跨运行变异系数。"),
        ("*_endpoint_delta_W","W","最高 C 下中位功率减最低 C 下中位功率。同 C 重复运行均保留。"),
        ("direction","类别","按 C 内中位数判别，same 同向，opposite 反向，mixed 有往复或端点不明，near_constant 至少一轴变化小。"),
        ("tier","类别","主要组 ≥4 种 C，探索组 3 种 C，且 GPU 跨度不低于 1 W 与中位数 1% 的较大值。其余仅列差值或水平。"),
        ("level","类别","global 全部，matched_pooled 主要组原始点，between 主要组均值等权，within 主要组按运行等权减组均值。"),
        ("pearson, spearman","无量纲","线性相关及平均秩相关。组均值若不足 3 个，或跨度不足，给出空值及原因。"),
        ("slope, intercept_W","W/自变量单位，W","描述性最小二乘直线斜率、截距。仅以观察范围为准，不解释待机基载。"),
        ("ols_mae_W, ols_rmse_W","W","上述直线在相同描述样本内的平均绝对残差与均方根残差。"),
        ("origin_slope, origin_mae_W","W/W，W","以未中心化 GPU 功率为输入的过原点最小二乘斜率及样本内平均绝对残差。"),
        ("reason","代码","ok 可计算。singleton_sd_na 单观测。insufficient_* 跨度不足。fewer_than_three_complete_points 完整点不足。"),
        ("scenario","类别","as_observed 主分析，C_medians 同 C 各功率取中位数，fixed_repeats 组内按重复次数细分，include_exploratory 纳入 3 点组。"),
        ("n_source_runs, n_points, n_units","个","进入相应对照的原始运行数、分析点数及分析单元数。后者可为扫描组与重复策略的组合。"),
        ("p025, p975","同指标","具体模型整簇配对重抽 2,000 次的描述性 95% 百分位区间。模型少于 8 或有效比例低于 95% 时留空。"),
    ]
    return pd.DataFrame(definitions, columns=["field","unit","definition_zh"])


def fmt(x, precision=2):
    return f"{x:,.{precision}f}" if pd.notna(x) else "—"


def pct(x, precision=1):
    return f"{x:.{precision}%}" if pd.notna(x) else "—"


def markdown(head,rows):
    return "\n".join(["| "+" | ".join(head)+" |", "|"+"---|"*len(head)] +
                     ["| "+" | ".join(str(v).replace("|","/") for v in row)+" |" for row in rows])


def dist_table(t):
    names = {Y:"代理功率（W）", G:"GPU 总功率（W）",RATIO:"代理/GPU",SHARE:"代理/(代理+GPU)", "per_gpu_W":"按卡数归一（W）"}
    out = []
    for metric in METRICS:
        z = t.loc[metric]
        f = pct if metric in (RATIO, SHARE) else fmt
        sd = fmt(z.sd*100,1)+" 个百分点" if metric in (RATIO,SHARE) else fmt(z.sd)
        out.append([names[metric],*(f(z[k]) for k in ("min","p10","p25","median","p75","p90","max","mean")),sd])
    return markdown(["量","最小","P10","P25","中位","P75","P90","最大","均值","标准差"],out)


def sub_table(sub,dim):
    t = sub[sub.dimension==dim]
    rows=[]
    for category,z in t.groupby("category",sort=False):
        x = z.set_index("metric")
        p = x.loc[Y]
        rows.append([str(category).split("/")[-1],int(p.n_runs),int(p.n_models),int(p.n_scan_groups),fmt(p["median"]),
                     f'{fmt(p.p10)}–{fmt(p.p90)}',fmt(x.at[G,"median"]),pct(x.at[RATIO,"median"]),pct(x.at[SHARE,"median"])])
    return markdown(["GPU 卡数" if dim=="num_gpus" else "任务","运行","模型","扫描组","代理中位 W","代理 P10–P90 W","GPU 中位 W","比值中位","两者中占比中位"],rows)


def write_reports():
    write_table(C/"metric_definitions.csv",metric_dictionary())
    def read(folder, name):
        return pd.read_csv(folder/(name+".csv"),encoding="utf-8-sig")
    def pooled(folder,name):
        t=read(folder,name)
        return t[t.split=="all"].copy()
    dist=pooled(B,"distribution_summary")
    sub=pooled(B,"subgroup_summary")
    sub=sub[sub.weighting=="run_equal"]
    v=read(B,"scan_group_variation")
    pts=read(C,"scan_points")
    var=pooled(B,"variance_decomposition").set_index("metric")
    v1=v[v.tier=="primary"]
    run=dist[dist.weighting=="run_equal"].set_index("metric")
    mod=dist[dist.weighting=="model_equal"].set_index("metric")
    p=run.loc[Y]
    baseline=var.loc[Y]
    n=f"{int(p.n_runs)} 条运行、{int(p.n_models)} 个模型、{int(p.n_scan_groups)} 个扫描组"
    summary=read(B,"supplemental_summary")
    sup=summary[(summary.metric==Y)&(summary.weighting=="run_equal")]
    s_table=markdown(["原筛选","窗口","未稳定原因","有效运行","模型","代理中位 W","代理 P10–P90 W"],
          [[z.cohort,z.window,z.unstable_reason,z.n_valid,z.n_models,fmt(z.median),f"{fmt(z.p10)}–{fmt(z.p90)}"] for z in sup.itertuples()])
    t = sub[sub.dimension=="model_id"]
    model_range = t[t.metric==Y].sort_values("median")
    ratio_range = t[t.metric==RATIO].sort_values("median")
    top = pts.nlargest(3,SHARE)
    tail = markdown(["run_id","模型","任务","卡数","C","代理 W","GPU W","比值","两者中占比"],
                    [[z.run_id,z.model_id.split("/")[-1],z.task,z.num_gpus,z.max_num_seqs,fmt(z.P_proxy_W),fmt(z.P_GPU_W),
                      pct(z.proxy_to_gpu),pct(z.proxy_share)] for z in top.itertuples()])
    report_b=f"""# 任务 B　稳态功率贡献与跨运行差异（proxy_only）

在 H100 文本推理的 {n}中，zone 0+2 代理功率的中位数为 **{fmt(p["median"])} W**，中间 80% 为 {fmt(p.p10)}–{fmt(p.p90)} W。逐运行代理/GPU 中位数为 {pct(run.at[RATIO,"median"])}，代理/(代理+GPU) 中位数为 {pct(run.at[SHARE,"median"])}。这两个比例的分母不同，均无法说明服务器整机中真实 CPU 所占的比例。

## 计量边界与分布

[测量裁决](../01_data/measurement_gate.json)仅支持代理分析。每个点使用同一条运行、同一个官方稳态窗口的能量除以时长，GPU 取实测聚合功率。顶层 zone 1、单列 DRAM、缺测的 B200 和未达稳定筛选的记录均不进入主统计。官方筛选不能证明代理功率瞬时平稳，跨运行变异也不能表示时间序列波动。本报告基于候选锁定后的稳定全样本，开发阶段[独立结果](../02_cpu_contribution/development/distribution_summary.csv)单独保留。

{dist_table(run)}

[总体分布](../02_cpu_contribution/distribution_summary.csv)逐运行等权，比例均先在运行内计算。改为先使各模型等权，再使模型内每次运行等权，代理功率均值为 {fmt(mod.at[Y,"mean"])} W，中位数为 {fmt(mod.at[Y,"median"])} W，代理/GPU 和两者中代理占比的中位数分别为 {pct(mod.at[RATIO,"median"])}、{pct(mod.at[SHARE,"median"])}。前者采用线性插值分位数，后者采用加权经验分布逆函数。

## 卡数、任务与模型

{sub_table(sub,"num_gpus")}

{sub_table(sub,"task")}

不同模型的代理中位数从 {fmt(model_range["median"].min())} W 到 {fmt(model_range["median"].max())} W，模型内代理/GPU 中位数从 {pct(ratio_range["median"].min())} 到 {pct(ratio_range["median"].max())}。卡数改变时，分母 GPU 总功率也在变化。应同时比较两列绝对功率，无法仅凭比值的差异推断 CPU 与卡数同比例变化。任务、模型、并行配置和机器可能共同变化，未知主机身份限制跨平台解释。

[分层源表](../02_cpu_contribution/subgroup_summary.csv)另列总参数量与激活参数量、架构、精度、并行配置、并发上限及实测速率等维度。分箱使用[固定边界及开发集切点](../03_cpu_gpu_association/development/bin_edges.json)，区间左开右闭。精确 C 与 C 分段分别提供。小样本切片只作描述。Q_tok 为输出 token/s，Q 为按全程平均输出长度换算的估计请求速率。

## 同一部署扫描中的变化

将每次观测减去对应扫描组均值，按原始运行等权分解总离差平方和。代理功率的组间部分占 {pct(baseline.between_fraction)}，组内部分占 {pct(baseline.within_fraction)}。GPU 总功率的相应比例为 {pct(var.at[G,"between_fraction"])} 和 {pct(var.at[G,"within_fraction"])}。该分解包括所有稳定合规组，仅描述记录中的离散来源，不能解释为由部署或并发引起的因果比例。

{len(v1)} 个主要组中，代理功率极差的组间中位数为 **{fmt(v1.proxy_range_W.median())} W**，极差除以本组中位数后再取各组中位数为 {pct(v1.proxy_relative_range.median())}，跨运行 CV 的中位数为 {pct(v1.proxy_cv.median())}。GPU 对应三项为 {fmt(v1.gpu_range_W.median())} W、{pct(v1.gpu_relative_range.median())}、{pct(v1.gpu_cv.median())}。全样本包含 {int(v.n_extra_runs.sum())} 条同组同 C 的额外记录，{int((v.n_repeat_strategies>1).sum())} 组改变过请求重复次数。主分析保留原运行。[逐组变化](../02_cpu_contribution/scan_group_variation.csv)和[重复策略对照](../02_cpu_contribution/repetition_sensitivity.csv)可按组追溯至[原始观测点](../03_cpu_gpu_association/scan_points.csv)。

## 常量近似与高占比工况

以全体运行的代理中位数作为描述性中心，平均绝对偏差为 {fmt(baseline.mean_abs_deviation)} W，P90 为 {fmt(baseline.p90_abs_deviation)} W。每条绝对偏差除以该条代理与 GPU 合计功率，再逐运行平均，得到 {pct(baseline.mean_proxy_sum_error_fraction,2)}。这些指标衡量[样本内部离散程度](../02_cpu_contribution/variance_decomposition.csv)，使用了全样本中心。泛化误差须以[任务 D](task_D_mapping_evaluation.md)中训练折单独确定的基载结果为准。

以下三次运行按两者中代理占比从高到低选取。对于同样的绝对偏差，代理与 GPU 合计越小，偏差在合计中所占的比例越大。这些工况值得优先核对计量边界和映射偏差。

{tail}

## 补充窗口

{s_table}

[补充表](../02_cpu_contribution/supplemental_summary.csv)按原筛选和窗口隔离。未稳定原因按原始代码汇总，附带的具体时长、填充率或并发值保留在运行账本。all 行已包括其下的分原因行，整段运行与稳态窗口可来自同一次实验，不能累加样本数。未达稳定条件不能等同于低需求或待机。补充口径均未用于候选选择。
"""
    (ROOT/"reports/task_B_cpu_contribution.md").write_text(report_b,encoding="utf-8")
    association_report(read,pooled,n,v1)


def association_report(read, pooled, n, v1):
    ga = pooled(C,"global_and_stratified_association")
    within = pooled(C,"within_between_association")
    boot = pooled(C,"model_cluster_bootstrap")
    one = pd.concat([ga,within])
    one = one[one.dimension=="overall"]
    x = one[one.predictor==G].set_index("level")
    s = read(C,"per_scan_group_association")
    scans = s[s.tier=="primary"]
    finite = scans[scans.reason=="ok"]
    dist = scans.direction.value_counts()
    sens = pooled(C,"sensitivity_summary")
    by_gpu = pd.concat([ga,within])
    by_gpu = by_gpu[(by_gpu.dimension=="num_gpus")&(by_gpu.predictor==G)]
    key = {"global":"全样本","matched_pooled":"主要组原始点","between":"组间均值","within":"组内中心化"}
    core = []
    for level,label in key.items():
        row = x.loc[level]
        interval = boot[(boot.metric=="pearson")&(boot.level==level)].iloc[0]
        ci = f'[{fmt(interval.p025,3)}, {fmt(interval.p975,3)}]' if interval.status=="descriptive" else "—"
        core.append([label,row.n_runs,row.n_models,row.n_scan_groups,row.n_valid,fmt(row.pearson,3),ci,fmt(row.spearman,3),
                     fmt(row.slope,5),fmt(row.ols_mae_W)])
    central = markdown(["统计口径","运行","模型","组","点","Pearson r","描述区间","Spearman ρ","斜率 W/W","样本内 MAE W"],core)
    cardrows=[]
    for k,t in by_gpu.groupby("category"):
        a = t.set_index("level")
        b = a.loc["within"]
        cardrows.append([k,a.at["global","n_runs"],fmt(a.at["global","pearson"],3),
                         b.n_runs,b.n_models,b.n_scan_groups,fmt(a.at["between","pearson"],3),
                         fmt(b.pearson,3),fmt(b.spearman,3),fmt(b.slope,5)])
    cards = markdown(["卡数","全部运行","总体 r","主要组运行","模型","组","组间 r","组内 r","组内 ρ","组内斜率 W/W"],cardrows)
    rep = {"as_observed":"原始运行","C_medians":"同 C 各取中位数","fixed_repeats":"按重复次数细分","include_exploratory":"加上三点探索组"}
    table = markdown(["策略","原运行","分析点","模型","单元","组内 r","组内 ρ","组内斜率 W/W"],
                     [[rep[z.scenario],z.n_source_runs,z.n_points,z.n_models,z.n_units,fmt(z.pearson,3),fmt(z.spearman,3),fmt(z.slope,5)]
                      for z in sens[sens.level=="within"].itertuples()])
    alt = one[one.level=="within"].set_index("predictor")
    raw = one[one.level=="global"].set_index("predictor")
    dev = read(C/"development","within_between_association")
    dev = dev[(dev.predictor==G)&(dev.dimension=="overall")].set_index("level")
    contrast = boot[boot.level=="within_minus_between"].iloc[0]
    card8 = by_gpu[(by_gpu.category.astype(str)=="8")&(by_gpu.level=="within")]
    extra8 = ""
    if len(card8):
        i = card8.iloc[0]
        cnt = sum((scans.num_gpus==8)&(scans.reason=="insufficient_proxy_range"))
        extra8 = (f"以 8 卡为例，组内 r 为 {fmt(i.pearson,3)}，斜率折合 GPU 每变化 100 W，代理拟合值变化 {fmt(i.slope*100)} W。"
                  f"{int(i.n_scan_groups)} 个主要组中有 {cnt} 组因代理跨度过小而无法单独描述斜率。相关系数与绝对变动幅度应同时查看。")
    report=f"""# 任务 C　实测 GPU 总功率与 zone 0+2 代理功率的关系（proxy_only）

**总体负相关主要反映不同配置的构成差异。** 在 H100 稳态合规的 {n}中，实测 GPU 总功率与代理功率的 Pearson r 为 {fmt(x.at["global","pearson"],3)}。限定同一批主要扫描组，组均值之间的 r 为 {fmt(x.at["between","pearson"],3)}，逐运行减去各自组均值后为 {fmt(x.at["within","pearson"],3)}。当前数据不支持用总体负斜率解释单个部署的并发变化，也不足以据此判定映射有跨模型预测价值。

## 使用相同扫描组分解总体关系

{central}

X 轴为同一窗口实测 GPU 聚合功率，Y 轴为 zone 0+2 代理功率，均为 W。组间每组一对均值，组内则逐运行等权，对两轴分别减去该组均值。主要组原始点、组间和组内三行具有同一支持范围。重复 C 的运行均参与平均。斜率与残差均来自样本内带截距最小二乘，仅作描述。代理组均值没有进入任务 D。

[分析协议](../00_protocol/analysis_protocol.json)在计算开发集关联前冻结。至少 4 个不同 C 且 GPU 极差不低于 1 W 与中位数 1% 中的较大值，才进入主要组。3 个不同 C 可作探索，2 个仅报告端点差。代理跨度过小的主要组仍参与合并分析，单组相关与斜率留空。跨度规则控制数值辨识风险，未对仪器准确度作假定。

[模型簇重抽样](../03_cpu_gpu_association/model_cluster_bootstrap.csv)以具体 model_id 为单位，每次保留簇内全部扫描与观测，使用固定种子 20261213 重抽 2,000 次。表中为 2.5% 与 97.5% 分位数。使用相同模型抽样计算组内 r 减去组间 r 的差，点估计为 {fmt(contrast.estimate,3)}，描述区间 [{fmt(contrast.p025,3)}, {fmt(contrast.p975,3)}]。少于 8 个模型或有效重抽比例不足 95% 的对比不报区间。这些区间不涵盖测量偏差、模型选择或新平台外推风险，模型家族及主机也可能共享。

## 条件关系与组间差异

{cards}

{extra8}表中横线表示点数或跨度不足，具体原因见[分层关联](../03_cpu_gpu_association/global_and_stratified_association.csv)和[组内组间表](../03_cpu_gpu_association/within_between_association.csv)。多个配置切片含有相同模型，模型数不能相加。按卡数归一化 GPU 聚合功率后，与代理功率的总体 r 变为 {fmt(raw.at["per_gpu_W","pearson"],3)}，该变换并未提供独立的单卡测量。

[逐组证据](../03_cpu_gpu_association/per_scan_group_association.csv)中有 {len(scans)} 个主要组、{(s.tier=="exploratory").sum()} 个探索组、{(s.tier=="two_points").sum()} 个两点组。主要组里 {len(finite)} 组有可报告的单组斜率，正斜率 {(finite.slope>0).sum()} 组，负斜率 {(finite.slope<0).sum()} 组，斜率中位数 {fmt(finite.slope.median(),5)} W/W，P10–P90 为 {fmt(finite.slope.quantile(.1),5)} 至 {fmt(finite.slope.quantile(.9),5)} W/W。单组 Pearson r 的中位数为 {fmt(finite.pearson.median(),3)}，范围 {fmt(finite.pearson.min(),3)} 至 {fmt(finite.pearson.max(),3)}。

按 C 排序并在重复 C 处取中位数后，两轴同向 {dist.get("same",0)} 组，反向 {dist.get("opposite",0)} 组，至少一轴近恒定 {dist.get("near_constant",0)} 组，方向混合 {dist.get("mixed",0)} 组。该分类同时考虑中间点的明显转向，不能与最小二乘斜率的正负互换。每个原始 C 点、重复次数和两轴中心化值见[扫描点表](../03_cpu_gpu_association/scan_points.csv)。

## 请求重复次数与速率诊断

{table}

[敏感性分析](../03_cpu_gpu_association/sensitivity_summary.csv)在固定重复次数时重建组与策略的组合单元，重新应用点数及 GPU 跨度门槛。各行覆盖存在差异，无法将估计变化单独归因于请求重复。C 内各取中位数仅用于敏感性分析，未添加虚构运行。记录中的静态条件一致，服务器实际生效设置、缓存状态及物理主机仍未完全核实。

代理功率与估计请求速率 Q 的总体和组内 r 分别为 {fmt(raw.at["Q","pearson"],3)}、{fmt(alt.at["Q","pearson"],3)}，与输出 token/s 的相应 r 为 {fmt(raw.at["Q_tok","pearson"],3)}、{fmt(alt.at["Q_tok","pearson"],3)}。Q 使用稳态输出速率除以全程实际平均每请求输出长度，无法代表外部到达率。改变 C 同时影响执行条件，不能由此推断固定并发上限时对真实需求的响应。

## 对映射评价的影响

逐运行代理/GPU 的 CV 为 {pct(x.at["global","proxy_to_gpu_cv"])}。全样本过原点最小二乘比例线的样本内 MAE 为 {fmt(x.at["global","origin_mae_W"])} W，带截距直线为 {fmt(x.at["global","ols_mae_W"])} W。代理/GPU 和代理/(代理+GPU) 都随分母中的 GPU 功率变化，不能将这种数学关系作为固定比例映射的证据。

[开发阶段](../03_cpu_gpu_association/development/within_between_association.csv)已观察到组间 r 为 {fmt(dev.at["between","pearson"],3)}、组内 r 为 {fmt(dev.at["within","pearson"],3)}。因此有必要比较按卡数的条件基载和加入实测 GPU 功率后的增益。本文的全样本描述在候选锁定与历史评分后生成。是否保留某类映射以[任务 D](task_D_mapping_evaluation.md)在相同支持域上的留出误差为准。即使条件映射改善，也仅适用于代理量，未验证 CPU package 身份或端到端事前预测。
"""
    (ROOT/"reports/task_C_cpu_gpu_association.md").write_text(report,encoding="utf-8")


if __name__ == "__main__":
    main()

