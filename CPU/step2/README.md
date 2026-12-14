# CPU_step2　推理负荷与 CPU 功率

**主结论**　在三次作业各自的推理主窗内，训练集常量已能较好地描述运行平均功率。三种模式来自不同主机，每种只有一个会话，不能据此推断换主机后的精度。CPU 量取 RAPL 两个顶层通道的代理值。完整 package 覆盖未核实，core 仅作诊断。没有整机功率标签。

[研究报告](reports/final_research_report.md) · [逐题裁决](05_simplification/scientific_verdict.json) · [计量审计](reports/measurement_audit.md) · [时序图册](figures/temporal/README.md) · [数据字典](00_protocol/data_dictionary.md)

## 网页版分析入口

**先读 [CSV 指南](CSV_GUIDE.md)，再读 [逐次运行主表](analysis_runs.csv)。** 下列 CSV 直接提供结果，无需先下载压缩包、运行代码或解析工作簿。

|要核对的问题|优先读取|分析单位|
|---|---|---|
|部署、需求、CPU 与 GPU 功率、留出预测|[analysis_runs.csv](analysis_runs.csv)|2,424 个有效主窗，每次运行一行|
|为什么有 2 次未进入主分析|[全部运行](01_data/run_master.csv) · [排除表](01_data/exclusions.csv)|2,426 次调用，按 run_id 对齐|
|固定部署下改变需求|[扫描组](03_mean_power_association/scan_group_manifest.csv) · [响应](03_mean_power_association/demand_response_summary.csv) · [组内关联](03_mean_power_association/within_between_association.csv)|22 组，按模式和配置分层|
|不同尺度的波动与有效样本数|[运行与尺度](04_temporal_analysis/primary_cpu_scales.csv) · [共同支持](04_temporal_analysis/scale_summary_matched.csv)|2,424 主窗 × 6 个尺度，样本不足保留空值及状态|
|复看实测时序与短时异常|[案例索引](04_temporal_analysis/case_windows.csv) · [分箱数值](04_temporal_analysis/case_bins.csv) · [离线突变](figures/temporal/D21_trace.png)|25 个代表窗口，3,916 行配对分箱，含不完整及无效箱|
|常量、需求、实测 GPU 的配对比较|[逐条预测](05_simplification/scored_predictions.csv) · [模型汇总](05_simplification/evaluation_metrics.csv) · [配对增量](05_simplification/paired_contrasts.csv)|7,632 条方案与候选记录，5,752 条可评分|

## 如何复核主要数字

|模式|主窗数|CPU 代理中位数|1 s CV 中位数|主留出|常量 MAE|常量 MAPE|
|---|---:|---:|---:|---:|---:|---:|
|在线定时 rate|200|230.26 W|0.290%|40|1.70 W|0.737%|
|有限请求 finite|1,024|243.99 W|0.557%|215|0.76 W|0.312%|
|离线批量 offline|1,200|248.56 W|0.161%|240|0.45 W|0.180%|

CPU 代理为同窗两路顶层能量差之和除以实际有效时间，GPU 为同一主机的四卡 NVML 合计。模型评价表按 `evaluation=condition`、`support=full`、`weighting=run`、`candidate=M0` 筛选。每个模式单独拟合训练下中位数。主留出 495 次，开发 1,929 次。按整需求水平划分，同一水平下的重复不跨主划分。其他评价是开发集内部诊断，不能相加为额外独立留出。

在线负荷为计划 req/s，离线负荷为批量，二者不能直接混用。实测 GPU 是事后条件输入。1 s 变异系数使用 CPU 单流有效时间。主窗 60 s 均无足够的箱数，缺值不能填零。状态定义、样本限制和独立核验方法分别见[时间审计](reports/timebase_audit.md)、[范围](00_protocol/study_scope.md)及[公开版复核说明](reproducibility/README.md)。

## 可供网页分析的问题

> 请按模式分开，以 run_id 连接主窗和留出预测，先用开发集下中位数核对 M0 的 MAE、MAPE 和最大绝对误差，再在共同支持上评价加入计划需求或实测 GPU 后的绝对 W 改善。比较各尺度有效样本数，查阅 D10、D16、D21，区分运行间均值和运行内波动。保留 proxy_only 计量限制，并说明哪些结论尚缺跨主机或空闲、压力实验支持。

## 详细成果

|主题|报告|人工查看|离线笔记|
|---|---|---|---|
|计量和时间|[计量](reports/measurement_audit.md) · [时间](reports/timebase_audit.md)|[审计表](01_data/data_audit.xlsx)|[计量与状态](notebooks/01_data_measurement_and_states.html)|
|状态贡献|[状态](reports/task_B_state_power.md)|[结果表](02_state_power/state_power_results.xlsx)|[实测分布](figures/states/B01_levels.png)|
|需求与关联|[平均功率](reports/task_C_mean_power_association.md)|[结果表](03_mean_power_association/mean_power_results.xlsx)|[逐组复查](notebooks/02_mean_power_association.html)|
|时序|[多尺度](reports/task_D_temporal_multiscale.md)|[结果表](04_temporal_analysis/temporal_results.xlsx)|[原始及多尺度](notebooks/03_temporal_and_multiscale.html)|
|简化|[模型](reports/task_E_simplification.md)|[结果表](05_simplification/simplification_results.xlsx)|[简化结论](notebooks/04_simplification_and_verdict.html)|

## 数据归属与公开范围

原始数据来自 DOE/NLR/ALLIANCE 的 [NLR 312 v2 数据集](https://data.nlr.gov/submissions/312)，DOI 10.7799/3025227。请随数据保留[完整许可与署名](00_protocol/upstream_license_and_citation.md)。公开版包括报告、结果表、图件、Notebook、代码和复核记录。原始包、全量高频单流分区、第三方原文副本、个人工作区状态及任务书不随本版发布。归档清单和通道来源字段中的原始文件名来自上游已公开数据。公开范围及哈希见[发布清单](reproducibility/artifact_manifest.json)。
