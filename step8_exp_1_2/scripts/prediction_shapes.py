"""Compare held-out response shapes at actual admissible points; no fitting or interpolation."""
import json

import numpy as np
import pandas as pd

from observed_curves import (ROOT,DATA,FIG,OUT,REPORT,SRC,META,INK,TEAL,RED,GOLD,
                             setup,savefig,csv,counts,binned,plt,PercentFormatter)

EVAL=ROOT/"04_evaluation"
SUPPORT_NAMES={"full":"Full paired support","L3_reference":"L3-eligible reference support"}
ORIGIN={"development":"Development OOF","confirmatory":"Historical confirmatory"}


def hierarchical_mean(d,y):
    """Mean within references, then groups, then models, then across models."""
    g=d.assign(y=np.asarray(y)).groupby(["model_id","scan_group_id","reference_curve_id"]).y.mean()
    return g.groupby(level=[0,1]).mean().groupby(level=0).mean().mean()


def level_plot(metrics,lock):
    winners=lock["level_winners"]
    groups=[]
    for support,levels in winners.items():
        for level,candidate in levels.items():
            s=metrics[(metrics.weighting=="hierarchical")&(metrics.support==support)&
                      (metrics.candidate_id==candidate)].copy()
            assert len(s)==2 and s.level.eq(level).all(), (support,level,candidate,len(s))
            groups.append(s)
    df=pd.concat(groups,ignore_index=True)
    csv(df,SRC/"model_comparison.csv")
    fig,axes=plt.subplots(2,2,figsize=(12,7.8),layout="constrained")
    for row,support in enumerate(("full","L3_reference")):
        frame=df[df.support==support]
        n=frame.groupby("split").n_pairs.first()
        levels=sorted(frame.level.unique()); ys=np.arange(len(levels))
        labels=[f"{b}   {frame.loc[frame.level.eq(b),'algorithm'].iloc[0].replace('extra_trees','ExtraTrees')}" for b in levels]
        scope=SUPPORT_NAMES[support]
        for ax,metric,unit in zip(axes[row],["k_MAE_pp","W_MAE"],["k MAE (percentage points)","GPU total power MAE (W)"]):
            for split,marker,color,off in [("development","o",TEAL,-.09),("confirmatory","D",GOLD,.09)]:
                sub=frame[frame.split==split].set_index("level").loc[levels]
                ax.scatter(sub[metric],ys+off,color=color,marker=marker,s=45,label=ORIGIN[split])
                for y,v in zip(ys,sub[metric]):
                    ax.annotate(f"{v:.1f}",(v,y+off),xytext=(6,-2),textcoords="offset points",fontsize=8,color=color)
            ax.set_yticks(ys,labels);ax.invert_yaxis()
            ax.set_xlim(0,max(1.2*frame[metric].max(),1))
            ax.set_xlabel(unit)
            ax.set_title(f"{scope}  ·  {n['development']} OOF / {n['confirmatory']} held-out pairs",fontsize=10)
    axes[0,0].legend(fontsize=8,loc="best")
    fig.suptitle("Error by information level\nPer-level candidates locked on development data. Power is recovered with measured reference watts.",fontsize=13)
    savefig(fig,"level_comparison")


def error_slices(pred):
    slices=[]; by_plot=[]
    for split,g in pred.groupby("split"):
        g=g.assign(rho_bin=binned(g.rho_request))
        for dim in ["model_id","rho_bin","above_reference","near_rho_pair_member","near_rho_curve","observed_drop_curve","C_ref"]:
            for value,z in g.groupby(dim,observed=True):
                row=dict(split=split,dimension=dim,value=str(value),**counts(z),
                    k_MAE_pp=100*hierarchical_mean(z,abs(z.k_hat-z.k_power)),
                    k_Bias_pp=100*hierarchical_mean(z,z.k_hat-z.k_power),
                    W_MAE=hierarchical_mean(z,abs(z.P_hat_independent_W-z.P_point_total_W)),
                    pair_abs_k_error_median_pp=100*abs(z.k_hat-z.k_power).median(),
                    pair_abs_k_error_P90_pp=100*abs(z.k_hat-z.k_power).quantile(.9))
                slices.append(row)
                if dim=="rho_bin":
                    by_plot.append(row)
    result=pd.DataFrame(slices)
    csv(result,EVAL/"shape_error_slices.csv")
    return pd.DataFrame(by_plot)


