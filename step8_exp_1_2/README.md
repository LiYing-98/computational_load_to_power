# Step 8 Expansion 1.2　独立相对稳态 GPU 功率预测

本研究用同组并发扫描内目标并发上限和估计请求吞吐量均较低的记录构造情景。2127 个合规非自配对中，有 336 个实测功率超过参考。使用相对吞吐量、参考并发、基本模型及硬件特征的 B3 ExtraTrees 在历史确认集上得到 7.17 个百分点的功率比 MAE；乘以已实测的参考功率后，总 GPU 功率 MAE 为 185.48 W。固定生产配置变外部请求供给的迁移状态仍为 `not_yet_validated`。[最终研究报告](reports/final_research_report.md)

| 内容 | 入口 |
|---|---|
| 研究口径、正式样本与来源 | [任务书](Codex_step8_exp_1_2_研究任务书.md) · [来源指纹](00_protocol/frozen_sources.json) · [筛选回执](01_data/filter_receipt.json) · [可筛选数据工作簿](01_data/pair_data.xlsx) |
| 观测规律、功率比大于 1、近似多值 | [曲线分析](reports/curve_analysis.md) · [分箱统计](02_curve_analysis/k_distribution_by_load.csv) |
| 模型、同支持比较、误差切片 | [建模协议](00_protocol/model_protocol.json) · [候选锁](03_modeling/candidate_lock.json) · [完整评价](04_evaluation/metrics.csv) · [预测工作簿](04_evaluation/prediction_results.xlsx) |
| 常规、超参考与失败曲线 | [形态报告和图](reports/prediction_shapes.md) · [逐参考诊断](04_evaluation/curve_shape_diagnostics.csv) |
| 独立调用和真实案例 | [接口文档](reports/prediction_api.md) · [预测脚本](scripts/predict_power_ratio.py) · [实测案例表](03_modeling/examples/application_examples.csv) |
| 科研复核 | [已执行 Notebook](notebooks/relative_power_response.ipynb) · [Notebook HTML](notebooks/relative_power_response.html) · [复现与验收](reproducibility/README.md) |

正式计算使用本目录的 Parquet、CSV 和 JSON。查看版工作簿保留原始精度；显示位数仅为阅读格式。
