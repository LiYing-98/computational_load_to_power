"""Audit deployed domain, render T4 report, source tables and workbook views."""
import argparse
import json
import os

import numpy as np
import pandas as pd

from load_model import (CAP, COUNT, GPU, HISTORY, KEYS, MODEL_DIR, RHO, ROOT, json_read,
                        json_write, key_tuple, level, sha, step8_paths, weights)
from modeling import LOCK, METHOD_LABELS, PAIRS, RUNS, counts, metrics
from predict_power import predict_variable_power


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "| " + " | ".join(["---"]*len(head)) + " |"] +
                     ["| "+" | ".join(map(str,row))+" |" for row in rows])


def domain(pred, runs, winner):
    """Same declared L1 topology/numerical and rho rules as predict_power; per OOF training models."""
    candidates = pred[~pred.is_reference_anchor & pred.method.isin(["M0",winner])].copy()
    levels = level()
    dev = runs[runs.split.eq("development")]
    fold_map = pd.read_parquet(step8_paths()[1]).set_index("paper_row_id").outer_fold
    parts=[]
    runs_indexed = runs.set_index("paper_row_id")
    for (split,fold), frame in candidates.groupby(["split","outer_fold"]):
        training = dev.loc[dev.paper_row_id.map(fold_map).ne(fold)] if split=="development" else dev
        seen_keys = {key_tuple(r) for _,r in training[KEYS].drop_duplicates().iterrows()}
        x = runs_indexed.loc[frame.ref_paper_row_id].set_axis(frame.index)
        cols = levels["numeric"]
        lo, hi = training[cols].min(), training[cols].max()
        outside = (((x[cols] < lo) & ~np.isclose(x[cols],lo)) | ((x[cols] > hi) & ~np.isclose(x[cols],hi))).any(axis=1)
        key_ok = np.array([key_tuple(row) in seen_keys for _,row in x[KEYS].iterrows()])
        frame["api_support_status"] = np.where(outside | ~key_ok,"unsupported_configuration",frame.rho_support)
        frame["api_provides_estimate"] = frame.api_support_status.eq("observed_neighbourhood")
        parts.append(frame)
    out = pd.concat(parts,ignore_index=True)
    by_status = (out[out.method.eq(winner)].groupby(["split","api_support_status"])
                 .size().rename("n_pairs").reset_index())
    by_status.to_csv(MODEL_DIR/"api_support_counts.csv",index=False)
    out[["pair_id","split","outer_fold","method","api_support_status","api_provides_estimate"]].to_parquet(
        MODEL_DIR/"api_support_by_pair.parquet",index=False)
    scores=[]
    for (split,method), m in out.groupby(["split","method"]):
        valid = m[m.api_provides_estimate]
        val = {} if valid.empty else metrics(valid,weights(valid))
        scores.append(dict(split=split,method=method,all_pairs=len(m),returned_pairs=len(valid),
                           returned_pct=100*len(valid)/len(m),**val))
    matched=pd.DataFrame(scores)
    matched.to_csv(MODEL_DIR/"api_supported_scores.csv",index=False)
    return out,matched


def examples(runs, pairs):
    available = pairs.loc[pairs.split.eq("development") & ~pairs.is_reference_anchor]
    groups = {
        "monotone": available.loc[~available.ref_curve_has_q_decline & ~available.ref_curve_has_p_decline &
                                  available[RHO].between(.4,.6)],
        "reference_below_observed_peak": available.loc[available.k_power.gt(1.05) & available[RHO].between(.4,1.05)]
    }
    source = runs.set_index("paper_row_id")
    result=[]
    dest=MODEL_DIR/"examples"
    dest.mkdir(exist_ok=True)
    for name,g in groups.items():
        # Deterministic first eligible case by frozen pair identity.
        for _, row in g.sort_values("pair_id").iterrows():
            x=source.loc[row.ref_paper_row_id,level()["columns"]].to_dict()
            x={k:None if pd.isna(v) else v for k,v in x.items()}
            request=dict(deployment_pre_features=x,max_num_seqs=int(row.C_ref),
                         relative_request_load=float(row[RHO]),regime="variable_load")
            result_api=predict_variable_power(**request)
            if result_api["predicted_power_W"] is None:
                continue
            json_write(dest/(name+".json"),request)
            json_write(dest/(name+"_result.json"),result_api)
            info = {k:row[k] for k in ("pair_id","ref_paper_row_id","point_paper_row_id","model_id","gpu_model",
                    "gpu_count","task","C_ref","C_point","Q_ref","Q_point","P_ref_total_W","P_point_total_W",RHO,"k_power")}
            result.append({"case":name, **info, **{k:v for k,v in result_api.items() if k!="warnings"}})
            break
        else:
            raise ValueError(f"No supported application example for {name}")
    frame=pd.DataFrame(result)
    frame.to_csv(MODEL_DIR/"application_examples.csv",index=False)
    return frame