def locked_scatter(pred,bin_scores,primary):
    df=pred[META+["k_hat","P_hat_independent_W","candidate_id","support","prediction_source"]].copy()
    csv(df,SRC/"locked_scatter.csv")
    csv(bin_scores,SRC/"locked_error_by_load.csv")
    fig,axs=plt.subplots(1,3,figsize=(14,4.8),layout="constrained",width_ratios=[1,1,1.35])
    lo=.05*np.floor(min(pred.k_power.min(),pred.k_hat.min())/.05)-.03
    hi=.05*np.ceil(max(pred.k_power.max(),pred.k_hat.max())/.05)+.03
    for ax,split in zip(axs[:2],["development","confirmatory"]):
        g=pred[pred.split==split]
        ax.scatter(g.k_power,g.k_hat,color=TEAL if split=="development" else GOLD,s=12,alpha=.44,edgecolors="none")
        ax.plot([lo,hi],[lo,hi],ls="--",c=INK,lw=1,label="1:1")
        ax.set(xlim=(lo,hi),ylim=(lo,hi),aspect="equal",xlabel="Measured k",ylabel="Predicted k")
        ax.xaxis.set_major_formatter(PercentFormatter(1,decimals=0))
        ax.yaxis.set_major_formatter(PercentFormatter(1,decimals=0))
        ax.set_title(f"{ORIGIN[split]}  ·  {len(g):,} pairs",fontsize=10)
    ax=axs[-1]; bins=list(bin_scores[bin_scores.split=="development"].value)
    for split,color,marker,off in [("development",TEAL,"o",-.08),("confirmatory",GOLD,"D",.08)]:
        rows=bin_scores[bin_scores.split==split].set_index("value").loc[bins]
        ax.scatter(np.arange(len(bins))+off,rows.k_MAE_pp,s=40,color=color,marker=marker,label=ORIGIN[split])
    ax.set_xticks(range(len(bins)),bins,rotation=28,ha="right")
    ax.set_xlabel("Relative request throughput, ρ");ax.set_ylabel("Hierarchical k MAE (pp)")
    ax.set_title("Error within each load bin",fontsize=10);ax.legend(fontsize=8)
    ax.set_ylim(bottom=0)
    fig.suptitle(f"{primary}   |   Held-out predictions on full support",fontsize=14)
    savefig(fig,"locked_predictions")


def direction(step):
    return np.where(step>.02,"rise",np.where(step<-.02,"fall","near-flat"))


