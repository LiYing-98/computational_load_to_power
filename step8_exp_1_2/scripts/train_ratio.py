"""Freeze candidates, fit grouped OOF, lock all comparisons, then evaluate historical holdout."""
import argparse
from datetime import datetime, timezone
import platform

import joblib
import numpy as np
import pandas as pd
import sklearn
from threadpoolctl import threadpool_limits

from ratio_methods import (CAP, COUNT, DATA, EVAL, GPU, KNOTS, LOCK, MODELS, PROTOCOL, RHO, ROOT,
                           SEED, TREES, SupportDomain, contract_spec, digest, fit, hierarchical_weights,
                           predict, read_json, write_json)

CANDIDATES = {"full":["B0_constant"]+[f"B{i}_{a}" for i in range(1,5) for a in ["ridge","extra_trees"]],
              "L3_reference":["B0_constant"]+[f"B{i}_{a}" for i in (1,4,5) for a in ["ridge","extra_trees"]]}
BINS=[0,.10,.25,.50,.75,.90,1.0]
BIN_NAMES=["(0,.10]","(.10,.25]","(.25,.50]","(.50,.75]","(.75,.90]","(.90,1)"]


def now():
    return datetime.now(timezone.utc).isoformat()


def protocol():
    sources={n:digest(DATA/n) for n in ("pair_master.parquet","reference_features.parquet")}
    content=dict(version=1,input_hash=sources,levels=contract_spec(),candidates=CANDIDATES,
        scientific_basis="Development only: six load-bin median k values 0.799/0.815/0.886/0.948/0.976/1.000. In the 50–75% bin B200/H100 medians 0.979/0.931 and Dense/MoE 0.931/0.962. 243 k>1; 18 of 387 references show a rho reversal. Use a global curve, conditional alternatives, no forced monotonicity.",
        target="k=P_point_total_W/P_ref_total_W; finite positive inputs with C_point<C_ref and Q_point<Q_ref; no self pairs",
        support_definition={"full":"all eligible non-self pairs","L3_reference":"eligible_B5 on reference row only"},
        ridge=dict(alpha=1.,solver="cholesky",hinges=KNOTS,features="intercept + rho + hinges + standardized numeric and one-hot categorical context + context*(1-rho); log2(reference cap); unconstrained native k"),
        extra_trees=TREES,preprocess="Training fold only: numeric medians with missingness indicators, category modes and one-hot unknown-ignore. Ridge additionally centers/scales numeric columns and their indicators.",
        selection="Minimize pooled Development grouped OOF hierarchical k MAE (pp); ties within 1e-10 pp choose first registered candidate. Full-support primary B0..B4; B5 assessed separately on reference L3 eligibility.",
        hyperparameter_search=None,weight="Within actual partition normalize equal model, within model equal group, within group equal reference, within reference equal pair. Fit weights multiplied by training pair count.",
        isolation="Frozen model_id outer folds in pair_master. Historical Confirmatory model results calculated only after lock; all preregistered comparisons reported including the common ExtraTrees contrast, without reselection.",
        inference="Use only primary candidate. Numeric training envelope with canonical missingness; categorical training levels. Match available cap/GPU type/count jointly; require rho within that cell range and nearest point at most 0.05 away. A missing measured W leaves W unset. No clipping. Any nonfinite/nonpositive predicted k counted and withheld by API.",
        software={"python":platform.python_version(),"pandas":pd.__version__,"numpy":np.__version__,"sklearn":sklearn.__version__},
        algorithm_code_sha256={n:digest(ROOT/"scripts"/n) for n in ("ratio_methods.py","train_ratio.py")})
    if PROTOCOL.exists():
        previous=read_json(PROTOCOL)
        previous.pop("frozen_utc")
        if previous!=content:
            raise ValueError("Input, protocol or training implementation differs from the frozen record.")
    else:
        write_json(PROTOCOL,dict(frozen_utc=now(),**content))
    return content


