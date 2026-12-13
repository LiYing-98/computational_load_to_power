"""Task D. Fixed-form conditional mappings of zone 0+2 proxy W, never GPU predictions.

Run protocol, development and confirmatory as three separate commands, in order.
The only historical inputs read by this module are frozen split identities.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from datetime import datetime, timezone
from numbers import Real
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linprog

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "01_data" / "paired_run_master.parquet"
GATE = SOURCE.with_name("measurement_gate.json")
PROTOCOL = ROOT / "00_protocol" / "model_protocol.json"
MODELS = ROOT / "04_mapping_modeling"
SPLITS = MODELS / "splits"
EVAL = ROOT / "05_evaluation"
LOCK = MODELS / "candidate_lock.json"
FROZEN = MODELS / "confirmatory_predictions_frozen.parquet"
RECEIPT = MODELS / "confirmatory_prediction_receipt.json"
HISTORY = ROOT.parent / "step8" / "03_splits"
FOLDS = HISTORY / "outer_folds" / "D_e8e47a4514f6fc30.csv"
HIST_SPLIT = HISTORY / "development_confirmatory_split.csv"
BRANCH = "proxy_only"
DOMAIN = "Zeus top-level integer zones 0+2, same official steady window, physical identity unresolved"
PLATFORM = "ML.ENERGY-V3-H100-recorded-cohort"
DEV, HOLD = "development", "confirmatory"
GPU, Y = "P_GPU_W", "P_proxy_W"
IDS = ["run_key", "run_id", "paper_row_id", "model_id", "scan_group_id", "gpu_model",
       "num_gpus", "max_num_seqs", "task", "architecture", "split", "fold", "num_request_repeats"]
THRESHOLDS = [0.01, 0.02, 0.03, 0.05]
SEED, DRAWS, MIN_MODELS = 20261213, 2000, 8
WEIGHTS = {"model": "model_id", "run": None, "scan": "scan_group_id"}
REGISTRY = {
    "M0": ("b", "1", "weighted lower median"),
    "M1": ("a*G, a>=0", "1", "L1 LP"),
    "M2": ("b+a*G", "2", "L1 LP"),
    "M3": ("b+a*G+d*max(G-k,0)", "3, plus fold-trained k=weighted lower median(G)", "L1 LP"),
    "M4a": ("b[N]", "K", "weighted lower median within N using original training weights"),
    "M4b": ("b[N]+a*G", "K+1", "L1 LP with shared slope"),
}
CANDIDATES = list(REGISTRY)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def save_csv(path, table):
    table.to_csv(path, index=False, encoding="utf-8-sig", lineterminator="\n")


def freeze(path, payload):
    """Replays preserve the original timestamp. A different lock requires documented intervention."""
    if path.exists():
        existing = read_json(path)
        stamp = existing.pop("frozen_utc")
        require(existing == payload, f"Frozen evidence changed: {path.name}. Review before rebuilding.")
    else:
        stamp = datetime.now(timezone.utc).isoformat()
        save_json(path, {**payload, "frozen_utc": stamp})
    return stamp


def check_gate():
    gate = read_json(GATE)
    require(gate["proxy_status"] == BRANCH, "No authorized proxy analysis branch")
    return gate["eligible_run_ids"]


def frame(split=None, *, features=False, target=False):
    """Use an explicit column allowlist. No holdout targets in protocol or development."""
    allowed = check_gate()
    if target and split == HOLD:
        receipt = read_json(RECEIPT)
        require(receipt["sha256"] == sha(FROZEN) and receipt["lock_sha256"] == sha(LOCK),
                "Holdout predictions must be frozen and verified before reading labels")
    require(not target or split in (DEV, HOLD), "Target reads require an explicit split")
    cols = IDS + ([GPU] if features else []) + ([Y] if target else [])
    filters = [("eligible_proxy", "==", True)] + ([("split", "==", split)] if split else [])
    d = pd.read_parquet(SOURCE, columns=cols, filters=filters, engine="pyarrow")
    if split is None:
        require(len(d) == len(allowed) and set(d.run_id) == set(allowed), "Gate/member mismatch")
    else:
        require(set(d.run_id) <= set(allowed) and d.split.eq(split).all(), "Wrong split")
    for col in (GPU, Y):
        if col in d:
            a = d[col].to_numpy(float)
            require(np.isfinite(a).all() and (a > 0).all(), f"Illegal {col} in eligible cohort")
    return d.sort_values("paper_row_id").reset_index(drop=True)


def verify_projection(d):
    for col in ["run_key", "run_id", "paper_row_id"]:
        require(d[col].notna().all() and d[col].is_unique, f"Missing/duplicate {col}")
    require(not d[["model_id", "scan_group_id", "num_gpus", "split"]].isna().any().any(),
            "Missing group identity")
    require(d.gpu_model.eq("H100").all() and set(d.split) == {DEV, HOLD}, "Wrong cohort")
    require(d.groupby("model_id").split.nunique().max() == 1, "Model leakage")
    require(d.groupby("scan_group_id").model_id.nunique().max() == 1, "Scan crosses models")
    dev = d[d.split == DEV]
    require(dev.fold.notna().all() and set(dev.fold) == set(range(5)), "Empty projected fold")
    require(dev.groupby("model_id").fold.nunique().max() == 1, "Fold leakage")
    require(d[d.split == HOLD].fold.isna().all(), "Holdout assigned to training folds")
    history = pd.read_csv(HIST_SPLIT).set_index("paper_row_id", verify_integrity=True)
    folds = pd.read_csv(FOLDS).set_index("paper_row_id", verify_integrity=True)
    for part, table in [(d, history), (dev, folds)]:
        matched = table.loc[part.paper_row_id]
        require(matched.diag_model_id.tolist() == part.model_id.tolist(), "Historical model mismatch")
        require(all(json.loads(a) == json.loads(b) for a, b in zip(matched.run_key, part.run_key)),
                "Historical run mismatch")
    require(history.loc[d.paper_row_id].split.tolist() == d.split.tolist(), "Historical split mismatch")
    require(folds.loc[dev.paper_row_id].fold.tolist() == dev.fold.tolist(), "Historical fold mismatch")
    models = {s: set(read_json(HISTORY / f"{s}_models.json")) for s in (DEV, HOLD)}
    require(models[DEV].isdisjoint(models[HOLD]), "Historical model overlap")
    for s in (DEV, HOLD):
        require(set(d[d.split == s].model_id) <= models[s], f"Unknown {s} models")


def trials(d):
    development = d[d.split == DEV]
    for fold in range(5):
        valid = development.fold == fold
        yield str(fold), development[~valid], development[valid]
    if HOLD in d.split.values:
        yield "historical", development, d[d.split == HOLD]


def describe_fold(part):
    return dict(n_runs=len(part), n_models=part.model_id.nunique(),
                n_scan_groups=part.scan_group_id.nunique(),
                gpu_count_models=json.dumps(part.groupby("num_gpus").model_id.nunique().to_dict()),
                tasks="|".join(sorted(part.task.unique())))


def write_splits(d):
    SPLITS.mkdir(exist_ok=True)
    save_csv(SPLITS / "run_splits.csv", d.assign(label_status=BRANCH))
    grouped = d.groupby(["split", "fold", "model_id"], dropna=False)
    save_csv(SPLITS / "model_splits.csv", grouped.agg(
        n_runs=("run_id", "size"), n_scan_groups=("scan_group_id", "nunique"),
        n_gpu_counts=("num_gpus", "nunique"), n_tasks=("task", "nunique")).reset_index())
    summary, assignments = [], []
    for trial, train, test in trials(d):
        require(train.model_id.nunique() >= 2 and len(test), "Insufficient training or evaluation models")
        require(set(train.model_id).isdisjoint(test.model_id), "Test model used for fitting")
        require(set(train.scan_group_id).isdisjoint(test.scan_group_id), "Scan leakage")
        for role, part in (("train", train), ("evaluation", test)):
            summary.append(dict(trial=trial, role=role, **describe_fold(part),
                                unseen_counts="|".join(map(str, sorted(set(part.num_gpus) - set(train.num_gpus))))))
            assignments.append(part[["run_id", "model_id", "scan_group_id"]].assign(trial=trial, role=role))
    save_csv(SPLITS / "fold_summary.csv", pd.DataFrame(summary))
    save_csv(SPLITS / "fold_membership.csv", pd.concat(assignments))


def protocol():
    d = frame()
    verify_projection(d)
    write_splits(d)
    save_json(MODELS / "feature_contract.json", {
        "label_status": BRANCH, "measurement_domain": DOMAIN, "target_W": Y, "platform": PLATFORM,
        "G": "P_GPU_W, measured aggregate steady W", "N": "num_gpus", "only_H": "N",
        "design_inputs": {"M0": [], "M1": [GPU], "M2": [GPU], "M3": [GPU],
                          "M4a": ["num_gpus"], "M4b": ["num_gpus", GPU]},
        "support_checks_only": ["gpu_model", "platform", "steady", GPU, "num_gpus"],
        "non_features": "All other columns, including identifiers, outcomes and post-run telemetry.",
        "GPU_predictors": "forbidden", "steady_target": "(E_zone0_J + E_zone2_J) / steady_seconds",
    })
    save_json(MODELS / "candidate_registry.json", {
        "label_status": BRANCH, "measurement_domain": DOMAIN,
        "K": "distinct counts in training only", "loss": "sum(abs(error_i)*w_i)",
        "weights": "1/(number of training model IDs * runs of this training model)",
        "solver": "scipy.optimize.linprog(method='highs') with residual epigraph, G scaled to kW internally",
        "median": "smallest value reaching 50% cumulative weight",
        "candidates": {name: dict(formula=f, coefficients=n, fitting=method)
                       for name, (f, n, method) in REGISTRY.items()},
    })
    paths = [SOURCE, GATE, Path(__file__), MODELS / "feature_contract.json", MODELS / "candidate_registry.json",
             *sorted(SPLITS.glob("*.csv")), HIST_SPLIT, FOLDS, HISTORY / "development_models.json",
             HISTORY / "confirmatory_models.json"]
    frozen = {
        "label_status": BRANCH, "measurement_domain": DOMAIN,
        "design": "Step 8 full-domain model_id isolation, projected five folds. No inner search or refits on holdout.",
        "rationale": "Task C shows substantial between-group heterogeneity. Keep only predeclared N as H. "
                     "Fold 0 has one training model for 2 GPUs, flag this support and avoid separate slopes. "
                     "The historical holdout has no 4-GPU rows and cannot evaluate that stratum.",
        "cohort": "all eligible_proxy H100 stable rows; keep every repeated run; no imputation",
        "training": "equal model weight; formulas and solver in 04_mapping_modeling/candidate_registry.json",
        "selection": "retain all six fixed contrasts, M0 simplicity reference, lowest model-weighted full OOF MAE "
                     "at full coverage as empirical comparator (registry order breaks ties); inspect bias, tails, "
                     "paired intervals, coverage and GPU strata before lock. No acceptance threshold or holdout ranking.",
        "support": "common H100 cohort, known count, measured G>0, steady. Primary includes flagged "
                   "within-count G extrapolations. Strict sensitivity restricts to shared training-count G range, "
                   "inclusive. Unknown settings unsupported, no fallback or clipping. Same fitting cohort for every form.",
        "metrics": "equal model primary, equal run and equal scan. e=prediction-target. Weighted MAE, RMSE, "
                   "bias, R2 about weighted mean, MAPE and MdAPE (target>0, flag <1W), P90/P95/max |e|. "
                   "Quantiles use left inverse weighted empirical CDF. delta=abs(e)/(target+G). Fractions, not percent.",
        "thresholds": THRESHOLDS, "paired_differences": "candidate minus reference, same-run absolute errors",
        "bootstrap": dict(seed=SEED, draws=DRAWS, min_models=MIN_MODELS, unit="model_id",
                          interval="2.5/97.5 percentiles, paired fixed predictions, full cluster retained"),
        "slices": "C <=16, <=64, <=256, >256; development run quartiles for G, proxy, proxy/G, proxy share. "
                  "Failure examples per split and candidate: max |e|, max delta, worst |e| above each Q3.",
        "sha256_relative_to_repo": {p.relative_to(ROOT.parent).as_posix(): sha(p) for p in paths},
    }
    freeze(PROTOCOL, frozen)
    print("Protocol and split identities frozen", d.groupby("split").size().to_dict())


def verify_protocol():
    for name, digest in read_json(PROTOCOL)["sha256_relative_to_repo"].items():
        require(sha(ROOT.parent / name) == digest, f"Protocol dependency changed: {name}")


def weights(d, kind="model"):
    col = WEIGHTS[kind]
    counts = np.ones(len(d)) if col is None else d.groupby(col)[col].transform("size").to_numpy(float)
    w = 1.0 / counts
    return w / w.sum()


def quantiles(x, w, probs):
    order = np.argsort(x)
    cdf = np.cumsum(w[order])
    ix = np.searchsorted(cdf, np.asarray(probs) * cdf[-1] - 1e-14)
    return x[order[np.minimum(ix, len(x) - 1)]]


def median(x, w):
    return float(quantiles(x, w, [0.5])[0])


def lad(X, y, w, *, nonnegative=False):
    """min sum w_i*t_i, with -t_i <= X_i*beta-y_i <= t_i and unrestricted beta by default."""
    n, k = X.shape
    require(np.linalg.matrix_rank(X) == k, "Unidentified design")
    residuals = -sparse.eye(n)
    constraints = sparse.bmat([[sparse.csr_matrix(X), residuals], [sparse.csr_matrix(-X), residuals]])
    bounds = [(0 if nonnegative else None, None)] * k + [(0, None)] * n
    solution = linprog(np.r_[np.zeros(k), w], A_ub=constraints, b_ub=np.r_[y, -y],
                       bounds=bounds, method="highs")
    require(solution.success, f"L1 solver: {solution.message}")
    beta = solution.x[:k]
    require(np.isclose(solution.fun, w @ np.abs(X @ beta - y)), "L1 objective mismatch")
    return beta


def fit_proxy(train, candidate):
    x, y = train[GPU].to_numpy(float), train[Y].to_numpy(float)
    w = weights(train)
    count = train.num_gpus.to_numpy(int)
    levels = np.unique(count)
    require(np.isfinite(x).all() and np.isfinite(y).all() and min(x) > 0 and min(y) > 0,
            "Power values must be positive and finite")
    support = {}
    for level in levels:
        a = count == level
        support[str(level)] = dict(gpu_min_W=float(x[a].min()), gpu_max_W=float(x[a].max()),
                                   n_models=train.loc[a, "model_id"].nunique(), n_runs=int(a.sum()))
    params = dict(candidate=candidate, formula=REGISTRY[candidate][0], label_status=BRANCH,
                  measurement_domain=DOMAIN, platform=PLATFORM, target=Y, support=support,
                  proxy_range_W=[float(y.min()), float(y.max())],
                  n_runs=len(train), n_models=train.model_id.nunique(),
                  training_run_ids_sha256=hashlib.sha256("\n".join(sorted(train.run_id)).encode()).hexdigest())
    if candidate == "M0":
        params["b"] = median(y, w)
    elif candidate == "M1":
        params["a"] = float(lad(x[:, None] / 1000, y, w, nonnegative=True)[0] / 1000)
    elif candidate in ("M2", "M3"):
        design = np.column_stack((np.ones(len(x)), x / 1000))
        if candidate == "M3":
            params["k"] = median(x, w)
            design = np.column_stack((design, np.maximum(x - params["k"], 0) / 1000))
        beta = lad(design, y, w)
        params.update(b=float(beta[0]), a=float(beta[1] / 1000))
        if candidate == "M3":
            params["d"] = float(beta[2] / 1000)
    elif candidate == "M4a":
        params["b_by_N"] = {str(n): median(y[count == n], w[count == n]) for n in levels}
    elif candidate == "M4b":
        design = np.column_stack((count[:, None] == levels[None, :], x / 1000))
        beta = lad(design, y, w)
        params.update(a=float(beta[-1] / 1000), b_by_N=dict(zip(map(str, levels), beta[:-1].tolist())))
    return params


def predict_proxy(params, *, P_GPU_W, num_gpus, gpu_model, platform, steady):
    """Read-only recalculation, conditional on a measured steady GPU aggregate in the recorded cohort."""
    require(params["label_status"] == BRANCH and params["measurement_domain"] == DOMAIN
            and params["platform"] == PLATFORM and params["target"] == Y, "Invalid proxy contract")
    out = dict(label_status=BRANCH, candidate=params["candidate"], prediction_W=None,
               support_status="unsupported_configuration", n_training_models_at_count=None)
    if not isinstance(gpu_model, str) or not isinstance(platform, str) or gpu_model != "H100" or platform != PLATFORM:
        return out
    if not isinstance(steady, (bool, np.bool_)) or not steady:
        return dict(out, support_status="unsupported_window")
    if not isinstance(P_GPU_W, Real) or isinstance(P_GPU_W, bool) or not np.isfinite(P_GPU_W) or P_GPU_W <= 0:
        return dict(out, support_status="unsupported_power")
    if not isinstance(num_gpus, Real) or isinstance(num_gpus, bool) or not np.isfinite(num_gpus) or int(num_gpus) != num_gpus:
        return dict(out, support_status="unsupported_count")
    key = str(int(num_gpus))
    if key not in params["support"]:
        return dict(out, support_status="unsupported_count")
    h = params["support"][key]
    status = "in_range" if h["gpu_min_W"] <= P_GPU_W <= h["gpu_max_W"] else "extrapolation"
    intercept = params["b_by_N"][key] if "b_by_N" in params else params.get("b", 0.0)
    value = intercept + params.get("a", 0) * P_GPU_W + params.get("d", 0) * max(P_GPU_W - params.get("k", 0), 0)
    return dict(out, prediction_W=float(value), support_status=status,
                n_training_models_at_count=h["n_models"], negative_prediction=value < 0,
                outside_training_target_range=not params["proxy_range_W"][0] <= value <= params["proxy_range_W"][1])


def predict_table(features, candidates):
    require(set(features) == set(IDS + [GPU]), "Unexpected field in prediction input")
    tables = []
    for candidate in CANDIDATES:
        results = [predict_proxy(candidates[candidate], P_GPU_W=r.P_GPU_W, num_gpus=r.num_gpus,
                                 gpu_model=r.gpu_model, platform=PLATFORM, steady=True)
                   for r in features.itertuples(index=False)]
        tables.append(pd.concat([features.reset_index(drop=True), pd.DataFrame(results)], axis=1))
    return pd.concat(tables, ignore_index=True)


def score(predictions, labels):
    require(Y not in predictions and set(predictions.run_id) == set(labels.run_id), "Wrong scoring inputs")
    require(not predictions.duplicated(["candidate", "run_id"]).any(), "Duplicate predictions")
    require(set(predictions.candidate) == set(CANDIDATES) and len(predictions) == len(labels) * len(CANDIDATES),
            "Missing candidate predictions")
    result = predictions.merge(labels[IDS + [Y]], how="left", on=IDS, validate="many_to_one")
    require(result[Y].notna().all() and result[Y].gt(0).all(), "Identity mismatch")
    result["proxy_to_gpu"] = result[Y] / result[GPU]
    result["proxy_share"] = result[Y] / (result[GPU] + result[Y])
    result["error_W"] = result.prediction_W - result[Y]
    result["abs_error_W"] = result.error_W.abs()
    result["ape"] = result.abs_error_W / result[Y]
    result["delta"] = result.abs_error_W / (result[Y] + result[GPU])
    result["common_scored"] = result.prediction_W.notna().groupby(result.run_id).transform("all")
    result["common_in_range"] = result.support_status.eq("in_range").groupby(result.run_id).transform("all")
    require((result.prediction_W.notna() == result.common_scored).all(), "Unequal support; refit required")
    return result


def metrics(d, weighting):
    a = d[d.prediction_W.notna()]
    info = dict(weighting=weighting, n_runs=len(d), n_scored=len(a), n_models=d.model_id.nunique(),
                n_scored_models=a.model_id.nunique(), n_scan_groups=d.scan_group_id.nunique(),
                coverage=len(a) / len(d), in_range_coverage=float(d.common_in_range.mean()),
                n_ape=int(a[Y].gt(0).sum()), n_proxy_below_1W=int(a[Y].lt(1).sum()),
                n_negative=int(a.negative_prediction.sum()), n_outside_target_range=int(a.outside_training_target_range.sum()))
    if not len(a):
        return dict(info, status="unsupported")
    w = weights(a, weighting)
    e, ae, y, ape, delta = (a[c].to_numpy(float) for c in ("error_W", "abs_error_W", Y, "ape", "delta"))
    p90, p95 = quantiles(ae, w, [0.90, 0.95])
    med, d90, d95 = quantiles(delta, w, [0.50, 0.90, 0.95])
    mse, var = w @ (e**2), w @ ((y - w @ y)**2)
    return dict(info, status="scored", mae_W=w @ ae, bias_W=w @ e, rmse_W=np.sqrt(mse),
                r2=1 - mse / var if np.ptp(y) > 0 else None, mape=w @ ape, mdape=median(ape, w),
                abs_error_p90_W=p90, abs_error_p95_W=p95, max_abs_error_W=ae.max(),
                delta_mean=w @ delta, delta_median=med, delta_p90=d90, delta_p95=d95)


def grouped_metrics(d, by=("split", "candidate"), kinds=tuple(WEIGHTS)):
    rows = []
    for keys, part in d.groupby(list(by), dropna=False, observed=True):
        fields = dict(zip(by, keys))
        for kind in kinds:
            rows.append(dict(label_status=BRANCH, **fields, **metrics(part, kind)))
    return pd.DataFrame(rows)


def thresholds(d):
    rows = []
    for (split, c), part in d.groupby(["split", "candidate"]):
        a = part[part.common_scored]
        for kind in WEIGHTS:
            for t in THRESHOLDS:
                ok = a.delta.le(t)
                rows.append(dict(label_status=BRANCH, split=split, candidate=c, weighting=kind, threshold=t,
                                 fraction=weights(a, kind) @ ok.to_numpy(float) if len(a) else None,
                                 n_pass=int(ok.sum()), n_runs=len(a), n_models=a.model_id.nunique()))
    return pd.DataFrame(rows)


def contrasts(d):
    """Compute run differences before aggregating. Resample whole concrete model IDs, not rows."""
    comparisons, by_model = [], []
    for split, part in d[d.common_scored].groupby("split"):
        wide = part.pivot(index=["model_id", "run_id"], columns="candidate", values="abs_error_W")
        require(wide.notna().all().all(), "Pair mismatch")
        n = wide.groupby(level="model_id").size()
        if len(n) >= MIN_MODELS:
            draws = np.random.default_rng(SEED).integers(len(n), size=(DRAWS, len(n)))
        for ref, candidate in itertools.combinations(CANDIDATES, 2):
            diff = wide[candidate] - wide[ref]
            means = diff.groupby(level="model_id").mean()
            record = dict(label_status=BRANCH, split=split, candidate=candidate, reference=ref)
            for model, value in means.items():
                by_model.append(dict(record, model_id=model, n_runs=n[model], delta_mae_W=value))
            stats = dict(n_models=len(n), n_runs=len(diff), delta_mae_model_W=means.mean(),
                         delta_mae_run_W=diff.mean(), n_models_improved=int((means < 0).sum()),
                         ci_status="insufficient_models", bootstrap_draws=0)
            if len(n) >= MIN_MODELS:
                m, sizes = means.to_numpy()[draws], n.to_numpy()[draws]
                stats.update(ci_status="descriptive_fixed_predictions", bootstrap_draws=DRAWS)
                for kind, sample in (("model", m.mean(axis=1)), ("run", (m*sizes).sum(axis=1) / sizes.sum(axis=1))):
                    lo, hi = np.quantile(sample, [0.025, 0.975])
                    stats[f"ci_low_{kind}_W"], stats[f"ci_high_{kind}_W"] = lo, hi
            comparisons.append(dict(record, **stats))
    return pd.DataFrame(comparisons), pd.DataFrame(by_model)


def diagnostic_bins(dev):
    base = dev[dev.candidate == "M0"]
    return {col: np.quantile(base[col], [0.25, 0.5, 0.75]).tolist()
            for col in (GPU, Y, "proxy_to_gpu", "proxy_share")}


def diagnostics(d, edges):
    """All bins are diagnostic only. Keep every run even when outside a training range."""
    binned = d.copy()
    binned["C_interval"] = pd.cut(binned.max_num_seqs, [-np.inf, 16, 64, 256, np.inf],
                                  labels=["C<=16", "16<C<=64", "64<C<=256", "C>256"])
    for name, cuts in edges.items():
        binned[name + "_bin"] = ["Q" + str(i + 1) for i in np.searchsorted(cuts, d[name], side="left")]
    slices = []
    for col in ["num_gpus", "task", "architecture", "C_interval", "num_request_repeats",
                "scan_group_id", "support_status", *[name + "_bin" for name in edges]]:
        grouped = grouped_metrics(binned, ("split", "candidate", col), ("run", "model"))
        slices.append(grouped.rename(columns={col: "level"}).assign(dimension=col))
    cases = []
    for _, part in d[d.common_scored].groupby(["split", "candidate"]):
        reasons = {}
        for label, subset, measure in [("max_abs_error", part, "abs_error_W"), ("max_delta", part, "delta"),
                                       *[(f"high_{k}", part[part[k] > cuts[2]], "abs_error_W")
                                         for k, cuts in edges.items()]]:
            if len(subset):
                index = subset[measure].idxmax()
                reasons.setdefault(index, []).append(label)
        for index, labels in reasons.items():
            cases.append(dict(part.loc[index].to_dict(), reason="|".join(labels)))
    support = d.groupby(["split", "candidate", "num_gpus", "support_status"], dropna=False).agg(
        n_runs=("run_id", "size"), n_models=("model_id", "nunique"), n_scored=("prediction_W", "count"),
        n_scan_groups=("scan_group_id", "nunique"), gpu_min_W=(GPU, "min"), gpu_max_W=(GPU, "max"),
        prediction_min_W=("prediction_W", "min"), prediction_max_W=("prediction_W", "max"),
        min_training_models_at_count=("n_training_models_at_count", "min"),
        n_training_count_single_model=("n_training_models_at_count", lambda x: int(x.eq(1).sum())),
        n_negative=("negative_prediction", "sum"), n_outside_target_range=("outside_training_target_range", "sum"),
    ).reset_index()
    support["n_candidate_runs"] = support.groupby(["split", "candidate"]).n_runs.transform("sum")
    support["fraction_of_candidate_runs"] = support.n_runs / support.n_candidate_runs
    return pd.concat(slices, ignore_index=True), pd.DataFrame(cases), support.assign(label_status=BRANCH)


def dev_selection(metrics_table, comparison, by_count):
    """Freeze a reference and empirical minimum; neither is an engineering recommendation."""
    m = metrics_table[metrics_table.weighting == "model"].set_index("candidate").loc[CANDIDATES]
    full = m[m.coverage == 1]
    require(len(full), "No full-coverage candidate: retain diagnostics, review evidence")
    best = full.mae_W.idxmin()
    lines = ["# Development 外折对照与锁定依据（proxy_only）", "",
             "仅按完整覆盖下模型等权 MAE 标记数值最低者，保留 M0 作为最简单参照，六项均锁定用于预设对照。"
             "没有工程容差，不能据此认定最低误差模型可直接采用。", "",
             "|候选|模型等权 MAE (W)|Bias (W)|绝对误差 P95 (W)|δ P95|完整覆盖|卡数内量程覆盖|按卡数分层 MAE 范围 (W)|",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name, r in m.iterrows():
        s = by_count[by_count.candidate == name].mae_W
        lines.append(f"|{name}|{r.mae_W:.2f}|{r.bias_W:+.2f}|{r.abs_error_p95_W:.2f}|{r.delta_p95:.2%}|"
                     f"{r.coverage:.1%}|{r.in_range_coverage:.1%}|{s.min():.2f}–{s.max():.2f}|")
    lines += ["", f"最低者为 **{best}**，相对 M0 的模型等权 MAE 差为 {m.loc[best,'mae_W']-m.loc['M0','mae_W']:+.2f} W。"
              "各卡数内重新按模型等权。范围反映不同部署的误差差异，不能据单个汇总值推断跨配置稳定。",
              "", "以下差值均按同一运行的绝对误差相减，再按模型等权。负值有利于前者。"]
    for a, b in [("M1", "M0"), ("M2", "M0"), ("M3", "M2"), ("M4a", "M0"), ("M4b", "M4a"), ("M4b", "M2")]:
        c = comparison[(comparison.candidate == a) & (comparison.reference == b)].iloc[0]
        interval = "模型数不足，未算区间"
        if c.bootstrap_draws:
            sign = ("区间跨零或触零" if c.ci_low_model_W <= 0 <= c.ci_high_model_W
                    else "区间在零以下" if c.ci_high_model_W < 0 else "区间在零以上")
            interval = f"95% 描述区间 [{c.ci_low_model_W:+.2f}, {c.ci_high_model_W:+.2f}] W，{sign}"
        lines.append(f"- {a} 减 {b} 为 {c.delta_mae_model_W:+.2f} W，{c.n_models_improved}/{c.n_models} 个模型改善，{interval}。")
    lines += ["", "M4b 对 M4a 检验给定卡数后加入实测 GPU 功率的增量。区间仅描述固定预测的模型间差异，"
              "不包含选模、重训和计量不确定性。跨零不能证明相同。历史留出仅作锁定后评价。"]
    (MODELS / "development_decision.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return best


def development():
    verify_protocol()
    dev = frame(DEV, features=True, target=True)
    params, held = {}, []
    for trial, train, test in trials(dev):
        params[trial] = {c: fit_proxy(train, c) for c in CANDIDATES}
        held.append(predict_table(test[IDS + [GPU]], params[trial]))
    oof = score(pd.concat(held, ignore_index=True), dev)
    oof.to_parquet(MODELS / "development_predictions.parquet", index=False)
    save_json(MODELS / "fold_parameters.json", params)
    save_json(MODELS / "diagnostic_quartiles.json", diagnostic_bins(oof))
    main = grouped_metrics(oof)
    by_count = grouped_metrics(oof, ("split", "candidate", "num_gpus"), ("model",))
    pairs, model_pairs = contrasts(oof)
    save_csv(MODELS / "development_metrics.csv", main)
    save_csv(MODELS / "development_by_gpu_count.csv", by_count)
    save_csv(MODELS / "development_paired_contrasts.csv", pairs)
    save_csv(MODELS / "development_per_model_contrasts.csv", model_pairs)
    save_csv(MODELS / "development_strict_metrics.csv", grouped_metrics(oof[oof.common_in_range]))
    best = dev_selection(main, pairs, by_count)
    proofs = [*sorted(MODELS.glob("development_*")), MODELS / "fold_parameters.json",
              MODELS / "diagnostic_quartiles.json"]
    frozen = dict(label_status=BRANCH, measurement_domain=DOMAIN, protocol_sha256=sha(PROTOCOL),
                  candidates=CANDIDATES, baseline="M0", lowest_oof=best,
                  decision="Keep all six fixed comparisons. Empirical minimum only. No engineering threshold.",
                  selection_metric="full-coverage Development OOF model-equal MAE_W",
                  holdout_used_for_selection=False, development_files={p.name: sha(p) for p in proofs})
    freeze(LOCK, frozen)
    print("Development locked", best)
    print(main[main.weighting == "model"][["candidate", "mae_W", "bias_W", "delta_p95"]].to_string(index=False))


def verify_lock():
    verify_protocol()
    lock = read_json(LOCK)
    require(lock["protocol_sha256"] == sha(PROTOCOL) and lock["candidates"] == CANDIDATES,
            "Protocol does not match lock")
    for name, digest in lock["development_files"].items():
        require(sha(MODELS / name) == digest, f"Development evidence changed: {name}")
    return lock


def freeze_holdout(lock):
    final = MODELS / "final_fit"
    final.mkdir(exist_ok=True)
    dev = frame(DEV, features=True, target=True)
    features = frame(HOLD, features=True)
    require(set(dev.model_id).isdisjoint(features.model_id), "Model overlap")
    require(set(dev.run_id).isdisjoint(features.run_id), "Run overlap")
    fitted, files = {}, {}
    for c in lock["candidates"]:
        path = final / f"{c}_proxy_only.json"
        fit = fit_proxy(dev, c)
        save_json(path, dict(fit, fitted_on=DEV, lock_sha256=sha(LOCK)))
        fitted[c], files[path.name] = read_json(path), sha(path)
    (final / "README.md").write_text(
        "# zone 0+2 代理映射复算（proxy_only）\n\n"
        "从 CPU_step1 运行下列代码。仅限已确认属于同一 H100 记录批次及官方稳态窗口的实测 GPU 总功率。"
        "示例读取冻结预测首行并复算该行，仅读取已有参数，不进行拟合。\n\n"
        "~~~python\nfrom scripts import mapping as m\n"
        "r = m.pd.read_parquet(m.FROZEN).iloc[0]\n"
        "p = m.read_json(m.MODELS / 'final_fit' / f'{r.candidate}_proxy_only.json')\n"
        "print(m.predict_proxy(p, P_GPU_W=r.P_GPU_W, num_gpus=r.num_gpus, gpu_model=r.gpu_model,\n"
        "                      platform=m.PLATFORM, steady=True))\n~~~\n\n"
        "prediction_W 仅表示代理量。in_range 表示在该训练卡数量程内，extrapolation 为外推诊断值，"
        "unsupported_* 不返回数值。禁止把其他主机、待机或未知窗口强行指定为该批次。"
        "卡数用于所有方案的范围检查，仅 M4a、M4b 在公式中使用卡数。\n",
        encoding="utf-8")
    predictions = predict_table(features, fitted)
    require({Y, "proxy_to_gpu", "proxy_share", "error_W", "delta"}.isdisjoint(predictions),
            "Target in holdout file")
    predictions.to_parquet(FROZEN, index=False)
    freeze(RECEIPT, dict(label_status=BRANCH, lock_sha256=sha(LOCK), lock_utc=lock["frozen_utc"],
                         parameter_files=files, file=FROZEN.name, sha256=sha(FROZEN), n_rows=len(predictions),
                         n_runs=len(features), columns=list(predictions), target_included=False))


def confirmatory():
    lock = verify_lock()
    freeze_holdout(lock)
    hold = score(pd.read_parquet(FROZEN), frame(HOLD, target=True))
    dev = pd.read_parquet(MODELS / "development_predictions.parquet")
    d = pd.concat([dev, hold], ignore_index=True)
    d.to_parquet(EVAL / "scored_predictions.parquet", index=False)
    main, strict = grouped_metrics(d), grouped_metrics(d[d.common_in_range])
    pairs, model_pairs = contrasts(d)
    strict_pairs, strict_model_pairs = contrasts(d[d.common_in_range])
    slices, cases, support = diagnostics(d, read_json(MODELS / "diagnostic_quartiles.json"))
    for name, table in {
        "metrics": main, "strict_metrics": strict, "paired_contrasts": pairs,
        "per_model_contrasts": model_pairs, "strict_paired_contrasts": strict_pairs,
        "strict_per_model_contrasts": strict_model_pairs,
        "per_model_metrics": grouped_metrics(d, ("split", "candidate", "model_id"), ("run",)),
        "error_contribution_thresholds": thresholds(d), "slice_metrics": slices,
        "failure_cases": cases, "support_diagnostics": support,
    }.items():
        save_csv(EVAL / (name + ".csv"), table)
    report(lock, main, strict, d, pairs, cases)
    freeze(EVAL / "scoring_receipt.json", dict(prediction_receipt_sha256=sha(RECEIPT),
           source_sha256=sha(SOURCE), label_status=BRANCH, metrics_sha256=sha(EVAL / "metrics.csv"),
           scored_sha256=sha(EVAL / "scored_predictions.parquet"), n_rows=len(d)))
    print("Frozen holdout scored")
    print(main[(main.weighting == "model") & (main.split == HOLD)][
        ["candidate", "mae_W", "bias_W", "delta_p95"]].to_string(index=False))


def report(lock, main, strict, d, pairs, cases):
    best = lock["lowest_oof"]
    m = main[main.weighting == "model"].set_index(["split", "candidate"])
    simple = m.loc[(DEV, "M0")]
    rec = m.loc[(DEV, best)]
    hold = m.loc[(HOLD, best)]
    lines = [
        "# 任务 D｜实测 GPU 稳态总功率与 zone 0+2 代理功率的条件映射（proxy_only）", "",
        f"**结论。** Development 模型等权外折 MAE 最低的候选为 **{best}**（{rec.mae_W:.2f} W），"
        f"固定基载 M0 为 {simple.mae_W:.2f} W。锁定后 {best} 的历史留出 MAE 为 {hold.mae_W:.2f} W，"
        f"δ 中位数为 {hold.delta_median:.2%}，P95 为 {hold.delta_p95:.2%}。"
        "这些结果只适用于同批 H100 文本推理、GPU 功率已实测的代理量探索。"
        "RAPL 物理域仍待核实，无法据此认定已建立 CPU 功率模型或确认节点工程精度。",
        "", "## 评价边界与防泄漏", "",
        "仅使用任务 A 放行的 eligible_proxy 官方稳态记录。每个运行保留一次，重复配置不随机拆分。"
        "按冻结 model_id 归属和五个外折评价，历史留出使用全 Development 拟合的参数。"
        "历史留出曾参与其他审计，不能视为全新盲测。模型隔离不保证底座权重或平台隔离。"
        "训练损失为模型等权绝对偏差，每个模型内各运行等权。没有调参、事后裁剪、跨类回退或 GPU 预测输入。",
        "", "M0 取训练加权中位数，M1 为非负比例，M2 为仿射，M3 在训练折 GPU 功率加权中位数设一个连续折点。"
        "M4a 按卡数取条件中位数，M4b 按卡数调整截距并共享斜率。训练中的配置支持有疏密之分，"
        "不逐卡数拟合斜率。外折 0 中 2 卡训练样本只来自一个模型，条件截距可能混入模型差异。"
        "历史留出缺少 4 卡样本，也没有独立 H100 主机批次，不能据此确认跨配置泛化。"
        "截距没有待机含义。完整参数见 [候选登记](../04_mapping_modeling/candidate_registry.json)"
        "、[逐折拟合](../04_mapping_modeling/fold_parameters.json)及[代理复算入口](../04_mapping_modeling/final_fit/README.md)。",
        "", "[划分](../04_mapping_modeling/splits/fold_summary.csv)和[协议](../00_protocol/model_protocol.json)"
        "在比较前冻结。[开发对照](../04_mapping_modeling/development_decision.md)先于"
        "[候选锁](../04_mapping_modeling/candidate_lock.json)，其后生成"
        "[无目标列留出预测的 SHA-256 回执](../04_mapping_modeling/confirmatory_prediction_receipt.json)，"
        "回读校验后才关联留出标签。保留六项预设对照，最低分受开发选择影响，不据历史留出重选。", "",
        "## 同一运行对照", "",
        "下表主列按模型等权，另列逐运行、扫描组等权 MAE。Bias 为预测减实测代理量。"
        "完整域包括标记的量程外结果，严格域仅保留卡数相同且 GPU 实测功率位于对应训练范围内的共同运行。"
        "严格域仅作评分敏感性分析，训练样本对各候选始终相同。覆盖率按运行计。",
    ]
    for split, title in [(DEV, "Development 外折"), (HOLD, "历史 Confirmatory")]:
        base = d[(d.split == split) & (d.candidate == "M0")]
        subset = main[main.split == split].pivot(index="candidate", columns="weighting", values="mae_W")
        inner = strict[(strict.split == split) & (strict.weighting == "model")].set_index("candidate")
        lines += ["", f"### {title}", "",
                  f"{len(base)} 次运行、{base.model_id.nunique()} 个模型、{base.scan_group_id.nunique()} 个扫描组。"
                  f"共同返回 {base.common_scored.sum()} 次，量程内 {base.common_in_range.sum()} 次，"
                  f"外推 {base.support_status.eq('extrapolation').sum()} 次。"
                  f"{base.n_training_models_at_count.eq(1).sum()} 次仅有一个同卡数训练模型。", "",
                  "|候选|MAE (W)|逐运行 MAE (W)|扫描组 MAE (W)|Bias (W)|RMSE (W)|绝对误差 P95 (W)|δ 均值|δ P95|量程内 MAE (W)|",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for c in CANDIDATES:
            r = m.loc[(split, c)]
            narrow = f"{inner.loc[c, 'mae_W']:.2f}" if c in inner.index else "不适用"
            lines.append(f"|{c}|{r.mae_W:.2f}|{subset.loc[c,'run']:.2f}|{subset.loc[c,'scan']:.2f}|"
                         f"{r.bias_W:+.2f}|{r.rmse_W:.2f}|{r.abs_error_p95_W:.2f}|{r.delta_mean:.2%}|"
                         f"{r.delta_p95:.2%}|{narrow}|")
        lines += ["", "配对 ΔMAE 先逐运行计算，再按模型等权。负数表示前者误差较小。"]
        for a, b, meaning in [("M1", "M0", "比例相对基载"), ("M2", "M0", "仿射相对基载"),
                               ("M3", "M2", "增加折点"), ("M4a", "M0", "基载按卡数分层"),
                               ("M4b", "M4a", "同卡数条件下加入实测 GPU 功率")]:
            pair = pairs[(pairs.split == split) & (pairs.candidate == a) & (pairs.reference == b)].iloc[0]
            lines.append(f"- {meaning}（{a} 减 {b}）为 {pair.delta_mae_model_W:+.2f} W，"
                         f"{pair.n_models_improved}/{pair.n_models} 个模型改善。")
        sub = d[(d.split == split) & (d.candidate == best)]
        lines += ["", f"{best} 按卡数分层的模型等权 MAE 为 " + "、".join(
            f"{count} 卡 {metrics(g, 'model')['mae_W']:.2f} W（{g.model_id.nunique()} 模型）"
            for count, g in sub.groupby("num_gpus")) + "。"]
        examples = cases[(cases.split == split) & (cases.candidate == best)]
        for _, row in examples.iterrows():
            tag = "、".join({"max_abs_error": "绝对误差最大", "max_delta": "δ 最大",
                            "high_P_GPU_W": "高 GPU 功率", "high_P_proxy_W": "高代理功率",
                            "high_proxy_to_gpu": "高代理/GPU 比值", "high_proxy_share": "高代理占比"}[s]
                           for s in row.reason.split("|"))
            lines.append(f"- {tag}。{row.model_id}，{row.task}，{row.num_gpus} 卡，C={row.max_num_seqs}，"
                         f"运行 `{row.run_id}`。实测 GPU {row.P_GPU_W:.1f} W，代理量 {row.P_proxy_W:.1f} W，"
                         f"预测 {row.prediction_W:.1f} W，偏差 {row.error_W:+.1f} W，δ={row.delta:.2%}，"
                         f"{'量程内' if row.common_in_range else '量程外'}。")
    lines += ["", "## 范围、误差与证据限制", "",
              f"全体 {len(d)} 条候选运行记录中，负预测 {int(d.negative_prediction.sum())} 条，"
              f"超出训练代理量全局范围 {int(d.outside_training_target_range.sum())} 条，未经裁剪。"
              "以上高值案例按 Development 逐运行第 75 百分位划分，各区间选绝对误差最大者，"
              "分位点见[分层界限](../04_mapping_modeling/diagnostic_quartiles.json)。没有因误差较大删除运行。"
              "个别高功率或高贡献样本的偏差不能单独说明物理机制。",
              "", "δ=|预测代理功率−实测代理功率|/(实测代理功率+实测 GPU 功率)。这里的加总仅为研究分母。"
              "1%、2%、3%、5% 是敏感性切点，不是节点精度承诺。MAPE 与 MdAPE 限正分母，接近零时会被放大。"
              "R² 受标签方差影响，常量层留空。分布统计按经验加权累积分布取左逆。"
              "表格将比例保存为小数，功率和误差单位为 W。",
              "", "每项配对对照以 model_id 整簇重采样，至少 8 个模型时给出 2,000 次重采样的百分位区间。"
              "模型数少时只保留逐模型实值。区间不涵盖候选搜索、标签身份偏差或平台外推，也不证明完全等效。"
              "升级候选仍需明确应用容差并核实同批次的物理域、计量边界和独立留出。",
              "", "## 复查入口", "",
              "- [逐运行评分](../05_evaluation/scored_predictions.parquet)、[主指标](../05_evaluation/metrics.csv)"
              "与[严格域指标](../05_evaluation/strict_metrics.csv)。",
              "- [全部配对](../05_evaluation/paired_contrasts.csv)、[逐模型差值](../05_evaluation/per_model_contrasts.csv)"
              "与[逐模型误差](../05_evaluation/per_model_metrics.csv)。",
              "- [阈值覆盖](../05_evaluation/error_contribution_thresholds.csv)、[分层误差](../05_evaluation/slice_metrics.csv)"
              "、[支持范围](../05_evaluation/support_diagnostics.csv)与[失败案例](../05_evaluation/failure_cases.csv)。"]
    (ROOT / "reports" / "task_D_mapping_evaluation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    commands = {"protocol": protocol, "development": development, "confirmatory": confirmatory}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=commands)
    commands[parser.parse_args().stage]()
