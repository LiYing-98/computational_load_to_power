"""Summarize only the phase 1.2 admissible pairs and their separate reference anchors."""
import itertools
import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "01_data"
OUT = ROOT / "02_curve_analysis"
FIG = ROOT / "figures"
SRC = FIG / "source_data"
REPORT = ROOT / "reports"
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".runtime" / "mpl_curves"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

BINS = [0,.1,.25,.5,.75,.9,1]
BIN_NAMES = ["0–10%", "10–25%", "25–50%", "50–75%", "75–90%", "90–100%"]
META = ["pair_id","reference_curve_id","scan_group_id","split","model_id","gpu_model","gpu_count","task",
        "ref_paper_row_id","point_paper_row_id","C_ref","C_point","Q_ref","Q_point",
        "P_ref_total_W","P_point_total_W","rho_request","k_power","is_reference_anchor","outer_fold"]
TEAL, INK, GOLD, RED = "#137d79", "#18394e", "#b05a1f", "#b53d44"


def read_pairs():
    p=pd.read_parquet(DATA/"pair_master.parquet")
    a=pd.read_parquet(DATA/"reference_anchors.parquet")
    assert (p.C_point<p.C_ref).all() and p.rho_request.between(0,1,inclusive="neither").all()
    assert a.is_reference_anchor.all() and len(a)==a.reference_curve_id.nunique()
    return p,a


def csv(df,path):
    path.parent.mkdir(exist_ok=True,parents=True)
    df.to_csv(path,index=False,encoding="utf-8-sig")


def binned(rho):
    return pd.cut(rho,bins=BINS,labels=BIN_NAMES)


def counts(g):
    return dict(n_pairs=len(g),n_references=g.reference_curve_id.nunique(),
                n_groups=g.scan_group_id.nunique(),n_models=g.model_id.nunique(),
                n_runs=len(set(g.point_paper_row_id)|set(g.ref_paper_row_id)))


def setup():
    for d in (OUT,FIG,SRC,REPORT):
        d.mkdir(exist_ok=True,parents=True)
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"axes.grid":True,
        "axes.axisbelow":True,"grid.color":"#dce2e6","grid.alpha":.75,
        "axes.spines.top":False,"axes.spines.right":False,"figure.facecolor":"white",
        "axes.titlelocation":"left","legend.frameon":False,"svg.fonttype":"none",
        "svg.hashsalt":"step8-exp-1-2"})


def savefig(fig,stem):
    for ext in ("png","svg"):
        metadata={"Date":None} if ext=="svg" else {}
        fig.savefig(FIG/f"{stem}.{ext}",dpi=150,bbox_inches="tight",metadata=metadata)
    plt.close(fig)


def observed_stats(p,anchors):
    support=[]
    p=p.assign(rho_bin=binned(p.rho_request))
    for split,g in [("all",p),*p.groupby("split")]:
        for b,sub in g.groupby("rho_bin",observed=True):
            support.append(dict(split=split,rho_bin=b,**counts(sub),k_median=sub.k_power.median(),
                k_p10=sub.k_power.quantile(.1),k_p90=sub.k_power.quantile(.9),
                rho_median=sub.rho_request.median(),k_above_one=sub.k_power.gt(1).sum()))
    support=pd.DataFrame(support)
    csv(support,OUT/"k_distribution_by_load.csv")
    cond=[]
    for col in ("C_ref","architecture","gpu_model","gpu_count","task"):
        for (split,b,val),g in p.groupby(["split","rho_bin",col],observed=True):
            cond.append(dict(split=split,rho_bin=b,dimension=col,value=val,**counts(g),
                             k_median=g.k_power.median(),k_p10=g.k_power.quantile(.1),k_p90=g.k_power.quantile(.9)))
    csv(pd.DataFrame(cond),OUT/"conditional_k_distribution.csv")
    refs, near = [], []
    for cid,g in pd.concat([p[META],anchors[META]]).groupby("reference_curve_id"):
        g=g.sort_values("C_point")
        ref=g.iloc[-1]
        assert ref.is_reference_anchor
        k=g.k_power.to_numpy(); rho=g.rho_request.to_numpy()
        closest=[]
        for a,b in itertools.combinations(g.itertuples(),2):
            dr=abs(a.rho_request-b.rho_request); dk=abs(a.k_power-b.k_power)
            if dr<=.02 and dk>=.05:
                case=dict(reference_curve_id=cid,split=ref.split,scan_group_id=ref.scan_group_id,model_id=ref.model_id,
                    C_ref=ref.C_ref,pair_a=a.pair_id,pair_b=b.pair_id,includes_anchor=b.is_reference_anchor,
                    C_a=a.C_point,C_b=b.C_point,rho_a=a.rho_request,rho_b=b.rho_request,
                    k_a=a.k_power,k_b=b.k_power,delta_rho_abs=dr,delta_k_abs=dk)
                near.append(case);closest.append(case)
        refs.append(dict(reference_curve_id=cid,model_id=ref.model_id,split=ref.split,scan_group_id=ref.scan_group_id,
                    gpu_model=ref.gpu_model,gpu_count=ref.gpu_count,task=ref.task,C_ref=ref.C_ref,
                    n_nonself=len(g)-1,n_observed_points=len(g),
                    n_rho_reversals=(np.diff(rho)<0).sum(),n_k_rises_gt_2pp=(np.diff(k)>.02).sum(),
                    n_k_declines_gt_2pp=(np.diff(k)<-.02).sum(),n_k_adjacent_within_2pp=(np.abs(np.diff(k))<=.02).sum(),
                    k_max_including_anchor=k.max(),k_min_including_anchor=k.min(),
                    n_above_reference=(k>1).sum(),n_close_rho_different_k=len(closest),
                    close_rho_max_dk=max((r["delta_k_abs"] for r in closest),default=0.)))
    curve=pd.DataFrame(refs)
    near=pd.DataFrame(near)
    csv(curve,OUT/"observed_curve_summary.csv");csv(near,OUT/"close_rho_cases.csv")
    return support,curve,near


