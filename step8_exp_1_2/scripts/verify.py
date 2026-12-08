"""Audit the completed phase independently using source tables and saved predictions."""
import argparse
from datetime import datetime
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

import nbformat
import numpy as np
import pandas as pd
from PIL import Image

from prepare_pairs import ROOT, OUT, read_json, write_json, record_sources

MODELS=ROOT/"03_modeling"
EVAL=ROOT/"04_evaluation"
REPRO=ROOT/"reproducibility"


def check_inherited_inputs():
    sources=record_sources()
    pairs=pd.read_parquet(OUT/"pair_master.parquet")
    setup=read_json(OUT/"filter_receipt.json")
    assert len(pairs)==setup["eligible"]["pairs"]
    assert not pairs.is_reference_anchor.any()
    assert pairs.C_point.lt(pairs.C_ref).all() and pairs.Q_point.lt(pairs.Q_ref).all()
    assert pairs.rho_request.between(0,1,inclusive="neither").all()
    assert pairs.k_power.gt(1).sum()==setup["eligible"]["k_above_1"]
    return pairs, setup, len(sources)


def check_inputs(pairs):
    protocol=read_json(ROOT/"00_protocol/model_protocol.json")
    parents=pd.read_parquet(OUT/"reference_features.parquet").set_index("paper_row_id")
    p=pairs.set_index("pair_id")
    sizes={}
    for layer in ("B0","B1","B2","B3","B4","B5"):
        x=pd.read_parquet(MODELS/f"X_pre_{layer}.parquet")
        assert list(x.columns)==protocol["levels"][layer]["columns"]
        base=p[p.eligible_B5] if layer=="B5" else p
        assert x.index.is_unique and set(x.index)==set(base.index)
        pair=base.loc[x.index]
        expected=parents.loc[pair.ref_paper_row_id].set_axis(x.index)
        for col in x.columns:
            if col=="rho_request":
                np.testing.assert_array_equal(x[col],pair.rho_request)
            else:
                assert col in expected and col not in {"eligible_L1","eligible_B5","split","outer_fold"}
                pd.testing.assert_series_equal(x[col],expected[col],check_dtype=False)
        sizes[layer]=dict(rows=len(x),inputs=len(x.columns))
    assert sizes["B0"]["inputs"]==0 and sizes["B1"]["inputs"]==1
    y=pd.read_parquet(MODELS/"y.parquet")
    np.testing.assert_array_equal(y.k_power,p.loc[y.index,"k_power"])
    assert len(y)==len(p)
    w=pd.read_parquet(MODELS/"sample_weights.parquet")
    for (support,split,role,fold),g in w.groupby(["support","split","role","fold"]):
        assert g.pair_id.is_unique and (g.weight>0).all()
        block=p.loc[g.pair_id].reset_index()
        eligible=pairs[pairs.split.eq(split)]
        if support=="L3_reference":
            eligible=eligible[eligible.eligible_B5]
        if role=="fold_train":
            eligible=eligible[eligible.outer_fold.ne(fold)]
        if role=="fold_score":
            eligible=eligible[eligible.outer_fold.eq(fold)]
        assert set(block.pair_id)==set(eligible.pair_id)
        m,sg,r="model_id","scan_group_id","reference_curve_id"
        np.testing.assert_allclose(g.weight.sum(),1,rtol=1e-12)
        for group in (m,[m,sg],[m,sg,r]):
            b=block.assign(weight=g.weight.to_numpy())
            if group==m:
                mean=b.groupby(group).weight.sum()
                np.testing.assert_allclose(mean,np.full(len(mean),1/len(mean)))
            else:
                indexes=list(range(len(group)-1))
                sums=b.groupby(group).weight.sum()
                np.testing.assert_allclose(sums,sums.groupby(level=indexes).transform("mean"))
        totals=block.assign(weight=g.weight.to_numpy()).groupby([m,sg,r]).weight.transform("mean")
        np.testing.assert_allclose(g.weight,totals)
    return sizes,len(w),protocol


