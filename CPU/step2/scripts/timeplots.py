"""Task D real-measurement atlas, regenerated from authorized event windows only."""
from __future__ import annotations
from functools import lru_cache
import os
from pathlib import Path

from temporal import ROOT, DATA, OUT, PROFILES, SCALE_ORDER, PROTOCOL, digest, windows, raw_path, EPS, quantiles, MIN_BINS
os.environ["MPLCONFIGDIR"]=str(OUT/".mplcache")
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator, ScalarFormatter, PercentFormatter
from matplotlib import font_manager
import pandas as pd
import numpy as np


FIG=ROOT/"figures/temporal"
SCRIPT=Path(__file__).resolve()
NAVY="#123351"
BLUE="#245D9F"
GREEN="#00786F"
ORANGE="#BD511D"
PLUM="#7C4491"
GRAY="#546779"
GREY_LIGHT="#EBF0F3"
RED="#B32F4A"
FAMILIES={"rate":"在线固定时长","finite":"在线有限请求","offline":"离线推理"}
NAME={"startup":"服务启动等待","steady_candidate":"协议内段 180 s","inference_active":"执行窗口",
      "interior_80pct":"执行内段 80%","entire_observed":"完整外层窗口"}
RULES={"low":"低配置","middle":"中位配置","high":"高配置","repeat_first":"重复一","repeat_second":"重复二",
       "special_or_unresolved_coordinate":"特殊配置","startup":"启动","high_cv":"CV 最高","low_cv":"CV 最低",
       "max_ramp":"最大爬坡","max_span":"最大极差"}
BANNER="NLR Kestrel    /    RAPL 0+1 代理    /    NVML 4×H100"
TICKS=["原始","1 s","5 s","10 s","30 s","60 s"]
PLOT_INDEX=[]


def configure():
    FIG.mkdir(exist_ok=True,parents=True)
    font=next((n for n in ["Microsoft YaHei","Noto Sans CJK SC","SimHei"] if n in font_manager.get_font_names()),None)
    if not font:
        raise RuntimeError("Install a CJK font")
    mpl.rcParams.update({"font.family":font,"svg.hashsalt":"cpu-d","axes.spines.top":False,
                         "axes.spines.right":False,"axes.spines.left":False,"axes.edgecolor":"#BED0DC",
                         "text.color":NAVY,"font.size":10.3,"axes.labelcolor":NAVY,"axes.titlecolor":NAVY,
                         "xtick.color":GRAY,"ytick.color":GRAY,"xtick.major.size":2,"ytick.major.size":0,
                         "axes.unicode_minus":False,"axes.titleweight":"bold","legend.frameon":False,
                         "path.simplify":False,"savefig.facecolor":"white"})


def style(ax):
    ax.grid(axis="y",color="#DBE5EA",lw=.65,zorder=-4)
    ax.set_axisbelow(True)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=4))
    ax.yaxis.set_major_formatter(ScalarFormatter(useOffset=False))
    ax.tick_params(labelsize=9)
    ax.margins(x=0,y=.1)


def title(fig,heading,sub):
    fig.text(.065,.966,heading,size=19,weight="bold",va="top")
    fig.text(.065,.918,sub,size=10.7,color=GRAY,va="top")


def local(p):
    return p.relative_to(ROOT).as_posix()


@lru_cache(maxsize=100)
def hash_cached(p):
    return digest(p)


def save(fig,key,heading,sources,run_ids,selection,axes,weight,n,s,bins,kind,labels="proxy_only"):
    paths={ext:FIG/(key+"."+ext) for ext in ("png","svg")}
    fig.savefig(paths["png"],dpi=200)
    fig.savefig(paths["svg"],metadata={"Date":None})
    plt.close(fig)
    PLOT_INDEX.append(dict(figure_id=key,title=heading,png=local(paths["png"]),svg=local(paths["svg"]),
        script=local(SCRIPT),script_sha256=hash_cached(SCRIPT),source=";".join(map(local,sources)),
        source_sha256=";".join(hash_cached(p) for p in sources),run_ids=run_ids,selection=selection,axes=axes,
        weighting=weight,n_runs=n,n_sessions=s,n_bins=bins,case_type=kind,label_status=labels))


