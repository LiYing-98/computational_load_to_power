# JointPower Step1 专项修订独立复审

本次公开的是 R1a 原基准修复和 R1b 单日规划入口。结果来自合成情景和数学复核，尚待独立科研审查。未开展全年联算、调度算法、低温制冷扩展或 Step2。

[研究报告](../output/pdf/report.pdf) · [可检索正文](../report.md) · [任务书](../sources/kit/JointPower_step1专项修订任务书与后续研究安排.md) · [数据字典](../interface.md) · [命令与成果索引](../README.md)

## 先核对证据

1. 核对 [R1a 表格](../r1a/results/review/tables.csv) 和 [反例](../r1a/results/review/changes.csv)，检查空闲状态缺失和风冷冲突如何处理，再对照 [0、200、250 W 的分项变化](../r1a/results/review/rp_delta_daily.csv)。
2. 对照 [24 个规划点](../rho_evidence/check_01/run_01/planning/points24.csv)、[反例清单](../rho_evidence/check_01/run_01/planning/negative.csv) 与 [双路径回执](../rho_evidence/check_01/summary.json)，区分原模型拒绝、直接预测和估算。检查同一主机的 CPU 及剩余项是否重复。
3. 从 [日内逐段台账](../results/batch_A/mixed/segments.csv) 复核训练台时、热状态、损耗、峰窗与 [代理值敏感性](../results/sensitivity/summary.csv)。检查 [天气越界](../results/batch_A/weather_gap/summary.json) 后未知入口是否保持缺失。
4. 查阅 [综合验收](verified/acceptance.json) 和 [独立重算](independent.json)。复现符合性不提供目标站的实测精度。

## 离线复核与版本

下载本目录的 JointPower_step1_R1ab.zip 及 .sha256 校验文件，解压到独立短路径，先读根目录 START_HERE.md。内含原 Step1 共享依赖切片和 16 张对照表。按修订版总说明使用 Python 3.12 标准库运行完整性检查、R1a 重建和 R1b 归档数学复核。GPU 实调另需完整受信项目、登记权重和匹配依赖。

基准版本为 [9945bdfd](https://github.com/LiYing-98/computational_load_to_power/tree/9945bdfded764e3910944d83623a4272ef364c8f/JointPower/step1)。本次只在 revision 目录中新增内容。原始本地归档保留，公开版处理范围如下。

- 以原复审包的 1,955 个修订文件为准，保留研究程序、正式输入、试验和反例、两次运行、全部图表、报告、原始模型响应、验算器及来源。排除调试试跑、重复解压树、临时缓存、无关的全仓工作树列表。
- 158 份运行记录中的本机物理路径以 ROOT、WORKSPACE 和 python 等占位符表示。20 个辅助系统回执沿用仓库的 auxiliary.json 命名，调用记录和依赖摘要同步更新。R1a 的 check_chain.py 采用原仓库已发布的兼容版，增加对两种文件名的识别，核算和容差不变。原程序、输入数据、功率及能量结果、数值核验和图件均未改动。
- [公开副本调整清单](public_changes.csv) 列出文件名或摘要变化。before 和 after 清单记录原研究时的工作树，保留当时的摘要。公开版复审包、摘要和解压验证记录在仓库 review 目录，包内不嵌套自身。仓库的 SHA256SUMS.txt 覆盖修订目录中除清单自身外的所有发布文件。
