# Step 8 Expansion 1　GPU 稳态功率的工况覆盖与变需求预测

本目录保存 2026 年 12 月 1 日任务书对应的独立拓展。研究使用 ML.ENERGY V3 的 H100/B200 文本推理运行。72 个并发扫描组中，32 组实测出现经验平台或明显峰后下降。给历史确认模型增加负荷修正后，全部 428 个离线代理配对的端到端总功率 MAE 从 479.17 降至 363.10 W。冻结接口的支持规则在其中 133 对给出数值。固定生产配置改变外部到达率的迁移状态为 `not_yet_validated`。[最终研究报告](reports/final_research_report.md)

| 想查看的内容 | 入口 |
|---|---|
| 两项研究的结论、负结果、用途与限制 | [总报告](reports/final_research_report.md) |
| 694 条原始运行与 565 条冻结运行 | [可筛选运行账本](01_data/run_ledger.xlsx) · [字段与来源](reports/data_and_comparability.md) · [组内配置核对](01_data/within_group_config_audit.csv) · [部署参数原文与缺口](01_data/deployment_recipe_settings.csv) |
| 逐组平台、峰值、尚未覆盖的工况 | [任务 A 报告](reports/task_A_coverage.md) · [覆盖工作簿](02_task_A_coverage/coverage_summary.xlsx) · [72 组图索引](02_task_A_coverage/figure_index.csv) |
| 从源运行到相对吞吐量和功率 | [任务 B 曲线报告](reports/task_B_curves.md) · [归一化工作簿](03_task_B_curves/normalized_curves.xlsx) · [逐参考曲线与图片索引](03_task_B_curves/reference_curve_manifest.csv) |
| 预测方法、验证成绩和调用示例 | [建模报告](reports/task_B_variable_load.md) · [输入与标签](04_task_B_modeling/model_inputs.xlsx) · [预测结果](04_task_B_modeling/prediction_results.xlsx) · [预测接口](scripts/predict_power.py) |
| 生产迁移证据和最小补充实验 | [实验方案](reports/production_transfer_validation.md) · [逐对证据](05_transfer_validation/equivalence_evidence.csv) |
| 交互式复算与离线阅读 | [任务 A Notebook](notebooks/task_A_coverage.ipynb) · [A 网页](notebooks/task_A_coverage.html) · [任务 B Notebook](notebooks/task_B_variable_load.ipynb) · [B 网页](notebooks/task_B_variable_load.html) |
| 冻结规则、复现、验收 | [任务书](Codex_step8_exp_1_研究任务书.md) · [决策记录](reports/decision_log.md) · [复现说明](reproducibility/README.md) · [验收回执](reproducibility/acceptance.json) |

模型与统计使用 Parquet、CSV 和 JSON。Excel 和 HTML 用于人工核查。目录内的原始数据映射与历史模型引用均指向本地项目，保留原访问条件。