def read_frames(split):
    df=pd.read_parquet(DATA/"pair_master.parquet",filters=[("split","==",split)]).set_index("pair_id",drop=False)
    ref=pd.read_parquet(DATA/"reference_features.parquet",filters=[("split","==",split)]).set_index("paper_row_id")
    X=ref.loc[df.ref_paper_row_id].set_axis(df.index).copy()
    X[RHO]=df[RHO]
    assert df.index.is_unique and ref.index.is_unique and not df.is_reference_anchor.any()
    assert df[RHO].between(0,1,inclusive="neither").all() and (df.C_point<df.C_ref).all()
    assert df.groupby("model_id").outer_fold.nunique().eq(1).all()
    np.testing.assert_array_equal(X[CAP],df.C_ref)
    np.testing.assert_allclose(X["x_p5_max_num_seqs_per_gpu"],df.C_ref/df.gpu_count)
    np.testing.assert_array_equal(X.eligible_B5,df.eligible_B5)
    np.testing.assert_array_equal(X.outer_fold,df.outer_fold)
    return df,X


def counts(df):
    return dict(n_pairs=len(df),n_reference_curves=df.reference_curve_id.nunique(),n_scan_groups=df.scan_group_id.nunique(),
                n_models=df.model_id.nunique(),n_original_runs=len(set(df.ref_paper_row_id)|set(df.point_paper_row_id)))


def check_subset(df,support):
    return df if support=="full" else df.loc[df.eligible_B5]


def predictions(meta,k_hat,candidate,support,status):
    result=meta.copy()
    level,algorithm=candidate.split("_",1)
    result["support"]=support
    result["level"]=level
    result["algorithm"]=algorithm
    result["candidate_id"]=candidate
    if not np.isfinite(k_hat).all():
        raise ValueError("Nonfinite predicted power ratio")
    result["k_hat"]=k_hat
    result["k_error_pp"]=100*(k_hat-result.k_power)
    result["P_hat_independent_W"]=result.P_ref_total_W*k_hat
    result["error_W"]=result.P_hat_independent_W-result.P_point_total_W
    result["api_support_status"]=status
    result.loc[result.k_hat.le(0),"api_support_status"]="invalid_model_output"
    return result.reset_index(drop=True)


def wq(a,w,q):
    i=np.argsort(a,kind="stable")
    return float(np.asarray(a)[i][np.searchsorted(np.cumsum(w[i]),q*np.sum(w))])


def metrics(df,w):
    w=np.asarray(w,dtype=float)
    ek=df.k_error_pp.to_numpy()
    ew=df.error_W.to_numpy()
    per=ew/df.gpu_count.to_numpy()
    ape=100*np.abs(ew/df.P_point_total_W.to_numpy())
    def av(v):
        return float(np.average(v,weights=w))
    return dict(**counts(df),k_MAE_pp=av(abs(ek)),k_RMSE_pp=av(ek**2)**.5,k_Bias_pp=av(ek),
                k_abs_error_median_pp=wq(abs(ek),w,.5),k_abs_error_p90_pp=wq(abs(ek),w,.9),
                W_MAE=av(abs(ew)),W_RMSE=av(ew**2)**.5,W_Bias=av(ew),W_MAPE_pct=av(ape),W_MdAPE_pct=wq(ape,w,.5),
                per_GPU_MAE_W=av(abs(per)),per_GPU_RMSE_W=av(per**2)**.5,n_invalid_k=int((df.k_hat<=0).sum()))


def scores(all_rows):
    rows=[]
    for (s,split,c),df in all_rows.groupby(["support","split","candidate_id"],sort=False):
        level,algorithm=c.split("_",1)
        for weight,w in [("hierarchical",hierarchical_weights(df)),("pair_equal",np.ones(len(df)))]:
            rows.append(dict(support=s,split=split,candidate_id=c,level=level,algorithm=algorithm,weighting=weight,**metrics(df,w)))
    return pd.DataFrame(rows)


def log_weights(df,support,role,fold):
    return df[["pair_id","split"]].assign(weight=hierarchical_weights(df),support=support,role=role,fold=fold).reset_index(drop=True)