def display_context(g):
    r=g.iloc[0]
    return (f"{r.model_id.split('/')[-1]}\n{r.gpu_count} × {r.gpu_model}   ·   {r.task}   ·   "
            f"Cref {int(r.C_ref)}   ·   {r.split.title()}")


def choose_observed(p,curve):
    dev=curve[(curve.split=="development") & (curve.n_nonself>=4)]
    regular=dev[(dev.n_k_declines_gt_2pp==0)&(dev.n_above_reference==0)]
    # Select long monotone/flat, strong overshoot, and near-rho ambiguity; break ties by stable ID.
    first=regular.sort_values(["n_nonself","reference_curve_id"],ascending=[False,True]).iloc[0].reference_curve_id
    over=dev[dev.reference_curve_id!=first].sort_values(["k_max_including_anchor","reference_curve_id"],ascending=[False,True]).iloc[0].reference_curve_id
    close=dev[~dev.reference_curve_id.isin([first,over])].sort_values(["close_rho_max_dk","reference_curve_id"],ascending=[False,True]).iloc[0].reference_curve_id
    return {"Growth / near-flat":first,"Above reference":over,"Similar throughput":close}


def observed_plot(p,a,support,curve):
    fig,axes=plt.subplots(2,2,figsize=(12.2,8.3),layout="constrained")
    ax=axes.flat[0]
    sc=p[META].copy()
    csv(sc,SRC/"observed_distribution.csv")
    ax.scatter(p.rho_request,p.k_power,s=9,color="#82a4aa",alpha=.24,edgecolors="none",label="Observed pair")
    h=support[support.split=="all"].sort_values("rho_median")
    ax.errorbar(h.rho_median,h.k_median,yerr=[h.k_median-h.k_p10,h.k_p90-h.k_median],fmt="o",
        color=INK,capsize=4,lw=2,label="Bin median and P10–P90")
    ax.set_title("All admissible pairs",fontweight="bold")
    ax.legend(fontsize=9)
    ex=[]
    for ax,(label,cid) in zip(list(axes.flat)[1:],choose_observed(p,curve).items()):
        g=pd.concat([p[p.reference_curve_id==cid],a[a.reference_curve_id==cid]]).sort_values("C_point")
        ex.append(g[META].assign(example=label))
        ax.plot(g.rho_request,g.k_power,color=TEAL,marker="o",ms=4.5,lw=1.5)
        ax.set_title(label,fontweight="bold",pad=40)
        ax.text(0,1.02,display_context(g),transform=ax.transAxes,fontsize=8.8,va="bottom")
    for ax in axes.flat:
        ax.scatter([1],[1],s=70,marker="D",facecolors="white",edgecolors=GOLD,zorder=4,linewidths=1.5)
        ax.axhline(1,ls="--",lw=.9,color=GOLD)
        ax.xaxis.set_major_formatter(PercentFormatter(1,decimals=0))
        ax.yaxis.set_major_formatter(PercentFormatter(1,decimals=0))
        ax.set_xlim(0,1.04)
        ax.set_xlabel("Relative request throughput, ρ");ax.set_ylabel("Relative GPU power, k")
    csv(pd.concat(ex),SRC/"observed_examples.csv")
    fig.suptitle("Measured response in concurrency scans\nLines follow increasing concurrency. The diamond marks the separately observed reference.",fontsize=14)
    savefig(fig,"observed_curves")


