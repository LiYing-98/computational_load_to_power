# 供 ChatGPT 网页分析的阅读顺序

**专项修订审查稿**　请先读[修订与冻结建议](reports/revision.md)、[主机疑点](audit/host_revision_flags.csv)、[分层误差](validation/host_revision_metrics.csv)和[原版与修订版核对](reproducibility/public_changes.csv)。原报空闲、严格裸空闲、说明性差额与同步差额应分别使用。本版供复核，是否冻结由研究负责人决定。

本阶段研究规划时已开机设备的基础功率。目标是判断哪些设备可直接查值、哪些只能提供情景、哪些必须补测。任务运行时的 GPU 绝对功率模型保持不变。

## 专项修订复核入口

- 对照[数值与计算柜回归](validation/lookup_revision.csv)、[计算柜示例](results/rack_answers.csv)及[原规划示例比对](validation/planning_revision.csv)。两个柜型是互斥的厂商估算，开机柜数只乘一次。
- 对照[正式差额回归](validation/b_revision.csv)、[接口一致性测试](validation/revision_pipeline.csv)及[真实覆盖表](parameters/coverage.csv)。310 W 只用于合成测试。区分可靠差额、GPU 模型对接资格和条件假设。
- 结合[认证主机复核](reports/host_revision.md)、[分层指标](validation/host_revision_metrics.csv)和[逐条预测](validation/host_revision_predictions.csv)，分别评估评分样本变化与重拟合的影响。核对 [N03、N09 原文补录](audit/hardware_revision.csv)对测量资格的影响。
- 以本目录顶层的参数表和程序为准。[旧版存档](reproducibility/baseline/)仅用于重放，勿重复合并到本轮数据。

## 可直接交给分析者的问题

> 请先阅读 reports/revision.md、decision.md 和 report.md，再用 analysis_reference.csv、parameters/coverage.csv、parameters/non_gpu.csv 和 validation/host_metrics.csv 独立核对结论。请区分整机端口、全卡范围、设备状态、统计方法、独立来源族与厂商估算。评估哪些值可以成为规划参数，哪些只能用于敏感性计算。请列出影响结论最大的缺证项及其 reference_id，分别给出 A、B、C 的冻结建议。不要把缺失值当成零，或用认证主机精度代表装卡服务器精度。

## 一次读少量表

1. [摘要](decision.md) 和 [完整报告](report.md) 提供结论与文献链接。可先浏览 [八卡对照图](figures/06_eight.png)。
2. [合并速查](analysis_reference.csv) 是整机主表和非 GPU 表的选列连接，每条 reference_id 只出现一次。67 行含边界、估算、无值和重复平台，不能当作 67 次独立测量。[计量分项](parameters/non_gpu.csv) 以该键回连。T3、T4 和正式差额严格分开。
3. [冻结需求](scope/targets_v1.csv) 与 [判定矩阵](parameters/coverage.csv) 按 target_id 一一对应。60 个整体空闲需求、52 个 N0、52 个 B_b、20 个 S1 共 184 个。S1 标为 N_b 的状态分支。以 target 列分别计数。统计有值时使用 value_kind，单侧界不能当中心。
4. [历史核算](audit/history_recalc.csv) 保留十例和 X10；[映射](scope/mapping.csv) 给出 physical_config、平台、实验族与来源组。新增的 [20 个扩展配置键](scope/extension_counts.csv) 不进入 60 项分母。F09 与 F13 是同一配置的两次任务分配。
5. [估算表](parameters/estimates.csv) 可按 reference_id 与 parameter_id 检视异源假设。parameter_id 对应 [Node_step2 的卡侧输入](inputs/node2/analysis_parameters.csv) 或表内明确标注的情景。不能把分支相加。
6. [认证主机误差](validation/host_metrics.csv) 首选 pool=main、subset=all、weighting=platform，分别查看 split=platform 和 manufacturer。L3_full 与 Huber 的两张紧凑表为 [留平台](validation/host_L3_platform.csv) 和 [留厂商](validation/host_L3_manufacturer.csv)，每表 969 行。完整 [83,966 行预测](validation/host_predictions.csv) 含不同子集、方法和输入层级，可下载原始 CSV。
7. [实装设备误差](validation/installed_metrics.csv) 须区分 strict_channel 与 experiment_only。同评测站三台机器的敏感性结果只用于说明。无独立预测时误差统计为空。
8. [批量结果](results/planning_answers.csv) 按 case_id 回连 18 个问题，五个厂商配置为互斥分支。[台时和规模](results/scale.csv) 与 [混合示例](results/mixed.csv) 都是规划情景。未覆盖台数和功率不能隐含补零。

## 重点反查

- N01 的三个数 171.30、119.00 和 44.60 W 分别扣除了哪些域。N04 的 361 和 369 W 为什么不能解释成差值的 P85。
- N05、F01、F02 是否可合并，N06 对 1,000 台设备提供的约束是什么。检查 [原文定位](evidence/record_sources.csv) 和 [冲突表](audit/conflicts.csv)。
- 核实 [昇腾控制变量](evidence/cn3/controls.csv) 中普通负载 0% 与 CPU 深睡字段的区别。不要把 19 个工具档当成独立试验。
- [下一阶段字段](results/step4_interface.csv) 只预留接口。本阶段没有启动 CPU 动态、其余增量或集群试验。
