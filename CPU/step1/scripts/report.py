"""Render the measurement audit and integrated scientific verdict solely from local evidence."""
import pandas as pd
from history import ROOT, read, save, REP

OUT=ROOT/'reports'
A=ROOT/'01_data'
B=ROOT/'02_cpu_contribution'
C=ROOT/'03_cpu_gpu_association'
D=ROOT/'05_evaluation'
M=ROOT/'04_mapping_modeling'


def frame(path):
    return pd.read_csv(path,float_precision='round_trip')


def write(file,text):
    (OUT/file).write_text(text.strip()+'\n',encoding='utf8')


def audit(m):
    v=read(ROOT/'00_protocol/source_versions.json')
    ids=read(A/'metadata_schema_check.json')
    d=m[m.steady_paired]
    med=d[['steady_three_zone_diag_W','P_proxy_W','steady_zone1_W','steady_dram_diag_W']].median()
    samples=[('全部文本',m),('H100',m[m.gpu_model=='H100']),('B200',m[m.gpu_model=='B200']),
             ('官方稳定',m[m.is_stable]),('非稳定',m[~m.is_stable]),('开发主集',m[m.eligible_proxy & (m.split=='development')]),
             ('历史留出主集',m[m.eligible_proxy & (m.split=='confirmatory')])]
    summary='\n'.join(f'|{label}|{len(f)}|{f.model_id.nunique()}|{f.scan_group_id.nunique()}|{f.steady_paired.sum()}|{f.eligible_proxy.sum()}|{f.eligible_verified.sum()}|' for label,f in samples)
    write('measurement_audit.md',f"""
# 任务 A　原始测量、运行身份与分支裁决

**完整 CPU package 可验证样本为 {m.eligible_verified.sum()}。** 现有证据允许在 {m.eligible_proxy.sum()} 次官方稳定运行研究本机可见顶层索引 0 与 2 之和，另有 {m.supplemental_proxy.sum()} 次非稳定运行只作补充。测量域状态为 **proxy_only**。本阶段没有独立节点交流输入标签。[测量裁决](../01_data/measurement_gate.json) · [证据与源码行号](../01_data/zone_evidence_matrix.csv)

## 运行身份和源版本

原始聚合表 {ids['raw_rows']:,} 行，按 GPQA、LM Arena Chat 和 Sourcegraph FIM 筛得 {ids['text_rows']} 行。由十个身份字段逐行还原 run_key，按原始 results_path 连接 Step 2，按 run_key 核对 Step 3 和扫描主表，稳定子集再核验 paper_row_id、具体模型归属和全域外折。每一层均要求键唯一、集合相等、关键字段一致。短 run_id 为 run_key 的 SHA-256 前 16 位，经核对无碰撞。原始行号仅供定位。全部 {ids['n_independent_metadata']} 份轻量头都通过源清单中的 SHA-256 校验。[源清单](../01_data/source_manifest.json) · [行级核对](../01_data/run_identity_audit.csv)

|范围|运行|模型|扫描组|两域有记录且配对|稳定代理主集|完整 CPU 已确认|
|---|---:|---:|---:|---:|---:|---:|
{summary}

各行是同一账本的不同切片。H100 的采集日为 2025 年 11 月 18–22 日，B200 为 23–26 日。两批次无日期交集。B200 的 CPU、DRAM 均为空，缺失机制可能涉及权限、运行环境或配置。没有主机清单可以分离这些因素。原始缺失和排除原因按运行保留。[覆盖表](../01_data/coverage_summary.csv) · [排除表](../01_data/exclusions.csv)

本机 HEAD 为 `{v['local_head']}`，任务书快照为 `{v['reference_commit']}`。对照的 {v['reference_comparison']['same']} 份快照内来源字节一致，{v['reference_comparison']['not_in_snapshot']} 份只在本地来源清单中可用。总体认知文档从本地 Git 指定提交只读提取。与既往冻结指纹直接相交的 {v['prior_overlap_verified']} 份资料匹配。数据 revision、benchmark、Zeus 源码和补查回执见[版本记录](../00_protocol/source_versions.json)。只补取了固定提交的 [runs.py](../00_protocol/runs.py.txt)，共 {v['supplemental_read']['bytes']:,} 字节，Git blob 与冻结记录一致。

## 配对和时间口径

- **设备范围。** 固定 benchmark 脚本检查 CUDA 可见卡数，在本机以同一卡列表启动 vLLM，使用回环地址。Zeus 默认选择进程可见 GPU 和可用 CPU 列表。两套窗口中，逐行 GPU 键集都与配置卡数一致。1、2、4、8 卡分别对应该次运行可见的设备，主机其他任务、物理卡序列号及机器独占情况未知。主机顶层读数也可能包含 driver、服务进程及背景活动。
- **时间范围。** 同一个监视器在 benchmark 起止处及请求进度确定的中段分别开关窗口。每个 Measurement 的 time 为经过秒数，各设备能量同属该逻辑窗口，读取存在先后，未测瞬时同步误差。轻量头截在 timeline 之前，账本起止时间戳留空。原 date 只作采集批次。整段能量仅除以 entire_benchmark_measurement.time，稳态能量仅除以 steady_state_measurement.time。
- **数值。** 直接 RAPL 路径以轮询计数补偿回绕，µJ 转 mJ，再由监视器转 J 并取窗口差值。守护进程路径另取 µJ。固定依赖锁为 Zeus 0.13.1，逐次运行安装版本、后端与回绕记录未保存。逐通道检查有限、非负与零值，时长须为正。当前两个窗口的已记录通道均为正数，没有把缺失替换为 0。无法从两个累计差值排除漏读等系统性误差。
- **交叉复算。** 聚合实测 GPU 功率与原表、Step 3、step8_exp_1 及适用的 Step 8 冻结目标逐条比较，最大绝对差 {m.max_gpu_diff_W.max():.8g} W，容差 rtol=1e−8、atol=1e−6 W。Q_tok 为稳态 GPU 能量除以每 token 能耗再除以稳态时间，Q 另除以全程实际平均输出长度。两项最大复算差分别为 {m.Q_tok_error.max():.3g} token/s 和 {m.Q_error.max():.3g} req/s。Q 不提供外部到达过程。官方稳定资格包含窗口、有效能耗、批填充和级联筛选，不能证明 CPU 瞬时平稳。[字段表](../01_data/field_dictionary.csv)

## RAPL 整数索引能证明什么

Zeus 按 intel-rapl:* 后缀排序建立对象列表。监视器按可见对象列表位置写整数键。顶层 name、路径后缀、列表位置和物理 socket 编号需要独立对照。程序按子域名称识别 dram。现存键值只说明两个子域有可对应的读数。以下统计包括非稳定运行，共 {len(d)} 条，单位 W。

|记录域|稳态中位数|证据裁决|
|---|---:|---|
|顶层 0+2|{med.P_proxy_W:.3f}|proxy_only。0 和 2 分别具有同索引 DRAM 记录，缺少各自名称、覆盖和互斥证明|
|顶层 1|{med.steady_zone1_W:.3f}|unresolved。无对应 DRAM 键，保持独立，不指定 psys 或整机身份|
|三个顶层量算术和|{med.steady_three_zone_diag_W:.3f}|只作异常量级诊断，可能重叠|
|DRAM 0+2|{med.steady_dram_diag_W:.3f}|独立读数已记录，与顶层域的物理关系未知，不参与加总|

[索引诊断图](../figures/02_zones.png) · [逐行双窗口读数](../01_data/paired_run_master.xlsx)

## 有界补查与仍需取得的证据

复用 Step 3 既有排查，补查了轻量头字段并集、本地固定 benchmark Git 树的主机拓扑与 powercap 采集入口、原始脚本、依赖锁和可用采集清单。show_env 的调用只能证明程序含环境输出路径。未取得对应运行的主机日志、域名或独立整机仪表。通用文档无法补全原主机身份。当前仅确认本机可见设备在同一逻辑窗口的配对，不能验证功率专属于某任务或所有记录来自同一台机器。[字段与配置检查](../01_data/metadata_schema_check.json)

最小补证是运行 ID、采集时间与主机标识的关联表，CPU 型号、socket/NUMA 清单，采集时可见 powercap 各顶层和子区的实际路径、name、父子关系与枚举顺序，Zeus 后端、版本及索引映射。另需 GPU UUID 与时间界限以核验完整设备范围。只有核实覆盖、不重叠和独立节点输入端口后，才有条件讨论真实节点分解。
""")