def views(out,matched,examples,results):
    from research_workbook import write_workbook
    inputs={}
    def combined(name):
        return pd.concat([pd.read_parquet(MODEL_DIR/f"{name}_{s}.parquet").reset_index()
                          for s in ("development","confirmatory")],ignore_index=True)
    inputs["X_pre"]=combined("X_pre")
    inputs["y"]=combined("y")
    metadata=combined("metadata")
    inputs["metadata"]=metadata.drop(columns=["split","outer_fold"])
    inputs["split"]=metadata[["pair_id","split","outer_fold"]]
    inputs["weights"]=pd.read_csv(MODEL_DIR/"sample_weights.csv")
    write_workbook(MODEL_DIR/"model_inputs.xlsx",inputs)
    predictions=pd.read_parquet(MODEL_DIR/"predictions.parquet")
    support=out[["method","pair_id","api_support_status"]]
    predictions=predictions.merge(support,on=["method","pair_id"],how="left",validate="1:1")
    cols=["pair_id","split","method","is_reference_anchor","ref_paper_row_id","point_paper_row_id","rho_request",
          "k_power","k_pred","step8_reference_W","predicted_power_W","P_point_total_W","error_W","oracle_W",
          "predicted_mean_gpu_W","rho_support","api_support_status","ambiguity_warning_from_training"]
    write_workbook(MODEL_DIR/"prediction_results.xlsx",dict(summary=results,API_domain=matched,
                         examples=examples,predictions=predictions[cols]))


