"""Derive the below-reference study population from frozen pair and run identities."""
from __future__ import annotations

import hashlib
from itertools import combinations
import json
from pathlib import Path
import platform

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
OUT = ROOT / "01_data"
PROTOCOL = ROOT / "00_protocol"
SOURCES = {
    "pairs": "step8_exp_1/03_task_B_curves/normalized_pair_master.parquet",
    "references": "step8_exp_1/03_task_B_curves/reference_curve_manifest.csv",
    "stable": "step8_exp_1/01_data/stable_run_master.parquet",
    "curve_report": "step8_exp_1/reports/task_B_curves.md",
    "comparison_report": "step8_exp_1/reports/data_and_comparability.md",
    "transfer_report": "step8_exp_1/reports/production_transfer_validation.md",
    "earlier_protocol": "step8_exp_1/04_task_B_modeling/model_protocol.json",
    "master": "step8/01_data/02_master/paper_master_all_features.parquet",
    "contract": "step8/02_feature_engineering/feature_contract.json",
    "split": "step8/03_splits/development_confirmatory_split.csv",
    "fold": "step8/03_splits/outer_folds/D_e8e47a4514f6fc30.csv",
}
SOURCE_RECEIPT = PROTOCOL / "frozen_sources.json"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+"\n", encoding="utf-8")


def record_sources(*, initialize=False):
    frozen = {}
    for role, name in SOURCES.items():
        path = REPO / name
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream,"sha256").hexdigest()
        frozen[role] = {"path": name, "sha256": digest, "bytes": path.stat().st_size}
    if SOURCE_RECEIPT.exists():
        if frozen != read_json(SOURCE_RECEIPT):
            raise ValueError("Frozen upstream inputs differ from registered bytes")
    elif initialize:
        PROTOCOL.mkdir(exist_ok=True)
        write_json(SOURCE_RECEIPT,frozen)
    else:
        raise FileNotFoundError(SOURCE_RECEIPT)
    return frozen


def frames():
    source = {k:REPO/v for k,v in SOURCES.items()}
    pairs = pd.read_parquet(source["pairs"])
    stable = pd.read_parquet(source["stable"]).set_index("paper_row_id")
    master = pd.read_parquet(source["master"]).set_index("paper_row_id")
    split = pd.read_csv(source["split"]).set_index("paper_row_id")
    folds = pd.read_csv(source["fold"]).set_index("paper_row_id")
    assert all(frame.index.is_unique for frame in (stable,master,split,folds))
    assert pairs.pair_id.is_unique and set(stable.index)==set(master.index)==set(split.index)
    fields = {"model_id":"diag_model_id","run_key":"run_key","split":"split","task":"x_protocol_task"}
    for left,right in fields.items():
        np.testing.assert_array_equal(stable[left],split.loc[stable.index,right])
        np.testing.assert_array_equal(stable[left],master.loc[stable.index,right])
    np.testing.assert_array_equal(stable.P,master.loc[stable.index,"P_total"])
    assert set(folds.index)==set(split.index[split.split=="development"])
    for field in ("run_key","diag_model_id"):
        np.testing.assert_array_equal(folds[field],split.loc[folds.index,field])
    assert folds.groupby("diag_model_id").fold.nunique().eq(1).all()
    assert len(set(folds.fold))==5 and split.groupby("diag_model_id").split.nunique().eq(1).all()
    for role in ("point","ref"):
        parent = stable.loc[pairs[f"{role}_paper_row_id"]]
        for col in ("model_id","split","scan_group_id","gpu_model","task"):
            np.testing.assert_array_equal(parent[col],pairs[col])
        for field,col in (("run_key",f"{role}_run_key"),("P",f"P_{role}_total_W"),
                          ("Q",f"Q_{role}"),("C",f"C_{role}"),("num_gpus","gpu_count")):
            np.testing.assert_array_equal(parent[field], pairs[col])
    anchors = pairs.is_reference_anchor
    same_parent = pairs.ref_paper_row_id.eq(pairs.point_paper_row_id)
    assert anchors.equals(same_parent) and pairs.loc[anchors,"ref_paper_row_id"].is_unique
    assert set(pairs.loc[anchors,"ref_paper_row_id"])==set(stable.index)
    p_and_q=pairs[["P_point_total_W","P_ref_total_W","Q_point","Q_ref"]]
    finite_positive=np.isfinite(p_and_q).all(axis=1) & p_and_q.gt(0).all(axis=1)
    cap=pairs[["C_point","C_ref"]]
    finite_cap=np.isfinite(cap).all(axis=1) & cap.gt(0).all(axis=1)
    valid_parent_values=finite_positive & finite_cap
    for col,calc in (("rho_request",pairs.loc[valid_parent_values,"Q_point"]/pairs.loc[valid_parent_values,"Q_ref"]),
                     ("k_power",pairs.loc[valid_parent_values,"P_point_total_W"]/pairs.loc[valid_parent_values,"P_ref_total_W"])):
        np.testing.assert_allclose(pairs.loc[valid_parent_values,col],calc,rtol=1e-13,atol=0)
        pairs.loc[valid_parent_values,col]=calc
    assert valid_parent_values[anchors].all() and pairs.loc[anchors,["rho_request","k_power"]].eq(1).all().all()
    # Precedence matters only when a row breaks more than one rule.
    codes=np.select([~valid_parent_values,pairs.C_point.ge(pairs.C_ref),pairs.Q_point.eq(pairs.Q_ref),pairs.Q_point.gt(pairs.Q_ref)],
                   ["invalid_measurements","C_point_not_less_than_C_ref","Q_point_equals_Q_ref","Q_point_above_Q_ref"],default="eligible")
    keep=~anchors & (codes=="eligible")
    under=pairs.loc[keep].copy()
    np.testing.assert_array_less(0,under.rho_request)
    np.testing.assert_array_less(under.rho_request,1)
    assert under.k_power.gt(0).all() and np.isfinite(under.k_power).all()
    assert not under.duplicate_C_endpoint.any()
    drop = pairs.loc[~anchors & ~keep,["pair_id","split","model_id","reference_curve_id","scan_group_id",
                                     "ref_paper_row_id","point_paper_row_id","C_ref","C_point","Q_ref","Q_point","rho_request"]].copy()
    drop["exclusion_reason"]=codes[~anchors & ~keep]
    reference_anchors = pairs.loc[anchors].copy()
    assert list(reference_anchors.reference_curve_id.sort_values()) == list(pd.read_csv(source["references"]).reference_curve_id.sort_values())
    features=read_json(source["contract"])["levels"]
    l1=features["L1"]["columns"]
    l3=features["L3"]["columns"]
    feature_table=master.loc[:,list(dict.fromkeys([*l1,*l3,"eligible_L1","eligible_L3"]))].rename(columns={"eligible_L3":"eligible_B5"})
    assert feature_table.eligible_L1.all()
    feature_table["split"]=split.split
    feature_table["outer_fold"]=folds.fold.reindex(feature_table.index).fillna(-1).astype(int)
    for f in (under,reference_anchors):
        f["outer_fold"]=f.ref_paper_row_id.map(feature_table.outer_fold)
        np.testing.assert_array_equal(f.outer_fold,f.point_paper_row_id.map(feature_table.outer_fold))
        f["eligible_B5"]=f.ref_paper_row_id.map(feature_table.eligible_B5).astype(bool)
        np.testing.assert_array_equal(f.ref_paper_row_id.map(feature_table.x_deployment_max_num_seqs),f.C_ref)
        np.testing.assert_allclose(f.ref_paper_row_id.map(feature_table.x_p5_max_num_seqs_per_gpu),f.C_ref/f.gpu_count)
        assert f.groupby("model_id").outer_fold.nunique().eq(1).all()
    return under, reference_anchors, drop, feature_table