def envelope(ax,df,col,origin,step,unit,color):
    """Displayed range by source-interval start; never a substitute for statistical bins."""
    f=df[df.valid]
    x=np.floor((f.t0_s-origin)/step).astype(int)
    g=f.groupby(x)[col].agg(["min","max","median"])
    g=g.reindex(range(g.index.min(),g.index.max()+1))
    centers=(g.index.to_numpy()+.5)*step/unit
    ax.fill_between(centers,g["min"],g["max"],color=color,alpha=.28,lw=0)
    ax.plot(centers,g["median"],color=color,lw=.8)


def select_frame(raw,a,b):
    left=raw.t0_s.to_numpy()
    return raw.iloc[max(0,left.searchsorted(a,"right")-1):left.searchsorted(b)]


def intervals(ax,df,y,origin,color,label=None,lw=.9,ok="valid"):
    if df.empty:
        return
    t=np.column_stack([df.t0_s-origin,df.t1_s-origin]).ravel()
    v=np.where(df[ok].to_numpy()&np.isfinite(y),y,np.nan)
    x=np.repeat(v,2)
    # Missing intervals remain explicit breaks in the path.
    gap=np.flatnonzero(np.abs(t[2::2]-t[1:-1:2])>1e-7)*2+2
    if len(gap):
        t=np.insert(t,gap,np.nan)
        x=np.insert(x,gap,np.nan)
    ax.plot(t,x,color=color,lw=lw,label=label,solid_capstyle="butt")


def invalid_spans(df,a,b):
    x=df[~df.valid&df.t1_s.notna()]
    return [(max(row.t0_s,a),min(row.t1_s,b)) for row in x.itertuples() if row.t1_s>a and row.t0_s<b]


