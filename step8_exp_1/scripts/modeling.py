"""Run from the expansion root with the Step 4 venv, using -B. See --help."""
import argparse
import datetime as dt
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

from load_model import (CAP, COUNT, GPU, HISTORY, KEYS, KNOTS, METHODS, MODEL_DIR, RHO, ROOT,
                        SEED, fit_model, json_read, json_write, level, multiplier, sha, step8_paths,
                        support_map, support_one, support_table, weights)

PAIRS = ROOT / "03_task_B_curves/normalized_pair_master.parquet"
RUNS = ROOT / "01_data/stable_run_master.parquet"
GATE = MODEL_DIR / "model_protocol.json"
LOCK = MODEL_DIR / "candidate_lock.json"
RHO_BINS = [0, .1, .25, .5, .75, .9, 1, np.inf]
METHOD_LABELS = {"M0":"无修正", "M1":"全局连续分段线性 Ridge", "M2":"参考配置交互 Ridge",
                 "M3":"完整 L1 ExtraTrees", "D1":"已知目标并发的 Step 8 诊断"}


def timestamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def freeze():
    # The supporting data description precedes any formal candidate comparison.
    dev = pd.read_parquet(PAIRS, filters=[("split", "==", "development")])
    dev = dev.loc[~dev.is_reference_anchor]
    data_inspection = dict(n_pairs=len(dev), n_models=dev.model_id.nunique(),
                           n_curves=dev.reference_curve_id.nunique(),
                           n_flagged_curves=dev.loc[dev.ref_curve_has_ambiguity, "reference_curve_id"].nunique(),
                           observed_rho_min=float(dev[RHO].min()), observed_rho_max=float(dev[RHO].max()),
                           k_min=float(dev.k_power.min()), k_max=float(dev.k_power.max()))
    protocol = dict(schema_version=1, design_evidence_development=data_inspection,
        scientific_rationale="Observed dispersion and possible folds of the mapping motivate one global curve, one contextual regression and one bounded-size tree ensemble. Compare on shared support.",
        candidates={"M0":"k=1", "M1":dict(hinge_knots=KNOTS, alpha=1, intercept=True),
             "M2":dict(base="M1 plus context terms and all context x basis interactions",
                       context=["log2(C_ref)-7","log2(GPU count)","B200"], alpha=1),
             "M3":dict(inputs="frozen L1 plus rho", n_estimators=128, min_samples_leaf=6,
                       max_features=1.0, random_state=SEED, n_jobs=1,
                       preprocessing="training-fold median+missing indicators, categorical mode + one-hot, ignore unknown")},
        fixed_parameters=True, parameter_search=None, model_versions={"sklearn":sklearn.__version__},
        support="all eligible benchmark non-anchor pairs in normalized pair master; retain true ratios above one",
        score="OOF weighted mean |k_pred-k|; ties to 1e-12 favor simpler method M0 -> M3",
        evaluation="same inherited L1 outer folds by model_id; no within-fold tuning. Confirmatory once after selection; only M0, selected g, D1",
        weights="1/(model count * groups per model * refs per group * nonanchors per reference) computed in each subset; mean 1 for fitting",
        reference="Candidate_L1 frozen, Development same-fold OOF, historical Confirmatory frozen predictions",
        diagnostics="D1 uses known target cap, oracle uses true reference P. Report separately.",
        support_output={"config_keys":KEYS,"reference_envelope":"all Development L1 numeric min/max; observed categorical and topology key",
                        "rho":"Development same configuration min..max, nearest non-anchor within 0.05",
                        "ambiguity":"any development near-neighbour (within 0.05) on curve with |delta rho|<=.02 and |delta k|>=.05. Diagnostic risk only."},
        formal_columns=level()["columns"] + [RHO],
        source_hashes={p.name:sha(p) for p in (PAIRS, RUNS)}, implementation_hashes={
            name:sha(ROOT/"scripts"/name) for name in ("modeling.py","load_model.py","predict_power.py")})
    if GATE.exists():
        saved = json_read(GATE)
        saved.pop("frozen_at_utc")
        if saved != protocol:
            raise ValueError("Existing frozen protocol/input hash differs. Use a fresh expansion copy.")
    else:
        protocol["frozen_at_utc"] = timestamp()
        json_write(GATE, protocol)


