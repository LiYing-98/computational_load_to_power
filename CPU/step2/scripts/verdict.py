"""Synthesize, without fitting or editing candidate choices. Tables retain conditional support."""
from report_ab import *
def data(p):return pd.read_csv(p)
def simple(df):return json.loads(df.to_json(orient='records',double_precision=12,force_ascii=False))
def show(v,n=3):return ('—' if pd.isna(v) else f'{v:.{n}f}')
def stored(name,p):return p.relative_to(R).as_posix()
def verdict():
    ac=read(A/'acquisition_receipt.json');gate=read(A/'measurement_gate.json')
    h=data(B/'hardware_session_summary.csv').set_index('family').loc[list(names)]
    start=data(B/'state_contrasts.csv').dropna(subset=['ref_W']).set_index('family')
    w=pd.read_parquet(A/'window_power.parquet');main=w.query('is_primary and eligible_pair').set_index('run_id')
    up=data(A/'upstream_reproduction.csv')
    group=data(C/'demand_response_summary.csv')
    within=data(C/'within_between_association.csv').query('weighting=="run"').set_index(['family','scope'])
    d=data(D/'scale_summary_all.csv').query('stream=="cpu" and weighting=="run"')
    scale=d[d.is_primary].set_index(['family','scale'])
    startup=d.query('window_type=="startup" and scale=="1s"').set_index('family')
    sync=data(D/'association_summary.csv').query('is_primary and scale=="1s" and weighting=="run"').set_index('family')
    choices='evaluation=="condition" and support=="full" and weighting=="run"'
    results=data(E/'evaluation_metrics.csv').query(choices).set_index(['family','candidate'])
    cont=data(E/'paired_contrasts.csv').query(choices).set_index(['family','candidate','baseline'])
    level=data(E/'support_and_thresholds.csv').query('evaluation=="condition" and candidate=="M0" and scale=="window"').set_index(['family','metric','threshold'])
    se=data(E/'scale_evaluation.csv').query('evaluation=="condition" and candidate=="M0" and weighting=="run" and scale=="1s"').set_index('family')
    fitted=read(E/'parameters/training_parameters.json')['models']
    pars={i['family']:i['intercept_W'] for i in fitted if i['evaluation']=='condition' and i['candidate']=='M0'}
    pred=pd.read_parquet(E/'predictions.parquet').query('evaluation=="condition" and candidate=="M0"')
    worst=pred.loc[pred.abs_error_W.idxmax()]
    assert worst.run_id=='offline_000076'
    case=main.loc[worst.run_id]
    profile=pd.read_parquet(D/'multiscale_profiles/paired.parquet',filters=[('window_id','=',case.window_id),('scale','=','1s')])
    profile=profile[profile.valid].sort_values('bin_id').copy()
    profile['relative_s']=profile.t0_s-(case.start_s if profile.t0_s.min()>1000 else 0)
    # Visual diagnostic from D21 only, never defines state labels.
    profile['comparison']=np.select([profile.relative_s.between(5,25,inclusive='left'),profile.relative_s.between(28,33,inclusive='left')],['earlier','excursion'],default='other')
    csv(profile,E/'offline_000076_diagnostic.csv')
    desc=profile.groupby('comparison')[['cpu_W','gpu_W']].mean()
    assert len(desc)==3
    def counts(part):return dict(n=len(part),under3=int((part.cpu_range_pct<=3).sum()),under5=int((part.cpu_range_pct<=5).sum()),under10=int((part.cpu_range_pct<=10).sum()))
    sc={k:counts(g) for k,g in group.groupby('segment')}
    cp=group[(group.family=='rate')&(group.segment=='full')].sort_values('scan_group_id')
    scales=['native','1s','5s','10s','30s','60s']
    shape={}
    for k in scales:
        vals=scale.xs(k,level='scale')[['n_runs','n_bins','cv_p50','std_W_p50','oracle_mean_mae_W_p50']].reset_index()
        shape[k]=dict(primary=simple(vals),status='inconclusive' if k=='60s' else 'partially_supported',
           interpretation={'native':'记录细波动与极端，保留原始间隔；不用作跨仪表亚秒推断。','1s':'常量可近似多数执行窗，保留局部失效与启动状态。','5s':'有条件使用，排除短窗。','10s':'注意仅长窗有支持。','30s':'只限在线定时。','60s':'无主窗达到五箱，不能给稳定性结论。'}[k])
    assocrows=[];summary=[];detail=[];cases=[];metrics=[]
    for f,n in names.items():
        g=h.loc[f];m=results.loc[(f,'M0')];r=within.loc[(f,'within')];t=sync.loc[f];a=se.loc[f]
        gt=cont.loc[(f,'M3','M0')]
        param=pars[f]
        assocrows.append([n,show(r.pearson),show(r.cpu_per_100W),show(within.loc[(f,'within_condition')].pearson),int(t.pearson_n),show(t.pearson_p50),show(t.per100_W_p50)])
        summary.append([n,int(g.n),f'{g.cpu_median_W:.2f}',f'{g.cpu_p10_W:.2f}–{g.cpu_p90_W:.2f}',f'{g.cpu_sd_W:.2f}',f'{g.median_gpu_W:.2f}',f'{g.median_cpu_share:.2%}'])
        detail.append([n,int(m.n_scored),show(param,2),show(m.mae_W),f'{m.mape:.3%}',show(m.abs_p95_W),show(m.max_abs_W,2),f'{m.delta_p95:.3%}',int(level.loc[(f,'absolute_W',5)].n_pass),int(level.loc[(f,'relative',.01)].n_pass)])
        cases.append([n,*[show(results.loc[(f,k)].mae_W) if (f,k) in results.index else '—' for k in ('M0','B_group','M2','M3','M3_group','M3_adjusted')],f'{gt.delta_mae_W:+.3f}',show(a.mean_run_mae_W)])
        metrics.append(dict(family=f,constant_W=param,n=int(m.n_scored),mae_W=m.mae_W,rmse_W=m.rmse_W,mape=m.mape,abs_p95_W=m.abs_p95_W,max_abs_W=m.max_abs_W,delta_p95=m.delta_p95,within_5W=int(level.loc[(f,'absolute_W',5)].n_pass),within_1pct=int(level.loc[(f,'relative',.01)].n_pass),mean_1s_run_mae_W=a.mean_run_mae_W,within_r=r.pearson,cpu_per_100W=r.cpu_per_100W,r_1s=t.pearson_p50,r_1s_n=int(t.pearson_n),M3_minus_M0_W=gt.delta_mae_W))
    n=len(main)
    common=dict(dataset='NLR 312 v2, Llama-3.1-70B-Instruct',definition='proxy_only; top-level RAPL 0+1, joint intervals with four NVML GPUs for paired metrics. Single-stream CPU for D distribution.',sessions=3)
    def rq(status,answer,scope,number,values,paths,uncertainty,alternative,trigger):
        ev=[p.relative_to(R).as_posix() for p in paths]
        assert all((R/p).is_file() for p in ev)
        return dict(**common,status=status,conclusion=answer,evidence_grade='P / conditional observations only',state_and_scale=scope,n=number,key_numbers=values,artifacts=ev,uncertainty=uncertainty,alternative_explanation=alternative,next_trigger=trigger)
    qs={
      'RQ1':rq('inconclusive','两个顶层索引可追溯，完整 package、覆盖颗数与 core 包含关系未获逐机证明。','原生通道及全体调用',len(up),dict(V=gate['V'],P=gate['P'],B=gate['B'],official_max_abs_W=up.max_abs_W.max(),reference_sockets=2),[A/'measurement_gate.json',A/'domain_evidence_matrix.csv',A/'upstream_reproduction.csv',OUT/'external_evidence.md'],'缺采集版本与原始拓扑。','core 可能为嵌套的部分核。','取得同一作业的 powercap 树、物理插槽映射及采集版本。'),
      'RQ2':rq('partially_supported','主窗均值集中，两次服务启动相对较低。系统与加载后空闲、压力均无同域实测。','运行主窗及两次启动等待',n,dict(primary=simple(h.reset_index()),startup=simple(start.reset_index())),[B/'hardware_session_summary.csv',B/'state_contrasts.csv',B/'state_anchor_registry.csv'],'每模式只有一个会话。','主机背景负载和服务加载过程也会改变均值。','同机交错重复测量空闲、加载、启动、执行及压力。'),
      'RQ3':rq('partially_supported','各组的需求水平中位数变化有限，在线定时仍有可见趋势，未证明严格恒定、饱和或共同平台。','定时 1–100 req/s，有限 10–1000 req/s；离线 batch 25–1000',n,sc,[C/'scan_group_manifest.csv',C/'demand_response_summary.csv',C/'request_semantics_audit.csv'],'只有计划需求，固定时长扫描有顺序混杂。','主机漂移、总请求数、种子和工作量可能共同变化。','同机随机交错真实到达率并记录队列和逐请求事件。'),
      'RQ4':rq('unsupported','不支持跨三模式稳定的 CPU–GPU 映射。有限请求同条件重复的关联趋近零。','主窗均值和同窗 1 s 有效箱',n,metrics,[C/'within_between_association.csv',D/'association_summary.csv',E/'paired_contrasts.csv'],'短窗、近常量和 NVML 平滑限制相关判断。','共同需求与阶段变化可形成表观关联。','同状态和需求下跨作业复现有实际瓦数价值的配对增益。'),
      'RQ5':rq('partially_supported','多数执行窗秒级波动小，启动与个别执行窗不能用单一常量描述细节；一分钟证据不足。','原生间隔至 60 s；执行与启动分列',n,dict(primary=shape,startup=simple(startup.reset_index()[['family','cv_p50','oracle_mean_mae_W_p50']]),failure=worst.run_id),[D/'scale_summary_all.csv',D/'scale_summary_matched.csv',D/'energy_consistency.csv',E/'offline_000076_diagnostic.csv'],'粗尺度样本收缩，整机容差未知。','异常间隔与非任务负载也能影响峰值。','需保留峰值或分钟形态时，验证时钟与更长独立窗口。'),
      'RQ6':rq('partially_supported','保留每模式同会话训练中位数 M0 为条件参照；无物理归一化或工程认定。','同会话未见需求水平，整窗为主、秒级另评',len(pred),metrics,[E/'evaluation_metrics.csv',E/'support_and_thresholds.csv',E/'reference_power_registry.csv',E/'failure_cases.csv'],'留出仅为条件内插与局部外推，单平台。','会话固定偏置可能比独立需求响应更强。','补主机和物理验表后外部检验；仅在残差影响目标时增加复杂度。')}
    obj=dict(stage='CPU_step2',measurement_status='proxy_only',verified_full_cpu=False,verdict='proxy_evidence_only',mean_power_structure='M0 per observed session and mode, training lower median; conditional baseline only',shape_structure_by_timescale=shape,
        demand_response_evidence=sc,gpu_mapping_increment={x['family']:x['M3_minus_M0_W'] for x in metrics},gpu_increment_unit='MAE(M3) minus MAE(M0) W; negative favors M3',
        hardware_scaling_status='inconclusive: one platform, actual packages unresolved',state_anchor_status='two startup waits; no paired idle, loaded idle or stress anchor',
        evaluation_scope='same-session held-out levels; no new host or SKU, no GPU predictor',engineering_approval=False,
        hypotheses=dict(H0='partially_supported',H1='inconclusive',H2='partially_supported',H3='unsupported',H4='inconclusive',H5='supported'),
        next_stage_recommendation='只补计量身份、独立状态和按主机留出的最小复测。可平行开展 DRAM 边界核验；先有整机同步读数再定义 Residual。暂不启动复杂 CPU 建模。',**qs)
    save(E/'scientific_verdict.json',obj)
    def three(key):return '、'.join(f'{x[key]:.2f}' for x in metrics)
    def diff(k,base):return '、'.join(f'{cont.loc[(f,k,base)].delta_mae_W:+.3f}' for f in ['rate','finite'])
    def sval(f,k):
        r=scale.loc[(f,k)]
        return f'{r.cv_p50:.3%} / {int(r.n_runs):,}' if r.n_runs else '不足 / 0'
    high=sc['high'];full=sc['full']
    rows=[['约 0.1 s' if k=='native' else k,*[sval(f,k) for f in names]] for k in scales]
    brief=f"""**在这三次采集各自的执行条件下，先用一个常量估算运行平均功率。** 按在线定时、有限请求、离线批量排序，用各会话开发集的中位数作为常量，在 {len(pred)} 次整需求水平留出运行上，平均绝对误差分别为 **{three('mae_W')} W**。这是 RAPL 双顶层代理的条件评价。没有证据表明三台主机通用一个常量，或换到新机器仍有这些误差。

**启动和短时异常需单列。** 主窗内 1 s 变异系数中位数均低于 0.6%，两次在线启动等待却达到 {startup.loc['rate'].cv_p50:.2%} 和 {startup.loc['finite'].cv_p50:.2%}。离线运行 {worst.run_id} 的全窗均值被低估 {worst.abs_error_W:.2f} W。没有主窗提供至少五个有效的 60 s 箱。

**暂缓扩大 CPU 模型。** 优先补充逐机计量域、独立空闲与压力记录和跨主机验证。可以另行核对 DRAM 域。整机剩余功率还需要同窗整机计量，不能从本次数据相减得到。"""
    final=f"""# CPU_step2　同一主机的推理 CPU 功率能简化到什么程度

## 研究摘要

{brief}

[逐题科学裁决](../05_simplification/scientific_verdict.json) · [图册](../figures/README.md) · [原始计量审计](measurement_audit.md) · [时间基准](timebase_audit.md) · [复核范围](../reproducibility/README.md)

## 1　原始计量能确认到哪一层

使用 [NLR 数据目录]({ac['catalog']}) v2 的原始 RAPL 能量、NVML、作业配置、服务及调用日志。[论文](https://arxiv.org/abs/2604.07345v1)中的平台为双路 AMD EPYC 9554，每颗 64 核，四卡 H100 SXM 80 GB。三份推理作业都能核对 Slurm CPU 资源数 128、四卡观测和同机时钟。未得到逐机的拓扑、功率限制、内存配置或实际采集后端版本。每个模式各自对应一个作业、一台不同主机，跨模式差异无法识别硬件或任务的独立作用。

官方代码把两个顶层与两个 core 一起求和再加四块设备。按上游规则独立重建 {len(up):,} 份合计曲线，全部等长，最大逐点绝差 {up.max_abs_W.max():.2e} W。core 可能嵌套于顶层域，无法验证物理可加性。本研究只对顶层 0 和 1 做正向能量差分，core 单列。完整封装 V 为 {gate['V']}，代理 P 为 {gate['P']:,}，主窗缺失 B 为 {gate['B']}。由此所有功率结论均限定在 P。计量判据和样本名单在结果分析前锁定。[域判据及原始证据](external_evidence.md) · [采集版本和许可](../00_protocol/upstream_license_and_citation.md)

## 2　状态和平均功率

{table('模式 主窗数 CPU代理中位/W P10–P90/W 跨运行SD/W 四卡中位/W 两项中CPU份额',summary)}

按实际共同覆盖时间积分，每次运行等权。{int(h.full.sum()):,} 个主窗覆盖完整，其余主窗只计有效时段。CPU 份额按每窗 C/(C+G) 后取中位数，不代表整机。定时使用协议内段 180 s，有限请求用结果日期回推执行时长，离线取日志执行窗。两次在线主窗平均值较各自启动等待均值高 {start.loc['rate'].difference_W:.2f}、{start.loc['finite'].difference_W:.2f} W。启动含加载和等待，不能当作空闲。缺少独立系统待机、加载后待机、压力及可验证的排空边界。[状态及分通道报告](task_B_state_power.md)

![运行间分布](../figures/states/B01_levels.png)

## 3　给定部署后，需求变化的解释力

按作业、数据集、输出策略、可用种子等建立 {full['n']} 个部分匹配扫描组。在线定时为 1–100 req/s，有限请求为 10–1,000 req/s 的**配置值**，离线为批量 25–1,000。客户端实际发送率和服务端接纳率未知。完成吞吐量不能冒充外部到达率。定时实验的请求总数也随配置速率增加，且扫描按顺序进行。

先对每组同一需求的重复取中位数，再以组内极差除以中位数。全段有 {full['under5']}/{full['n']} 组不超过 5%，{full['under3']}/{full['n']} 组不超过 3%。高需求段对应 {high['under5']}/{high['n']} 和 {high['under3']}/{high['n']}。在线定时的 InstructCoder 与 MLPerf 从低到高端点仍变化 {cp.iloc[0].cpu_delta_W:+.2f}、{cp.iloc[1].cpu_delta_W:+.2f} W。可观察到经验性的窄幅区间，但未证明严格恒定、设备饱和或存在统一阈值。[分组定义及重复敏感性](task_C_mean_power_association.md) · [MLPerf 扫描图](../figures/association/C_rate_MLPerf.png)

## 4　GPU 是否提供稳定的 CPU 映射

{table('模式 组内r CPU变化W/100W 同条件重复r 1s有效运行 1s相关中位 1s斜率中位W/100W',assocrows)}

组内结果先扣除各扫描组的均值，同条件再固定需求及记录的匹配因素。定时没有可比重复。有限请求控制需求后相关接近零，离线仍有弱关联且对个别条件敏感。秒级只在变化量可辨的配对运行内计算，系数中位数与跨运行斜率含义不同。定时和有限请求的组内平均关系折算到每增加 100 W GPU，CPU 仅增加约半瓦或更少。共同需求、服务阶段、时间偏移和仪表平滑都能形成或改变这种关联。未根据时滞峰值移动时钟。[零滞后及边界诊断](task_D_temporal_multiscale.md)

## 5　时序形态和时间尺度

下表各格为运行内 CPU 代理 CV 的中位数与合格运行数。要求至少五个足宽箱，每箱实际覆盖不少于 95%。各尺度的样本不同，不能把筛掉短窗产生的差异全部解释为平滑效果。[同一时间支持的对照图](../figures/temporal/D_matched.png) · [分箱能量](../04_temporal_analysis/energy_consistency.csv)

{table('尺度 在线定时 有限请求 离线批量',rows)}

在 50 req/s 的定时实例中，主窗内主要是小幅起伏，CPU 均值 {main.loc['rate_000050'].cpu_W:.2f} W，P5–P95 为 {main.loc['rate_000050'].cpu_p5_W:.2f}–{main.loc['rate_000050'].cpu_p95_W:.2f} W。完整调用的开头有更明显的尖峰。推理原生间隔约 0.1 s，约 0.2 s 的训练边界样本单列。GPU 轮询频率不能当成仪表响应频率。

![定时实测与局部](../figures/temporal/D10_trace.png)

[同一条运行的六个尺度](../figures/temporal/D10_scales.png) · [有限请求实例](../figures/temporal/D02_trace.png) · [启动等待实例](../figures/temporal/D16_trace.png) · [全案例索引](../figures/temporal/README.md)

如果事先知道每个主窗真实均值，用常量近似 1 s 曲线的运行内 MAE 中位数为 {'、'.join(show(scale.loc[(f,'1s')].oracle_mean_mae_W_p50) for f in names)} W。启动等待则为 {startup.loc['rate'].oracle_mean_mae_W_p50:.2f} 和 {startup.loc['finite'].oracle_mean_mae_W_p50:.2f} W。这是对形态误差的事后诊断，实际预测还要计入估计均值的误差。60 s 在定时主窗最多 3 箱，另两类也未达到门槛。外层调用包含不同阶段，不能替代主窗。

### 一条真实失效记录

离线批量 {int(case.batch_size)}，运行约 {case.duration_s:.1f} s。代理均值 {case.cpu_W:.2f} W，原生峰值 {case.cpu_max_W:.2f} W。在图中突变前的第 5 至 25 s，1 s 分箱的 CPU / GPU 平均为 {desc.loc['earlier'].cpu_W:.1f} / {desc.loc['earlier'].gpu_W:.1f} W。在第 28 至 33 s 变为 {desc.loc['excursion'].cpu_W:.1f} / {desc.loc['excursion'].gpu_W:.1f} W。代理上升与 GPU 一度下降同时出现。两段由图后选取，只用于说明这一案例，无法确定是后台负载、调度还是计算阶段切换，也不估计发生频率。[逐秒记录](../05_simplification/offline_000076_diagnostic.csv)

![异常运行](../figures/temporal/D21_trace.png)

## 6　最简单可保留的结构

M0 为该会话开发样本的下中位数。每个模式按完整未见需求水平留出，重复记录同侧。训练与留出来自相同会话，评价对象是已知条件内的新水平。下表采用全部留出支持和运行等权。δ 为单次 CPU 绝对误差除以实测两项合计。最后两列为满足假设容差的运行数。

{table('模式 留出 M0/W MAE/W MAPE P95绝差/W 最大绝差/W δ的P95 ≤5W 相对≤1%',detail)}

{table('模式 M0 分组常量 M2需求 M3实测GPU 分组GPU 需求加GPU M3减M0 M0的1s误差',cases)}

上表单位 W。前六项为相同留出上的平均绝对误差，最后一项先对每个合格窗口的 1 s 箱算 MAE 再做运行平均。M2 在分组常量上加入计划速率，两个在线模式的增量为 {diff('M2','B_group')} W。再加入实测 GPU 后相对于 M2 的变化为 {diff('M3_adjusted','M2')} W。离线无外部速率，未套用 M2。部分 GPU 输入超过训练量程，按全量与域内分别审查。没有第二个独立会话，不能从细小差值断言严格等效，无法给出跨会话收益区间。未调用既有 GPU 预测器。[候选及支持域](task_E_simplification.md) · [同支持增量](../05_simplification/paired_contrasts.csv) · [容差图](../figures/simplification/E07_thresholds.png)

若只关心这三种主窗的均值，并把 5 W 作为探索性单次容差，M0 有 {sum(k['within_5W'] for k in metrics)}/{len(pred)} 次落在范围内。若每次都必须通过，离线已有反例。若目标是捕捉启动、峰值或秒级越限，均值模型不能替代时序验证。这些探索值没有构成工程验收条件。

## 7　物理归一化、前阶段与下一步

单颗 EPYC 9554 的名义 TDP 360 W，平台双路名义 720 W。未核实实际覆盖域及每台主机的功率配置，不赋予代理值物理 TDP 系数。缺少同域压力、系统空闲和加载后空闲，压力系数和动态系数同样未决。任务极值不能充当标定。即使补齐本机身份，单一 CPU 型号仍无法证明跨型号缩放。[物理参考表](../05_simplification/reference_power_registry.csv)

CPU_step1 的 ML.ENERGY 整数域 0+2 与 NLR 顶层 0+1 分开处理。两套观测都支持特定运行条件下平均值相对集中。启动强波动、离线短时突变和定时需求趋势限制了全程统一常量的解释。两边都没有通过完整 CPU 计量门，不能互相校准瓦数。[历史证据](mlenergy_followup_evidence.md) · [分布对照](../figures/states/B04_history.png)

|假设|本阶段判断|后续触发条件|
|---|---|---|
|H0 条件基载|部分支持，限同会话执行均值|新主机留出仍满足指定瓦数容差|
|H1 状态基载|启动与执行有差异，完整状态体系未决|同机重复系统待机、加载后空闲、启动、推理与压力|
|H2 需求响应|在线定时有局部收益，其余有限|固定硬件，随机交错实际到达率，保留队列及完成事件|
|H3 GPU 映射|稳定增益缺乏支持|同状态独立作业复现有实际意义的 W 增益|
|H4 独立复杂因素|局部失效存在，机制未决|越限重复出现，增加 CPU 利用率、频率、进程与调度日志|
|H5 计量或覆盖不足|成立|锁定采集器版本、RAPL 目录与 name、socket 和 NUMA 映射|

建议 CPU_step3 限于小规模补证。先在同型号第二台主机交错复测，按整台主机留出。需要 60 s 分布时，每次目标状态至少覆盖五个完整有效分钟并留出缺测余量。若关心硬件迁移，再增加第二种 CPU 型号和负荷匹配实验。DRAM 可独立审计计量域，Residual 需同窗节点输入功率、独立分项和非重叠证据。未在本阶段启动后续实验。
"""
    emit(OUT/'final_research_report.md',final)
    emit(OUT/'executive_summary.md','# CPU_step2　结论摘要\n\n'+brief+'\n\n[完整证据](final_research_report.md) · [实测代表图](../figures/temporal/D10_trace.png) · [例外](../figures/temporal/D21_trace.png)')
    emit(R/'README.md',f"""# CPU_step2　推理负荷下的 CPU 功率

{brief}

**建议从[完整研究报告](reports/final_research_report.md)或[实测时序图册](figures/temporal/README.md)开始。** 全部资料留在本地。后续使用请保留[上游署名和完整许可](00_protocol/upstream_license_and_citation.md)。

|主题|报告|人工查看|离线笔记|
|---|---|---|---|
|计量和时间|[计量](reports/measurement_audit.md) · [时间](reports/timebase_audit.md)|[审计表](01_data/data_audit.xlsx)|[计量与状态](notebooks/01_data_measurement_and_states.html)|
|状态贡献|[状态](reports/task_B_state_power.md)|[结果表](02_state_power/state_power_results.xlsx)|[实测分布](figures/states/B01_levels.png)|
|需求与关联|[平均功率](reports/task_C_mean_power_association.md)|[结果表](03_mean_power_association/mean_power_results.xlsx)|[逐组复查](notebooks/02_mean_power_association.html)|
|时序|[多尺度](reports/task_D_temporal_multiscale.md)|[结果表](04_temporal_analysis/temporal_results.xlsx)|[原始及多尺度](notebooks/03_temporal_and_multiscale.html)|
|简化|[模型](reports/task_E_simplification.md)|[结果表](05_simplification/simplification_results.xlsx)|[简化结论](notebooks/04_simplification_and_verdict.html)|

[研究边界](00_protocol/study_scope.md) · [图件索引](figures/README.md) · [数据字典](00_protocol/data_dictionary.md) · [科学裁决](05_simplification/scientific_verdict.json) · [运行说明](reproducibility/README.md) · [验收回执](reproducibility/acceptance_receipt.json)

在本目录使用 Python 3.12 和记录的依赖运行 python run.py verify 核对本地结果。新建副本重算的命令和依赖范围见运行说明，禁止覆盖原冻结物。
""")
    print('verdict',n,len(pred),desc.round(2))
if __name__=='__main__':verdict()
