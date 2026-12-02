"""Observed scan panels and Chinese research reports; inputs are formal tables."""
import json
import math
import os
from pathlib import Path

import numpy as np
import pandas as pd

from curves import DATA, FIG, LABELS, OUT, REPORT, ROOT, TRANSFER, counts, csv

os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".runtime" / "mpl"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.ticker import PercentFormatter, MaxNLocator


def chart(g, ax, norm, compact=True):
    g = g.sort_values("C_point")
    ax.axhline(1,lw=.7,color="#8a979e",linestyle="--",zorder=0)
    ax.axvline(1,lw=.7,color="#8a979e",linestyle="--",zorder=0)
    ax.plot(g.rho_request,g.k_power,color="#526676",lw=1,alpha=.8)
    ax.scatter(g.rho_request,g.k_power,c=g.C_point,cmap="viridis",norm=norm,s=22,zorder=3)
    ax.scatter([1],[1],facecolors="none",edgecolors="#b23a26",s=74,linewidths=1.5,zorder=4)
    if not compact:
        for p in g.itertuples():
            shift=(3,8) if p.C_point in (1024,256,64,16) else (3,-12)
            ax.annotate(str(p.C_point),(p.rho_request,p.k_power),xytext=shift,
                        textcoords="offset points",fontsize=8)
    ax.set_title(f"Reference C = {g.C_ref.iloc[0]:g}  |  {g.ref_paper_row_id.iloc[0]}",loc="left",fontsize=10)
    ax.grid(which="major",color="#dce3e5",lw=.5)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=5)); ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.spines[["top","right"]].set_visible(False)


def plots(p):
    for gid,g in p.groupby("scan_group_id"):
        cf=list(g.groupby(["C_ref","reference_curve_id"],sort=True))
        cols=min(4,len(cf)); rows=math.ceil(len(cf)/cols)
        fig,axes=plt.subplots(rows,cols,figsize=(3.05*cols+1,2.4*rows+1),squeeze=False,
                              layout="constrained",sharex=True,sharey=True)
        row=g.iloc[0]
        norm=LogNorm(vmin=g.C_point.min(),vmax=max(g.C_point.min()+1,g.C_point.max()))
        for (_,curve),ax in zip(cf,axes.flat):
            chart(curve,ax,norm)
        for ax in list(axes.flat)[len(cf):]:
            ax.set_visible(False)
        fig.suptitle(f"{gid}   {row.model_id}   |   {row.gpu_count} × {row.gpu_model}   |   {row.task}\n"
            "Observed points connected in increasing concurrency order. Ring marks the backlogged reference.",
            fontsize=11)
        fig.supxlabel("Request throughput relative to the reference",fontsize=10)
        fig.supylabel("GPU power relative to the reference",fontsize=10)
        sm=plt.cm.ScalarMappable(norm=norm,cmap="viridis")
        bar=fig.colorbar(sm,ax=list(axes.flat)[:len(cf)],shrink=.64,pad=.015)
        bar.set_label("Point C",fontsize=9)
        ticks=sorted(g.C_point.unique())
        bar.set_ticks(ticks if len(ticks)<7 else ticks[::math.ceil(len(ticks)/5)]+([ticks[-1]] if ticks[-1] not in ticks[::math.ceil(len(ticks)/5)] else []))
        bar.ax.set_yticklabels([str(int(x)) for x in bar.get_ticks()])
        fig.savefig(FIG/f"{gid}.png",dpi=115);plt.close(fig)
    ex=p[(p.model_id.str.lower()=="openai/gpt-oss-120b")&(p.task=="gpqa")&(p.gpu_model=="B200")&
         (p.gpu_count==1)&p.C_ref.isin([256,3072])].copy()
    csv(ex,OUT/"example_reference_curves.csv")
    fig,axes=plt.subplots(1,2,figsize=(10,4.7),layout="constrained",sharey=True)
    for (_,g),ax in zip(ex.groupby("C_ref"),axes):
        chart(g,ax,LogNorm(8,3072),False)
        ax.set_xlim(0,1.20);ax.set_ylim(.57,1.52)
    fig.suptitle("GPT-OSS-120B  |  1 × B200  |  GPQA",fontsize=14)
    fig.supxlabel("Request throughput relative to the reference");fig.supylabel("GPU power relative to the reference")
    fig.savefig(FIG/"two_reference_examples.png",dpi=150)
    plt.close(fig)