def frames(split):
    pairs = pd.read_parquet(PAIRS, filters=[("split", "==", split)])
    runs = pd.read_parquet(RUNS)
    data = runs.loc[runs.split.eq(split)].set_index("paper_row_id", verify_integrity=True)
    paired = pairs.set_index("pair_id", drop=False, verify_integrity=True)
    parent_ids = [paired.point_paper_row_id, paired.ref_paper_row_id]
    for ids in parent_ids:
        np.testing.assert_array_equal(data.loc[ids, "model_id"].to_numpy(), paired.model_id)
        np.testing.assert_array_equal(data.loc[ids, "scan_group_id"].to_numpy(), paired.scan_group_id)
    X = data.loc[paired.ref_paper_row_id, level()["columns"]].set_axis(paired.index)
    X[RHO] = paired[RHO]
    np.testing.assert_array_equal(X[CAP], paired.C_ref)
    np.testing.assert_allclose(X["x_p5_max_num_seqs_per_gpu"], paired.C_ref / paired.gpu_count)
    _, dev, conf = step8_paths()
    saved = pd.read_parquet(dev if split == "development" else conf).set_index("paper_row_id", verify_integrity=True)
    np.testing.assert_allclose(saved.loc[paired.point_paper_row_id, "y_true_total"], paired.P_point_total_W)
    np.testing.assert_allclose(saved.loc[paired.ref_paper_row_id, "y_true_total"], paired.P_ref_total_W)
    if split == "development":
        membership = pd.read_csv(HISTORY/"03_splits/outer_folds/D_e8e47a4514f6fc30.csv").set_index("paper_row_id")
        np.testing.assert_array_equal(membership.loc[saved.index,"fold"], saved.outer_fold)
        paired["outer_fold"] = saved.loc[paired.ref_paper_row_id, "outer_fold"].to_numpy()
        np.testing.assert_array_equal(paired.outer_fold, saved.loc[paired.point_paper_row_id, "outer_fold"])
        assert paired.groupby("model_id").outer_fold.nunique().max() == 1
    else:
        paired["outer_fold"] = -1
    paired["step8_reference_W"] = saved.loc[paired.ref_paper_row_id, "y_pred_total"].to_numpy()
    paired["step8_point_W_D1"] = saved.loc[paired.point_paper_row_id, "y_pred_total"].to_numpy()
    paired["reference_source"] = (dev if split == "development" else conf).relative_to(HISTORY.parent).as_posix()
    paired[GPU] = X[GPU]
    return paired, X


def save_inputs(meta, X, split):
    m = meta[~meta.is_reference_anchor]
    X.loc[m.index].to_parquet(MODEL_DIR/f"X_pre_{split}.parquet")
    m[["k_power","P_point_total_W"]].to_parquet(MODEL_DIR/f"y_{split}.parquet")
    cols = ["model_id","scan_group_id","reference_curve_id","point_paper_row_id","ref_paper_row_id",
            "split","outer_fold","comparison_quality","ref_curve_has_q_decline","ref_curve_has_p_decline",
            "ref_curve_has_ambiguity","reference_source"]
    m[cols].to_parquet(MODEL_DIR/f"metadata_{split}.parquet")


def counts(m):
    return dict(n_pairs=len(m), n_reference_curves=m.reference_curve_id.nunique(),
                n_scan_groups=m.scan_group_id.nunique(), n_models=m.model_id.nunique(),
                n_original_runs=len(set(m.ref_paper_row_id) | set(m.point_paper_row_id)))


def weighted_median(values, w):
    idx = np.argsort(values,kind="stable")
    sorted_w = np.asarray(w)[idx]
    return np.asarray(values)[idx][np.searchsorted(np.cumsum(sorted_w), sorted_w.sum()/2)]


