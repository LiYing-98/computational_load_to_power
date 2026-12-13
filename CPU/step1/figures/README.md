# CPU_step1 图件

图中代理量为 zone 0 与 zone 2 在同一窗口内的功率之和（proxy_only），物理域身份未确认。测量诊断图单列各区。比例和映射误差贡献均不代表整机指标。

[图件索引](figure_index.csv) · [运行身份](source/run_identity.csv) · 图件源表以 run_id 对应主表。运行数按唯一 run_id 计，模型数按不同 model_id 计。模型数不代表独立硬件数或模型家族数。

在 CPU_step1 下使用 python -B scripts/figures.py 可从对应阶段机器表生成图件。阈值、相对贡献与 CV 在绘图时由小数转换成百分比。

[锁定前 Development 探索图](development/README.md) · [代表案例选择](source/scan_selection.csv) · [各批扫描组索引](source/scan_atlas.csv)

代表图在主要组中按代理 CV 最小、Pearson r 正值最大、绝对 r 最小、开发模型等权 MAE 最低候选的最大绝对误差依次选组。每一步剔除已选组，缺失的统计量不参与该步，并列时按 scan_group_id 升序。这是锁定后选取的描述性示例，未用于建模或选模。G 编号按原始组 ID 升序，可用图册索引反查。

各扫描组按原始 C 展示实测点，连线只连接同 C 中位数。扫描图仅比较相同组内的变化。未通过主要和探索层资格的组仅展示原始测量点，未给出组内斜率或相关系数。

候选对照使用相同可评分运行，包含标记的训练范围外点。历史留出已被查看。