def candidates_by_level(names):
    return sorted({n.split("_")[0] for n in names})


def select(names,score):
    return next(c for c in names if score[c]<=min(score[x] for x in names)+1e-10)


def artpath(support,candidate):
    return MODELS/"artifacts"/(support+"__"+candidate+".joblib")


def fit_dev(specs):
    df,X=read_frames("development")
    outputs,weight_log=[],[]
    (MODELS/"artifacts").mkdir(parents=True,exist_ok=True)
    for support,candidates in CANDIDATES.items():
        pop=check_subset(df,support)
        for fold in sorted(pop.outer_fold.unique()):
            tr,va=pop.loc[pop.outer_fold!=fold],pop.loc[pop.outer_fold==fold]
            assert set(tr.model_id).isdisjoint(va.model_id)
            w=hierarchical_weights(tr)
            weight_log.extend([log_weights(tr,support,"fold_train",int(fold)),log_weights(va,support,"fold_score",int(fold))])
            for name in candidates:
                level=name.split("_")[0]
                spec=specs[level]
                Xtr,Xval=X.loc[tr.index,spec["columns"]],X.loc[va.index,spec["columns"]]
                model=fit(name,Xtr,tr.k_power,w,spec)
                domain=SupportDomain(X.loc[tr.index],spec)
                status=domain.assess(X.loc[va.index])
                outputs.append(predictions(va,predict(model,Xval),name,support,status))
        w=hierarchical_weights(pop)
        weight_log.append(log_weights(pop,support,"development_full_fit_and_OOF_score",-1))
        for name in candidates:
            spec=specs[name.split("_")[0]]
            model=fit(name,X.loc[pop.index,spec["columns"]],pop.k_power,w,spec)
            model["domain"]=SupportDomain(X.loc[pop.index],spec)
            joblib.dump(model,artpath(support,name),compress=3)
    oof=pd.concat(outputs,ignore_index=True)
    results=scores(oof)
    scores_dev=results[results.weighting.eq("hierarchical")]
    winners={}
    for support,names in CANDIDATES.items():
        scored=scores_dev[scores_dev.support.eq(support)].set_index("candidate_id").k_MAE_pp
        winners[support]={l:select([n for n in names if n.startswith(l+"_")],scored) for l in candidates_by_level(names)}
        if support=="full":
            primary=select(names,scored)
    oof.to_parquet(EVAL/"development_predictions.parquet",index=False)
    results.to_csv(EVAL/"development_metrics.csv",index=False)
    pd.concat(weight_log,ignore_index=True).to_parquet(MODELS/"development_weights.parquet",index=False)
    hashes={f.name:digest(f) for f in sorted((MODELS/"artifacts").glob("*.joblib"))}
    write_json(LOCK,dict(locked_utc=now(),primary=primary,level_winners=winners,
                         protocol_sha256=digest(PROTOCOL),oof_sha256=digest(EVAL/"development_predictions.parquet"),
                         development_metrics_sha256=digest(EVAL/"development_metrics.csv"),artifact_hashes=hashes))
    print("Locked:",primary,winners,flush=True)


def save_design(dev,conf,specs):
    df=pd.concat([dev[0],conf[0]])
    X=pd.concat([dev[1],conf[1]])
    for l,spec in specs.items():
        idx=df.index[df.eligible_B5] if l=="B5" else df.index
        X.loc[idx,spec["columns"]].to_parquet(MODELS/f"X_pre_{l}.parquet")
    df[["k_power"]].to_parquet(MODELS/"y.parquet")
    fields=["model_id","scan_group_id","reference_curve_id","ref_paper_row_id","point_paper_row_id","split",
            "outer_fold","eligible_B5","C_ref","C_point","comparison_quality","P_ref_total_W","P_point_total_W","gpu_count"]
    df[fields].to_parquet(MODELS/"metadata.parquet")