def average_by_model(d,values):
    v=d[["model_id","scan_group_id","reference_curve_id"]].join(values)
    stage=v.groupby(["model_id","scan_group_id","reference_curve_id"])[list(values)].mean()
    return stage.groupby(level=[0,1]).mean().groupby(level=0).mean().mean()


def check_metrics(pairs):
    pred=pd.read_parquet(EVAL/"predictions.parquet").reset_index(drop=True)
    summary=pd.read_csv(EVAL/"metrics.csv")
    assert pred[["support","candidate_id","split","pair_id"]].duplicated().sum()==0
    assert not {"P_ref_hat","step8_reference_W","predicted_reference_power_W"}.intersection(pred.columns)
    p=pairs.set_index("pair_id").loc[pred.pair_id].reset_index()
    for col in ["model_id","scan_group_id","reference_curve_id","split","k_power","P_ref_total_W","P_point_total_W"]:
        np.testing.assert_array_equal(pred[col],p[col])
    np.testing.assert_allclose(pred.P_hat_independent_W,p.P_ref_total_W*pred.k_hat)
    np.testing.assert_allclose(pred.error_W,pred.P_hat_independent_W-p.P_point_total_W)
    np.testing.assert_allclose(pred.k_error_pp,(pred.k_hat-p.k_power)*100)
    for r in summary.itertuples(index=False):
        d=pred[(pred.support==r.support)&(pred.split==r.split)&(pred.candidate_id==r.candidate_id)]
        e=pairs[pairs.split.eq(r.split)]
        if r.support=="L3_reference":
            e=e[e.eligible_B5]
        assert len(d)==len(e) and set(d.pair_id)==set(e.pair_id)
        k,w,per=d.k_error_pp,d.error_W,d.error_W/d.gpu_count
        abs_err=pd.DataFrame(dict(k_mae=k.abs(),k_mse=k**2,k_bias=k,w_mae=w.abs(),w_mse=w**2,w_bias=w,
                                   mape=w.abs()/d.P_point_total_W*100,per_mae=per.abs(),per_mse=per**2))
        f=average_by_model(d,abs_err) if r.weighting=="hierarchical" else abs_err.mean()
        np.testing.assert_allclose(
            [r.k_MAE_pp,r.k_RMSE_pp,r.k_Bias_pp,r.W_MAE,r.W_RMSE,r.W_Bias,r.W_MAPE_pct,r.per_GPU_MAE_W,r.per_GPU_RMSE_W],
            [f.k_mae,np.sqrt(f.k_mse),f.k_bias,f.w_mae,np.sqrt(f.w_mse),f.w_bias,f.mape,f.per_mae,np.sqrt(f.per_mse)],
            rtol=2e-9,atol=1e-9)
    lock=read_json(MODELS/"candidate_lock.json")
    confirmation=read_json(EVAL/"evaluation_receipt.json")
    assert datetime.fromisoformat(confirmation["evaluated_utc"])>=datetime.fromisoformat(lock["locked_utc"])
    for file,want in [(MODELS/"candidate_lock.json",confirmation["lock_sha256"]),
                      (EVAL/"predictions.parquet",confirmation["predictions_sha256"]),
                      (EVAL/"development_predictions.parquet",lock["oof_sha256"]),
                      (ROOT/"00_protocol/model_protocol.json",lock["protocol_sha256"]),
                      *[(MODELS/"artifacts"/name,sha) for name,sha in lock["artifact_hashes"].items()]]:
        assert hashlib.sha256(file.read_bytes()).hexdigest()==want,file
    selected=lock["primary"]
    dev=summary[(summary.split=="development") & (summary.support=="full") & (summary.weighting=="hierarchical")]
    assert len(dev)>1
    assert np.isclose(dev.loc[dev.candidate_id==selected,"k_MAE_pp"].iloc[0],dev.k_MAE_pp.min(),atol=1e-8,rtol=0)
    return len(pred),len(summary),selected


