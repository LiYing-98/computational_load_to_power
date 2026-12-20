# Node_step2 网页版分析导读

本阶段考察设备在不同空闲状态下消耗多少功率，以及这些参数用于规划时的可信程度。整机部分仅核对既有数据与代表案例。研究没有拟合整机配置模型。

[研究报告](reports/final_research_report.md) · [单页摘要](reports/decision_brief.md) · [43 个设备的四态功率](POWER_TABLE.md) · [图表](figures/README.md) · [核验方法](reproducibility/README.md)

## 从结论追到原始依据

| 研究问题 | 从哪张表开始 | 关键区分 |
|---|---|---|
| 有多少设备真正能估 | [分组统计](coverage_summary.csv)、[逐轮变化](coverage_rounds.csv)、[逐格变化](coverage_changes.csv) | 固定主分母 172。搜索覆盖不等于有值覆盖，D 不填零 |
| 同一型号的不同状态能否直接相减 | [配对设备](coverage_pair_details.csv)、[同组配对](analysis_pairs.csv)、[逐卡统计](audit/control_windows.csv) | 8/43 两端有值，4/43 有同组 A 或 B 观测，其中 2/43 为 A。C 仅限供体假设 |
| 持模、引擎静置与服务待机有什么区别 | [状态参数](analysis_parameters.csv)、[未采用观测](analysis_observations.csv)、[上下文实验](audit/context_response.csv) | 核对软件、并行度、功率限额、物理卡集合、模型和窗口。不用显存或低利用率单独认定 S1 |
| 类比方法在未知设备上有多大风险 | [遮蔽输入](audit/loo_inputs.csv)、[逐折结果](analysis_holdouts.csv)、[误差汇总](analysis_holdout_summary.csv)、[类比清单](audit/transfers.csv) | 按产品或架构留出。7 个任务后持模目标的限额比例法 MAE 46.12 W/卡，MAPE 58.3%。目标迁移路径仍未验证 |
| 如何解释整机功率 | [整机案例](analysis_server_bases.csv)、[选件核验](audit/apa_248.csv)、[历史窗口](audit/previous_server_windows.csv) | 原状态 Nb 与全卡裸空闲 N0 分列。实装和未装卡的整机差额不能当作单卡值 |
| 哪些误差会改变决策 | [同组规模换算](analysis_pair_impact.csv)、[假设算例](analysis_scenarios.csv)、[决策临界值](analysis_decisions.csv)、[补测清单](audit/priority_gaps.csv) | 按受影响的净卡数或卡时放大，共同项先抵消。349.8 kW 为混合算例 |

## 表之间如何关联

1. [范围表](coverage_scope.csv)的 device_id 确定物理对象。P01–P43 为板卡，P44–P45 为整柜，N01–N10 为固定整机案例。[X 编号](coverage_extensions.csv)为新增方向。不可把 45 个入口全部乘四。
2. [覆盖矩阵](coverage_matrix.csv)按 denominator 分组。core 为 172 个主目标，diagnostic 为 172 个诊断目标，rack 为 2 个整柜，server_case 为 20 个整机状态目标。用 target_id 与 [172 行规划表](planning_values.csv)连接。
3. 从规划表的 parameter_id 到 [参数台账](analysis_parameters.csv)。all_variants 包含同一目标的候选编号，按空格拆开。每格只计一次最高适用等级。用 mid_W 作数值核算，用 planning_W_rounded 浏览。区间含义看 range_definition。D 行通过 gap_reason 查原因。
4. 从 source_id 到 [来源登记](source_register.csv)。读 source_family、locator、url、access 和 status。C 级还需跟进 donors、donor_source 和 donor_url。同源转载、同卡重复窗口和重复读数不增加独立硬件数。
5. 计算 S1−S0 用 [配对表](analysis_pairs.csv)已匹配的 S0_W、S1_W、cards。TP2 等子组的基准只取参与设备，不能直接套用整个主机。A、B、C 分开报告。

## 三个可复算的检查点

- P01 的 A1_multi_gpu_tp4_baseline 在同一文件中取 g09–g12 四块卡的均值之和。先算组差 502.34025 − 286.82650 = 215.51375 W，再除以 4，得到 53.8784375 W/卡。
- P06 的 S1 留空。裸空闲、CUDA 上下文和任务后持模均不能替代这一状态。核查 [B200 图表数据](figures/data/04_b200.csv) 与 [待核清单](audit/priority_gaps.csv)。
- 10,000 张卡中若有 20% 待机，且同向偏差 20 W/卡，则误差 40 kW。仅在该比例全年持续 8,760 小时时才对应 350.4 MWh。

## 网页读取

[报告原文](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Node/step2/reports/final_research_report.md) · [四态速查](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Node/step2/POWER_TABLE.md) · [规划 CSV](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Node/step2/planning_values.csv) · [参数 CSV](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Node/step2/analysis_parameters.csv) · [来源 CSV](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Node/step2/source_register.csv)

CSV 使用 UTF-8，部分带 BOM。保留文本型编号和带引号字段。若只能读取一个页面，[速查表](POWER_TABLE.md)可提供全部 43 个方向的整数示例和等级。详细结论以具体部署的台账、原始证据与测量端口为准。
