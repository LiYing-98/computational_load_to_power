# 阶段进度

| 阶段 | 交付状态 | 可复核结果 |
|---|---|---|
| T0 初始化与来源 | 完成 | [历史关键文件基线](../reproducibility/history_before.json)覆盖 201 个文件。[源码版本](../00_protocol/source_versions.json)登记官方字段与处理实现。 |
| T1 运行与分组 | 完成 | 694 条文本记录与上游逐一对齐。565 条的真实标签和原划分一致。核对 694 份小型元数据、72 个并发扫描组。 |
| T2 覆盖识别 | 完成 | [覆盖报告](task_A_coverage.md)列出每组分类、直接证据点、模型对照、重复并发与阈值敏感性。 |
| T3 曲线 | 完成 | 2163 个严格非自配对、565 个自参考记录；另存涉及重复 C 的敏感性点、回折区间和歧义证据。[曲线报告](task_B_curves.md) |
| T4 修正模型 | 完成 | 按相同外折比较四个候选，冻结 M3，再评价固定历史确认模型。[协议](../04_task_B_modeling/model_protocol.json) · [逐对结果](../04_task_B_modeling/predictions.parquet) |
| T5 迁移研究 | 离线证据与实验设计完成 | 无可信的双端稳定自然对照。真实生产实验待外部资源及单独授权。[验证方案](production_transfer_validation.md) |
| T6 交付 | 完成 | 两份已执行 Notebook 和 HTML、五个可筛选工作簿、两套全组扫描图、核心测试和 G1–G7 [验收结果](../reproducibility/acceptance.json)。 |

当前阶段的离线研究已交付。生产实验设计与本阶段的离线验证分别记录。