def metrics(m, w):
    def stats(error):
        return [float(np.average(abs(error),weights=w)), float(np.sqrt(np.average(error**2,weights=w))),
                float(np.average(error,weights=w))]
    out = counts(m)
    for name,pred,true in [("k","k_pred","k_power"), ("oracle_W","oracle_W","P_point_total_W"),
                           ("end_W","predicted_power_W","P_point_total_W")]:
        e = m[pred] - m[true]
        for metric,val in zip(["MAE","RMSE","bias"],stats(e)):
            out[name+"_"+metric]=val
        if name != "k":
            out[name+"_MdAPE_pct"] = weighted_median(abs(e/m[true])*100,w)
            for metric,val in zip(["MAE","RMSE","bias"],stats(e/m.gpu_count)):
                out[name+"_per_GPU_"+metric]=val
    for metric in ("MAE","RMSE","bias"):
        out["k_"+metric+"_pp"] = 100*out["k_"+metric]
    out["nonpositive_k_predictions"] = int((m.k_pred <= 0).sum())
    return out


def evaluate(method, fitted, X, meta, neighborhood):
    cols = ["pair_id","model_id","scan_group_id","reference_curve_id","split","outer_fold",
            "ref_paper_row_id","point_paper_row_id","is_reference_anchor","C_ref","C_point",
            "gpu_count",GPU,RHO,"k_power","P_ref_total_W","P_point_total_W","step8_reference_W","reference_source",
            "comparison_quality","ref_curve_has_ambiguity","ref_curve_has_q_decline","ref_curve_has_p_decline"]
    out = meta[cols].copy()
    out["method"] = method
    if method == "D1":
        out["k_pred"] = meta.step8_point_W_D1 / meta.step8_reference_W
    else:
        out["k_pred"] = multiplier(fitted, method, X)
    if not np.isfinite(out.k_pred).all():
        raise ValueError("Nonfinite multiplier")
    out["oracle_W"] = out.P_ref_total_W * out.k_pred
    out["predicted_power_W"] = out.step8_reference_W * out.k_pred
    out["error_W"] = out.predicted_power_W - out.P_point_total_W
    out["predicted_mean_gpu_W"] = out.predicted_power_W / out.gpu_count
    # Exploratory held-out errors cover every benchmark pair even if API would decline.
    out["rho_support"] = [s[0] for s in neighborhood]
    out["ambiguity_warning_from_training"] = [s[1] for s in neighborhood]
    return out.reset_index(drop=True)


def scored(pred):
    rows = []
    for (split,method), m in pred.loc[~pred.is_reference_anchor].groupby(["split","method"], sort=False):
        for weighting, w in [("hierarchical",weights(m)), ("pair_equal",np.ones(len(m)))]:
            rows.append(dict(split=split,method=method,weighting=weighting,**metrics(m,w)))
    return pd.DataFrame(rows)


def run_dev():
    meta, X = frames("development")
    save_inputs(meta, X, "development")
    outputs, weight_log = [], []
    m = meta.loc[~meta.is_reference_anchor]
    for fold in sorted(meta.outer_fold.unique()):
        train, val = m[m.outer_fold != fold], meta[meta.outer_fold == fold]
        assert set(train.model_id).isdisjoint(val.model_id)
        w = weights(train)
        wval = weights(val[~val.is_reference_anchor])
        weight_log += [w.rename("weight").to_frame().assign(role="fold_train",fold=fold),
                       wval.rename("weight").to_frame().assign(role="fold_score",fold=fold)]
        support = support_map(support_table(X.loc[train.index],train))
        statuses = [support_one(row,support) for _,row in X.loc[val.index].iterrows()]
        for method in METHODS + ["D1"]:
            fit = None if method == "D1" else fit_model(method,X.loc[train.index],train.k_power,w)
            outputs.append(evaluate(method,fit,X.loc[val.index],val,statuses))
    oof = pd.concat(outputs, ignore_index=True)
    scores = scored(oof)
    ordered = scores[scores.weighting.eq("hierarchical") & scores.method.isin(METHODS)].set_index("method")
    winner = next(name for name in METHODS if ordered.loc[name,"k_MAE"] <= ordered.k_MAE.min()+1e-12)
    full_w = weights(m)
    fit = fit_model(winner,X.loc[m.index],m.k_power,full_w)
    joblib.dump(fit,MODEL_DIR/"model.joblib",compress=3)
    support_table(X.loc[m.index],m).to_parquet(MODEL_DIR/"development_load_support.parquet",index=False)
    all_dev = pd.read_parquet(RUNS,filters=[("split","==","development")])
    all_dev[level()["columns"]].drop_duplicates().to_parquet(MODEL_DIR/"reference_support.parquet",index=False)
    weight_log.append(full_w.rename("weight").to_frame().assign(role="development_full_fit_and_OOF_score",fold=-1))
    pd.concat(weight_log).reset_index().to_csv(MODEL_DIR/"development_weights.csv",index=False)
    oof.to_parquet(MODEL_DIR/"development_predictions.parquet",index=False)
    scores.to_csv(MODEL_DIR/"development_results.csv",index=False)
    lock = dict(selected=winner,scores=ordered.k_MAE.to_dict(),protocol_sha256=sha(GATE),
                locked_at_utc=timestamp(), fit_support=counts(m),
                artifact_hashes={n:sha(MODEL_DIR/n) for n in ("model.joblib","development_load_support.parquet",
                             "reference_support.parquet","development_predictions.parquet","development_results.csv")})
    json_write(LOCK,lock)
    print("Selected",winner,lock["scores"],flush=True)