def check_views():
    workbooks=[]
    for f in sorted(ROOT.glob("0*/*.xlsx")):
        with zipfile.ZipFile(f) as zipped:
            assert zipped.testzip() is None and "xl/workbook.xml" in zipped.namelist()
            ns="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
            tables=[ET.fromstring(zipped.read(name)) for name in zipped.namelist()
                    if name.startswith("xl/tables/table") and name.endswith(".xml")]
            assert tables
            for table in tables:
                auto_filter=table.find(ns+"autoFilter")
                assert auto_filter is not None and auto_filter.get("ref")==table.get("ref"),f
        receipt=read_json(REPRO/"workbook_previews"/f.stem/"verification.json")
        assert receipt["workbook"]==f.relative_to(ROOT).as_posix()
        assert receipt["cells_verified"]>0
        workbooks.append({"file":receipt["workbook"],"verified_cells":receipt["cells_verified"]})
    assert len(workbooks)>=2
    notebooks=[]
    for f in sorted((ROOT/"notebooks").glob("*.ipynb")):
        nb=nbformat.read(f,as_version=4)
        nbformat.validate(nb)
        code=[cell for cell in nb.cells if cell.cell_type=="code"]
        assert [c.execution_count for c in code]==list(range(1,len(code)+1))
        outputs=[o for c in code for o in c.outputs]
        assert outputs and all(o.output_type!="error" for o in outputs)
        imgs=sum("image/png" in o.get("data",{}) for o in outputs)
        assert imgs>0 and f.with_suffix(".html").read_text(encoding="utf-8").count("data:image/png;base64,")>=imgs
        notebooks.append(dict(file=f.name,executed_cells=len(code),embedded_figures=imgs))
    assert notebooks
    imgs=sorted((ROOT/"figures").glob("*.png"))
    assert len(imgs)>=4
    for f in imgs:
        with Image.open(f) as im:
            im.verify()
    return {"workbooks":workbooks,"notebooks":notebooks,"readable_pngs":len(imgs)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--core",action="store_true",help="Verify numerical results before viewer exports")
    args=parser.parse_args()
    REPRO.mkdir(exist_ok=True)
    pairs, setup, source_count=check_inherited_inputs()
    inputs, weights, protocol=check_inputs(pairs)
    predictions, scores, selected=check_metrics(pairs)
    res=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s",str(ROOT/"tests"),"-v"],cwd=ROOT,
                       text=True,encoding="utf-8",errors="replace",capture_output=True)
    (REPRO/"test_log.txt").write_text(res.stdout+res.stderr,encoding="utf-8")
    if res.returncode:
        print(res.stdout+res.stderr)
        raise RuntimeError("Phase-specific test suite failed")
    receipt={"historical_fingerprints_verified":source_count,"nonself_pairs":len(pairs),"anchors":setup["anchors"],
             "legal_k_gt_1":setup["eligible"]["k_above_1"],"reference_feature_tables":inputs,
             "recomputed_weight_rows":weights,"checked_predictions":predictions,"recomputed_metric_rows":scores,
             "selected_using_development":selected,"transfer_validation_status":"not_yet_validated",
             "tests":res.stderr.strip().splitlines()[-3:]}
    if not args.core:
        receipt["viewer_artifacts"]=check_views()
    write_json(REPRO/("core_check.json" if args.core else "acceptance.json"),receipt)
    packages=["numpy","pandas","pyarrow","scikit-learn","scipy","joblib","matplotlib","Pillow","nbconvert","nbformat","ipython"]
    write_json(REPRO/"environment.json",{"python":sys.version,"os":platform.platform(),
               "packages":{p:importlib.metadata.version(p) for p in packages}})
    print(json.dumps(receipt,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