def trace_case(rows,r,cpu,gpu,stats,profiles):
    case=rows.case_id.iloc[0]
    rid=str(r.run_id)
    status="预定代表" if rows.case_type.eq("planned").any() else "事后极端"
    why=" / ".join(RULES.get(k,k) for k in rows.rule.unique())
    if rows.case_type.nunique()>1:
        status="预定代表兼事后极端"
    config="" if not np.isfinite(r.demand) else (" · batch " if r.family=="offline" else " · 配置 ")+f"{r.demand:g}"+("" if r.family=="offline" else " req/s")
    a,e=r.start_s,r.end_s
    outer_a,outer_b=r.outer_start_s,r.outer_end_s
    duration=e-a
    metric=stats[(stats.window_id==r.window_id)&(stats.stream=="cpu")]
    m=metric[metric.scale=="native"].iloc[0]
    heading=f"{case}    {FAMILIES[r.family]}{config}    /    {status} · {why}"
    sub=f"{BANNER}    /    {NAME[r.window_type]}    /    {rid}    /    1 次记录，1 会话，按有效秒加权"
    fig,axes=plt.subplots(5,2,figsize=(14.2,10.7),sharex="col",gridspec_kw={"width_ratios":[1.7,1.]})
    fig.subplots_adjust(left=.08,right=.972,bottom=.155,top=.83,hspace=.23,wspace=.14)
    title(fig,heading,sub)
    half=min(5.,duration/2)
    mid=(a+e)/2
    zoom_a,zoom_b=mid-half,mid+half
    own_mu=r.cpu_own_W
    gpu_mu=r.gpu_own_W
    all_cpu=select_frame(cpu,outer_a,outer_b)
    all_gpu=select_frame(gpu,outer_a,outer_b)
    ylabels=["顶层通道 (W)","核心通道 (W)","代理功率 (W)","GPU 合计 (W)","相对均值 (%)"]
    titles=["完整调用边界，灰色区域在本窗外",f"窗口中段放大   ·   {2*half:.1f} s"]
    missing=invalid_spans(all_cpu,outer_a,outer_b)+invalid_spans(all_gpu,outer_a,outer_b)
    for col,(left,right) in enumerate([(outer_a,outer_b),(zoom_a,zoom_b)]):
        c=select_frame(all_cpu,left,right)
        g=select_frame(all_gpu,left,right)
        ax=axes[:,col]
        ax[0].set_title(titles[col],loc="left",size=12,pad=8)
        for j,panel in enumerate(ax):
            style(panel)
            panel.set_xlim(left-a,right-a)
            if col==0:
                panel.set_ylabel(ylabels[j],size=10)
                if outer_a<a-EPS:
                    panel.axvspan(outer_a-a,0,color=GREY_LIGHT,zorder=-2)
                    panel.axvline(0,color=GRAY,lw=.65,ls="--")
                if outer_b>e+EPS:
                    panel.axvspan(duration,outer_b-a,color=GREY_LIGHT,zorder=-2)
                    panel.axvline(duration,color=GRAY,lw=.65,ls="--")
            for l,u in missing:
                if u>left and l<right:
                    panel.axvspan(l-a,u-a,color=RED,alpha=.25)
                    panel.axvline(l-a,color=RED,lw=.6)
        for j,color in [(0,BLUE),(1,ORANGE)]:
            intervals(ax[0],c,c[f"cpu{j}_W"].to_numpy(),a,color,f"cpu-{j}",.85)
            core=c[f"core{j}_W"].to_numpy()
            intervals(ax[1],c,np.where(core>=0,core,np.nan),a,color,f"cpu-{j}-core",.85)
        intervals(ax[2],c,c.cpu_W.to_numpy(),a,GREEN)
        ax[2].axhline(own_mu,color=NAVY,ls="--",lw=1)
        ax[2].axhspan(m.p5_W,m.p95_W,color=GREEN,alpha=.09)
        if r.eligible_pair:
            intervals(ax[3],g,g.gpu_W.to_numpy(),a,PLUM)
            ax[3].axhline(gpu_mu,color=PLUM,ls="--",lw=.85)
            if min(own_mu,gpu_mu)>0:
                intervals(ax[4],g,100*(g.gpu_W.to_numpy()/gpu_mu-1),a,PLUM,lw=.78)
                intervals(ax[4],c,100*(c.cpu_W.to_numpy()/own_mu-1),a,GREEN,lw=.82)
                ax[4].axhline(0,color=GRAY,ls=":",lw=.8)
        else:
            for j in (3,4):
                ax[j].text(.5,.5,"无合格配对",ha="center",transform=ax[j].transAxes)
        ax[4].set_xlabel("相对所选窗口起点 (s)")
    for j in (0,1):
        axes[j,0].legend(loc="upper left",bbox_to_anchor=(0,1.03),fontsize=8,ncols=2,
                         facecolor="white",framealpha=.85,frameon=True,edgecolor="none",borderpad=.25)
    fig.text(.066,.081,f"代理均值 {own_mu:.1f} W（虚线），P5–P95 为 {m.p5_W:.1f}–{m.p95_W:.1f} W（浅绿色）。"
                      f"顶层两项相加，核心域仅作诊断。原始间隔中位数约 {m.scale_s:.3f} s，CPU 有效覆盖 {r.cpu_coverage:.2%}。",size=10)
    fig.text(.066,.05,"相对变化 = 100 × (本域功率 / 本域窗口均值 − 1)。绿色为代理，紫色为 GPU。NVML 读数可能经过约 1 s 平滑，放大图不证明亚秒先后。",size=9.4,color=GRAY)
    fig.text(.066,.022,f"红线标示无效区间起点（本图 {len(missing)} 段），不跨缺口补值。灰区的供给、预热或排空状态未逐请求核实。",size=9.4,color=GRAY)
    sources=[DATA/"window_power.parquet",raw_path(r.session_id,"cpu"),raw_path(r.session_id,"gpu"),
             OUT/"representative_case_registry.csv",OUT/"temporal_metrics.parquet",PROTOCOL]
    save(fig,case+"_trace",heading,sources,rid,r.window_id+";"+why,
         "seconds from selected event; CPU top-level and core, proxy and GPU W, per-domain relative change %",
         "observed intervals; own means weighted by valid seconds",1,1,m.n_bins,"|".join(rows.case_type.unique()))
    scale_case(rows,r,metric,profiles,heading,sub,sources)