def run_confirmatory():
    lock = json_read(LOCK)
    assert lock["protocol_sha256"] == sha(GATE)
    assert all(sha(MODEL_DIR/n)==v for n,v in lock["artifact_hashes"].items())
    meta, X = frames("confirmatory")
    dev_meta = pd.read_parquet(MODEL_DIR/"metadata_development.parquet")
    assert set(meta.model_id).isdisjoint(dev_meta.model_id)
    save_inputs(meta,X,"confirmatory")
    support = support_map(pd.read_parquet(MODEL_DIR/"development_load_support.parquet"))
    statuses = [support_one(row,support) for _,row in X.iterrows()]
    out = [pd.read_parquet(MODEL_DIR/"development_predictions.parquet")]
    for method in dict.fromkeys(["M0",lock["selected"],"D1"]):
        fit = joblib.load(MODEL_DIR/"model.joblib") if method == lock["selected"] else None
        out.append(evaluate(method,fit,X,meta,statuses))
    pred = pd.concat(out,ignore_index=True)
    pred.to_parquet(MODEL_DIR/"predictions.parquet",index=False)
    results = scored(pred)
    results.to_csv(MODEL_DIR/"model_results.csv",index=False)
    conf_w = weights(meta.loc[~meta.is_reference_anchor]).rename("weight").to_frame().assign(role="confirmatory_score",fold=-1)
    weights_all = pd.concat([pd.read_csv(MODEL_DIR/"development_weights.csv"), conf_w.reset_index()])
    weights_all.to_csv(MODEL_DIR/"sample_weights.csv",index=False)
    anchors = pred[pred.is_reference_anchor].copy()
    anchors["regime"] = "backlogged_reference"
    anchors["variable_mode_k_at_anchor"] = anchors.k_pred
    anchors["backlogged_k"] = 1.0
    anchors["backlogged_W"] = anchors.step8_reference_W
    anchors.to_parquet(MODEL_DIR/"anchor_checks.parquet",index=False)
    # Slices get fresh hierarchical weights for the rows in that slice.
    primary = pred[~pred.is_reference_anchor & pred.method.isin([lock["selected"],"M0"])].copy()
    primary["rho_bin"] = pd.cut(primary[RHO],RHO_BINS,include_lowest=True)
    primary["near_one"] = abs(primary[RHO]-1) <= .02
    slices = []
    for key in ["model_id","scan_group_id","C_ref",GPU,"rho_bin","near_one","ref_curve_has_ambiguity",
                "ref_curve_has_p_decline","ref_curve_has_q_decline","rho_support","comparison_quality"]:
        for (split,method,value), g in primary.groupby(["split","method",key], observed=True,dropna=False):
            slices.append(dict(split=split,method=method,dimension=key,value=str(value),**metrics(g,weights(g))))
    pd.DataFrame(slices).to_csv(MODEL_DIR/"slice_metrics.csv",index=False)
    return pred,results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage",choices=["freeze","development","confirmatory","all"],default="all")
    args = parser.parse_args()
    MODEL_DIR.mkdir(exist_ok=True)
    if args.stage in {"freeze","all"}:
        freeze()
    if args.stage in {"development","all"}:
        if not GATE.is_file():
            raise ValueError("Freeze protocol before fitting.")
        freeze()  # verify protocol, base inputs and implementation
        run_dev()
    if args.stage in {"confirmatory","all"}:
        run_confirmatory()

