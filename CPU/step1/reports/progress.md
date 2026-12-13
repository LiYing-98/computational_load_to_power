# CPU_step1 工作记录

研究日期为 2026 年 12 月 13 日。时间戳以各 JSON 的时区标记为准。下表为执行记录，重跑请使用[隔离复现入口](../reproducibility/README.md)。

|阶段|执行状态|命令或脚本|实际结果与去向|
|---|---|---|---|
|T0 历史与协议|completed|python scripts/history.py before|登记 752 项直接来源及历史树。见[来源版本](../00_protocol/source_versions.json)与[原始指纹](../01_data/source_manifest.json)。|
|T1 计量核对|completed，V blocked，P proxy_only|python scripts/audit.py|694 次记录的两个窗口均已复查。565 次官方稳定，274 次进入稳定代理主集，99 次仅作非稳定补充，321 次缺失。[计量判定](../01_data/measurement_gate.json)|
|T2 开发探索|proxy_only|python scripts/association.py protocol 和 development，python scripts/figures.py --development|开发 218 次、17 个模型。给定扫描条件后关联明显不同于混合关联，保留卡数对照。[开发量级](../02_cpu_contribution/development/distribution_summary.csv)与[开发关联](../03_cpu_gpu_association/development/within_between_association.csv)|
|T3 冻结与外折|proxy_only|python scripts/mapping.py protocol 和 development|冻结五折投影及六项低复杂度比较，1,308 条外折预测。开发集模型等权 MAE 最低者 M4a。[候选锁](../04_mapping_modeling/candidate_lock.json)|
|T4 留出与全量|proxy_only|python scripts/mapping.py confirmatory，python scripts/association.py full|先保存 336 条不含代理标签的预测，再合入观测并评分。历史留出 56 次、5 个模型。之后生成全量描述和[敏感性分析](../03_cpu_gpu_association/sensitivity_summary.csv)。|
|T5 解释与展示|completed|python scripts/report.py、figures.py、workbooks.py、notebooks.py|[研究报告](final_research_report.md)、35 组主图及 3 组开发图、4 本工作簿、2 本已执行 Notebook 与 HTML。[校正记录](correction_notes/supplemental_reason.md)|
|T6 独立核算和交付|completed|python -m unittest discover -s tests -v，python reproducibility/run.py replay，python scripts/history.py after，python scripts/verify.py --seal|用真实窗口复算、按逐条预测独立核对全部权重和阈值，检查源码与历史成果。具体结果见[独立核算](../reproducibility/independent_review.json)、[复现记录](../reproducibility/replay_receipt.json)和[验收回执](../reproducibility/acceptance_receipt.json)。|

## 锁定顺序

北京时间 22 时 31 分 00 秒冻结模型协议，08 秒锁定开发选择，22 秒记录历史预测指纹，26 秒记录评分指纹。留出评分后没有修改候选。复现运行在单独目录中生成新的时间戳，原始记录沿用[预测回执](../04_mapping_modeling/confirmatory_prediction_receipt.json)和[评分回执](../05_evaluation/scoring_receipt.json)。

## 仍待解决

- **blocked**　找不到可关联至单次运行的 powercap 域名称、socket 拓扑、主机覆盖及跨域重叠关系。未建立完整 CPU 标签。优先补齐主机映射及同窗原始计量。
- **data_insufficient**　B200 批次没有 CPU/DRAM 记录。历史留出没有四卡和 FIM，不能据此评价相应泛化。建议补测独立主机、两卡偏差工况和四卡留出。
- **not_applicable**　未调用 GPU 预测器，未拟合独立事前 CPU 模型，未计算节点残差、设施功率或生产环境固定并发下的到达率响应。这些结论需另行设计验证。