def scale_case(rows,r,metric,profiles,heading,sub,sources):
    case=rows.case_id.iloc[0]
    prof=profiles[profiles.window_id==r.window_id]
    duration=r.end_s-r.start_s
    fig,axs=plt.subplots(6,1,figsize=(12.4,9.5),sharex=True,sharey=True)
    fig.subplots_adjust(left=.105,right=.785,bottom=.14,top=.845,hspace=.25)
    title(fig,case+"    代理功率的多尺度表示    /    "+NAME[r.window_type],sub)
    for k,(ax,s) in enumerate(zip(axs,SCALE_ORDER)):
        style(ax)
        row=metric[metric.scale.eq(s)].iloc[0]
        v=prof[prof.scale.eq(s)]
        ax.set_ylabel(TICKS[k]+" (W)",size=9)
        ax.set_xlim(0,duration)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=3))
        intervals(ax,v,v.cpu_W.to_numpy(),0,GREEN if k==0 else BLUE,lw=.85 if k==0 else 1.5)
        bad=v[~v.valid]
        if k>0 and len(bad)>0:
            for rr in bad.itertuples():
                ax.axvspan(rr.t0_s,rr.t1_s,color=GREY_LIGHT,zorder=-2)
        ax.text(1.03,.68,f"合规 {int(row.n_bins)} 段",weight="bold",transform=ax.transAxes,va="center",fontsize=10)
        if row.n_bins>=MIN_BINS:
            label=f"SD {row.std_W:.2f} W   ·   CV {row.cv:.2%}"
        elif row.n_bins>1:
            label="仅均值及端点"
        elif row.n_bins==1:
            label="仅均值"
        else:
            label="无完整合规区间"
        ax.text(1.03,.32,label,transform=ax.transAxes,va="center",fontsize=9,color=GRAY)
    axs[-1].set_xlabel("相对窗口起点 (s)")
    fig.text(.065,.06,"各尺度共用同一纵轴，按实际支持区间积分。原始读数按前向区间均值表示，固定时长分箱均从同一事件起点开始。",fontsize=10)
    fig.text(.065,.028,"灰色区段为尾段或覆盖不足，未补齐。每尺度至少 5 个完整且覆盖 ≥95% 的区间才报告波动，统计对应各自有效支持。",fontsize=9.5,color=GRAY)
    save(fig,case+"_scales",heading+" · 多尺度",sources+[PROFILES/"cpu.parquet"],str(r.run_id),r.window_id,
         "s since window start; CPU proxy W by observed time step and 1,5,10,30,60 s",
         "valid-duration weighting; full-width bins only",1,1,int(metric.n_bins.sum()),"|".join(rows.case_type.unique()))



def overview(sid,f,w,c,g):
    a=min(c.t0_s.min(),g.t0_s.min())
    b=max(c.t1_s.max(),g.t1_s.max())
    step=max(1,int(np.ceil((b-a)/1400)))
    fig,axs=plt.subplots(3,1,sharex=True,figsize=(13.5,8.5),gridspec_kw={"height_ratios":[1.,1.,.55]})
    fig.subplots_adjust(left=.085,right=.965,bottom=.16,top=.833,hspace=.26)
    p=w[w.is_primary]
    n=len(p)
    count=int(c.valid.sum()+g.valid.sum())
    heading=FAMILIES[f]+"    /    整次会话中的实测变化"
    title(fig,heading,BANNER+f"    /    {sid}    /    {n} 个已识别主窗口 · 1 个会话 · 共 {count:,} 个有效域区间")
    for ax in axs:
        style(ax)
    envelope(axs[0],c,"cpu_W",a,step,3600,GREEN)
    envelope(axs[1],g,"gpu_W",a,step,3600,PLUM)
    axs[0].set_ylabel("代理功率 (W)")
    axs[1].set_ylabel("GPU 合计 (W)")
    axs[2].hlines(p.demand,(p.start_s-a)/3600,(p.end_s-a)/3600,color=BLUE,lw=.95)
    axs[2].set_ylabel("配置 (req/s)" if f!="offline" else "批大小")
    axs[2].set_xlim(0,(b-a)/3600)
    axs[2].set_xlabel("相对会话首个采样点 (h)")
    omitted=0
    for ax,df in zip(axs[:2],[c,g]):
        for x,y in invalid_spans(df,a,b):
            ax.axvline((x-a)/3600,color=RED,lw=.55,alpha=.7)
            omitted+=1
    fig.text(.065,.076,f"每 {step} s 将按采样起点落入同格的有效读数画出最小至最大包络和中位数，红线标出无效区段起点（两域合计 {omitted} 段）。"
                         "原始数据未为统计降采样。",size=9.6)
    fig.text(.065,.036,"本图仅定位工作时段，不把连续会话作为长运行。第三行仅标记已识别的主窗口；空白时段的状态未确认。",size=9.6,color=GRAY)
    save(fig,"session_"+f,heading,[raw_path(sid,"cpu"),raw_path(sid,"gpu"),DATA/"window_power.parquet"],
         "session_id="+sid,"full original stream; primary events","h since first record, power W, planned configuration",
         "sampling envelope and observation median for visual context only",n,1,count,"session_overview")


def cell_data(table,f,stream):
    v=table[table.is_primary&table.family.eq(f)&table.weighting.eq("run")&table.stream.eq(stream)]
    return v.set_index("scale").reindex(SCALE_ORDER)


