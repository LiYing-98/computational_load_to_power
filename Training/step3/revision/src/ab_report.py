"""R06 figures and narrative generated from revision tables only."""
from pathlib import Path
import argparse,os
import numpy as np
import pandas as pd

def build(out):
    (out/'.runtime/ab/mpl').mkdir(parents=True,exist_ok=True)
    os.environ['MPLCONFIGDIR']=str((out/'.runtime/ab/mpl').resolve())
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    cjk=next((name for name in ['Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC','SimHei','PingFang SC']
              if name in {x.name for x in font_manager.fontManager.ttflist}),None)
    if not cjk:raise RuntimeError('需要中文字体 Microsoft YaHei 或 Noto Sans CJK SC 等')
    plt.rcParams.update({'font.family':cjk,'font.size':10.5,'axes.unicode_minus':False,
        'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,
        'axes.edgecolor':'#b7cccd','axes.labelcolor':'#314552','xtick.color':'#334755',
        'ytick.color':'#334755','axes.titlecolor':'#112e43','axes.titlepad':12,
        'legend.frameon':False,'axes.axisbelow':True,'grid.color':'#d8e2e5',
        'xtick.major.size':2,'ytick.major.size':0,'text.color':'#163249'})
    paths=['branches','scores','ab/pairs','ab/m1','ab/mechanism','ab/cases','ab/distribution','ab/history','ab/intervals']
    b,s,p,m,h,c,d,t,w=(pd.read_csv(out/'results'/(a+'.csv')) for a in paths)
    dark,red,green,blue,gray='#143b58','#ce5a2d','#10857a','#4276b0','#597787'
    def fig(title,sub):
        f,axs=plt.subplots(2,2,figsize=(14,8.5))
        f.subplots_adjust(left=.076,right=.972,top=.808,bottom=.119,wspace=.234,hspace=.509)
        f.text(.045,.945,title,ha='left',size=19,fontweight='bold')
        f.text(.045,.902,sub,ha='left',size=11,color=gray)
        f.add_artist(plt.Line2D([.045,.97],[.875,.875],lw=1,color='#b9ccd2'))
        for ax in axs.flat:ax.grid(axis='y',lw=.7)
        return f,axs.flat
    def save(f,name,note):
        f.text(.045,.025,note,ha='left',size=10,color=gray)
        f.savefig(out/'figures'/(name+'.png'),dpi=156,metadata={'Software':'Training step3 revision R06'})
        plt.close(f)
    f,(a,aa,e,ee)=fig('R06-1    全程闭合与分箱误差分开核对',
        'S01  每物理节点四卡 GPU 均值  /  A 层使用整条记录  /  B 层仅用前半段估参，后半段核对')
    q=m[(m.source=='S01')&(m.scope=='whole')].sort_values('wall_error_Wh')
    ticks=np.arange(1,len(q)+1)
    a.vlines(ticks,0,q.wall_error_Wh,lw=1,color='#bfc9d7')
    a.scatter(ticks,q.wall_error_Wh,color=red,s=14,label='原墙钟放置')
    a.plot(ticks,q.active_error_Wh,color=green,lw=2,label='累计有效秒放置')
    a.set(xlabel='按原残差从小到大排序的作业',ylabel='估计减实测（Wh）',ylim=(-.08,1.9))
    a.set_title('A   原首尾矩形中有 38 / 46 条多计电量',loc='left',fontsize=12)
    a.legend(loc='upper left',fontsize=9.5)
    a.annotate('N10743001   +1.71 Wh',(46,1.71),(22,1.48),arrowprops={'arrowstyle':'->','color':gray},size=9)
    aa.set_title('B   闭合后，首尾箱仍有局部误差',loc='left',fontsize=12)
    for j,(scope,col,key) in enumerate([('first900',blue,'首刻钟'),('tail900',red,'末不足刻钟')]):
        z=m[(m.scope==scope)&(m.source=='S01')].set_index('run_id').loc[q.run_id]
        aa.scatter(ticks,z.active_error_Wh,s=20,color=col,alpha=.85,label=key,marker=['o','^'][j])
    aa.axhline(0,lw=.85,color=gray);aa.set(xlabel='与左图相同的作业顺序',ylabel='校正后估计减实测（Wh）')
    aa.set_ylim(-85,70);aa.legend(loc='upper right',fontsize=9,ncol=2)
    z=p[(p.source=='S01')&(p.task=='LoRA')&(p.cards!='ALL')&(p.method=='M1')&(p.scope=='common')&(p.scale_s==900)&(p.protocol=='B')].copy()
    z=z.iloc[np.argsort(z.cards.astype(int).values)]
    x=np.arange(len(z))
    e.bar(x,z.total,width=.6,label='全体',color='#dce8ed')
    e.bar(x,z.common,width=.6,label='有合格刻钟',color=green)
    for i,item in enumerate(z.itertuples()):e.text(i,item.total+.25,f'{item.common}/{item.total} 条  ·  {item.bins} 箱',size=9,ha='center')
    e.legend(ncol=2,fontsize=9,loc='upper right')
    e.set(xticks=x,xticklabels=list(z.cards),xlabel='作业总卡数',ylabel='作业数',ylim=(0,8.5))
    e.set_title('C   B 层 LoRA 只有 10 / 21 条可核刻钟',loc='left',fontsize=12)
    z=s[(s.source=='S01')&(s.method=='M1')&(s.scope=='common')&(s.scale_s==900)&(s.protocol=='B')].sort_values('improvement_W')
    for q0,mark,col,tag in [(z.bins==1,'^',red,'单箱'),(z.bins>1,'o',blue,'多箱')]:
        idx=np.arange(len(z))[q0]
        ee.scatter(idx+1,z[q0].improvement_W,color=col,s=26,marker=mark,label=tag)
    ee.axhline(0,lw=1,color=gray)
    ee.legend(loc='upper left',fontsize=9,ncol=2)
    ee.set(xlabel='按配对差排序的 S01 作业（含扩散与 LoRA）',ylabel='M0 减 M1 的 MAE（W）')
    ee.set_title('D   后半段换用主体常值，26 条改善、5 条变差',loc='left',fontsize=12)
    save(f,'ab01','A、B 图使用完整历史记录。C、D 图只看前半锁参后的合格刻钟。单箱只比较平均负荷，不能判断幅差。')
    f,(a,aa,e,ee)=fig('R06-2    刻钟误差降低时，变化幅度仍可几乎消失',
        'B 层同窗比较  /  N10742981 为 S01 每节点四卡均值，X04_083 为导出四卡合计  /  各图纵轴独立')
    v=h[h.scale_s==60]
    for col,name,pen in [('actual_W','实测',dark),('fixed_W','M2 方波',red),('posterior_W','事后分段均值',green)]:
        a.stairs(v[col].to_numpy(),np.r_[v.start_s,v.end_s.iloc[-1]]/60.,baseline=None,color=pen,label=name,lw=1.7)
    a.legend(fontsize=9,ncol=3,loc='upper right');a.set(ylim=(0,2850),xlim=(75,120),xlabel='相对起点（分钟）',ylabel='分钟平均功率（W）')
    a.set_title('A   N10742981   45 个完整分钟',loc='left',fontsize=12)
    v=h[h.scale_s==900]
    for col,name,pen,marker in [('actual_W','实测',dark,'o'),('fixed_W','M2 方波',red,'^'),('posterior_W','事后分段均值',green,'s')]:
        aa.plot(np.arange(3),v[col],marker=marker,color=pen,label=name,lw=2)
    aa.legend(fontsize=9,ncol=3,loc='upper right')
    aa.set(xticks=np.arange(3),xticklabels=['75–90','90–105','105–120'],xlabel='相对起点的刻钟区间（分钟）',ylabel='刻钟平均功率（W）',ylim=(1550,2090))
    aa.set_title('B   实测幅差 273.86 W，固定方波仅 0.54 W',loc='left',fontsize=12)
    for ax,scale,label in [(e,60,'C   X04_083   30 分钟'),(ee,900,'D   X04_083   2 个刻钟')]:
        z=c[(c.run_id=='X04_083')&(c.protocol=='B')&(c.scope=='common')&(c.scale_s==scale)].set_index('method')
        names=['M2','phase1','phase2','phase3','M3']
        vals=z.loc[names].mae_W.to_numpy()
        ax.bar(np.arange(5),vals,color=[red,blue,blue,blue,green],width=.58)
        ax.axhline(z.loc['M1','mae_W'],color=dark,lw=1.4,ls='--',label=f"M1  {z.loc['M1','mae_W']:.2f} W")
        for j,value in enumerate(vals):ax.text(j,value-max(vals)*.083,f'{value:.2f}',ha='center',size=9.5,color='white')
        ax.set(xticks=np.arange(5),xticklabels=['原相位','+1/4','+1/2','+3/4','抽样均线'],ylim=(0,max(vals)*1.29),
               xlabel='预设偏移（周期）及 M3 对照',ylabel='MAE（W）')
        ax.legend(loc='upper right',fontsize=9)
        ax.set_title(label+'   ·   固定方波相位敏感性',loc='left',fontsize=12)
    save(f,'ab02','绿色分段线调用事后组界与均值，仅分解误差。预设移相不按后半段择优。M3 抽样均线先平均 20 条曲线，再评分。')
    narrative(out,b,s,p,m,h,c,d,t,w)