def curve_report(p,c):
    m=p[~p.is_reference_anchor]; t=pd.read_csv(OUT/"load_support_summary.csv").query('scope=="all"')
    conf=pd.read_csv(OUT/"conditional_curve_summary.csv")
    diag=pd.read_csv(OUT/"coordinate_diagnostics.csv").query('scope=="all"')
    near=pd.read_csv(OUT/"ambiguity_cases.csv")
    sel=near.query("delta_rho_abs<=.02 and delta_k_abs>=.05")
    worst=sel.loc[sel.delta_k_abs.idxmax()]
    qhot=m[m.rho_request>1]; phot=m[m.k_power>1]; low=m[m.rho_request<=.1]
    same=m[~m.repeat_count_changed]
    sens=pd.read_csv(OUT/"duplicate_C_pair_sensitivity.csv")
    band=conf[(conf.condition=="gpu_model")&(conf.rho_bin=="(.50,.75]")]
    gpu_text="、".join(f"{r.value} 为 {r.median_of_model_medians:.1%}（{r.n_models} 个模型）" for r in band.itertuples())
    req_vs="，".join(f"{r.coordinate} 为 {r.median_abs_diff:.2%}（P90 {r.p90_abs_diff:.2%}）" for r in diag.itertuples())
    ex=pd.read_csv(OUT/"example_reference_curves.csv")
    def example(ref,pt):
        return ex[(ex.C_ref==ref)&(ex.C_point==pt)].iloc[0]
    x=example(256,128); y=example(3072,256); z=example(3072,1024)
    lines=["# 相对请求吞吐量与相对功率曲线", "",
        f"冻结的 {p.point_paper_row_id.nunique()} 条记录来自 {p.model_id.nunique()} 个模型、{p.scan_group_id.nunique()} 个扫描组。对每条记录取其实际部署并发上限为参考 C_ref，保留 {len(c)} 个自参考点。在 {counts(m)['n_original_runs']} 条实际参与非自配对的记录上得到 {len(m)} 个较小并发→参考并发配对，覆盖 {m.reference_curve_id.nunique()} 条有信息的参考曲线与 {m.scan_group_id.nunique()} 个组。多个配对共享原始实验。",
        "", "## 负荷坐标与观测支持","",
        "每组内 ρ=Q_point/Q_ref，k=P_point/P_ref。Q 使用 benchmark 稳态请求吞吐量估计字段，P 为稳态 GPU 聚合平均 W。分母取实际配置持续供给点。低于参考并发仍可能得到更大的 ρ 或 k。部署时给定相对需求情景；要从绝对请求率换算，还需要独立的 Q_ref 及稳态流量平衡证据。",
        "", "| 相对请求吞吐量区间 | 非自配对 | 参考数 | 扫描组 | 模型 | k 第10百分位 / 中位 / 第90百分位 |",
        "|---|---:|---:|---:|---:|---|"]
    for r in t.itertuples():
        lines.append(f"| {r.rho_bin} | {r.n_pairs} | {r.n_curves} | {r.n_groups} | {r.n_models} | {r.k_q10:.1%} / {r.k_median:.1%} / {r.k_q90:.1%} |")
    bycap=c.groupby("scan_group_id").C_ref.transform("max").eq(c.C_ref)
    cf=c[bycap]
    lines+=["",f"非自配对观测 ρ 范围为 {m.rho_request.min():.3%}–{m.rho_request.max():.2%}，k 范围为 {m.k_power.min():.2%}–{m.k_power.max():.2%}。ρ≤10% 的 {len(low)} 对来自 {low.scan_group_id.nunique()} 个组、{low.reference_curve_id.nunique()} 个参考配置；同组各参考配置的最低值见 reference_curve_manifest.csv。零负荷待机功率无对应测量。",
        "", "## 配置依赖、回折与近似多值","",
        f"ρ>1 有 {len(qhot)} 对，涉及 {qhot.reference_curve_id.nunique()} 个参考、{qhot.scan_group_id.nunique()} 个组。k>1 有 {len(phot)} 对，涉及 {phot.reference_curve_id.nunique()} 个参考、{phot.scan_group_id.nunique()} 个组。在各组最大测试 C 作为参考的 {len(cf)} 条曲线中，{cf.q_fold.sum()} 条吞吐量序列既有增加又有减少，{cf.p_fold.sum()} 条功率序列既有增加又有减少。此计数以任意严格差值判方向，1% 相邻下降的结果另列于曲线清单。",
        "",f"同参考内 |Δρ|≤2 个百分点且 |Δk|≥5 个百分点时，筛出 {len(sel)} 对曲线点（含与锚点比较），分布于 {sel.reference_curve_id.nunique()} 条参考、{sel.scan_group_id.nunique()} 个组。最大差异出现在 {worst.reference_curve_id}，C 从 {worst.C_a} 到 {worst.C_b}，ρ 为 {worst.rho_a:.2%}、{worst.rho_b:.2%}，k 为 {worst.k_a:.2%}、{worst.k_b:.2%}。这给出了相近负荷的经验误差尺度；两点横坐标通常仍有差别。阈值敏感性见 ambiguity_sensitivity.csv，实际回折区间见 q_foldback_segments.csv。",
        "", "ambiguity_cases.csv 逐点标出位于观察功率峰之前、峰值或峰后。Q_interval 用两端之间全部实测点判断：整个区间的 ρ 振幅不超过 2 个百分点时标为局部近平台，明显超出该幅度且曾双向变化则标为回折。单个相邻小差值并不确立硬件平台。above_reference_by_cap_gpu.csv 列出各参考 C 与 GPU 类型下超参考事件的分子分母。",
        "",f"以相同观测负荷区间 50%<ρ≤75% 比较，先求模型内 k 中位数，再对模型取中位，{gpu_text}。逐任务、架构、卡数、参考并发与模型的同口径统计在 conditional_curve_summary.csv。配置组合不同，横向差异不能单独归因 GPU。表中分位范围为实测点描述，各组未插值，也未向缺测负荷外推。",
        "",f"各辅助代理坐标与请求吞吐量比的绝对差（中位数与 P90，均以百分比表示）：{req_vs}。并发比仅供诊断。同一并发比例下，每条请求输出长度及执行性能都可能有变化。",
        "", "## 可复核的同组示例","",
        f"GPT-OSS-120B / 1×B200 / GPQA，以 C_ref=256 为参考（{x.ref_paper_row_id}），C_point=128 的 ρ={x.rho_request:.2%}、k={x.k_power:.2%}。以 C_ref=3072 为参考（{y.ref_paper_row_id}），C_point=256 的 {y.P_point_total_W:.1f} W 高于参考的 {y.P_ref_total_W:.1f} W，ρ={y.rho_request:.2%}、k={y.k_power:.2%}；同曲线 C_point=1024 达到 ρ={z.rho_request:.2%}。图中以并发递增次序连接，圆环为请求充分供给的参考。该组两条曲线的逐点源数据见 example_reference_curves.csv。",
        "", "![两个真实参考配置](../figures/task_B/two_reference_examples.png)",
        "", "## 比较资格与建模含义","",
        f"三处重复并发各有两条不同重复策略的记录。主曲线保留这些记录的自参考身份，涉及它们的 {len(sens)} 个非自配对另列 duplicate_C_pair_sensitivity.csv，ρ>1 为 {(sens.rho_request>1).sum()} 个，k>1 为 {(sens.k_power>1).sum()} 个。主集合中再要求两端重复次数相同时有 {len(same)} 对，其中 ρ>1 为 {(same.rho_request>1).sum()} 个，k>1 为 {(same.k_power>1).sum()} 个。重复次数、请求长度及引擎运行态仍可能影响比较。",
        "", "观测负荷分箱的 k 分布和同参考回折共同支持检验一个有条件的功率修正模型，并要求保留 M0 的同支持比较。ρ 单独给出的功率具有分支歧义。开发模型按具体 model_id 隔离，训练权重按模型、扫描组、参考和非自配对分层。部署支持限于已观测区间。真实固定部署变到达率的证据另见生产迁移报告。",
        "", "逐参考绘图索引为 03_task_B_curves/reference_curve_manifest.csv，所有图使用 normalized_pair_master.parquet 的原始观测。归一化工作簿为 normalized_curves.xlsx，格式化显示保留原始数值。"]
    (REPORT/"task_B_curves.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def transfer_report():
    raw=pd.read_parquet(DATA/"run_master.parquet")
    e=pd.read_csv(TRANSFER/"equivalence_evidence.csv")
    den=json.loads((TRANSFER/"screening_denominators.json").read_text())
    matches5=e[e.meets_5pct]
    timeline=[]
    repo=ROOT.parent
    for folder in ["power_timeline_P0065","gpqa_qwen3_14b_power_timeline"]:
        loc=repo/"step8"/"13_diagnostics"/folder
        meta=json.loads((loc/"source_receipt.json").read_text(encoding="utf-8"))
        df=pd.read_csv(loc/"power_timeline.csv")
        win=df[(df.metric=="device_instant") & (df.inside_official_steady_window)]
        timeline.append(dict(folder=folder,model_id=meta["model_id"],gpu_model=meta["gpu_model"],C=meta["max_num_seqs"],
            stable=meta["official_is_stable"],fill=meta["official_avg_batch_size"]/meta["max_num_seqs"],
            steady_s=meta["official_steady_duration_seconds"],energy_derived_W=meta["official_steady_avg_power_watts"],
            instant_inside_n=len(win),instant_p10_W=win.power_watts.quantile(.1),instant_p90_W=win.power_watts.quantile(.9),
            synchronized_queue_fields=False))
    csv(pd.DataFrame(timeline),TRANSFER/"local_timeline_evidence.csv")
    metadata=[]
    for fn in sorted((repo/"step1"/"data"/"selected_runs_raw").glob("*/metadata.json")):
        z=json.loads(fn.read_text(encoding="utf-8"))
        metadata.append(dict(source_path=str(fn.relative_to(repo)),**{k:z.get(k) for k in [
                "model_id","gpu_model","num_gpus","max_num_seqs","num_request_repeats","request_rate","burstiness","max_concurrency"]}))
    csv(pd.DataFrame(metadata),TRANSFER/"local_arrival_metadata.csv")
    example=e[(e.model_id=="Qwen/Qwen3-14B")&(e.gpu_model=="H100")&(e.task=="gpqa")&
        (e.C_high==128)&(e.C_low==64)].iloc[0]
    qual=raw.loc[~raw.is_stable,"unstable_reason"].str.split(":").str[0].value_counts()
    qtxt="、".join(f"{k} {v} 条" for k,v in qual.items())
    lines=["# 固定部署变到达率的可辨识性", "", "**生产迁移状态为 `not_yet_validated`。**",
        "", f"对 {den['text_rows']} 条文本记录按相同 scan_group_id 枚举 {den['distinct_C_pairs']} 个不同 C 的点对。B、Q 同时以对称相对差 2|a−b|/(a+b) 筛查，5% 以内 {len(matches5)} 对、{matches5.scan_group_id.nunique()} 组，10% 以内 {len(e)} 对、{e.scan_group_id.nunique()} 组。两个阈值下两端都被官方标为稳定的分别有 {matches5.both_stable.sum()}、{e.both_stable.sum()} 对。宽松筛查中实测功率绝对差中位数为 {e.delta_P_abs_W.median():.1f} W，范围 {e.delta_P_abs_W.min():.1f}–{e.delta_P_abs_W.max():.1f} W。equivalence_evidence.csv 保留每一对的两端原始身份、绝对差、质量标记与窗口时长。",
        "", f"Qwen3-14B / H100 / GPQA 的 C=64 和 128 两点，B 为 {example.B_low:.2f}、{example.B_high:.2f}，Q 为 {example.Q_low:.4f}、{example.Q_high:.4f} req/s，P 为 {example.P_low:.1f}、{example.P_high:.1f} W，功率差 {example.delta_P_abs_W:.1f} W。较大 C 的填充率 {example.r_B_high:.2%}，被官方筛除。其独立功率时序在官方窗口内的瞬时功率 P10–P90 为 {timeline[1]['instant_p10_W']:.0f}–{timeline[1]['instant_p90_W']:.0f} W。该时间序列只含功率与时间戳；队列、实际到达率和运行段间的缓存状态无法从中辨别。",
        "",f"129 条未入主样本的记录原因为 {qtxt}。比较表保留 ITL、输出长度和重复次数；短窗口、重复策略改变及积压状态未测均可能影响表观功率接近程度。每个不同 C 即使 B/Q 接近，调度可用空间、prefill/decode 混合、KV 容量占用或运行时长仍可能有变化。这些属于有待检验的解释。",
        "",f"逐条核验的 Step 2 运行元数据中，{raw.meta_request_rate.astype(str).str.lower().eq('inf').sum()}/{len(raw)} 条配置 request_rate=inf，{raw.meta_max_concurrency.isna().sum()} 条客户端 max_concurrency 为空。相近 B、Q 的筛查全落在持续供给实验内，没有固定 C 下受控降低到达率的配对。",
        "", f"Step 1 本地保留 {len(metadata)} 个小样本元数据，{sum(str(m['request_rate']).lower()=='inf' for m in metadata)} 个记录 request_rate=inf。来源清单未保留批量时间线及 Prometheus。Step 8 另保留两个单次功率时序，P0065 的官方稳态窗口为 {timeline[0]['steady_s']:.1f} 秒，填充率 {timeline[0]['fill']:.2%}；H100 Qwen3-14B 的窗口为 {timeline[1]['steady_s']:.1f} 秒，填充率 {timeline[1]['fill']:.2%}。已核对本地表列，两者均缺少同步的 waiting/running、缓存、服务端流失和到达时间序列。证据涵盖稳态功率与相似 B/Q 的自然线索，无法识别固定 C 下单独改变请求供给的效果。",
        "", "## 最小新增实验（设计，未执行）","",
        "建议验证两种已有对照。第一组为 Llama-3.1-8B-Instruct / 1×H100 / LM Arena Chat / C_prod=256，属于任务 A 观察到的高位平台；第二组为 GPT-OSS-120B / 1×B200 / GPQA / C_prod=3072，属于峰后下降。按实际资源和数据授权在采集前确认名单。每组登记模型/引擎版本、TP/DP/EP、精度、GPU 数、实际生产 C、请求列表和采样设定。固定部署，先测模型加载待机功率，再测持续充分供应的 P_ref 与 Q_ref。保存测量窗口、功率积分和时钟同步信息。",
        "", "分别按参考 Q_ref 的 10%、25%、50%、75%、90% 生成开放到达率请求，独立记录充分供给参考。主批次用同一请求分布和随机到达过程；在预算允许时加 50% 的突发到达对照。每批轮换到达率顺序，采用至少三个独立到达随机种子，保留预热后的等长时间块；重复数与运行预算须在实验前确认。对每个时间块记录实际到达、接受、完成、丢弃和队列净变化，以及运行序列、功率、输出长度、ITL 和可用的 KV/调度状态。高于服务能力的队列增长段另列。",
        "", "在采集前约定有效稳态窗口和规划误差容忍度。可用预实验定足够长的观测窗口及累计请求数，随后冻结阈值，以功率块均值变化、完成/到达平衡及队列斜率共同验收；低负荷允许 B/C 低于 85%。同一工况用冻结的 g 和 Step 8 事前参考 W 给出预测，另用实测参考 W 分解修正误差，比较总 W、每 GPU W、相对误差与部署间一致性。供业主在采集前确认的一组规划标准为：逐部署按五档到达率等权，总 W 的 MAE ≤ 该部署实测 P_ref 的 10%，绝对平均偏差 ≤ 5%；每档必须有独立测量且接口可返回预测。另报未返回的档位、超差的单档与随机种子间差异。只有独立实测支持的负荷范围才能作为固定部署规划的验证域。",
        "", "机器证据见 05_transfer_validation/equivalence_evidence.csv、screening_denominators.json、local_timeline_evidence.csv 及 local_arrival_metadata.csv。"]
    (REPORT/"production_transfer_validation.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def views():
    pairs=pd.read_parquet(OUT/"normalized_pair_master.parquet")
    curves=pd.read_csv(OUT/"reference_curve_manifest.csv")
    plots(pairs)
    curve_report(pairs,curves)
    transfer_report()
