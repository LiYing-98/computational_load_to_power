"""Publish read-only, cell-verified inspection workbooks from the canonical tables."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research_workbook import write_workbook

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "01_data"
EVAL = ROOT / "04_evaluation"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def first_columns(table, columns):
    return table[columns + [name for name in table if name not in columns]]


def denominators(frame, scope):
    return dict(数据范围=scope, 配对数=len(frame), 参考曲线=frame.reference_curve_id.nunique(),
                扫描组=frame.scan_group_id.nunique(), 模型数=frame.model_id.nunique(),
                父运行数=len(set(frame.ref_paper_row_id) | set(frame.point_paper_row_id)),
                功率高于参考=(frame.k_power > 1).sum())


def data_view():
    pairs = pd.read_parquet(DATA/"pair_master.parquet")
    anchors = pd.read_parquet(DATA/"reference_anchors.parquet")
    manifest = pd.read_csv(DATA/"reference_curve_manifest.csv")
    excluded = pd.read_csv(DATA/"excluded_pairs.csv")
    protocol = read_json(DATA/"filter_receipt.json")
    pairs_and_anchors = set(pairs.pair_id) | set(anchors.pair_id)
    assert len(pairs_and_anchors) == len(pairs)+len(anchors)
    assert pairs_and_anchors.isdisjoint(excluded.pair_id)
    assert len(pairs)+len(excluded)==protocol["source_nonself"]
    assert pairs.Q_point.lt(pairs.Q_ref).all() and pairs.C_point.lt(pairs.C_ref).all()
    np.testing.assert_allclose(pairs.rho_request,pairs.Q_point/pairs.Q_ref)
    np.testing.assert_allclose(pairs.k_power,pairs.P_point_total_W/pairs.P_ref_total_W)
    assert anchors[["rho_request","k_power"]].eq(1).all().all()
    assert np.isclose(0, (pairs.loc[pairs.split=="development","model_id"].isin(
        pairs.loc[pairs.split=="confirmatory","model_id"])).sum())
    assert manifest.n_nonself.sum()==len(pairs)
    sections = [("全部",pairs),("开发",pairs[pairs.split=="development"]),
                ("历史确认",pairs[pairs.split=="confirmatory"])]
    summary = pd.DataFrame([denominators(block,label) for label,block in sections])
    notes = pd.DataFrame([
        ("正式配对", "同一扫描组内，目标并发上限与请求吞吐量均严格低于实测参考点，两端 P、Q 为有限正数。"),
        ("相对需求 rho", "目标吞吐量除以参考吞吐量。Q_ref、Q_point 单位为 req/s。"),
        ("相对功率 k", "目标 GPU 聚合功率除以参考 GPU 聚合功率。数值大于 100% 的有效点予以保留。"),
        ("参考工况", "给定部署和 C_ref，在 benchmark 请求持续供应时的实测运行。功率单位为 W。"),
        ("参考锚点", "每条原始冻结运行对应一个 (1,1) 自参考点，独立于训练和主要评价。"),
        ("排除配对", "按父记录原方向检查目标请求吞吐量；逐对保留 ID 和原因。"),
        ("追溯", "pair_id 对应本阶段 01_data/pair_master.parquet；ref_ 与 point_ 分别标识参考端和目标端。"),
        ("模型输入", "事前情景 rho 和合法参考配置构成模型输入。表中 B、P、Q、实际输出等字段供检查及标签计算。")
    ],columns=["字段或范围","含义"])
    ordered = ["pair_id","ref_paper_row_id","point_paper_row_id","rho_request","k_power",
               "P_ref_total_W","P_point_total_W","Q_ref","Q_point","C_ref","C_point",
               "model_id","gpu_model","gpu_count","task","split","reference_curve_id","scan_group_id",
               "comparison_quality","provenance_id"]
    return write_workbook(DATA/"pair_data.xlsx",{
        "样本范围":summary,"字段口径":notes,"正式配对":first_columns(pairs,ordered),
        "参考锚点":first_columns(anchors,ordered),"参考曲线":manifest,"排除配对":excluded})


def check_predictions(pred,metrics):
    """Independent recalculation, renormalizing each scored candidate population."""
    np.testing.assert_allclose(pred.P_hat_independent_W, pred.P_ref_total_W*pred.k_hat)
    np.testing.assert_allclose(pred.error_W, pred.P_hat_independent_W-pred.P_point_total_W,atol=1e-10)
    np.testing.assert_allclose(pred.k_error_pp,100*(pred.k_hat-pred.k_power),atol=1e-10)
    strata=["support","split","candidate_id"]
    assert not pred.duplicated(strata+["pair_id"]).any()
    audit=[]
    for key, group in pred.groupby(strata):
        population = group.model_id.nunique()
        groups_per_model = group.groupby("model_id").scan_group_id.transform("nunique")
        refs_per_group = group.groupby(["model_id","scan_group_id"]).reference_curve_id.transform("nunique")
        pairs_per_ref = group.groupby(["model_id","scan_group_id","reference_curve_id"]).pair_id.transform("size")
        hierarchical = 1/(population*groups_per_model*refs_per_group*pairs_per_ref)
        assert np.isclose(hierarchical.sum(),1)
        current=metrics
        for col,val in zip(strata,key):
            current=current[current[col]==val]
        for weighting, w in [("hierarchical",hierarchical),("pair_equal",np.ones(len(group)))]:
            row = current[current.weighting==weighting].iloc[0]
            assert len(current[current.weighting==weighting])==1
            def avg(v): return np.average(v,weights=w)
            k = group.k_error_pp
            e = group.error_W
            ape = 100*abs(e)/group.P_point_total_W
            checks = {"k_MAE_pp":avg(abs(k)), "k_RMSE_pp":np.sqrt(avg(k*k)), "k_Bias_pp":avg(k),
                      "W_MAE":avg(abs(e)), "W_RMSE":np.sqrt(avg(e*e)), "W_Bias":avg(e),
                      "W_MAPE_pct":avg(ape), "per_GPU_MAE_W":avg(abs(e/group.gpu_count)),
                      "per_GPU_RMSE_W":np.sqrt(avg((e/group.gpu_count)**2))}
            for col,val in checks.items():
                np.testing.assert_allclose(val,row[col],rtol=1e-9,atol=1e-9)
            audit.append(len(checks))
    return sum(audit)


def prediction_view():
    metrics = pd.read_csv(EVAL/"metrics.csv")
    lock = read_json(ROOT/"03_modeling/candidate_lock.json")
    pred = pd.read_parquet(EVAL/"predictions.parquet")
    checked=check_predictions(pred,metrics)
    main = lock["primary"]
    focus = pred[(pred.support=="full") & (pred.candidate_id==main)].copy()
    baseline = pred[(pred.support=="full") & (pred.candidate_id=="B0_constant")][
        ["pair_id","split","k_hat","P_hat_independent_W","error_W"]].rename(columns={
            "k_hat":"B0_k_hat","P_hat_independent_W":"B0_P_hat_W","error_W":"B0_error_W"})
    focus=focus.merge(baseline,on=["pair_id","split"],validate="one_to_one",how="left")
    assert focus.B0_k_hat.eq(1).all()
    assert len(focus)==len(pd.read_parquet(DATA/"pair_master.parquet",columns=["pair_id"]))
    selected_cols=["pair_id","split","candidate_id","rho_request","k_power","k_hat","k_error_pp","P_ref_total_W",
                   "P_point_total_W","P_hat_independent_W","error_W","B0_k_hat","B0_P_hat_W","B0_error_W",
                   "C_ref","C_point","Q_ref","Q_point","gpu_model","gpu_count","task","model_id","reference_curve_id",
                   "scan_group_id","ref_paper_row_id","point_paper_row_id","outer_fold"]
    overview=metrics[(metrics.support=="full") & metrics.candidate_id.isin(["B0_constant",main]) &
                     (metrics.weighting=="hierarchical")][["split","candidate_id","k_MAE_pp","W_MAE","W_RMSE",
                        "k_RMSE_pp","k_Bias_pp","W_Bias","W_MAPE_pct","W_MdAPE_pct","per_GPU_MAE_W","per_GPU_RMSE_W"]]
    notes=pd.DataFrame([
        ("锁定方法",str(main)+"；由开发集模型级折外结果预先选定。"),
        ("相对预测","k_hat 仅依赖所选层级的参考部署事前信息和相对负荷情景。k 误差以百分点报告。"),
        ("独立 W","P_hat_independent_W = P_ref_total_W × k_hat，用同一实测参考功率恢复。"),
        ("误差方向","error_W = 预测总 W 减目标实测总 W。B0 使用恒定 k=1。"),
        ("分母","层级指标按模型、扫描组、参考曲线和非自配对逐层等权。另列逐配对等权与匹配支持结果。"),
        ("验证范围","历史确认曾被查看；固定生产部署改变外部到达率的迁移状态为 not_yet_validated。"),
        ("逐点来源","04_evaluation/predictions.parquet 保存全部已评价候选的逐点预测。")
    ],columns=["指标","含义"])
    # Provide every scored combination in a compact wide table, keyed by the same pair IDs.
    ratio_wide=pred.pivot(index=["pair_id","split"],columns=["support","candidate_id"],values="k_hat")
    ratio_wide.columns=[" / ".join(x) for x in ratio_wide.columns]
    receipt=write_workbook(EVAL/"prediction_results.xlsx",{
        "主结果":overview,"指标口径":notes,"锁定预测":focus[selected_cols],
        "全部指标":metrics,"逐点候选k":ratio_wide.reset_index()})
    print(f"{checked} aggregate metric values independently recomputed from point predictions.")
    return receipt


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("view",choices=["data","predictions"])
    view=parser.parse_args().view
    print(data_view() if view=="data" else prediction_view())