def report(results,pred,pairs,runs,out,matched,ex,winner):
    rows = results[results.weighting.eq("hierarchical")]
    cols=["split","method","n_original_runs","n_models","n_scan_groups","n_reference_curves","n_pairs"]
    den=rows[rows.method.eq(winner)][cols]
    scores=table(["数据","方法","k MAE / 百分点","总功率 MAE / W","总功率 RMSE / W","总功率偏差 / W",
                  "平均单卡 MAE / W","实测参考诊断 MAE / W"],
                 [[r.split,r.method,f"{r.k_MAE_pp:.2f}",f"{r.end_W_MAE:.2f}",f"{r.end_W_RMSE:.2f}",
                   f"{r.end_W_bias:+.2f}",f"{r.end_W_per_GPU_MAE:.2f}",f"{r.oracle_W_MAE:.2f}"] for r in rows.itertuples()])
    domain_table=table(["数据","方法","返回数 / 全部对","返回比例","可返回对 k MAE / 百分点","可返回对总 MAE / W"],
                      [[r.split,r.method,f"{r.returned_pairs} / {r.all_pairs}",f"{r.returned_pct:.1f}%",
                        f"{r.k_MAE_pp:.2f}" if r.returned_pairs else "—",f"{r.end_W_MAE:.2f}" if r.returned_pairs else "—"]
                       for r in matched.itertuples()])
    by_method=rows.set_index(["split","method"])
    dev0,dev1,dev3=[by_method.loc[("development",n)] for n in ("M0","M1",winner)]
    conf0,conf3=[by_method.loc[("confirmatory",n)] for n in ("M0",winner)]
    sliced=pd.read_csv(MODEL_DIR/"slice_metrics.csv")
    conf_slices=sliced.query("split=='confirmatory'")
    model_scores=conf_slices[conf_slices.dimension.eq("model_id")].pivot(index="value",columns="method",values="end_W_MAE")
    worse=model_scores[model_scores[winner]>model_scores["M0"]]
    ref_branch=conf_slices[(conf_slices.method==winner)&(conf_slices.dimension=="ref_curve_has_ambiguity")].set_index("value")
    flagged=ref_branch.loc["True"]
    unflagged=ref_branch.loc["False"]
    lines=["# 任务 B · 给定相对请求吞吐量情景的稳态 GPU 功率修正","",
        f"按模型隔离的开发集评价中，仅用 ρ 的全局曲线已将 k 平均绝对误差从 {dev0.k_MAE_pp:.2f} 降至 {dev1.k_MAE_pp:.2f} 个百分点。加入参考部署特征后，选中的 {winner} 达到 {dev3.k_MAE_pp:.2f} 个百分点。历史确认集上，{winner} 将修正系数误差从 {conf0.k_MAE_pp:.2f} 降至 {conf3.k_MAE_pp:.2f} 个百分点，同支持的总功率 MAE 从 {conf0.end_W_MAE:.2f} 降至 {conf3.end_W_MAE:.2f} W。可在跨模型离线代理中利用负荷信息；固定部署改变到达率的真实功率还需实测。","",
        f"各确认模型的绝对功率收益有差异。六个模型中有 {len(worse)} 个在 {winner} 下的总功率 MAE 高于 M0。"+ " ".join(f"{n} 从 {v['M0']:.2f} 增至 {v[winner]:.2f} W。" for n,v in worse.iterrows())+
        f" 含近似多值证据的确认参考曲线上有 {int(flagged.n_pairs)} 个非自配对，k MAE 为 {flagged.k_MAE_pp:.2f} 个百分点；其余 {int(unflagged.n_pairs)} 对为 {unflagged.k_MAE_pp:.2f} 个百分点。两类包含不同模型和配置，仅作误差切片描述。","",
        "## 计算口径与证据","","同组较小并发实验为目标，较大并发的充分供给实验为参考。以实测吞吐量比 ρ=Qᵢ/Qⱼ 构造离线负荷坐标，以实测总功率比 k=Pᵢ/Pⱼ 作监督。用户提供规划情景 ρ 后，总功率预测为冻结 Candidate_L1 在参考配置的功率预测乘以修正系数。固定实际部署改变外部供应的生产迁移状态为 `not_yet_validated`。吞吐量与并发扫描、分母与分支证据见 [曲线分析](task_B_curves.md)，开放到达率验证方案见 [生产迁移](production_transfer_validation.md)。","",
        table(["数据","原始行","模型","扫描组","有较小点的参考曲线","严格非自配对"],
              [[r.split,r.n_original_runs,r.n_models,r.n_scan_groups,r.n_reference_curves,r.n_pairs] for r in den.itertuples()]),
        "","每条配对依赖两条原始行，原始行数取双端去重。可比性见 pair 主表。每个数据子集的权重依次等分至模型、模型内扫描组、组内参考、参考内较小点。拟合权重均值缩放至 1。所有自参考行留作边界检查，训练和主指标排除这些行。","",
        "## 输入、候选与评价","","X_pre 用参考行的 26 项 L1 合法配置特征和情景 ρ。run_key、任务、model_id、较小 C、实测 P/Q/B、时长、输出长度等只用于追溯、标签或诊断。训练和部署的 C 与每卡序列上限都按同一参考行计算。工作簿和 Parquet 通过 pair_id 互查。","",
        "M0 固定 k=1。M1 用预设结点的全局连续分段线性 Ridge。M2 增加参考并发、卡数、GPU 型号与基函数的交互项。M3 用完整参考 L1 和 ρ 训练 128 棵 ExtraTrees，叶节点至少含 6 对。固定超参数，折内拟合插补与编码。遍历冻结 Candidate_L1 的相同 5 个模型外折，汇集 OOF 预测后按层级权重计算绝对 k 误差。开发阶段选定 "+winner+" 后，用全部可用开发模型重新拟合，随后才评固定历史确认模型。历史确认集已查看，仅支持有限的留出模型比较。","",
        "D1 用已知等效 Cᵢ 调用历史候选的 OOF 或历史确认预测，代表额外状态信息。每种公平候选均用同一行的 OOF 或历史确认参考功率。oracle 诊断将同一个预测 k 乘以实测参考功率，可分辨曲线误差和参考预测的影响。误差方向均为预测减实测。","",scores,"",
        "逐对等权敏感性、MdAPE、RMSE 和偏差保存在 `model_results.csv`。按模型、扫描组、GPU、C_ref、ρ 区间、近 1 区域、非单调、分支歧义及重复次数可比性切片见 `slice_metrics.csv`。历史确认只有六个具体模型。","",
        "## 实际接口可返回的范围","",
        "上表离线评价保留全部非自配对，允许检查跨范围误差。对外接口另执行冻结的保守支持规则。首先在训练集查找 GPU 类型和数量、并发上限、TP/DP/EP、精度及架构类别的共同组合，并检查 L1 数值处于开发集总体范围。对于变负荷工况，还要求 ρ 位于该组合的训练非自配对范围内，距离最近的训练 ρ 至多 0.05。满足条件仅说明有相邻观测。生产迁移仍需独立验证。","",
        domain_table,"",
        "此处在相同可返回对上重算层级等权指标。开发折边界只用该折训练模型。拒绝原因、实际行号可查 `api_support_counts.csv`、`api_support_by_pair.parquet`。ρ≈1 时的不同分支仍可得到不同于 1 的估计，ρ>1 在有观察支持时可返回估计并给出提示。相近开发参考条件中检出分支歧义时返回警告；未触发警告也不能保证映射单值。0 或其他无支持负荷返回空的变负荷功率。","",
        "## 调用与实测案例","","在仓库根目录用 Step 4 的 Python 运行，或导入 `scripts/predict_power.py` 中同名函数。JSON 示例含全部参考部署特征，可直接复算。","",
        "```powershell","$env:PYTHONDONTWRITEBYTECODE='1'","& .\\step4\\.venv\\Scripts\\python.exe -B step8_exp_1/scripts/predict_power.py step8_exp_1/04_task_B_modeling/examples/monotone.json","```","",
        "显式传 `regime='backlogged_reference'` 并省略 ρ，可在支持配置直接取原 Step 8 参考功率。变负荷模式用 `regime='variable_load'` 和 `relative_request_load`。若从绝对到达率换算 ρ，需要另有同工作负载、同部署的 Q_ref、流量平衡和队列稳定证据。此处展示最终模型在开发记录的实际调用，以便核查接口算术；独立误差以外折和历史确认结果为准。",""]
    for r in ex.itertuples():
        lines.append(f"- {r.case}（{r.pair_id}），{r.model_id}，{r.gpu_count}×{r.gpu_model}，{r.task}。参考 C={r.C_ref:g}，目标扫描点 C={r.C_point:g}。实测参考/目标吞吐量 {r.Q_ref:.3f}/{r.Q_point:.3f} req/s，实测参考/目标功率 {r.P_ref_total_W:.1f}/{r.P_point_total_W:.1f} W。取 ρ={r.rho_request:.4f} 时，Step 8 给出参考 {r.reference_power_W:.1f} W，修正 k̂={r.power_multiplier:.4f}，预测 {r.predicted_power_W:.1f} W（{r.predicted_mean_gpu_W:.1f} W/GPU）。")
    lines += ["","各参考曲线的观测峰值描述跨 C 条件；当前资料支持 benchmark 代理负荷规划研究。生产容量上限、加载待机功率和开放系统过载功率仍需相应实测。","",
              "## 复算","",
              "配对生成后执行 `scripts/modeling.py --stage all`，再执行 `scripts/model_report.py`。阶段支持 freeze、development、confirmatory。所有 T4 模型和结果位于 `04_task_B_modeling`。model_protocol.json 固定候选和输入哈希，candidate_lock.json 记录选择与工件哈希，predictions.parquet 保留逐条预测，anchor_checks.parquet 保留可复查的边界。model_inputs.xlsx 和 prediction_results.xlsx 是机器可读结果的查看版。"]
    (ROOT/"reports/task_B_variable_load.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def plot(results):
    os.environ.setdefault("MPLCONFIGDIR",str(ROOT/".runtime/matplotlib"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator
    rows=results[results.weighting.eq("hierarchical") & ~results.method.eq("D1")]
    dest=ROOT/"figures/task_B"
    dest.mkdir(exist_ok=True,parents=True)
    rows.to_csv(dest/"model_comparison_source.csv",index=False)
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    for ax,col,label in zip(axes,["k_MAE_pp","end_W_MAE"],["Multiplier MAE (percentage points)","Total power MAE (W)"]):
        for i,(split,g) in enumerate(rows.groupby("split",sort=False)):
            xs=g.method.str[1:].astype(int).to_numpy()+(i-.5)*.32
            ax.bar(xs,g[col],width=.32,label={"development":"Development OOF","confirmatory":"Historical confirmatory"}[split],
                   color=("#386789","#ce823b")[i])
        ax.set_xticks(range(4),["M0","M1","M2","M3"])
        ax.set_ylabel(label)
        ax.spines[["top","right"]].set_visible(False)
    handles,labels=axes[0].get_legend_handles_labels()
    fig.legend(handles,labels,ncol=2,loc="upper center",frameon=False)
    fig.tight_layout(rect=(0,0,1,.91))
    fig.savefig(dest/"model_comparison.png",dpi=150)
    plt.close(fig)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--skip-workbooks",action="store_true")
    args=parser.parse_args()
    winner=json_read(LOCK)["selected"]
    pred=pd.read_parquet(MODEL_DIR/"predictions.parquet")
    results=pd.read_csv(MODEL_DIR/"model_results.csv")
    pairs=pd.read_parquet(PAIRS)
    runs=pd.read_parquet(RUNS)
    out,matched=domain(pred,runs,winner)
    ex=examples(runs,pairs)
    report(results,pred,pairs,runs,out,matched,ex,winner)
    plot(results)
    if not args.skip_workbooks:
        views(out,matched,ex,results)


if __name__=="__main__":
    main()

