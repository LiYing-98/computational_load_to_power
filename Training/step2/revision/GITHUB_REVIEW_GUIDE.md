# Training Step2 专项修订研究审查指南

[中文主报告](reports/revision_report.md) · [Q1–Q6 修订对照表](reports/changes.csv) · [五组图件与源表](figures/index.csv) · [字段说明](FIELDS.md) · [大表索引](web/index.md)

本次仅审查 Training Step2 的 Z00–Z08 专项修订。技术验收完成，科研结论待负责人复审。原 H02、H03 仍受阻。未开展模型拟合、后续阶段或在线推理实验。[修订前的 Step2 版本](https://github.com/LiYing-98/computational_load_to_power/blob/978734189a949dd1f5b8818704c35c9ecef48bfe/Training/step2/README.md)固定在 `978734189a949dd1f5b8818704c35c9ecef48bfe`。

## 建议给网页版 ChatGPT 的提问

> 请对照主报告、逐题修订表和原 Step2 结论，分别判断 Q1–Q6 哪些有充分支持，哪些需收窄适用条件。请从明细独立复算关键量，列出文件路径、筛选条件、分母、统计权重和单位。区分原始实测复核、派生明细重算和审查意见对照。检查短缺测、尾段、设备口径及联动配置对结论的影响。标注未读取或不能核验的材料。最后按重要性列出须修订之处与尚需补充的实测证据。

## 按证据读表

| 问题 | 建议核查的资料 | 解释边界 |
|---|---|---|
| 结论如何变化 | [比较协议](audit/protocol.md) · [方法变更](audit/method_changes.csv) · [原验收](audit/original_acceptance.csv) · [本轮验收](audit/acceptance.csv) | 技术检查与科研批准分别判断 |
| 低谷分布与规模差 | [Z01–02](results/z12/report.md) · [位置](results/z12/locations.csv) · [事件](results/z12/event_jobs.csv) · [守恒](results/z12/conservation.csv) · [分解](results/z12/closure.csv) | 区分作业等权和合并时长，比较严格连续与跨短缺测合并 |
| 分钟与刻钟 | [Z03、Z05](results/z35/report.md) · [共同时间](results/z35/runs.csv) · [配置](results/z35/settings.csv) | 区分 S01 与 X04、主样本与受限样本，联动参数不能直接解释为单因素效应 |
| 末次评估与裁边 | [Z04](results/z04/report.md) · [逐事件](results/z04/pairs.csv) · [尾段](results/z04/terminal.csv) · [对象索引](results/z04/sources.csv) | 原报 node_0，十次运行不能按十套硬件计数 |
| 输入时点和历史修正 | [目标](results/targets.csv) · [候选输入](results/inputs.csv) · [映射](results/input_map.csv) · [历史修订](prior/corrections.csv) · [端口](prior/hardware_counts.csv) | 区分事前可知、事后诊断和标签，端口匹配与覆盖合格分别计数 |
| 如何复核 | [967 条记录](audit/rechecks.csv) · [重建记录](reproducibility/rebuild.csv) · [原回执](reproducibility/receipt.json) | 报告、审查表和自动重建结果分开核查 |

完整 CSV 均在原路径。超过 450,000 字节的 5 张表另附 [分片索引](web/index.md)及[行号清单](web/parts.csv)，每片至多 2,000 条记录。完整表与分片是同一份数据，只计一次。若网页工具未能读取仓库，可上传本目录完整 ZIP。单独查阅时可用 GitHub 的 Raw 链接。

## 公开版本和复现范围

- [逐文件对照](PUBLIC_SCOPE.csv)覆盖[原清单](reproducibility/outputs.csv)登记的 113 件和清单自身、最终回执、核验日志，共 116 件。正文仅替换来源链接，README 补充发布提示。[输入核验表](audit/inputs.csv)中 8 个 MIT 受限原始对象的摘要留空，行号、字节数与原核验判断保留。发布未改变统计值、图件或验收状态。
- [公开清单](PUBLIC_MANIFEST.csv)覆盖本目录除清单自身以外的文件。研究回执中的 `published=false` 和 `commit_created=false` 描述当时离线交付的状态。历史摘要按本地原件验证，公开副本按公开清单验证。运行环境、缓存、原日志和任务执行包属于输入，不随成果发布。
- 下载并解压完整目录后，在本目录运行 `python -B review.py`。程序仅使用 Python 3.9 或更高版本的标准库，核对 SHA-256、逐行比对分片、检查验收与复核记录，并从公开明细重算部分汇总。其范围不包括重新读取原始传感器或日志。原科研环境的完整复现见 [README](README.md)。

## 来源及使用说明

沿用[原阶段来源说明](https://github.com/LiYing-98/computational_load_to_power/blob/978734189a949dd1f5b8818704c35c9ecef48bfe/Training/step2/sources/context.md)和 [DOE/NLR/ALLIANCE 声明](sources/NLR_NOTICE.md)。X04 使用 Wang 等的 [LLM-PowerTrace](https://github.com/systems-power-review/AI-power-trace-explorer)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 标注，本次筛选、分组并重算误差。MLCommons [Training v6.1](https://github.com/mlcommons/training_results_v6.1/tree/d5458b9f8c3c4a767e6f2c894b008cb95200e6f7/TTA/results/TTA_4xH100NVL_NVLink/llama31_8b/) 仅提供本研究派生积分和相关分析，见[上游许可](https://github.com/mlcommons/training_results_v6.1/blob/d5458b9f8c3c4a767e6f2c894b008cb95200e6f7/LICENSE.md)。