def slices(all_rows,lock):
    outputs=[]
    for s,c in [("full",lock["primary"]),("L3_reference",lock["level_winners"]["L3_reference"]["B5"])]:
        chosen=all_rows[(all_rows.support==s)&(all_rows.candidate_id==c)].copy()
        chosen["load_bin"]=pd.cut(chosen[RHO],BINS,labels=BIN_NAMES)
        chosen["true_k_above_1"]=chosen.k_power>1
        for key in ["model_id","load_bin","true_k_above_1"]:
            for (split,value),g in chosen.groupby(["split",key],observed=True):
                outputs.append(dict(support=s,candidate_id=c,split=split,dimension=key,value=str(value),**metrics(g,hierarchical_weights(g))))
    pd.DataFrame(outputs).to_csv(EVAL/"slice_metrics.csv",index=False)
    rows=[]
    for split,g in all_rows[all_rows.support.eq("full") & all_rows.candidate_id.eq(lock["primary"])].groupby("split"):
        accepted=g.api_support_status.eq("observed_neighbourhood")
        ids=set(g.loc[accepted,"pair_id"])
        for c in dict.fromkeys(["B0_constant",lock["primary"]]):
            pop=all_rows[(all_rows.support=="full") & (all_rows.split==split)&(all_rows.candidate_id==c)&all_rows.pair_id.isin(ids)]
            rows.append(dict(support="full",split=split,candidate_id=c,n_considered=len(g),n_returned=len(pop),
                             coverage_pct=100*len(pop)/len(g),**(metrics(pop,hierarchical_weights(pop)) if len(pop) else {})))
    pd.DataFrame(rows).to_csv(EVAL/"api_supported_metrics.csv",index=False)


def score_confirmatory(specs):
    lock=read_json(LOCK)
    assert lock["protocol_sha256"]==digest(PROTOCOL) and lock["oof_sha256"]==digest(EVAL/"development_predictions.parquet")
    assert all(digest(MODELS/"artifacts"/n)==v for n,v in lock["artifact_hashes"].items())
    dev=read_frames("development")
    conf=read_frames("confirmatory")
    meta,X=conf
    assert set(meta.model_id).isdisjoint(dev[0].model_id)
    save_design(dev,conf,specs)
    outputs=[pd.read_parquet(EVAL/"development_predictions.parquet")]
    ws=[pd.read_parquet(MODELS/"development_weights.parquet")]
    for s,names in CANDIDATES.items():
        pop=check_subset(meta,s)
        ws.append(log_weights(pop,s,"confirmatory_score",-1))
        for name in names:
            model=joblib.load(artpath(s,name))
            x=X.loc[pop.index]
            status=model["domain"].assess(x)
            k=predict(model,x[model["spec"]["columns"]])
            outputs.append(predictions(pop,k,name,s,status))
    all_rows=pd.concat(outputs,ignore_index=True)
    assert not all_rows.duplicated(["support","split","candidate_id","pair_id"]).any()
    all_rows.to_parquet(EVAL/"predictions.parquet",index=False)
    scores(all_rows).to_csv(EVAL/"metrics.csv",index=False)
    pd.concat(ws,ignore_index=True).to_parquet(MODELS/"sample_weights.parquet",index=False)
    slices(all_rows,lock)
    write_json(EVAL/"evaluation_receipt.json",dict(lock_sha256=digest(LOCK),evaluated_utc=now(),
               predictions_sha256=digest(EVAL/"predictions.parquet"),protocol_sha256=digest(PROTOCOL)))
    print("Done",len(all_rows),"prediction records",flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--stage",choices=["all","freeze","development","confirmatory"],default="all")
    stage=parser.parse_args().stage
    for folder in [MODELS,EVAL,PROTOCOL.parent]:
        folder.mkdir(parents=True,exist_ok=True)
    spec=protocol()["levels"]
    with threadpool_limits(limits=1):
        if stage in {"development","all"}:
            fit_dev(spec)
        if stage in {"confirmatory","all"}:
            score_confirmatory(spec)


if __name__=="__main__":
    main()

