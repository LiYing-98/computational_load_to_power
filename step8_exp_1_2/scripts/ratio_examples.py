"""Generate two direct API calls from real eligible held-out deployments."""
import json
import pandas as pd
import numpy as np

from ratio_methods import ROOT, DATA, EVAL, LOCK, MODELS, PROTOCOL, RHO, read_json, write_json
from predict_power_ratio import predict_power_ratio


def main():
    winner=read_json(LOCK)["primary"]
    spec=read_json(PROTOCOL)["levels"][winner.split("_")[0]]
    cols=[x for x in spec["columns"] if x!=RHO]
    ref=pd.read_parquet(DATA/"reference_features.parquet").set_index("paper_row_id")
    pred=pd.read_parquet(EVAL/"predictions.parquet",filters=[("split","==","confirmatory"),
                         ("candidate_id","==",winner),("support","==","full")])
    eligible=pred.loc[pred.api_support_status.eq("observed_neighbourhood")]
    # Select by observed state and frozen ID without ranking prediction errors.
    cases={"mid_load":eligible.loc[eligible.k_power.lt(1)&eligible[RHO].between(.4,.6)],
           "above_reference_power":eligible.loc[eligible.k_power.gt(1.05)&eligible[RHO].between(.8,.95)]}
    dest=MODELS/"examples"
    dest.mkdir(exist_ok=True)
    examples=[]
    for label,g in cases.items():
        row=g.sort_values("pair_id").iloc[0]
        features=ref.loc[row.ref_paper_row_id,cols].to_dict()
        features={k:None if pd.isna(v) else v for k,v in features.items()}
        req=dict(relative_request_load=float(row[RHO]),reference_pre_features=features,regime="variable_load")
        ratio=predict_power_ratio(**req)
        assert ratio["predicted_power_W"] is None
        req["measured_reference_power_W"]=float(row.P_ref_total_W)
        converted=predict_power_ratio(**req)
        np.testing.assert_allclose([ratio["predicted_power_ratio"],converted["predicted_power_ratio"]],
                                   row.k_hat,rtol=1e-12)
        np.testing.assert_allclose(converted["predicted_power_W"],row.P_hat_independent_W)
        write_json(dest/(label+".json"),req)
        write_json(dest/(label+"_result.json"),converted)
        fields=["pair_id","model_id","gpu_model","gpu_count","task","C_ref","C_point","ref_paper_row_id",
                "point_paper_row_id","Q_ref","Q_point",RHO,"k_power","k_hat","P_ref_total_W","P_point_total_W",
                "P_hat_independent_W","api_support_status"]
        examples.append({"example":label,"prediction_source":"historical_confirmatory",**row[fields].to_dict()})
    df=pd.DataFrame(examples)
    df.to_csv(dest/"application_examples.csv",index=False)
    lines=["# 相对功率接口与实测部署示例","",
           f"当前开发集锁定模型为 `{winner}`。常规调用传入相对参考吞吐量情景和以下参考部署字段。",
           "",*["- `"+k+"`" for k in cols],"",
           "在仓库根目录执行以下命令可复算第一个案例。示例文件内的实测参考功率仅参与最后一步乘法。删除该项时，接口仍返回相同的相对功率，绝对功率字段为 null。","",
           "```powershell","& .\\step4\\.venv\\Scripts\\python.exe -B step8_exp_1_2/scripts/predict_power_ratio.py step8_exp_1_2/03_modeling/examples/mid_load.json","```","",
           "两个案例来自历史确认模型，按实测负荷、功率区间及 pair_id 顺序选择。直接调用锁定工件的结果与对应历史确认逐对预测一致。",""]
    for r in df.itertuples():
        lines.append(f"- {r.pair_id}，{r.model_id}，{r.gpu_count}×{r.gpu_model}，{r.task}。C_ref={r.C_ref}、目标扫描 C={r.C_point}，实测 Q_ref={r.Q_ref:.4f} req/s、目标 Q={r.Q_point:.4f} req/s。情景 ρ={r.rho_request:.4f} 时，预测 k={r.k_hat:.4f}，实测 k={r.k_power:.4f}。提供实测参考 {r.P_ref_total_W:.2f} W 后得到 {r.P_hat_independent_W:.2f} W，目标实测 {r.P_point_total_W:.2f} W。")
    lines += ["","仅给出显式参考工况 `regime=\"backlogged_reference\"` 时，返回定义性 k=1。变负荷模式要求 0<ρ<1，按训练数据检查已观测类别与数值范围、共同并发上限/GPU 类型/卡数条件，并要求该条件下训练 ρ 覆盖输入，最近观测距离至多 0.05。超范围或缺乏局部观测时返回空结果及具体状态。坐标邻近程度衡量训练数据支持，固定部署变外部请求供给的迁移状态为 `not_yet_validated`。",
              "","主模型只预测 k。给定实测参考 W 时，返回的是以其为条件的功率估计。若在其他应用中用外部预测的参考功率替代实测参考，则需要重新评估组合误差。",
              "","运行 `scripts/ratio_examples.py` 可重新生成两个案例及本说明。"]
    (ROOT/"reports").mkdir(exist_ok=True)
    (ROOT/"reports/prediction_api.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()