def report(p,support,curve,near):
    bins_all=support[support.split=="all"]
    dev=curve[(curve.split=="development")&(curve.n_nonself>0)]
    d=p[p.split=="development"]
    band=d[d.rho_request.between(.5,.75,inclusive="right")]
    med=band.groupby("gpu_model").k_power.median()
    ex=choose_observed(p,curve)
    text=["# 参考吞吐量以下的相对功率观测", "",
        f"实测 {len(p):,} 个合规非自配对的相对吞吐量 ρ 为 {p.rho_request.min():.2%}–{p.rho_request.max():.2%}。其中 {p.k_power.gt(1).sum()} 对在吞吐量较低时仍比参考配置消耗更高的稳态平均功率（{p.k_power.gt(1).mean():.2%}）。每个功率比均使用两个以 W 为单位的实测总 GPU 平均功率相除。", "",
        "| ρ | 配对 | 有效参考 | 组 | 模型 | 两端去重运行 | k 中位数 | k P10–P90 | k>1 配对 |",
        "|---|---:|---:|---:|---:|---:|---:|---|---:|"]
    for r in bins_all.itertuples():
        text.append(f"| {r.rho_bin} | {r.n_pairs} | {r.n_references} | {r.n_groups} | {r.n_models} | {r.n_runs} | {r.k_median:.1%} | {r.k_p10:.1%}–{r.k_p90:.1%} | {r.k_above_one} |")
    text+=["", "区间左开右闭，端点 1 的自参考另存。表内分位按原始配对等权，分母按各区间去重；一条曲线或模型可跨多个区间。后续主要预测误差按模型、组、参考、配对分层等权。","",
        f"开发集 {len(d):,} 对的六箱 k 中位数从 {support.query('split==\"development\"').iloc[0].k_median:.1%} 上升至 {support.query('split==\"development\"').iloc[-1].k_median:.1%}，支持检验只用 ρ 的 B1。50–75% 区间的 B200 配对中位数为 {med['B200']:.1%}，H100 为 {med['H100']:.1%}。在相同需求箱内，卡型、参考并发、架构和任务的分布差异促成 B2–B5 的同支持比较。这些差异包含条件构成效应，无法给出单一配置变量的因果作用。各配置分子分母见 conditional_k_distribution.csv。","",
        f"按 C 递增连接每条合规曲线及其独立锚点。在 {len(dev)} 个开发集有效参考中，{dev.n_rho_reversals.gt(0).sum()} 条出现吞吐量回折，{dev.n_close_rho_different_k.gt(0).sum()} 条含相近的 ρ 和相差至少 5 个百分点的 k（|Δρ|≤0.02）。该筛查使用同参考的两个不同 C，包含与锚点比较。不同 ρ 的邻近点仅指示需求单变量辨识的困难。相邻 k 差值高于 2 个百分点、低于 −2 个百分点、其余分别记为明显升高、明显下降和局部近平台。全部判据按本阶段数据重算。","",
        "![相对需求与功率观测](../figures/observed_curves.png)","",
        "代表曲线只根据开发集观测选择，要求至少四个非自配对点。常规例取无明显下降且 k≤1 的最长曲线，超参考例取 k 最大者，邻近吞吐量例取其余曲线中符合上述接近条件且 k 差最大者。并列按 reference_curve_id 排序。三个参考依次为 "+"、".join(ex.values())+"。逐点实测 P/Q、C 与身份见 figures/source_data/observed_examples.csv。"]
    (REPORT/"curve_analysis.md").write_text("\n".join(text)+"\n",encoding="utf-8")


def main():
    setup()
    p,a=read_pairs()
    support,curve,near=observed_stats(p,a)
    observed_plot(p,a,support,curve)
    report(p,support,curve,near)


if __name__=="__main__":
    main()