def draw_band(ax,x,block,prefix,color,offset=0,mult=1):
    y=block[prefix+"_p50"].to_numpy()*mult
    good=np.isfinite(y)
    lower=block[prefix+"_p10"].to_numpy()*mult
    upper=block[prefix+"_p90"].to_numpy()*mult
    ax.vlines(x[good]+offset,lower[good],upper[good],color=color,lw=2,alpha=.7)
    ax.scatter(x[good]+offset,y[good],s=34,color=color,edgecolor="white",linewidth=.55,zorder=3)


def shape_plot():
    tab=pd.read_csv(OUT/"scale_summary_all.csv")
    v=pd.read_parquet(OUT/"temporal_metrics.parquet")
    fig,axes=plt.subplots(4,3,figsize=(15,11))
    fig.subplots_adjust(left=.076,right=.979,bottom=.178,top=.828,wspace=.22,hspace=.27)
    h="从原始间隔到 60 秒，代理功率的运行内波动"
    main=v[v.is_primary&v.stream.eq("cpu")&v.status.eq("distribution")]
    n=main.run_id.nunique()
    title(fig,h,BANNER+f"    /    各任务主窗口    /    {n:,} 次运行，3 个会话    /    单次按有效秒，跨运行等权")
    fields=[("cv","CV (%)",100),("std_W","标准差 (W)",1),("p95_p5_W","P95 − P5 (W)",1),
            ("oracle_mean_mae_W","均值近似 MAE (W)",1)]
    x=np.arange(6)
    for j,f in enumerate(FAMILIES):
        block=cell_data(tab,f,"cpu")
        for i,(field,ylabel,fac) in enumerate(fields):
            ax=axes[i,j]
            style(ax)
            ax.set_xlim(-.5,5.5)
            if j==0:
                ax.set_ylabel(ylabel)
            if i==0:
                ax.set_title(FAMILIES[f]+"  ·  1 会话",size=12,pad=12)
            draw_band(ax,x,block,field,GREEN,mult=fac)
            ax.set_ylim(bottom=0)
            ax.set_xticks(x)
            labels=[f"{k}\n{int(n)}\n{int(b)}" for k,n,b in zip(TICKS,block.n_runs,block.n_bins)] if i==3 else [""]*len(x)
            ax.set_xticklabels(labels,size=8.4)
            for k,num in enumerate(block.n_runs):
                if num==0:
                    ax.text(k,.5,"不足",size=8,color=GRAY,ha="center",transform=ax.get_xaxis_transform())
    fig.text(.066,.086,"横轴从上到下为尺度、合格运行数和有效分箱数。点为跨运行中位数，竖线为 P10–P90。每次运行至少需要 5 个完整且覆盖达到 95% 的非重叠分箱。",fontsize=10)
    fig.text(.066,.046,"各尺度支持可能不同。末行使用本窗实际均值作常量，仅反映形态偏差。180 s 的固定时长窗口最多只有 3 个 60 s 分箱。",fontsize=9.6,color=GRAY)
    save(fig,"D_scale_distribution",h,[OUT/"scale_summary_all.csv",OUT/"temporal_metrics.parquet"],"all primary eligible",
         "CPU distributions, >=5 bins","native through 60 s; CV %, SD W, P95-P5 W, oracle MAE W","run equal in family",
         n,3,int(main.n_bins.sum()),"all")


