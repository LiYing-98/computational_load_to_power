"""Cross-check the delivery from machine-readable files, without fitting any model."""
import importlib.metadata
import json
import platform
import subprocess
import sys
import zipfile

import nbformat
import numpy as np
import pandas as pd
from PIL import Image
from sources import ROOT, RECEIPT, inventory, digest

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    before=read(RECEIPT)
    after=inventory()
    assert before==after, "historical files changed"
    a=ROOT/"02_task_A_coverage"
    b=ROOT/"03_task_B_curves"
    m=ROOT/"04_task_B_modeling"
    runs=pd.read_parquet(ROOT/"01_data/run_master.parquet")
    stable=runs[runs.in_step8].set_index("paper_row_id")
    bygroup=pd.read_csv(a/"scan_group_classification.csv")
    point=pd.read_csv(a/"saturation_point_membership.csv").set_index("paper_row_id")
    assert stable.index.is_unique and point.index.is_unique
    assert set(point.index)==set(stable.index)
    assert len(bygroup)==stable.scan_group_id.nunique()
    summary=pd.read_csv(a/"coverage_summary.csv").query("dimension=='all' and category=='direct_evidence'").iloc[0]
    assert int(summary.rows)==point.direct_evidence.sum()
    curves=pd.read_parquet(b/"normalized_pair_master.parquet")
    strict=curves[~curves.is_reference_anchor].copy()
    anchor=curves[curves.is_reference_anchor]
    assert curves.pair_id.is_unique and set(anchor.ref_paper_row_id)==set(stable.index)
    for left,right in [("ref_paper_row_id","point_paper_row_id")]:
        assert (anchor[left]==anchor[right]).all()
        assert (strict[left]!=strict[right]).all()
    for prefix in ("point","ref"):
        src=curves[prefix+"_paper_row_id"]
        for col in ("split","model_id","scan_group_id"):
            np.testing.assert_array_equal(src.map(stable[col]),curves[col])
        np.testing.assert_array_equal(src.map(stable.C),curves["C_"+prefix])
    assert (strict.C_point<strict.C_ref).all()
    for source,ratio in (("P","k_power"),("Q","rho_request")):
        v=curves.point_paper_row_id.map(stable[source])/curves.ref_paper_row_id.map(stable[source])
        np.testing.assert_allclose(v,curves[ratio],rtol=1e-13)
    # Rebuild weighted MAE directly with nested means. No model evaluation helper is imported.
    pred=pd.read_parquet(m/"predictions.parquet")
    scores=pd.read_csv(m/"model_results.csv").query("weighting=='hierarchical'")
    lock=read(m/"candidate_lock.json")
    for filename,sha in lock["artifact_hashes"].items():
        assert digest(m/filename)==sha
    for row in scores.itertuples():
        g=pred[(pred.split==row.split)&(pred.method==row.method)&(~pred.is_reference_anchor)].copy()
        assert len(g)==row.n_pairs and g.pair_id.is_unique
        assert set(g.pair_id)==set(strict.loc[strict.split==row.split,"pair_id"])
        g["ke"]=(g.k_pred-g.k_power).abs()
        g["we"]=(g.predicted_power_W-g.P_point_total_W).abs()
        np.testing.assert_allclose(g.step8_reference_W*g.k_pred,g.predicted_power_W)
        hier=g.groupby(["model_id","scan_group_id","reference_curve_id"])[["ke","we"]].mean()
        model_mean=hier.groupby(level=[0,1]).mean().groupby(level=0).mean().mean()
        np.testing.assert_allclose(model_mean,[row.k_MAE,row.end_W_MAE],rtol=1e-10)
    notes=[]
    for f in sorted((ROOT/"notebooks").glob("*.ipynb")):
        nb=nbformat.read(f,as_version=4)
        nbformat.validate(nb)
        code=[c for c in nb.cells if c.cell_type=="code"]
        assert [c.execution_count for c in code]==list(range(1,len(code)+1))
        assert all(c.outputs and all(o.output_type!="error" for o in c.outputs) for c in code)
        png=sum("image/png" in o.get("data",{}) for c in code for o in c.outputs)
        html=f.with_suffix(".html").read_text(encoding="utf-8")
        assert png>0 and html.count("data:image/png;base64,")>=png
        notes.append(dict(file=f.name,cells=len(code),embedded_plots=png))
    assert len(notes)==2
    browser=read(ROOT/"reproducibility/html_previews/browser_check.json")
    for viewed in browser:
        f=ROOT/"notebooks"/(viewed["notebook"]+".html")
        assert digest(f)==viewed["html_sha256"]
        assert viewed["decoded_figures"]>0 and viewed["tables"]>0
    books=[]
    for f in sorted(ROOT.glob("0*/*.xlsx")):
        receipt=read(ROOT/"reproducibility/workbook_previews"/f.stem/"verification.json")
        with zipfile.ZipFile(f) as z:
            assert z.testzip() is None
        assert receipt["cells_verified"]>0
        books.append(dict(file=f.relative_to(ROOT).as_posix(),cells_checked=receipt["cells_verified"],sha256=digest(f)))
    assert len(books)==5
    imgs=sorted((ROOT/"figures").rglob("*.png"))
    for f in imgs:
        with Image.open(f) as im: im.verify()
    for task in ("task_A","task_B"):
        listed={f.stem for f in (ROOT/"figures"/task).glob("SG_*.png")}
        assert listed==set(stable.scan_group_id)
    env={p:importlib.metadata.version(p) for p in ["numpy","pandas","pyarrow","scikit-learn","scipy","joblib",
        "matplotlib","Pillow","nbclient","nbconvert","nbformat","ipython"]}
    res=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s",str(ROOT/"tests"),"-v"],cwd=ROOT,
                       capture_output=True,text=True,encoding="utf-8",errors="replace")
    (ROOT/"reproducibility/test_log.txt").write_text(res.stdout+res.stderr,encoding="utf-8")
    if res.returncode:
        raise RuntimeError("Tests failed. See reproducibility/test_log.txt")
    assert inventory()==before
    (ROOT/"reproducibility/environment.json").write_text(json.dumps(dict(python=sys.version,os=platform.platform(),packages=env),indent=2),encoding="utf-8")
    gates=dict(G1=dict(historical_key_files_unchanged=len(after),baseline_file_sha256=digest(RECEIPT)), G2=dict(text_runs=len(runs),stable=len(stable),excluded=len(runs)-len(stable)),
        G3=dict(groups=len(bygroup),strong=int(bygroup.strong.sum()),direct=int(summary.rows)),
        G4=dict(nonself=len(strict),anchors=len(anchor),above_reference_Q=int(strict.rho_request.gt(1).sum()),above_reference_P=int(strict.k_power.gt(1).sum())),
        G5=dict(verified_weighted_score_rows=len(scores),selected=lock["selected"],split_parent_check="pass"),
        G6=dict(transfer_status="not_yet_validated",arrival_rate_inf_rows=int(runs.meta_request_rate.astype(str).eq("inf").sum()),
                evidence=read(ROOT/"05_transfer_validation/screening_denominators.json")),
        G7=dict(workbooks=books,notebooks=notes,chart_pngs_opened=len(imgs),browser=browser,
                unit_test_log="test_log.txt"))
    (ROOT/"reproducibility/acceptance.json").write_text(json.dumps(gates,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps({key:"PASS" for key in gates}),res.stderr.splitlines()[-3:])


if __name__=="__main__":
    main()

