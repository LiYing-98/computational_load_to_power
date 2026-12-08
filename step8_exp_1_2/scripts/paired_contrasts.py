"""Paired model-cluster intervals conditional on the fixed, saved predictions."""
import numpy as np
import pandas as pd

from prepare_pairs import ROOT

EVAL=ROOT/"04_evaluation"
COMPARISONS={
    "full":[("B1_ridge","B0_constant"),("B2_extra_trees","B1_extra_trees"),
            ("B3_extra_trees","B2_extra_trees"),("B4_extra_trees","B3_extra_trees")],
    "L3_reference":[("B5_extra_trees","B4_extra_trees")],
}


def main():
    columns=["support","split","candidate_id","pair_id","model_id","scan_group_id","reference_curve_id","k_error_pp","error_W"]
    pred=pd.read_parquet(EVAL/"predictions.parquet",columns=columns)
    pred["k_abs"]=pred.k_error_pp.abs()
    pred["w_abs"]=pred.error_W.abs()
    records=[]
    model_deltas=[]
    rng=np.random.default_rng(20261208)
    for (support,split),g in pred.groupby(["support","split"]):
        for later,earlier in COMPARISONS[support]:
            meta=["pair_id","model_id","scan_group_id","reference_curve_id"]
            before=g[g.candidate_id.eq(earlier)].set_index(meta)[["k_abs","w_abs"]].sort_index()
            after=g[g.candidate_id.eq(later)].set_index(meta)[["k_abs","w_abs"]].sort_index()
            assert before.index.equals(after.index)
            curve=(after-before).groupby(level=[1,2,3]).mean()
            by_model=curve.groupby(level=[0,1]).mean().groupby(level=0).mean()
            n=len(by_model)
            means=by_model.to_numpy()[rng.integers(n,size=(5000,n))].mean(axis=1)
            low,high=np.quantile(means,[.025,.975],axis=0)
            records.append(dict(support=support,split=split,new=later,comparison=earlier,
                                n_models=n,n_pairs=len(before),draws=5000,
                                delta_k_MAE_pp=by_model.k_abs.mean(),k_low_pp=low[0],k_high_pp=high[0],
                                delta_W_MAE=by_model.w_abs.mean(),W_low=low[1],W_high=high[1]))
            model_deltas.append(by_model.rename(columns={"k_abs":"delta_k_MAE_pp","w_abs":"delta_W_MAE"})
                                .assign(support=support,split=split,new=later,comparison=earlier).reset_index())
    pd.DataFrame(records).to_csv(EVAL/"paired_model_cluster_contrasts.csv",index=False,encoding="utf-8-sig")
    pd.concat(model_deltas).to_csv(EVAL/"paired_model_deltas.csv",index=False,encoding="utf-8-sig")


if __name__=="__main__":
    main()