def shape_tables(p):
    refs=[]; segments=[]
    for cid,frame in p.groupby("reference_curve_id"):
        g=frame.sort_values("C_point")
        t=g.k_power.to_numpy(); f=g.k_hat.to_numpy(); stations=g.C_point.to_numpy()
        r=g.iloc[0]; nt=len(g)
        peak=np.flatnonzero(t==t.max()); hat_peak=np.flatnonzero(f==f.max())
        truth,est=direction(np.diff(t)),direction(np.diff(f))
        if nt>=4 and g.rho_request.nunique()>=4:
            for i,(true,estimated) in enumerate(zip(truth,est)):
                segments.append(dict(split=r.split,reference_curve_id=cid,model_id=r.model_id,
                                      scan_group_id=r.scan_group_id,from_pair=g.pair_id.iloc[i],
                                      to_pair=g.pair_id.iloc[i+1],C_from=stations[i],C_to=stations[i+1],
                                      true_step_k=t[i+1]-t[i],predicted_step_k=f[i+1]-f[i],
                                      observed_direction=true,predicted_direction=estimated,agree=true==estimated))
        # Equal maxima use the earliest C for displacement, with ties exposed separately.
        j,h=peak[0],hat_peak[0]
        refs.append(dict(reference_curve_id=cid,scan_group_id=r.scan_group_id,model_id=r.model_id,
            split=r.split,C_ref=r.C_ref,n_nonself=nt,n_rho=g.rho_request.nunique(),
            eligible_shape=nt>=4 and g.rho_request.nunique()>=4,
            k_peak=t.max(),predicted_k_peak=f.max(),peak_height_error_pp=100*(f.max()-t.max()),
            peak_C=stations[j],predicted_peak_C=stations[h],n_predicted_peak_ties=len(hat_peak),
            peak_rho=g.rho_request.iloc[j],predicted_peak_rho=g.rho_request.iloc[h],
            peak_location_matches_first=bool(stations[j]==stations[h]),
            peak_location_matches_any=bool(np.intersect1d(peak,hat_peak).size),
            peak_rho_abs_error_pp=100*abs(g.rho_request.iloc[j]-g.rho_request.iloc[h]),
            observed_tail_drop_pp=100*(t.max()-t[-1]),predicted_tail_drop_pp=100*(f.max()-f[-1]),
            observed_drop=t.max()-t[-1]>=.05,predicted_drop=f.max()-f[-1]>=.05,
            n_segments=max(nt-1,0),n_rise=(truth=="rise").sum(),n_fall=(truth=="fall").sum(),
            n_flat=(truth=="near-flat").sum(),n_rho_reversals=(np.diff(g.rho_request)<0).sum(),
            above_reference_points=(t>1).sum(),predicted_above_reference_points=(f>1).sum(),
            curve_k_MAE_pp=100*np.mean(abs(f-t)),curve_W_MAE=np.mean(abs(g.P_hat_independent_W-g.P_point_total_W))))
    ref=pd.DataFrame(refs)
    seg=pd.DataFrame(segments)
    csv(ref,EVAL/"curve_shape_diagnostics.csv");csv(seg,EVAL/"adjacent_step_predictions.csv")
    return ref,seg


def near_cases(p,anchors):
    near=pd.read_csv(OUT/"close_rho_cases.csv").copy()
    k=pd.concat([p.set_index("pair_id").k_hat,anchors.set_index("pair_id").k_power],verify_integrity=True)
    near["k_hat_a"]=near.pair_a.map(k)
    near["k_hat_b"]=near.pair_b.map(k)
    assert near[["k_hat_a","k_hat_b"]].notna().all().all()
    near["predicted_abs_gap_pp"]=100*abs(near.k_hat_b-near.k_hat_a)
    near["observed_abs_gap_pp"]=100*near.delta_k_abs
    near["predicted_signed_gap_pp"]=100*(near.k_hat_b-near.k_hat_a)
    near["same_direction"]=np.sign(near.k_b-near.k_a)==np.sign(near.k_hat_b-near.k_hat_a)
    csv(near,EVAL/"near_rho_prediction_cases.csv")
    return near