def matched_plot():
    tab=pd.read_csv(OUT/"scale_summary_matched.csv")
    fig,axes=plt.subplots(3,3,figsize=(14.8,10.3))
    fig.subplots_adjust(left=.08,right=.979,bottom=.169,top=.812,wspace=.22,hspace=.28)
    h="固定运行及有效时间后，分箱平滑还能改变多少波动"
    main=tab[tab.is_primary&tab.weighting.eq("run")&tab.stream.eq("cpu")]
    n=main.groupby("family").n_runs.max().sum()
    title(fig,h,BANNER+f"    /    各任务主窗口    /    每种任务 1 会话    /    蓝色为同时间支持下的原始读数，绿色为目标尺度")
    x=np.arange(5)
    for j,f in enumerate(FAMILIES):
        v=cell_data(tab,f,"cpu").loc[SCALE_ORDER[1:]]
        for i,(field,unit,fac) in enumerate([("cv","CV (%)",100),("p95_p5_W","P95 − P5 (W)",1),("oracle_mean_mae_W","均值近似 MAE (W)",1)]):
            ax=axes[i,j]
            style(ax)
            if j==0:ax.set_ylabel(unit)
            if i==0:ax.set_title(FAMILIES[f]+"  ·  1 会话",pad=12)
            draw_band(ax,x,v,"native_"+field,BLUE,-.12,fac)
            draw_band(ax,x,v,"target_"+field,GREEN,.12,fac)
            ax.set_xlim(-.53,4.53)
            ax.set_ylim(bottom=0)
            ax.set_xticks(x)
            ax.set_xticklabels([f"{k}\n{int(n)}\n{int(b)}" for k,n,b in zip(TICKS[1:],v.n_runs,v.n_bins)] if i==2 else [""]*5,size=8.7)
            for k,num in enumerate(v.n_runs):
                if num==0:
                    ax.text(k,.5,"不足",size=8,color=GRAY,ha="center",transform=ax.get_xaxis_transform())
    fig.text(.066,.079,"每列分别比较同一批运行、同一有效时间范围内的原始和目标尺度。点为运行等权中位数，竖线为 P10–P90。横轴从上到下为尺度、配对运行数和目标分箱数。",size=10)
    fig.text(.066,.04,"每个目标尺度单独取共同时间支持，分箱尾段和覆盖不足的区段在两侧同时排除。尺度之间不能脱离样本构成直接比较。",size=9.7,color=GRAY)
    save(fig,"D_matched",h,[OUT/"scale_summary_matched.csv",OUT/"matched_windows.parquet"],"eligible matched windows",
         "primary CPU, target vs native on matched run and duration","target scale vs native CV %, P95-P5 W and oracle MAE W",
         "run equal within family; matched accepted target time",int(n),3,int(main.n_bins.sum()),"all")


def ramp_plot():
    tab=pd.read_csv(OUT/"scale_summary_all.csv")
    main=tab[tab.is_primary&tab.weighting.eq("run")&tab.stream.eq("cpu")]
    n=main.groupby("family").n_runs.max().sum()
    fig,axes=plt.subplots(2,3,figsize=(14.,8.1))
    fig.subplots_adjust(left=.087,right=.976,bottom=.225,top=.79,wspace=.23,hspace=.32)
    h="相邻连续分箱的跳变量与单位时间爬坡"
    title(fig,h,BANNER+f"    /    主窗口，{n:,} 次运行，3 会话    /    相邻差值取绝对值，运行间等权")
    x=np.arange(6)
    for j,f in enumerate(FAMILIES):
        v=cell_data(tab,f,"cpu")
        for i,(field,unit) in enumerate([("abs_p95_W","绝对差 P95 (W)"),("abs_p95_Wps","绝对爬坡 P95 (W/s)")]):
            ax=axes[i,j];style(ax)
            if j==0:ax.set_ylabel(unit)
            if i==0:ax.set_title(FAMILIES[f]+"  ·  1 会话",pad=12)
            draw_band(ax,x,v,field,ORANGE)
            ax.set_xlim(-.53,5.53);ax.set_ylim(bottom=0)
            ax.set_xticks(x)
            ax.set_xticklabels([f"{k}\n{int(n)}" for k,n in zip(TICKS,v[field+"_n"])] if i==1 else [""]*6)
            for k,num in enumerate(v[field+"_n"]):
                if num==0:ax.text(k,.45,"不足",size=8,color=GRAY,ha="center",transform=ax.get_xaxis_transform())
    fig.text(.066,.107,"先在各运行内求绝对相邻差及绝对爬坡的 P95，再按运行等权汇总。圆点为中位数，竖线为 P10–P90。横轴下行为有有效爬坡的运行数。",size=10)
    fig.text(.066,.059,"分母为相邻有效区间中心时刻之差，不跨已知缺口、部分覆盖分箱、运行或阶段边界。各面板纵轴量程不同。",size=9.7,color=GRAY)
    save(fig,"D_ramps",h,[OUT/"scale_summary_all.csv",OUT/"ramp_metrics.csv"],"primary eligible",
         "native and coarser CPU ramps","P95 |step| W and P95 |ramp| W/s","adjacent-pair equal; run equal",
         int(n),3,int(main.n_bins.sum()),"all")