| 图件 | 运行 / 模型 | 文件 | 数据 |
|---|---:|---|---|
| 01  从文本推理运行到可配对样本 | 694 / 27 | [PNG](01_coverage.png) · [SVG](01_coverage.svg) | [运行](source/01_coverage.csv) |
| 02  三个顶层测量区的窗口平均功率 | 373 / 22 | [PNG](02_zones.png) · [SVG](02_zones.svg) | [运行](source/02_zones.csv) |
| 03  稳态窗口内的代理功率与相对贡献 | 274 / 22 | [PNG](03_distribution.png) · [SVG](03_distribution.svg) | [运行](source/03_distribution.csv) |
| 04  按GPU 卡数观察代理功率与相对贡献 | 274 / 22 | [PNG](04_by_gpu.png) · [SVG](04_by_gpu.svg) | [运行](source/04_by_gpu.csv) |
| 05  按模型观察代理功率与相对贡献 | 274 / 22 | [PNG](05_by_model.png) · [SVG](05_by_model.svg) | [运行](source/05_by_model.csv) |
| 06  按推理任务观察代理功率与相对贡献 | 274 / 22 | [PNG](06_by_task.png) · [SVG](06_by_task.svg) | [运行](source/06_by_task.csv) |
| 07  按架构观察代理功率与相对贡献 | 274 / 22 | [PNG](07_by_architecture.png) · [SVG](07_by_architecture.svg) | [运行](source/07_by_architecture.csv) |
| 08  按并发上限 C观察代理功率与相对贡献 | 274 / 22 | [PNG](08_by_concurrency.png) · [SVG](08_by_concurrency.svg) | [运行](source/08_by_concurrency.csv) |
| 09  实测 GPU 总功率与代理功率的关系 | 274 / 22 | [PNG](09_measured.png) · [SVG](09_measured.svg) | [运行](source/09_measured.csv) |
| 09b  按模型比较代理功率与实测 GPU 总功率 | 274 / 22 | [PNG](09b_by_model.png) · [SVG](09b_by_model.svg) | [运行](source/09b_by_model.csv) |
| 09c  按推理任务比较代理功率与实测 GPU 总功率 | 274 / 22 | [PNG](09c_by_task.png) · [SVG](09c_by_task.svg) | [运行](source/09c_by_task.csv) |
| 09d  按架构比较代理功率与实测 GPU 总功率 | 274 / 22 | [PNG](09d_by_architecture.png) · [SVG](09d_by_architecture.svg) | [运行](source/09d_by_architecture.csv) |
| 09e  实测 GPU 总功率与两项相对贡献指标 | 274 / 22 | [PNG](09e_ratios.png) · [SVG](09e_ratios.svg) | [运行](source/09e_ratios.csv) |
| 10  部署之间的均值与同一部署内的功率变化 | 260 / 21 | [PNG](10_within_between.png) · [SVG](10_within_between.svg) | [运行](source/10_within_between.csv) |
| 11  扫描组内的关联强度与跨运行变异 | 272 / 22 | [PNG](11_scan_statistics.png) · [SVG](11_scan_statistics.svg) | [运行](source/11_scan_statistics.csv) |
| 12  同一部署改变并发上限的实测响应 | 40 / 4 | [PNG](12_scan_examples.png) · [SVG](12_scan_examples.svg) | [运行](source/12_scan_examples.csv) · [汇总](source/scan_atlas.csv) |
| 12p01  并发扫描图册   /   G01 至 G04 | 35 / 4 | [PNG](12p01_scans.png) · [SVG](12p01_scans.svg) | [运行](source/12p01_scans.csv) · [汇总](source/scan_atlas.csv) |
| 12p02  并发扫描图册   /   G05 至 G08 | 42 / 4 | [PNG](12p02_scans.png) · [SVG](12p02_scans.svg) | [运行](source/12p02_scans.csv) · [汇总](source/scan_atlas.csv) |
| 12p03  并发扫描图册   /   G09 至 G12 | 22 / 4 | [PNG](12p03_scans.png) · [SVG](12p03_scans.svg) | [运行](source/12p03_scans.csv) · [汇总](source/scan_atlas.csv) |
| 12p04  并发扫描图册   /   G13 至 G16 | 21 / 4 | [PNG](12p04_scans.png) · [SVG](12p04_scans.svg) | [运行](source/12p04_scans.csv) · [汇总](source/scan_atlas.csv) |
| 12p05  并发扫描图册   /   G17 至 G20 | 32 / 4 | [PNG](12p05_scans.png) · [SVG](12p05_scans.svg) | [运行](source/12p05_scans.csv) · [汇总](source/scan_atlas.csv) |
| 12p06  并发扫描图册   /   G21 至 G24 | 28 / 4 | [PNG](12p06_scans.png) · [SVG](12p06_scans.svg) | [运行](source/12p06_scans.csv) · [汇总](source/scan_atlas.csv) |
| 12p07  并发扫描图册   /   G25 至 G28 | 31 / 4 | [PNG](12p07_scans.png) · [SVG](12p07_scans.svg) | [运行](source/12p07_scans.csv) · [汇总](source/scan_atlas.csv) |
| 12p08  并发扫描图册   /   G29 至 G32 | 27 / 4 | [PNG](12p08_scans.png) · [SVG](12p08_scans.svg) | [运行](source/12p08_scans.csv) · [汇总](source/scan_atlas.csv) |
| 12p09  并发扫描图册   /   G33 至 G36 | 36 / 4 | [PNG](12p09_scans.png) · [SVG](12p09_scans.svg) | [运行](source/12p09_scans.csv) · [汇总](source/scan_atlas.csv) |
| 13  六种条件估计方法的代理功率误差 | 274 / 22 | [PNG](13_model_comparison.png) · [SVG](13_model_comparison.svg) | [运行](source/13_model_comparison.csv) · [汇总](source/mae_summary.csv) |
| 14  代理合计误差贡献不超过给定阈值的比例 | 274 / 22 | [PNG](14_delta.png) · [SVG](14_delta.svg) | [运行](source/14_delta.csv) · [汇总](source/delta_summary.csv) |
| 15  按模型比较代理功率 MAE（W） | 274 / 22 | [PNG](15_by_model_errors.png) · [SVG](15_by_model_errors.svg) | [运行](source/15_by_model_errors.csv) · [汇总](source/15_by_model_errors_mae.csv) |
| 16  按GPU 卡数与任务比较代理功率 MAE（W） | 274 / 22 | [PNG](16_by_gpu_errors.png) · [SVG](16_by_gpu_errors.svg) | [运行](source/16_by_gpu_errors.csv) · [汇总](source/16_by_gpu_errors_mae.csv) |
| 17  代理功率实测值与估计值   /   Development 外折 | 218 / 17 | [PNG](17_actual_vs_predicted_development.png) · [SVG](17_actual_vs_predicted_development.svg) | [运行](source/17_actual_vs_predicted_development.csv) |
| 17b  代理功率实测值与估计值   /   Development 外折   ·   除 M1 外的五种方法 | 218 / 17 | [PNG](17b_actual_vs_predicted_development.png) · [SVG](17b_actual_vs_predicted_development.svg) | [运行](source/17b_actual_vs_predicted_development.csv) |
| 18  代理功率实测值与估计值   /   历史 Confirmatory | 56 / 5 | [PNG](18_actual_vs_predicted_confirmatory.png) · [SVG](18_actual_vs_predicted_confirmatory.svg) | [运行](source/18_actual_vs_predicted_confirmatory.csv) |
| 18b  代理功率实测值与估计值   /   历史 Confirmatory   ·   除 M1 外的五种方法 | 56 / 5 | [PNG](18b_actual_vs_predicted_confirmatory.png) · [SVG](18b_actual_vs_predicted_confirmatory.svg) | [运行](source/18b_actual_vs_predicted_confirmatory.csv) |
| 19  M4a 的代理功率残差与实测功率 | 274 / 22 | [PNG](19_residuals.png) · [SVG](19_residuals.svg) | [运行](source/19_residuals.csv) |
| 20  M4a 的大误差运行 | 10 / 5 | [PNG](20_failures.png) · [SVG](20_failures.svg) | [运行](source/20_failures.csv) |