def choose_examples(ref):
    s=ref[ref.eligible_shape]
    normal=s[(s.split=="development")&(s.above_reference_points==0)&(s.n_fall==0)&(s.n_rise>=2)]
    ordered=normal.sort_values(["curve_k_MAE_pp","reference_curve_id"])
    first=ordered.iloc[(len(ordered)-1)//2].reference_curve_id
    unusual=s[(s.split=="development")&(s.n_fall>0)&(s.n_rise>0)&(s.above_reference_points>0)]
    second=unusual.sort_values(["k_peak","reference_curve_id"],ascending=[False,True]).iloc[0].reference_curve_id
    third=s[s.split=="confirmatory"].sort_values(["curve_k_MAE_pp","reference_curve_id"],ascending=[False,True]).iloc[0].reference_curve_id
    return {"typical":first,"above_reference":second,"high_error":third}


def examples_plot(p,a,ref):
    chunks=[]; index=[]
    titles={"typical":"Growth and near-flat response","above_reference":"Above-reference response and reversal",
            "high_error":"Highest curve MAE among historical confirmatory references with ≥4 distinct load points"}
    for name,cid in choose_examples(ref).items():
        g=p[p.reference_curve_id==cid].sort_values("C_point")
        r=g.iloc[0]; anchor=a[a.reference_curve_id==cid].iloc[0]
        scope=ORIGIN[r.split]
        caption=f"{r.model_id}   ·   {r.gpu_count} × {r.gpu_model}   ·   {r.task}   ·   Cref {int(r.C_ref)}"
        meta=f"{scope}  |  {r.candidate_id}  |  measured reference: {r.P_ref_total_W:,.1f} W and {r.Q_ref:.3f} estimated req/s"
        fig,axes=plt.subplots(1,2,figsize=(11.5,4.9),layout="constrained")
        for ax,truth,estimated,ylabel,refval in zip(axes,["k_power","P_point_total_W"],
               ["k_hat","P_hat_independent_W"],["GPU power relative to reference","Measured-reference GPU power (W)"],
               [1.,r.P_ref_total_W]):
            ax.plot(g.rho_request,g[truth],"o-",lw=1.55,ms=5,color=INK,label="Observed points")
            ax.plot(g.rho_request,g[estimated],"s--",lw=1.3,ms=4,color=TEAL,label="Held-out prediction")
            ax.scatter([1],[refval],facecolors="white",edgecolors=GOLD,marker="D",s=70,linewidths=1.5,label="Reference")
            ax.axhline(refval,ls=":",lw=.85,color=GOLD)
            ax.set(xlabel="Relative request throughput, ρ",ylabel=ylabel,xlim=(0,1.06))
            ax.xaxis.set_major_formatter(PercentFormatter(1,decimals=0))
        axes[0].yaxis.set_major_formatter(PercentFormatter(1,decimals=0))
        axes[1].legend(loc="best",fontsize=8)
        fig.suptitle(titles[name]+"\n"+caption+"\n"+meta,fontsize=11)
        savefig(fig,f"case_{name}")
        case=g[META+["candidate_id","k_hat","P_hat_independent_W","prediction_source"]].copy()
        anc=anchor[META].to_frame().T
        anc["candidate_id"]=r.candidate_id
        anc["prediction_source"]="backlogged_reference_definition"
        anc["k_hat"]=1.;anc["P_hat_independent_W"]=r.P_ref_total_W
        chunks.append(pd.concat([case,anc],ignore_index=True).assign(example=name))
        index.append(dict(example=name,reference_curve_id=cid,model_id=r.model_id,gpu_count=r.gpu_count,
               gpu_model=r.gpu_model,task=r.task,C_ref=r.C_ref,P_ref_total_W=r.P_ref_total_W,Q_ref=r.Q_ref,
               prediction_source=scope,split=r.split,n_nonself=len(g),candidate_id=r.candidate_id,
               k_MAE_pp=100*(g.k_hat-g.k_power).abs().mean(),
               W_MAE=(g.P_hat_independent_W-g.P_point_total_W).abs().mean(),figure=f"figures/case_{name}.png"))
    ex=pd.concat(chunks,ignore_index=True)
    index=pd.DataFrame(index)
    csv(ex,SRC/"prediction_examples.csv");csv(index,SRC/"example_index.csv")
    return index,ex


def summary(p,refs,seg,near):
    rows=[]
    for split,g in p.groupby("split"):
        eligible=refs[(refs.split==split)&refs.eligible_shape]
        decline=eligible[eligible.observed_drop]
        stair=seg[seg.split==split]
        close=near[near.split==split]
        overs=g[g.k_power>1]; detected=overs.k_hat>1
        rows.append(dict(split=split,**counts(g),n_above_one=len(overs),pred_above_one=g.k_hat.gt(1).sum(),
             above_one_captured=detected.sum(),above_one_missed=(~detected).sum(),
             above_one_k_MAE_pp=100*hierarchical_mean(overs,abs(overs.k_hat-overs.k_power)),
             remaining_k_MAE_pp=100*hierarchical_mean(g[g.k_power<=1],abs(g[g.k_power<=1].k_hat-g[g.k_power<=1].k_power)),
             n_shape_curves=len(eligible),n_shape_models=eligible.model_id.nunique(),
             obs_peak_C_found=eligible.peak_location_matches_first.sum(),
             n_peak_prediction_ties=eligible.n_predicted_peak_ties.gt(1).sum(),
             median_abs_peak_height_pp=eligible.peak_height_error_pp.abs().median(),
             median_abs_peak_rho_pp=eligible.peak_rho_abs_error_pp.median(),n_measured_drop=len(decline),
             n_detected_drop=decline.predicted_drop.sum(),n_predicted_drop=eligible.predicted_drop.sum(),
             n_false_drop=(eligible.predicted_drop&~eligible.observed_drop).sum(),
             n_adjacent_steps=len(stair),n_same_direction=stair.agree.sum(),n_near_cases=len(close),
             n_near_cases_including_anchor=close.includes_anchor.sum(),
             near_median_true_gap_pp=close.observed_abs_gap_pp.median(),
             near_median_est_gap_pp=close.predicted_abs_gap_pp.median()))
    df=pd.DataFrame(rows)
    csv(df,EVAL/"shape_summary.csv")
    confusion=seg.groupby(["split","observed_direction","predicted_direction"],as_index=False).size()
    csv(confusion,EVAL/"adjacent_direction_counts.csv")
    return df


def make_reports(p,summary_df,index,ex,slices,primary):
    lines=["# 独立预测的曲线形态与误差","",
        f"主候选 `{primary}` 的开发结果采用按具体模型隔离的五折 OOF，确认结果取开发锁定后的一次历史保留模型评价。每个预测对应真实非自配对。绝对预测功率使用同一个参考的实测稳态 GPU 总功率乘以预测 k。","",
        "| 集合 | 全部配对 | 实测 k>1 | 预测 k>1 | 实测 k>1 且预测 k>1 | k>1 子集 MAE（pp） | k≤1 子集 MAE（pp） |",
        "|---|---:|---:|---:|---:|---:|---:|"]
    for r in summary_df.itertuples():
        lines.append(f"| {r.split} | {r.n_pairs} | {r.n_above_one} | {r.pred_above_one} | {r.above_one_captured} | {r.above_one_k_MAE_pp:.2f} | {r.remaining_k_MAE_pp:.2f} |")
    bin_rows=slices[slices.split=="confirmatory"].set_index("value")
    worst_bin=bin_rows.k_MAE_pp.idxmax()
    lower=bin_rows.loc[worst_bin]
    lines+=["","两个 k 子集均重新进行四级等权。命中数按配对计数。切片包含不同部署和具体模型，误差差异仅描述这批实验。",
        "",f"历史确认误差最大的需求区间是 {worst_bin}，{int(lower.n_pairs)} 对的 k MAE 为 {lower.k_MAE_pp:.2f} pp，使用实测参考功率恢复后的 MAE 为 {lower.W_MAE:.1f} W。同一模型在低负荷与接近参考点时的预测能力不可仅由总体 MAE 推断。","",
        "![信息层级比较](../figures/level_comparison.png)","",
        "层级图分别在全支持与 L3 参考支持上比较。每层算法已在开发数据锁定。同支持不同算法的得分可回答部署方案的表现，特征增益仍应核对同算法匹配结果。",
        "","![主候选预测与误差分箱](../figures/locked_predictions.png)","","## 峰值与下降","",
        "形态比较要求同一参考至少有四个不同 ρ 的非自配对点，按 C 递增顺序排列。只比较这些测点中的峰值。自参考锚点单独画出，以免将已知边界计作峰值预测成功。若预测有并列峰，峰位取最早 C，另存并列数及任一峰重合标记。末端指最大合规目标 C；末端较峰值回落 ≥5 个 k 百分点标为下降。相邻 k 增加超过 2 个百分点判为升高，减少超过 2 个百分点判为下降，其余归为局部近平台。相邻步及参考均有共享原始运行，以下为描述性计数。",
        "", "| 集合 | 可判参考 | 首个峰位 C 一致 | 峰高绝对误差中位（pp） | 峰位 ρ 绝对差中位（pp） | 实测下降 / 正确检出 / 误报 | 相邻方向一致 / 步数 |",
        "|---|---:|---:|---:|---:|---|---|"]
    for r in summary_df.itertuples():
        lines.append(f"| {r.split} | {r.n_shape_curves} | {r.obs_peak_C_found} | {r.median_abs_peak_height_pp:.2f} | {r.median_abs_peak_rho_pp:.2f} | {r.n_measured_drop} / {r.n_detected_drop} / {r.n_false_drop} | {r.n_same_direction} / {r.n_adjacent_steps} |")
    lines+=["","上述统计只能评价离散点域中的峰位与下降；相邻两个 C 之间的形态没有额外测量。逐参考见 curve_shape_diagnostics.csv，逐步方向及三分类交叉计数见 adjacent_step_predictions.csv 和 adjacent_direction_counts.csv。","",
            "## 相近需求与大误差案例",""]
    for r in summary_df.itertuples():
        anchored=int(r.n_near_cases_including_anchor)
        lines.append(f"- {r.split} 在本阶段观测曲线中有 {r.n_near_cases} 对点满足 |Δρ|≤0.02 且 |Δk|≥0.05，其中 {anchored} 对包含锚点。实测绝对功率比差中位为 {r.near_median_true_gap_pp:.2f} pp，同一对点的预测绝对差中位为 {r.near_median_est_gap_pp:.2f} pp。涉及锚点的预测采用显式定义 k=1，逐对见 near_rho_prediction_cases.csv。")
    lines+=["","常规案例从具备至少两个实测明显上升步、无明显下降且 k≤1 的开发曲线中按该参考 MAE 取中位；超参考例取开发集中既升又降的曲线中实测 k 最大者。反例取历史确认中满足点数条件且曲线 MAE 最大者。三者均使用实测点坐标，无网格插值。",""]
    for r in index.itertuples():
        g=ex[(ex.example==r.example)&(~ex.is_reference_anchor.astype(bool))].copy()
        e=g.loc[(g.k_hat-g.k_power).astype(float).abs().idxmax()]
        lines+=[f"### {r.reference_curve_id} · {r.model_id}","",
            f"{r.gpu_count}×{r.gpu_model}，{r.task}，C_ref={r.C_ref}，实测 P_ref={r.P_ref_total_W:.1f} W、Q_ref={r.Q_ref:.3f} req/s。{r.prediction_source} 的 {r.n_nonself} 个目标点上，k MAE 为 {r.k_MAE_pp:.2f} pp，W MAE 为 {r.W_MAE:.1f} W。偏差最大的目标点 C={e.C_point}、ρ={e.rho_request:.2%}，实测 k={e.k_power:.2%}、预测 k={e.k_hat:.2%}，实测 P={e.P_point_total_W:.1f} W、预测 P={e.P_hat_independent_W:.1f} W。","",
            f"![{r.reference_curve_id}相对功率与绝对功率](../{r.figure})",""]
    lines+=["案例的逐点实测与预测见 figures/source_data/prediction_examples.csv。逐模型、需求区间、参考并发、歧义点与回落曲线的层级等权误差见 04_evaluation/shape_error_slices.csv。真实固定部署开放到达率的迁移状态为 `not_yet_validated`。"]
    (REPORT/"prediction_shapes.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def main():
    setup()
    lock=json.loads((ROOT/"03_modeling/candidate_lock.json").read_text(encoding="utf-8-sig"))
    metrics=pd.read_csv(EVAL/"metrics.csv")
    level_plot(metrics,lock)
    primary=lock["primary"]
    p=pd.read_parquet(EVAL/"predictions.parquet",filters=[("support","==","full"),("candidate_id","==",primary)]).copy()
    anchors=pd.read_parquet(DATA/"reference_anchors.parquet")
    assert p.pair_id.is_unique and not p.is_reference_anchor.any()
    np.testing.assert_allclose(p.P_ref_total_W*p.k_hat,p.P_hat_independent_W)
    p["prediction_source"]=p.split.map(ORIGIN)
    refs,seg=shape_tables(p)
    near=near_cases(p,anchors)
    p["near_rho_pair_member"]=p.pair_id.isin(set(near.pair_a)|set(near.pair_b))
    p["near_rho_curve"]=p.reference_curve_id.isin(near.reference_curve_id)
    p["above_reference"]=p.k_power>1
    p["observed_drop_curve"]=p.reference_curve_id.map(refs.set_index("reference_curve_id").apply(
                      lambda r: "insufficient_points" if not r.eligible_shape else "drop" if r.observed_drop else "no_material_drop",axis=1))
    slices=error_slices(p)
    locked_scatter(p,slices,primary)
    summary_df=summary(p,refs,seg,near)
    index,ex=examples_plot(p,anchors,refs)
    make_reports(p,summary_df,index,ex,slices,primary)


if __name__=="__main__":
    main()