def association_plot():
    tab=pd.read_csv(OUT/"association_summary.csv")
    main=tab[tab.is_primary&tab.weighting.eq("run")&tab.stream.eq("paired")]
    fig,axes=plt.subplots(3,3,figsize=(14.4,10.3))
    fig.subplots_adjust(left=.085,right=.978,bottom=.177,top=.815,wspace=.215,hspace=.29)
    h="同一运行内的时序关联与代理形态误差"
    n=main.groupby("family").n_runs.max().sum()
    title(fig,h,BANNER+f"    /    共同窗口，从 1 s 起    /    最多 {n:,} 次运行，3 个会话    /    运行等权")
    x=np.arange(5)
    for j,f in enumerate(FAMILIES):
        v=cell_data(tab,f,"paired").loc[SCALE_ORDER[1:]]
        for i,(field,unit,fac) in enumerate([("pearson","同步 Pearson r",1),("per100_W","每 100 W 对应变化 (W)",1),
                                             ("delta_mean","两项合计偏差 (%)",100)]):
            ax=axes[i,j];style(ax)
            if j==0:ax.set_ylabel(unit)
            if i==0:ax.set_title(FAMILIES[f]+"  ·  1 会话",pad=12)
            draw_band(ax,x,v,field,PLUM if i<2 else GREEN,mult=fac)
            if i<2:ax.axhline(0,color=GRAY,ls="--",lw=.7,zorder=-2)
            if i==0:ax.set_ylim(-1.08,1.08)
            if i==2:ax.set_ylim(bottom=0)
            ax.set_xlim(-.5,4.5)
            ax.set_xticks(x)
            ax.set_xticklabels([f"{k}\n{int(n)}" for k,n in zip(TICKS[1:],v[field+"_n"])] if i==2 else [""]*5)
            for k,num in enumerate(v[field+"_n"]):
                if num==0:ax.text(k,.5,"不足",size=8,color=GRAY,ha="center",transform=ax.get_xaxis_transform())
                elif i<2:ax.text(k,.96,str(int(num)),size=7.8,color=GRAY,ha="center",va="top",transform=ax.get_xaxis_transform())
    fig.text(.066,.086,"数字为可用运行数，点为中位数，竖线为 P10–P90。近常量时不计算相关和斜率。第二行为以 GPU 总功率解释代理波动的线性斜率 × 100。",size=9.75)
    fig.text(.066,.043,"末行为 |代理 − 本窗配对均值| / (代理 + GPU) 的时长加权均值。仅描述条件形态简化偏差，不涵盖主机其他器件、预测误差或设施负荷。",size=9.55,color=GRAY)
    save(fig,"D_synchronous",h,[OUT/"temporal_cpu_gpu_association.csv",OUT/"association_summary.csv"],"eligible primary windows",
         "paired >=5 coherent bins","1–60 s vs Pearson, W per 100 W, proxy shape delta %","common seconds; run equal",
         int(n),3,int(main.n_bins.sum()),"all")


def lag_plot():
    lag=pd.read_csv(OUT/"lag_diagnostics.csv")
    v=lag[lag.is_primary & lag.scale.isin(["1s","5s"]) & lag.pearson.notna()]
    fig,axes=plt.subplots(2,3,figsize=(14,8.4),sharex=True,sharey=True)
    fig.subplots_adjust(left=.075,right=.971,bottom=.205,top=.797,wspace=.11,hspace=.26)
    h="同一采集时钟下的有界偏移诊断"
    title(fig,h,BANNER+"    /    主窗口，按运行等权    /    同窗有效点至少 30 且不少于零偏移有效点的 80%")
    for j,f in enumerate(FAMILIES):
        for i,scale in enumerate(["1s","5s"]):
            ax=axes[i,j];style(ax)
            g=v[v.family.eq(f)&v.scale.eq(scale)]
            ax.set_title(f"{FAMILIES[f]}  ·  {scale}  ·  {g.run_id.nunique()} 次 / 1 会话",size=11,pad=9)
            if j==0:ax.set_ylabel("Pearson r")
            if i==1:ax.set_xlabel("偏移 τ (s)")
            ax.set_xticks([-5,-2,0,2,5])
            ax.set_xlim(-5.55,5.55);ax.set_ylim(-1.06,1.06)
            ax.axhline(0,color=GRAY,ls="--",lw=.7)
            ax.axvline(0,color=GRAY,ls=":",lw=.7)
            if not len(g):
                ax.text(.5,.56,"有效重叠不足",ha="center",transform=ax.transAxes,color=GRAY)
                continue
            q=pd.DataFrame.from_dict({k:quantiles(a.pearson.to_numpy(),np.ones(len(a)),[10,50,90])
                                      for k,a in g.groupby("lag_s")},orient="index",columns=[.1,.5,.9])
            ax.vlines(q.index,q[.1],q[.9],color=PLUM,lw=1.6)
            ax.scatter(q.index,q[.5],s=31,color=PLUM,zorder=4)
    fig.text(.065,.098,"各偏移先在单次运行内计算 corr(C(t), G(t+τ))。点为跨运行中位数，竖线为 P10–P90。正偏移对应先读到代理变化，负偏移相反。",size=9.8)
    fig.text(.065,.047,"仅在同一连续有效段内配对，不跨缺口。采样异步与设备内部平滑限制时间解释。不同偏移可用样本不同，不由最高相关认定因果或真实延迟。",size=9.65,color=GRAY)
    save(fig,"D_lags",h,[OUT/"lag_diagnostics.csv",OUT/"lag_summary.csv"],"eligible primary windows",
         "1s and 5s, |lag| <=5, corr(C(t),G(t+lag))","s vs Pearson r","run equal by lag",v.run_id.nunique(),
         v.session_id.nunique(),int(v[v.lag_s.eq(0)].n_pairs.sum()),"all")