def narrative(out,b,s,p,m,h,c,d,t,w):
    def pair_rows():
        for r in p[(p.task=='ALL')&(p.scope=='common')&p.method.isin(['M1','M1_active','M2','M2L','M3','M4'])].sort_values(['protocol','source','scale_s','method'],ascending=[1,1,0,1]).itertuples():
            def desc(prefix):
                v=r._asdict()
                return f'{v[prefix+"_med_W"]:.2f} [{v[prefix+"_q25_W"]:.2f}, {v[prefix+"_q75_W"]:.2f}] · {int(v[prefix+"_better"])}/{int(v[prefix+"_tie"])}/{int(v[prefix+"_worse"])}'
            yield f'|{r.protocol} {r.source}|{r.scale_s}|{r.method}|{r.total} → {r.feasible} → {r.common}|{r.bins} / {r.single}|{r.mae_med_W:.2f}|{desc("M0")}|{desc("M1") if r.method!="M1" else "同项"}|'
    def sim_rows():
        for r in d[(d.scope=='common')&(d.protocol=='B')].itertuples():
            yield f'|{r.run_id}|{r.scale_s}|{r.bins}|{r.mean_single_W:.2f}|{r.median_W:.2f} [{r.q25_W:.2f}, {r.q75_W:.2f}]|{r.best_W:.2f} 至 {r.worst_W:.2f}|{r.mae_W:.2f}|'
    def sens_rows():
        for r in p[(p.task=='ALL')&p.scope.isin(['common','native','shift30','cov99','tail','middle','first'])&
                (p.method=='M1')&((p.scale_s==900)|(p.scope.isin(['common','native','tail'])&(p.protocol=='B')))].itertuples():
            yield f'|{r.protocol} {r.source}|{r.scale_s}|{r.scope}|{r.total} → {r.common}|{r.common_mix.replace("|","，")}|{r.bins} / {r.single}|{r.M0_med_W:.2f} [{r.M0_q25_W:.2f}, {r.M0_q75_W:.2f}]|{r.M0_avg_W:.2f}|{int(r.M0_better)}/{int(r.M0_tie)}/{int(r.M0_worse)}|'
    def threshold():
        for r in p[(p.task=='ALL')&(p.scope=='common')&p.method.isin(['M0','M1','M2','M2L','M3'])&(p.protocol=='B')&(p.scale_s==900)].itertuples():
            yield f'|{r.source}|{r.method}|{r.common}/{r.total}，{r.bins} 箱|{r.mae_med_W:.2f}|{r.max_run_MAE_W:.2f}|{r.all_bins_needed_W:.2f}|{r.worst_run}|{r.signed_kWh_med:+.5f}|{r.abs_kWh_med:.5f}|'
    def join(fn):return '\n'.join(fn())
    # Narrative anchors are specific to this immutable packet. Refuse stale report assembly.
    check=c[(c.run_id=='N10742981')&(c.protocol=='B')&(c.scope=='common')&(c.method=='M2')&(c.scale_s==900)].iloc[0]
    if (len(b)!=4704 or check.bins!=3 or abs(check.mae_W-125.201155)>1e-5 or
        abs(check.est_swing_W-.542109)>1e-5 or t.max_abs_delta.max()>1e-6):
        raise ValueError('结果变更，请重新审查分报告')
    text=f"""# R06　从实际输出重审曲线比较

**阶段性判断**　当前数据可检查给定实测记录后的简化代价。A 层端点修正能消除有效电量的结构性残差，但未保证局部误差下降。B 层 M1 只检验前段去启动后得到的常值能否用于后段，M4 未得到外周期顺推证据。固定方波可能降低平均误差，同时丢失几乎全部刻钟变化。不同任务、窗口、误差目标需分别判断。以下均限本批既有记录，未做新作业预报或算法定型。

## 1　已验证事实与计量范围

按 Training_step3 原研究主层复算 S01 的 46 个完整作业和 X04 的 122 个 PASS_MAIN 导出记录。129 条 PASS_LIMITED 不升级。S01 为同掩码下节点平均的四卡 GPU 功率，X04 为压缩导出四卡合计。表内 W、Wh、kWh 都对应各自四卡域。S01 除以 4 为均摊每卡，乘节点数为作业整组。X04 除以 4 为导出均摊。无逐节点或整机输入功率解释。

从历史 [traces.py](../../src/traces.py) 与 [curves.py](../../src/curves.py) 复建相同掩码、阈值、参数及实际调用分支。旧 [parameters](../../results/parameters.csv) 按 run_id、protocol、method、param_id 查，旧 [windows](../../results/windows.csv) 按作业、域、方法、协议、箱长、起点与原点查，旧 [scores](../../results/scores.csv) 按 support_id、method 查。旧版提交与本机对象的对应关系采用 R00 核验范围。原有 287,360 行逐窗输出全部对应，曲线最大差小于 5.1×10⁻⁹ W。原 14,002 行评分重算 MAE 最大差小于 5.0×10⁻⁹ W。抽样 1,100 行旧单次评分最大差小于 5.1×10⁻¹⁰ W。新表另列缺口闭合对照、首窗、主体、全窗、未用箱及移相敏感性。原文件未覆盖。

A 可用完整记录，M0 直接取全程均值，H3 取 10% 与 90% 切段，Hdip 再使用实测谷位。其有效全程电量由取均值定义闭合，合格刻钟子集未必闭合。M1 把启动、结束窗内有效低段等效为矩形，其余按有效时间重算。M2 取主规则最长连续合格链的周期中位数、占空比中位数、高低态时长加权功率与首个高态起点。M2L 采用 local70 的短谷敏感性规则，可能也纳入较长的谷。M3 对同链周期与占空比联合重抽，M4 依赖阶段边界与段内参数。这些近似曲线不能凭构造保证全程闭合。例见 [intervals.csv](../results/ab/intervals.csv)，S01 A 的 M2 全程残差介于 −4.94 与 +81.77 Wh。

B 先按实测记录跨度二分，前窗只保留切点及以前的样点，多流取可见共同末点。后半从各路首个不早于切点的可见样点之最晚者开始计有效秒，跨切点箱剔除。只在锁参后调用后半实测掩码与评分区间。已知切点、可用数据和既有覆盖均属条件，不能预知任务实际终点。原点为相对 0 秒，窗口左闭右开。未确认与计费自然时钟同步，不补自然刻钟。

[windows.csv](../results/windows.csv) 对每箱记录实测、估计、有效秒和电差。used 是适用切片的并列标记，不得跨切片累加。common 要求每一刻钟内 15 个完整分钟各至少覆盖 95%，同时对这套分钟单列。native 分别按完整分钟或完整刻钟自身的覆盖计。cov99 把成套分钟门槛改为 99%，shift30 独立将原点平移 30 秒。tail 只含不完整末箱，first 是通过门槛的相对首箱，middle 为起后 300 秒至结束前 60 秒间完整合格箱的固定诊断切片，observed 包括全部非交叉有覆盖箱。intervals 的 whole、body 则分别直接积分实测可见全窗、固定主体区间，含跨诊断边界的有效片段。上述主体时间切片和 M1 排除首尾合格谷后的剩余集合不同。B 的结束边界仅用于评分。

同窗以有效秒加权计算作业 MAE。逐箱电差为（估计 W − 实测 W）× 有效秒 ÷ 3600 的 Wh。[scores.csv](../results/scores.csv) 同列总有符号偏差和逐箱绝对值之和，换成 kWh，二者用途不同。单箱不定义峰谷差及保留率，实测差 ≤10⁻⁵ W 时不除。配对差为同一作业的基准 MAE 减候选 MAE，作业等权。沿用 ±10⁻⁵ W 数值持平区间以屏蔽浮点噪声。未预设工程容差。

## 2　已验证事实　M1 为什么不严格闭合

设首尾矩形的有效时长为 a、b，功率为 H、L，余下有效秒的均值为 P。墙钟首 a 秒、末 b 秒中分别有 g₁、g₂ 秒无效。原 M1 对这些矩形再次扣除缺口，相对于实测多计的 Wh 为 [g₁(P−H)+g₂(P−L)]/3600。对照 M1_active 把横轴换成从起点累计的有效秒，再放置相同矩形。仅调整事后表达，不填补缺测。

S01 全程 38/46 条正偏超过 10⁻⁵ Wh。最大 N10743001，首末缺秒 3.4042、0.6008，原多计 1.71043 Wh/节点四卡，折算 16 节点整组 27.37 Wh。累计有效时间版全程残差最大 2.1×10⁻¹² Wh 以内。X04 的 122 条主层导出结果未见这种放置差异。S01 首刻钟、末不足刻钟的箱均值最大改动分别 6.80、5.56 W，修正后这两类窗口仍分别可能偏离实测 76.67、43.80 Wh。末不足分钟的最大功率改动达 30.33 W，覆盖短时功率与电量不能互换解释。

S01 A 合格刻钟中，M1_active 对原 M1 的作业 MAE 改善/持平/变差为 22/9/15，中位约 0 W。相同分钟为 25/9/12，中位改善 0.10 W。闭合修正的依据是能量守恒。只求分窗误差时，局部谷位仍会产生近似代价。逐作业公式、首分钟、末 60 秒及各尾箱见 [m1.csv](../results/ab/m1.csv)。

![R06-1 全程闭合、首尾残差和后半可用覆盖](../figures/ab01.png)

## 3　已验证事实　B 层究竟检验了哪条曲线

- M0 为前半可见均值。M1 去掉前 300 秒中符合主规则的启动谷，再取剩余均值。后段只有常值。S01 的 46 条均有首谷，X04 中 86 条有、36 条无，后者等于 M0。最短可用前段 506.65 秒，没有不足 300 秒的实测主层案例。另以合成 210 秒前段检查无谷、全低无剩余主体两种退回边界。B 不验证首刻钟和尾段矩形。
- S01 的 31/46 条有共同刻钟，含 10 条单箱。LoRA 只有 10/21 条共 15 箱，8 卡、16 卡各 5 条，其中 16 卡均仅一箱，32 卡和 64 卡即 8 节点和 16 节点均无合格刻钟。M0 减 M1 的刻钟 MAE 中位 197.31 W，算术均值 211.74 W，只限这 10 条。扩散为 21/25 条、117 箱，中位改善 5.53 W，16 好、5 差。32 卡扩散仅 5 个单箱，中位 −77.55 W、均值 +15.69 W，两种概括方向相反。
- M2、M3 在 B 有前半支持的分别都是 S01 的 3 条和 X04 的 5 条。合格刻钟剩 S01 3 条共 5 箱，X04 2 条共 5 箱。S01 中 N10742992、N10742993 仅 1 箱，M2 相对 M1 分别变差 67.74、90.54 W。M2L 的适用面较大，但 S01 共同刻钟上对 M1 为 6 好、15 差。不得把不同分母的各列直接排位。
- M4 按实际分支核对。可构造 63/168 条，其中 35 条为前半内部二分后的末段常值延续，28 条有已知组界但外间隔不足，后段退回扣除这些组后的主体均值。可核共同刻钟仅 14+23=37 条。登记在 [branches.csv](../results/branches.csv) 的 true_extrapolation 专指 M4 外层周期顺推，本批为 0，无法评价该规则的迁移效果。M4share 同样单列在表内，不能增加独立作业数。

**反例**　32 卡扩散 N10742994 的 A 层 3 个刻钟中 M0→M1 的 MAE 为 119.92→68.04 W。B 层唯一合格刻钟为 24.55→116.13 W，变差 91.58 W。同一 B 时段的 15 个分钟却由 250.83 降至 164.32 W。单刻钟无法判断起伏。另看 S01 B 的末不足分钟，M1 对 M0 的 46 条全部变差，中位差 −193.59 W。末不足刻钟则 29 好、17 差。后半常值对末端突降的描述有明确局限。

## 4　平均水平、变化幅度与相位

![R06-2 N10742981 与 X04_083 的同窗分解](../figures/ab02.png)

**已验证事实**　N10742981 为 16 卡扩散作业。B 同一批 45 个分钟、3 个刻钟，M0、M1、M2 的分钟 MAE 依次为 290.08、299.64、270.93 W，刻钟 MAE 为 147.73、158.76、125.20 W。放宽到全部 60 个原生合格分钟，M2 为 228.89 W，分母和时段已变。共同刻钟实测水平 1799.70 W，M2 估计 1834.39 W，差 +34.69 W。总偏差 +0.02593 kWh，逐箱绝对偏差和 0.09359 kWh。刻钟实测峰谷差 273.86 W，M2 仅 0.542 W，保留 0.198%。分钟幅差 1688.54 W 和 17.90 W。水平改进不能证明起伏恢复。

|相对区间（秒）|有效秒|实测 W|固定方波 W|密集占比|事后两水平 W|箱内密集段 W|箱内其余 W|
|---|---:|---:|---:|---:|---:|---:|---:|
|4500–5400|896.60|1732.92|1834.73|37.72%|1913.44|1223.67|2041.38|
|5400–6300|897.60|1969.95|1834.26|43.73%|1883.44|1713.89|2168.91|
|6300–7200|897.00|1696.09|1834.18|100%|1602.22|1696.09|无其余|

1. **箱长与周期。** 前半锁定 T=19.973961 秒，60 秒包含约 3.00391 周期，900 秒约 45.05867 周期。去掉评分缺口，仅对模型的连续方波作数学积分，各箱余段在此相位落入同一高态，三刻钟均为 1833.65 W。固定占空比、两态功率、相位锚点，改为整除的 T=20 秒，连续积分均为 1832.60 W。再施加原掩码，近整除和严格整除的幅差分别为 0.54 和 1.41 W。这是在分解方波输出，没有补造缺测实测值。一般近整除只限制可能的幅差，不能推出任意相位的幅差都完全为零。
2. **阶段转换。** 只为事后诊断，按历史 [groups.csv](../../results/groups.csv) 中主规则、60 秒断组、至少两谷的原 M4 候选边界分割上述共同窗。此处分组口径专用于回查旧模型。用这 45 个分钟共同的密集段均值 1602.22 W、其余均值 2101.95 W 与每箱两类有效时间相乘。仅改变驻留比例可产生 311.22 W 幅差，刻钟 MAE 仍有 120.28 W，首两箱排序相反。两类时段的局部水平也在变。直接采用每箱各自均值可按定义还原实测，但不能用于顺推。这里没有证明具体活动原因。
3. **稳定性。** 平移 30 秒保留 3 箱，M2 刻钟 MAE 128.37 W、幅差 1.24 W，实测 290.28 W。提高到每分钟 99% 后无合格共同刻钟，不能作严门槛确认。对这次原点相同的 3 箱，若仅考察三箱整体均值，至少容许 34.69 W 偏差才可能采用 M2。要求每箱都符合时需容许 138.10 W，要求保留幅差时则损失约 273.32 W。对于需追踪峰谷的用途，本例不支持省略阶段变化。

**已验证事实**　X04_083 是 H200 四卡导出的 qlora 记录。前半周期 252.2 秒、初相位锚点 564.5 秒。30 分钟共同窗从 M1 到 M2 的 MAE 为 159.24→139.50 W，2 个刻钟为 7.50→11.19 W。固定其他参数，按原相位、加 1/4、1/2、3/4 周期的分钟 MAE 为 139.50、245.03、244.63、121.69 W，刻钟为 11.19、11.19、21.21、10.18 W。未用后半择优。平移 30 秒后可用 45 分钟与 3 刻钟，M1 与 M2 分别为 172.69 与 129.81 W、10.67 与 12.80 W。99% 覆盖下原比较不变。原共同刻钟峰谷差实测 15.00 W，M2 为 27.42 W，M3 均线为 6.06 W。相位误差和抽样平滑会以不同方向影响峰谷。

## 5　同窗配对与敏感性

按作业先算自身误差，再等权配对。表列总量、可构造数、候选与基准共同合格作业数，然后列箱数和仅一个箱的作业数。末两列是基准减候选 MAE 的中位数 [Q1,Q3]（W）及改善/持平/变差数。卡数分布、可构造但无窗数、不可构造数、均值与分任务结果见 [pairs.csv](../results/ab/pairs.csv) 的 total_mix、common_mix、no_window、unavailable、M0_avg_W、M1_avg_W 等字段。逐作业流失原因见 [branches.csv](../results/branches.csv) 和 [windows.csv](../results/windows.csv)。分组没有作业时不计算分位数。

|层与来源|秒|候选|总→可构造→共同|箱 / 单箱作业|候选 MAE 中位 W|相对 M0|相对 M1|
|---|---:|---|---:|---:|---:|---|---|
{join(pair_rows)}

### 5.1　M3 的两个评分问题

每条记录固定原种子及后续 19 个种子。抽样顺序与相位轨迹均受前半限制。单次 MAE 先评分再看 20 次分布，均线 MAE 先逐箱平均曲线再评分。绝对值为凸函数，后者不会超过同一批的平均单次误差。均线的平滑也可能消去真实峰谷。20 条轨迹代表同一作业的随机实现，不构成 20 个独立作业。A、B 全部切片与每次实现分别保留于 [distribution.csv](../results/ab/distribution.csv)、[draws.csv](../results/ab/draws.csv)。

|B 作业|秒|箱|单次均值 W|单次中位 [Q1,Q3] W|范围 W|均线 MAE W|
|---|---:|---:|---:|---:|---:|---:|
{join(sim_rows)}

### 5.2　M0 减 M1 的各时段配对差

按原点、平移、门槛与时段分别计算，时间有重叠，不累加。卡数列为总卡数=共同作业数。完整的 M2、M2L、M3、M4 和移相结果同样见 pairs.csv。

|层与来源|秒|切片|总→共同|卡数分布|箱 / 单箱作业|中位 [Q1,Q3] W|均值 W|好/平/差|
|---|---:|---|---:|---|---:|---:|---:|---:|
{join(sens_rows)}

## 6　阶段性判断与尚未解决的问题

下面给出 B 共同刻钟已观察到的误差。若要让表内所有作业的 MAE 均可接受，所需绝对容差至少为“最大作业 MAE”。若要求每箱均符合，则至少为“最大箱差”。不同候选各自的可用分母不同，直接比较最大值不代表算法排序。电差列分别先在作业内汇总有符号与绝对量，再列中位数。

|来源|方法|作业与箱|中位 MAE W|最大作业 MAE W|最大箱差 W|该箱作业|有符号 kWh|绝对和 kWh|
|---|---|---:|---:|---:|---:|---|---:|---:|
{join(threshold)}

- 全程事后核算仅需同域有效电量和有效时长。要求矩形表达兼顾闭合时保留累计有效时间。若需保留首尾局部负荷，仍需首尾谷时点或更窄的误差界。M1 相较 M0 需要可观察的启动窗口、谷阈值和剩余主体功率。无可见首谷时不能假定额外修正有益。
- 分钟或刻钟平均若可以接受对应误差，前段常值可作为该条件下的简化参照。M2、M2L 需合格连续间隔、高低态及相位，M3 还需周期和占空比的联合分布。应逐个检查它们相对于 M1 的配对收益。需要描述变化时，应另设峰谷容差，单箱或无先验相位不得作可忽略处理。
- M4 需要可见重复阶段及可靠的外层间距。该输入在 B 层未达有效顺推条件。缺少可用历史时长、结束或阶段日程时，不能把后半常值结果外推到首刻钟、实际终点或完整作业电量。外层周期的适用性、活动因果和新作业表现仍未解决。

## 7　复核与检索

在修订目录用授权输入运行 `python -B src/ab.py --repo ../../.. --out .`，再运行 `python -B tests/ab.py --repo ../../.. --out .`。可将两处 --out 同时换成修订目录内的独立路径。前者调用历史读取与曲线实现，后者不导入本次研究程序，利用原始单卡点的梯形积分、分离有效区间上的端点反算、逐窗电差回加和历史参数分支重查。另对稳定、分阶段、单箱、无谷、切点附近有删失等典型作业替换 B 后半，屏蔽完整记录摘要并延长生成区间，逐时刻检查确定曲线和 20 条随机轨迹。边界合成数据只检查程序。

[历史误差对照](../results/ab/history.csv) 记录新旧评分差。[独立复核](../audit/check_ab.csv) 记录每项偏差与容差。计数零容差，历史有效位数、积分累计和浮点相消误差留 10⁻⁶ 至 10⁻⁵ W、10⁻⁷ kWh 或相应更细的 Wh 余量，仅用于数值核对。原始载荷与历史对象缺失时不能靠公开摘要复建原始曲线。R06-1 对应 [m1](../results/ab/m1.csv)、[pairs](../results/ab/pairs.csv) 和 [scores](../results/scores.csv)。R06-2 对应 [mechanism](../results/ab/mechanism.csv) 和 [cases](../results/ab/cases.csv)，按作业、协议、秒数、方法与 scope 检索。
"""
    (out/'reports').mkdir(parents=True,exist_ok=True)
    (out/'reports/ab.md').write_text(text,encoding='utf-8',newline='\n')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',type=Path,default=Path('../../..'))
    parser.add_argument('--out',type=Path,default=Path('.'))
    build(parser.parse_args().out)
