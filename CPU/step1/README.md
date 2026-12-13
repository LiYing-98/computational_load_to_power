# CPU Step 1　LLM 推理中的主机侧代理功率与 GPU 功率

[最终研究报告](reports/final_research_report.md) · [274 行分析数据](analysis_runs.csv) · [模型对照](05_evaluation/metrics.csv) · [图册](figures/README.md) · [数据来源及许可](00_protocol/UPSTREAM_DATA_LICENSE.txt)

**本阶段只支持代理证据。** 在 ML.ENERGY V3 的 694 次文本推理中，373 次 H100 运行记录了本机读数，其中 274 次通过官方稳定筛选，另 99 次只作补充描述。321 次 B200 运行缺少 CPU 和 DRAM 读数。RAPL 整数索引的物理身份和覆盖范围未核实，完整 CPU package 已验证样本为 0。这里的代理功率仅包含同窗顶层索引 0 与 2，不加索引 1 或 DRAM，也不能用于推断整机占比。

## 给数据分析者的入口

建议先读取 [analysis_runs.csv](analysis_runs.csv)。每行对应一次稳定运行，已按 run_id 将实测量和六项预测一一对应，避免把同一运行的六个候选当作六条独立样本。可直接用它复核下列观察。

|问题|分析口径|本阶段结果|
|---|---|---|
|主机侧代理量占多大比例？|逐运行计算 proxy_to_gpu 和 proxy_share，再取中位数。后者分母仅为代理与 GPU 之和。|代理功率中位数 535.12 W，两种比值中位数分别为 56.08% 和 35.93%。|
|总体关联是否也见于相同部署？|全体 274 次看总体相关。限定 scan_tier 为 primary，按 scan_group_id 对两种功率分别减去组均值，再计算相关。|总体 Pearson r 为 −0.693。31 个主要组共 260 次，组间均值相关为 −0.846，组内相关为 +0.079。|
|给定卡数后，实测 GPU 功率是否提供额外信息？|对每个 split 各自按 model_id 计算 MAE，再对模型等权平均。比较 M4a_W 和 M4b_W。|按卡数估计基载的 M4a 开发外折和历史留出 MAE 为 9.48 W 和 10.02 W。M4b 增加实测 GPU 功率后为 9.51 W 和 10.01 W。|

- **观测值**　P_GPU_W 是同一次运行中可见卡的聚合功率，P_proxy_W 是对应的代理功率，单位均为 W。max_num_seqs 是并发上限，Q 是请求速率估计，不能等同于外部到达率。
- **验证**　development 为 218 次、17 个模型的五折外折结果。confirmatory 为 56 次、5 个模型的历史留出，既往已查看，缺少四卡和 FIM。选择只依据开发集。support_status 标记各卡数训练量程内外的位置。
- **候选**　M0 固定基载，M1 固定比例，M2 仿射，M3 单折点，M4a 按卡数基载，M4b 按卡数基载加共享斜率。δ 为绝对误差除以代理与实测 GPU 功率之和。未使用 GPU 预测器。
- **进一步复核**　[完整账本 CSV](01_data/paired_run_master.csv) 包含 694 次记录和缺失情况。[逐候选 CSV](05_evaluation/scored_predictions.csv) 有 1,644 行，用 run_id 与 candidate 联合识别。[字段词典](01_data/field_dictionary.csv) · [关联定义](03_cpu_gpu_association/metric_definitions.csv) · [阈值覆盖](05_evaluation/error_contribution_thresholds.csv) · [失败工况](05_evaluation/failure_cases.csv)。

## 按研究问题查阅

|问题|报告|便于筛选的工作簿|
|---|---|---|
|哪些读数能够配对，为什么只能标注为代理量？|[计量边界与数据身份](reports/measurement_audit.md)|[694 次运行账本](01_data/paired_run_master.xlsx)|
|代理量多大，配置内的波动有多大？|[功率贡献](reports/task_B_cpu_contribution.md)|[绝对功率与比例](02_cpu_contribution/contribution_results.xlsx)|
|总体负相关在相同配置下还成立吗？|[组内与组间关联](reports/task_C_cpu_gpu_association.md)|[关联与扫描组](03_cpu_gpu_association/association_results.xlsx)|
|输入实测 GPU 功率能否改善估计？|[候选与留出评价](reports/task_D_mapping_evaluation.md)|[六项对照和逐运行误差](05_evaluation/prediction_results.xlsx)|

- 直接查看 [01 计量与贡献 HTML](notebooks/01_measurement_and_contribution.html) 或 [02 关联与映射 HTML](notebooks/02_association_and_mapping.html)。两份都内嵌实测图，打开时无需连接研究数据库。
- 对应的已执行 Notebook 为 [01 计量与贡献](notebooks/01_measurement_and_contribution.ipynb) 和 [02 关联与映射](notebooks/02_association_and_mapping.ipynb)。
- 研究条件见[研究范围](00_protocol/study_scope.md)、[决策记录](reports/decision_log.md)及[工作进度](reports/progress.md)。
- 复核可从[运行说明](reproducibility/README.md)、[独立核算结果](reproducibility/independent_review.json)、[验收回执](reproducibility/acceptance_receipt.json)和[科学判定](05_evaluation/scientific_verdict.json)进入。计算采用 Parquet、CSV 及 JSON，Excel 仅供查看。

公开版保留了原始研究结果、图表、代码和验证记录，另附三份 CSV 便于直接分析。原工作树清单仅保留摘要。复核公开表的方法和全流程重算条件见[复核说明](reproducibility/README.md)。