def generate():
    configure()
    w=windows()
    stats=pd.read_parquet(OUT/"temporal_metrics.parquet")
    cases=pd.read_csv(OUT/"representative_case_registry.csv")
    files=[DATA/"window_power.parquet",OUT/"representative_case_registry.csv",OUT/"temporal_metrics.parquet",
           PROFILES/"cpu.parquet"]
    prof=pd.read_parquet(PROFILES/"cpu.parquet",columns=["window_id","scale","t0_s","t1_s","cpu_W","valid"],
                         filters=[("window_id","in",cases.window_id.unique().tolist())])
    shape_plot()
    ramp_plot()
    matched_plot()
    association_plot()
    lag_plot()
    print("Summary figures:",len(PLOT_INDEX),flush=True)
    for sid,ws in w.groupby("session_id"):
        f=ws.family.iloc[0]
        base=["t0_s","t1_s","valid"]
        c=pd.read_parquet(raw_path(sid,"cpu"),columns=base+["cpu_W","cpu0_W","cpu1_W","core0_W","core1_W"])
        g=pd.read_parquet(raw_path(sid,"gpu"),columns=base+["gpu_W"])
        overview(sid,f,ws,c,g)
        for wid,rows in cases[cases.session_id.eq(sid)].groupby("window_id",sort=False):
            row=ws.set_index("window_id",drop=False).loc[wid]
            print("Chart",rows.case_id.iloc[0],row.run_id,flush=True)
            trace_case(rows,row,c,g,stats,prof)
        del c,g
    idx=pd.DataFrame(PLOT_INDEX)
    assert idx.figure_id.is_unique
    idx.to_csv(FIG/"figure_index.csv",index=False,encoding="utf-8-sig")
    outline=["# NLR 主机侧代理功率时序图册","","[源表与图件指纹索引](figure_index.csv) · "
             "[案例选择与原始标识](../../04_temporal_analysis/representative_case_registry.csv) · "
             "[时序研究报告](../../reports/task_D_temporal_multiscale.md)","",
             "原始 CPU 两个顶层通道的和仅作代理，核心通道单列。GPU 功率取同一作业可见的四卡合计。"
             "时间轴在每次运行的实际窗口起点归零，尺度和分母见各页图注。","","## 总体与会话",""]
    for row in idx.itertuples():
        if row.case_type in ("all","session_overview"):
            outline.append(f"- [{row.title}]({Path(row.png).name}) · [SVG]({Path(row.svg).name})")
    outline+=["","## 按案例查阅","","|编号|运行 ID|选择规则|完整与放大|各尺度|",
              "|---|---|---|---|---|"]
    for case,rows in cases.groupby("case_id"):
        rules="、".join(("事后" if k=="post_hoc_extreme" else "")+RULES.get(v,v)
                         for k,v in zip(rows.case_type,rows.rule))
        outline.append(f"|{case}|{rows.run_id.iloc[0]}|{rules}|[轨迹]({case}_trace.png)|[分箱]({case}_scales.png)|")
    (FIG/"README.md").write_text("\n".join(outline)+"\n",encoding="utf8")
    print("Generated",len(idx),"PNG/SVG pairs",flush=True)


if __name__=="__main__":
    generate()