def references(pairs, anchors):
    identity=["reference_curve_id","scan_group_id","ref_paper_row_id","model_id","split","gpu_model","gpu_count",
              "task","C_ref","Q_ref","P_ref_total_W","eligible_B5","outer_fold","duplicate_C_endpoint"]
    values=[]
    for rid,g in pairs.groupby("reference_curve_id",sort=False):
        values.append({"reference_curve_id":rid,"n_nonself":len(g),"rho_min":g.rho_request.min(),
                       "rho_max":g.rho_request.max(),"k_min":g.k_power.min(),"k_max":g.k_power.max(),
                       "k_above_1_n":int(g.k_power.gt(1).sum())})
    stats=anchors[identity].merge(pd.DataFrame(values),on="reference_curve_id",how="left",validate="one_to_one")
    for col in ("n_nonself","k_above_1_n"):
        stats[col]=stats[col].fillna(0).astype(int)
    stats["anchor_only"]=stats.n_nonself.eq(0)
    return stats


def counts(d):
    return {"pairs":len(d),"references":d.reference_curve_id.nunique(),"groups":d.scan_group_id.nunique(),
            "models":d.model_id.nunique(),"original_runs":len(set(d.ref_paper_row_id)|set(d.point_paper_row_id)),
            "k_above_1":int(d.k_power.gt(1).sum())}


def main():
    record_sources(initialize=True)
    OUT.mkdir(exist_ok=True)
    pairs,anchors,excluded,features=frames()
    # Remove inherited curve flags so every diagnostic used here is defined on the new population.
    flags=[c for c in pairs if c.startswith("ref_curve_has_")]
    pairs=pairs.drop(columns=flags)
    anchors=anchors.drop(columns=flags)
    pairs["source_pair_table"]=SOURCES["pairs"]
    anchors["source_pair_table"]=SOURCES["pairs"]
    pairs.to_parquet(OUT/"pair_master.parquet",index=False)
    anchors.to_parquet(OUT/"reference_anchors.parquet",index=False)
    features.reset_index().to_parquet(OUT/"reference_features.parquet",index=False)
    excluded.to_csv(OUT/"excluded_pairs.csv",index=False,encoding="utf-8-sig")
    refs=references(pairs,anchors)
    refs.to_csv(OUT/"reference_curve_manifest.csv",index=False,encoding="utf-8-sig")
    support={"full":pairs,"B5":pairs[pairs.eligible_B5]}
    receipt={
        "source_nonself":len(pairs)+len(excluded),"anchors":len(anchors),
        "excluded":len(excluded),"excluded_counts":excluded.groupby(["split","exclusion_reason"]).size().unstack(fill_value=0).to_dict(orient="index"),
        "eligible":counts(pairs),"rho_min":pairs.rho_request.min(),"rho_max":pairs.rho_request.max(),
        "k_min":pairs.k_power.min(),"k_max":pairs.k_power.max(),
        "support":{name:{split:counts(g) for split,g in d.groupby("split")} for name,d in support.items()},
        "B5_development_fold_pairs":pairs[pairs.eligible_B5 & pairs.split.eq("development")].outer_fold.value_counts().sort_index().to_dict(),
        "B5_reference_eligible_target_not_eligible":int((pairs.eligible_B5 & ~pairs.point_paper_row_id.map(features.eligible_B5)).sum()),
        "source_manifest":"00_protocol/frozen_sources.json"
    }
    write_json(OUT/"filter_receipt.json",receipt)
    print(json.dumps(receipt,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