def main():
    m=pd.read_parquet(A/'paired_run_master.parquet')
    audit(m)
    d=m[m.eligible_proxy]
    dist=frame(B/'distribution_summary.csv').query("split=='all' and weighting=='run_equal'").set_index('metric')
    v=frame(B/'variance_decomposition.csv').query("split=='all' and metric=='P_proxy_W'").iloc[0]
    scan=frame(B/'scan_group_variation.csv').query("tier=='primary'")
    cluster=frame(C/'model_cluster_bootstrap.csv').query("split=='all' and metric=='pearson'").set_index('level')
    groups=frame(C/'within_between_association.csv').query("split=='all' and level=='within' and predictor=='P_GPU_W'")
    strata=groups[groups.dimension=='num_gpus'].set_index('category')
    a=dist.loc['P_proxy_W']
    w=cluster.loc['within']
    scores=frame(D/'metrics.csv').query("weighting=='model'").set_index(['split','candidate'])
    strict=frame(D/'strict_metrics.csv').query("weighting=='model'").set_index(['split','candidate'])
    contrasts=frame(D/'paired_contrasts.csv').set_index(['split','candidate','reference'])
    lock=read(M/'candidate_lock.json')
    assert lock['lowest_oof']=='M4a'
    h=scores.loc['confirmatory']
    o=scores.loc['development']
    final=read(M/'final_fit/M4a_proxy_only.json')
    full=pd.read_parquet(D/'scored_predictions.parquet')
    risk=full.query("candidate=='M4a' and split=='confirmatory'").sort_values('abs_error_W',ascending=False).iloc[0]
    q=frame(D/'error_contribution_thresholds.csv').query("weighting=='model' and candidate=='M4a'").set_index(['split','threshold'])
    delta=contrasts.loc['development','M4a','M0']
    add=contrasts.loc['development','M4b','M4a']
    names=['全局固定基载','固定比例','仿射','单折点连续分段','按卡数分层的固定基载','按卡数分层基载加共享斜率']
    models='\n'.join(f'|{c} {name}|{o.loc[c].mae_W:.2f}|{h.loc[c].mae_W:.2f}|{h.loc[c].bias_W:+.2f}|{h.loc[c].rmse_W:.2f}|{h.loc[c].delta_mean:.2%}|{h.loc[c].delta_p95:.2%}|' for c,name in zip(lock['candidates'],names))
    counts=[]
    for n,g in d.groupby('num_gpus'):
        counts.append(f'|{n}|{len(g)}|{g.model_id.nunique()}|{g.P_proxy_W.median():.2f}|{g.P_GPU_W.median():.2f}|{g.proxy_to_gpu.median():.1%}|{g.proxy_share.median():.1%}|{strata.loc[str(n)].pearson:+.3f}|{final["b_by_N"][str(n)]:.2f}|')
    thresholds='\n'.join(f"|{t:.0%}|{q.loc[('development',t)].fraction:.2%}|{q.loc[('confirmatory',t)].fraction:.2%}|{int(q.loc[('confirmatory',t)].n_pass)}/{int(q.loc[('confirmatory',t)].n_runs)}|" for t in [.01,.02,.03,.05])
    save(D/'scientific_verdict.json',dict(status='proxy_evidence_only',verified_cpu_status='unresolved',n_verified=0,
        n_stable_proxy=len(d),n_nonstable_proxy=int(m.supplemental_proxy.sum()),n_missing=int(m.P_proxy_W.isna().sum()),
        support='ML.ENERGY V3 H100, official stable window, integer indices 0+2',reference='M4a',selection='frozen development OOF',
        hypotheses={'A':'global constant useful comparator; count-specific level materially better on observed data',
                    'B':'unsupported','C':'improved vs M0; hinge advantage not replicated on historical holdout',
                    'C-H':'configuration baseline supported as proxy only; no repeatable measured-G increment',
                    'D':'investigate two-GPU errors after measurement validation; need for independent model undecided',
                    'E':'identity unresolved; no new platform, 4-GPU historical holdout missing'},
        development_mae_W=o.loc['M4a'].mae_W,historical_mae_W=h.loc['M4a'].mae_W,
        historical_delta_mean=h.loc['M4a'].delta_mean,historical_delta_p95=h.loc['M4a'].delta_p95,
        engineering_approval=False,verified_mapping_supported=False,verified_mapping_assessed=False,
        next_evidence=['host-linked powercap identity and coverage','repeat independent hosts, especially 2 and 4 GPU','independent synced node power before node attribution']))
    write('final_research_report.md',f"""
# LLM 文本推理中，实测 GPU 功率能否解释主机侧功率变化？

**研究建议是先保留按卡数分层的固定基载 M4a，作为索引 0+2 的代理基线。** 在开发集五折和历史留出上，M4a 的模型等权 MAE 分别为 **{o.loc['M4a'].mae_W:.2f} W** 和 **{h.loc['M4a'].mae_W:.2f} W**。给定卡数后再输入实测 GPU 功率，误差变化均小于 0.03 W。固定比例偏差很大。采集记录没有给出足以识别完整 CPU package 的硬件证据，因此真实 CPU 的功率贡献、节点总功率误差和事前预测能力仍待验证。[科学判定](../05_evaluation/scientific_verdict.json)

## 一、数据与计量边界

从 ML.ENERGY V3 的 1,138 条记录筛出 {len(m)} 次文本推理。H100 批次 {m.steady_paired.sum()} 次有读数，其中 {len(d)} 次符合稳定主集，覆盖 {d.model_id.nunique()} 个模型和 {d.scan_group_id.nunique()} 个配置扫描组。另有 {m.supplemental_proxy.sum()} 次非稳定运行用于描述。B200 批次 {m.P_proxy_W.isna().sum()} 次均缺少 CPU 和 DRAM，采集日期与 H100 完全错开。完整 CPU 已确认样本 **0 条**。[任务 A 计量审计](measurement_audit.md) · [运行账本](../01_data/paired_run_master.xlsx)

同一次运行、同一 Zeus Measurement 内，P_GPU 是可见卡能量总和除以时长，P_proxy 是顶层区 0 与 2 的能量之和除以相同时长。两区都有同索引的 DRAM 子区读数，顶层物理名称、主机身份、覆盖及重叠关系未知。区 1 和 DRAM 单列。统计结果只适用于这一代理定义。官方稳定是筛选条件，无法由窗口均值判断 CPU 的瞬时稳定性。

## 二、绝对量与占比为何给出不同印象

稳定代理功率中位数 **{a['median']:.2f} W**，P10–P90 为 {a.p10:.2f}–{a.p90:.2f} W，跨运行标准差 {a.sd:.2f} W。逐运行先算比值再取中位数，代理/GPU 为 {dist.loc['proxy_to_gpu','median']:.2%}，代理/(代理+GPU) 为 {dist.loc['proxy_share','median']:.2%}。后者只使用两个观测量作分母。[分布表](../02_cpu_contribution/distribution_summary.csv) · [贡献工作簿](../02_cpu_contribution/contribution_results.xlsx)

|卡数|运行|模型|代理中位 W|GPU 中位 W|代理/GPU 中位|代理合计占比中位|主要组内 r|开发拟合基载 W|
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(counts)}

前七列是完整稳定代理主集的描述。组内 r 仅用主要扫描组，最后一列由开发数据按模型等权拟合。卡数从 1 变到 8 时，代理功率的组别中位数相差约 {d[d.num_gpus==1].P_proxy_W.median()-d[d.num_gpus==8].P_proxy_W.median():.1f} W，而 GPU 分母的中位数增加近 3 kW。配置构成足以显著改变比值，不能把它转换成统一固定比例。模型和任务可能在多个卡数组中出现。[分组源表](../02_cpu_contribution/subgroup_summary.csv) · [参数](../04_mapping_modeling/final_fit/M4a_proxy_only.json)

![代理量及两种比值随卡数的分布](../figures/04_by_gpu.png)

全体稳定记录中，代理功率总离差平方和的 {v.between_fraction:.1%} 位于扫描组之间，{v.within_fraction:.1%} 位于组内。主要的 {len(scan)} 组里，组内极差中位数为 {scan.proxy_range_W.median():.2f} W，相对极差中位数为 {scan.proxy_relative_range.median():.1%}，CV 中位数为 {scan.proxy_cv.median():.1%}。GPU 相对极差中位数为 {scan.gpu_relative_range.median():.1%}。这些量反映不同并发实验之间的变化。[变异分解](../02_cpu_contribution/variance_decomposition.csv) · [各组结果](../02_cpu_contribution/scan_group_variation.csv) · [任务 B](task_B_cpu_contribution.md)

## 三、跨部署的负相关能否用于同一部署

全部稳定样本的 Pearson r 为 {cluster.loc['global'].estimate:+.3f}。限定至少四个不同并发上限且 GPU 变化范围合规的 {int(w.n_scan_groups)} 组，共 {int(w.n_runs)} 次运行、{int(w.n_models)} 个模型。对相同记录，原始点 r 为 {cluster.loc['matched_pooled'].estimate:+.3f}，组均值之间为 **{cluster.loc['between'].estimate:+.3f}**，减去各自组均值后为 **{w.estimate:+.3f}**。以具体模型整簇重抽 2,000 次，组内 r 的 95% 描述区间为 [{w.p025:+.3f}, {w.p975:+.3f}]。总体负相关主要反映部署之间的差异。[关联与计量定义](../03_cpu_gpu_association/association_results.xlsx) · [重抽区间](../03_cpu_gpu_association/model_cluster_bootstrap.csv)

![组间与组内关系](../figures/10_within_between.png)

8 卡的组内 r 相对高，但 GPU 每增加 100 W 对应的代理线性拟合增量仅为 {strata.loc['8'].slope*100:.2f} W，且只有 {int(strata.loc['8'].n_models)} 个具体模型。1、2 卡下几乎看不到统一方向。组内均值只用于描述。C 代表并发上限，Q 为估计请求吞吐量，缺少固定 C 下真实到达率变化的独立实验。[任务 C](task_C_cpu_gpu_association.md) · [实际并发扫描](../figures/12_scan_examples.png) · [重复策略敏感性](../03_cpu_gpu_association/sensitivity_summary.csv)

## 四、用相同测试点比较六个条件估计

开发集 {int(o.loc['M4a'].n_runs)} 次运行、{int(o.loc['M4a'].n_models)} 个模型，按具体模型分五折。将最低开发误差候选及全部对照锁定后，用全开发集拟合，先为历史留出的 {int(h.loc['M4a'].n_runs)} 次运行、{int(h.loc['M4a'].n_models)} 个模型生成无代理标签的预测文件并保存指纹，再关联真实记录。历史留出此前已有审计，且缺少 4 卡与 FIM 场景。[候选锁](../04_mapping_modeling/candidate_lock.json) · [预测回执](../04_mapping_modeling/confirmatory_prediction_receipt.json) · [评价源表](../05_evaluation/metrics.csv)

|候选|开发外折 MAE W|历史 MAE W|历史 Bias W|历史 RMSE W|历史 δ 均值|历史 δ P95|
|---|---:|---:|---:|---:|---:|---:|
{models}

各模型等权、模型内逐运行等权。Bias 为预测减观测。全域各候选均返回数值，含显式标出的量程外点。限定在各卡数对应训练功率区间，开发保留 {int(strict.loc[('development','M4a')].n_runs)} 次，历史留出保留 {int(strict.loc[('confirmatory','M4a')].n_runs)} 次，M4a 的 MAE 分别为 {strict.loc[('development','M4a')].mae_W:.2f} W 和 {strict.loc[('confirmatory','M4a')].mae_W:.2f} W。[量程内评价](../05_evaluation/strict_metrics.csv) · [支持范围](../05_evaluation/support_diagnostics.csv)

- M4a 相对 M0 的开发 MAE 降低 {-delta.delta_mae_model_W:.2f} W，{int(delta.n_models_improved)}/{int(delta.n_models)} 个模型改善，前者减后者的配对描述区间为 [{delta.ci_low_model_W:.2f}, {delta.ci_high_model_W:.2f}] W。历史留出五个模型均改善。
- M4b 再加实测 GPU 功率，开发 MAE 变化 {add.delta_mae_model_W:+.3f} W，区间 [{add.ci_low_model_W:+.3f}, {add.ci_high_model_W:+.3f}] W，历史变化 {h.loc['M4b'].mae_W-h.loc['M4a'].mae_W:+.3f} W。缺少可重复的增益。区间跨零不能证明两者严格等效。
- M2 和 M3 能部分捕捉跨配置的量级差异。M3 在开发集优于 M2，历史留出未复现这一排序。M1 的过原点约束无法兼顾单卡和多卡的不同分母。[配对差值](../05_evaluation/paired_contrasts.csv) · [逐模型误差](../05_evaluation/per_model_metrics.csv)

![六项映射比较](../figures/13_model_comparison.png)

### 误差贡献与失败案例

δ = |代理估计值 − 代理观测值| / (代理观测值 + 实测 GPU 总功率)。下表列出 M4a 的研究敏感性阈值。前两列覆盖率采用模型等权，最后一列给出真实行数。没有独立整机计量或工程验收阈值。[阈值表](../05_evaluation/error_contribution_thresholds.csv)

|δ 上限|开发覆盖率|历史覆盖率|历史行数|
|---:|---:|---:|---:|
{thresholds}

历史留出最大绝对误差出现在 {risk.model_id} 的 {risk.task}、{risk.num_gpus} 卡、C={risk.max_num_seqs}，运行 `{risk.run_id}`。GPU 实测 {risk.P_GPU_W:.2f} W，代理实测 {risk.P_proxy_W:.2f} W，M4a 估计 {risk.prediction_W:.2f} W，低估 {abs(risk.error_W):.2f} W，δ 为 {risk.delta:.2%}。该点在训练 GPU 量程内。两卡的历史证据只覆盖两个模型，平均误差无法代替对该类偏差的检查。[失败案例](../05_evaluation/failure_cases.csv) · [任务 D 及分层误差](task_D_mapping_evaluation.md) · [预测工作簿](../05_evaluation/prediction_results.xlsx)

## 五、科研判定与下一步

1. **计量证据为 E，统计结果为 proxy_evidence_only。** 目前无法计算真实 CPU 占整机的比例。优先找回主机与运行的关联、采集时的 powercap 目录及 name、父子关系、socket/NUMA 和实际 Zeus 后端，核对跨域重叠与设备覆盖。
2. **在观测代理域内，按卡数分层的基载值得保留。** 固定比例缺乏支持。现有证据支持卡数提供信息，尚未证明同卡数下 GPU 实测值具有额外的稳定映射价值。卡数可能同时代表不同模型、资源配额和主机背景，不能赋予因果含义。
3. **是否值得独立建模仍取决于真实标签和目标容差。** 优先在已知主机上重复两卡高偏差工况，补充四卡留出和独立主机。保持任务与部署一致，记录 CPU 型号、可用核与线程绑定、后台负荷和分词调度位置。只有在真实标签下仍存在影响应用要求的系统性偏差时，再评估少量可事前获得的 CPU 特征。工程接入还需单独验证 GPU 预测误差传播。

[图件和完整扫描图册](../figures/README.md) · [数据与贡献 HTML](../notebooks/01_measurement_and_contribution.html) · [关联与映射 HTML](../notebooks/02_association_and_mapping.html) · [复现与验收](../reproducibility/README.md)
""")


if __name__=='__main__':
    main()
