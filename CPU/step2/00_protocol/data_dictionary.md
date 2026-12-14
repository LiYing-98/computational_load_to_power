# CPU_step2 科学数据字典

本字典覆盖原研究数据。另增的网页 CSV 见[字段和使用指南](../CSV_GUIDE.md)。高频单流仅提供代表性窗口的 CSV，完整配对分箱表保留。

[机器表](data_dictionary.csv)逐文件列出主键、行数、字段清单、来源、关键公式、单位、缺失与状态。复核脚本为 [dictionary.py](../scripts/dictionary.py)。fields 以分号分隔，JSON 仅展开顶层键，@ 表示一个文档。CSV/Parquet 按所列组合键核验唯一，非适用的维度允许为空，如未留组时的 omitted_group。字段中数值 ID 只作标识。原始归档内部、临时文件、报告、图件及复现日志不计为科学表。

## 跨表查询

- 由 run_id 关联设计、运行主表与试验分组。window_id 定位具体事件窗。主窗 is_primary 每个有效运行仅一个。startup 为会话启动记录。entire_observed、interior_80pct、finite_plus_1s 分别是外层、内侧 80% 及平移敏感性窗，不能与主窗相加。session_id、host_id、job_id 分别为会话、主机代号与作业。直接比较以同族同状态为限。
- 由 session_id 定位 timeseries 对应分区。sample_index 是单流行号，不能按行配对两种传感器。样本 t0_s、t1_s 相对会话 origin，事件 [start_s,end_s) 与它同轴。D 分箱 t0_s、t1_s 相对各自事件窗，需加 start_s 才能回到原时标。时间戳是日志本地时钟，_ns 为纳秒，reading_ns 是读取开销。
- rate 为固定时长在线，finite 为固定请求数在线，offline 为离线推理。demand 在前两者对应计划 lambda_config，单位 req/s，在后者对应 batch_size，单位 items/batch。num_prompts 为配置请求数，max_output_tokens 为输出设置，seed 与 repeat 区分输入随机性和重复。scan_group_id 为冻结组，config_id 为不含重复及种子的需求配置。匹配等级 partially_matched 只说明可见条件有限一致。
- 主窗 steady_candidate 是调用起点后 60–240 s。finite 的 inference_active 由 vLLM 结果时间减 duration_benchmark_s 定位，offline 使用执行日志起止。Q_completed 为全程完成数/执行秒数，Q_tok_in/out 为实际输入/输出 token 总数除同一时长。lambda_sent 与 lambda_admitted 需事件证据。running_mean、waiting_mean、waiting_max 和 waiting_positive_fraction 描述窗内快照，分别为运行均数、等待均数、等待峰值和正等待快照占比。缺快照不能记为零。

## 计量和统计

- label_status=proxy_only。_W 为瓦，_J 为焦，_uJ 为微焦，_mW 为毫瓦，_C 在 gpu 通道表示摄氏度。布尔 eligible_C 指任务 C 资格。CPU 代理取顶层 0+1，core 为重叠诊断。GPU 为 NVML 本机四卡和。cpu_logged_W 为日志顶层 W，upstream_sum_diagnostic 为包含子域的历史诊断，overlap_increment_W 为后者减前者。gpu_linear_W 为线性插值敏感性。negative、gap、invalid_dt、nonfinite 等是质量标记，最终看 valid。超过三倍会话中位间隔按缺口处理。
- duration_s 为窗长，cpu_valid_s、gpu_valid_s 分别是两侧有效秒，valid_s 是主窗口表的共同有效秒，missing_s 为未覆盖秒数。eligible_cpu 以 CPU 自有覆盖为准，eligible_pair 以两域交集为准。coverage_90/100 在逐窗表为布尔，在汇总表为窗数。delta_allowed 仍需分母为正。energy_scope 的 observed_time_only 表示只对实测秒积分。cpu_gpu_ratio=CPU/GPU，cpu_share=CPU/(CPU+GPU)，two_component_W 为两项和。cpu0_share=域 0/CPU，socket_diff_W=域 0−域 1。域名称未逐机核实，以上合计均不代表节点。
- SD 在窗内为时长加权总体标准差，跨运行 B 表按归一化权重 w 计算平方离差加权和除以 1−Σw² 再开方。CV=SD/绝对均值，IQR=P75−P25。pXX 为百分位。B 跨运行等权取线性分位，不等权按累计权重中点插值。窗内分位按累计时长左逆。_pct 表示百分数，share、ratio、fraction、coverage、cv、ape、delta 以小数表示。n_ 表示对应支持数量。近常量、缺少分母、未识别事件或缺独立状态时保留原因，不以零补值。
- C 的 pooled、between、within、within_condition 分别为族内运行、组均值、组内中心化和同组同需求同种子中心化。pearson、spearman 为无量纲相关，slope_W_per_W 为 CPU 对 GPU 带截距斜率。每百瓦或千瓦仅换算斜率。原生及多尺度统计、需求响应拟合和预测误差属于不同研究对象。查阅 [C 逐表口径](../03_mean_power_association/field_dictionary.csv)、[D 指标和滞后方向](../04_temporal_analysis/metric_dictionary.md)、[E 评分](../05_simplification/metric_dictionary.csv)。
- E 由 evaluation、candidate、run_id 关联冻结预测与评分，用 fit_id 追溯训练成员。绝对误差为 |预测−观测|，MAE 为均值，RMSE 为平方误差均值开方，bias 为有符号均值，MAPE 和 MdAPE 分别为 APE 的均值和左中位数。support 的 full、in_range、extrapolation 分别为完整评价、训练坐标范围内与至少一维范围外。单会话不作独立外部验证。
- scientific_verdict.json 按 RQ1–RQ6 读取。measurement_status 为计量身份，mean_power_structure 与 shape_structure_by_timescale 分别为均值结构及分尺度形状，demand_response_evidence 与 gpu_mapping_increment 记录需求响应及 GPU 增量。hardware_scaling_status、state_anchor_status 记录硬件迁移和参照，evaluation_scope 给出评价范围，engineering_approval 不能从科学支持等级推导，next_stage_recommendation 是下一阶段建议。

## 00_protocol

| 文件 | 行数 | 定位键 | 说明 |
|---|---:|---|---|
| [analysis_protocol.json](../00_protocol/analysis_protocol.json) | 1 | @ | 研究与计量规则、事件窗、用途限制、网格阈值及评价划分。seed 是随机种子，不是试验次数。 |
| [feature_contract.json](../00_protocol/feature_contract.json) | 1 | @ | 研究与计量规则、事件窗、用途限制、网格阈值及评价划分。seed 是随机种子，不是试验次数。 |
| [measurement_contract.json](../00_protocol/measurement_contract.json) | 1 | @ | 研究与计量规则、事件窗、用途限制、网格阈值及评价划分。seed 是随机种子，不是试验次数。 |
| [model_protocol.json](../00_protocol/model_protocol.json) | 1 | @ | 研究与计量规则、事件窗、用途限制、网格阈值及评价划分。seed 是随机种子，不是试验次数。 |
| [source_versions.json](../00_protocol/source_versions.json) | 1 | @ | 资源标识、URL、版本与哈希。 |
| [temporal_protocol.json](../00_protocol/temporal_protocol.json) | 1 | @ | 研究与计量规则、事件窗、用途限制、网格阈值及评价划分。seed 是随机种子，不是试验次数。 |

## 01_sources

| 文件 | 行数 | 定位键 | 说明 |
|---|---:|---|---|
| [references/external_sources.json](../01_sources/references/external_sources.json) | 1 | @ | 计量边界、代码定位与适用范围。 |
| [references/script_lookup.json](../01_sources/references/script_lookup.json) | 1 | @ | 计量边界、代码定位与适用范围。 |

## 01_data

| 文件 | 行数 | 定位键 | 说明 |
|---|---:|---|---|
| [acquisition_receipt.json](../01_data/acquisition_receipt.json) | 1 | @ | 归档校验、文件量及下载预算。CRC 与 SHA-256 用于完整性。 |
| [alignment_receipt.json](../01_data/alignment_receipt.json) | 1 | @ | 同源会话时钟与正向差分检查、关联授权。 |
| [archive_inventory.csv](../01_data/archive_inventory.csv) | 3,191 | member | 原始路径、压缩前后字节、ZIP 本地时间及处理状态。 |
| [archive_receipt.json](../01_data/archive_receipt.json) | 1 | @ | 归档校验、文件量及下载预算。CRC 与 SHA-256 用于完整性。 |
| [channel_dictionary.csv](../01_data/channel_dictionary.csv) | 24 | session_id channel_id | 原始字段和计量域至存储字段的映射、单位与用途。 |
| [channel_quality.csv](../01_data/channel_quality.csv) | 24 | session_id channel_id | 间隔分位数、负差分、缺口时长、有效覆盖和正反向差分相对日志 W 的绝对偏差。 |
| [cohort_manifest.json](../01_data/cohort_manifest.json) | 1 | @ | 测量分支与运行清单、合格主窗、独立启动及排除。 |
| [coverage_sensitivity.csv](../01_data/coverage_sensitivity.csv) | 11 | family window_type | 各覆盖门（90%、95%、100%）的通过窗数。 |
| [design.csv](../01_data/design.csv) | 2,426 | run_id | 按调用顺序与原始 ID 关联，先冻结身份、计划需求和主窗。 |
| [domain_evidence_matrix.csv](../01_data/domain_evidence_matrix.csv) | 15 | session_id domain | 按会话记录域定义、后端可信边界、纳入或排除依据。 |
| [exclusions.csv](../01_data/exclusions.csv) | 2 | window_id | 无法识别主窗或覆盖不合格的逐窗原因。 |
| [hardware_field_sources.csv](../01_data/hardware_field_sources.csv) | 33 | field | 逐字段依据与证据等级。 |
| [hardware_inventory.csv](../01_data/hardware_inventory.csv) | 3 | session_id | 参考 CPU 配置、进程可见卡数与并行参数。TDP 每颗标称值。 |
| [measurement_gate.json](../01_data/measurement_gate.json) | 1 | @ | 测量分支与运行清单、合格主窗、独立启动及排除。 |
| [run_master.parquet](../01_data/run_master.parquet) | 2,426 | run_id | 逐次运行合并队列快照、主窗资格和排除原因。 |
| [run_window_manifest.csv](../01_data/run_window_manifest.csv) | 7,100 | window_id | 半开事件窗映射、有效资格和嵌套关系。 |
| [server_log_receipt.json](../01_data/server_log_receipt.json) | 1 | @ | 各在线作业的服务日志解析凭据。 |
| [server_observations.parquet](../01_data/server_observations.parquet) | 12,133 | session_id line | 日志行对应运行中、等待中请求快照、累计 HTTP 记录和服务端 token 速率。 |
| [source_manifest.csv](../01_data/source_manifest.csv) | 2,482 | path | 内容路径、版本、校验与授权依据。 |
| timeseries/S_finite_cpu.parquet（仅本地全量） | 715,989 | sample_index | 第 i 个区间功率为相邻累计读数后减前乘 1e−6 再除 dt_s。cpu_W=cpu0_W+cpu1_W，core* 不叠加。 |
| timeseries/S_finite_gpu.parquet（仅本地全量） | 715,989 | sample_index | 每卡 mW/1000，四卡求和并按原时标向前保持。 |
| timeseries/S_offline_cpu.parquet（仅本地全量） | 504,711 | sample_index | 第 i 个区间功率为相邻累计读数后减前乘 1e−6 再除 dt_s。cpu_W=cpu0_W+cpu1_W，core* 不叠加。 |
| timeseries/S_offline_gpu.parquet（仅本地全量） | 504,711 | sample_index | 每卡 mW/1000，四卡求和并按原时标向前保持。 |
| timeseries/S_rate_cpu.parquet（仅本地全量） | 644,135 | sample_index | 第 i 个区间功率为相邻累计读数后减前乘 1e−6 再除 dt_s。cpu_W=cpu0_W+cpu1_W，core* 不叠加。 |
| timeseries/S_rate_gpu.parquet（仅本地全量） | 644,135 | sample_index | 每卡 mW/1000，四卡求和并按原时标向前保持。 |
| [upstream_reproduction.csv](../01_data/upstream_reproduction.csv) | 2,426 | run_id | 复算官方流程与绝对误差，顶层、core 与 GPU 分列。 |
| [window_power.parquet](../01_data/window_power.parquet) | 7,100 | window_id | 按覆盖秒数积分。共同观测均值=共同 J/valid_s，own 仅各自有效域。分布按时间加权。 |
| [window_quality.csv](../01_data/window_quality.csv) | 7,100 | window_id | coverage=valid_s/duration_s，主门为共同有效时长至少 95%。 |

## 02_state_power

| 文件 | 行数 | 定位键 | 说明 |
|---|---:|---|---|
| [contribution_summary.csv](../02_state_power/contribution_summary.csv) | 528 | family state metric weighting | 按 metric 跨窗计量。run、session、duration 分别按运行、会话和有效时间加权。 |
| [hardware_session_summary.csv](../02_state_power/hardware_session_summary.csv) | 3 | session_id | 合格主窗逐会话 CPU、GPU、两域与重叠量摘要。 |
| [historical_comparison.csv](../02_state_power/historical_comparison.csv) | 4 | family | 不同来源各自的均值、中位数、样本 SD 与 run_cv。 |
| [state_anchor_registry.csv](../02_state_power/state_anchor_registry.csv) | 8 | anchor | 独立参照值、可用性与依据。 |
| [state_contrasts.csv](../02_state_power/state_contrasts.csv) | 12 | family contrast | difference_W=主窗平均值−参考，relative=差/参考。 |
| [state_coverage.csv](../02_state_power/state_coverage.csv) | 36 | family state | 各状态去重运行、会话、主机、配置及有效时长。 |
| [training_boundary.csv](../02_state_power/training_boundary.csv) | 10 | member | 训练作业边界抽查，整条单节点可观察时段。 |
| [window_sensitivity.csv](../02_state_power/window_sensitivity.csv) | 15 | family alternative | 同一运行替代口径减主口径，跨运行汇总。linear_gpu 为 GPU，其余为 CPU。 |
| [window_statistics.parquet](../02_state_power/window_statistics.parquet) | 7,100 | window_id | relative_imbalance=∣cpu0_W−cpu1_W∣/cpu_W。逐窗和跨运行统计分开。 |

## 03_mean_power_association

| 文件 | 行数 | 定位键 | 说明 |
|---|---:|---|---|
| [adjacent_differences.csv](../03_mean_power_association/adjacent_differences.csv) | 600 | scan_group_id demand | 按需求升序对相邻水平中位数后减前，百分数以前值为基，斜率为差/步长。 |
| [condition_influence.csv](../03_mean_power_association/condition_influence.csv) | 742 | scan_group_id demand seed | 探索性留出一整同种子条件。GG、CC、GC 是余下条件中心化后的平方和与乘积和。 |
| [demand_response_summary.csv](../03_mean_power_association/demand_response_summary.csv) | 44 | scan_group_id segment | 以水平中位数计算端点差、100×极差/中位数、OLS 及阈值。raw 保留所有运行。high 含最大需求一半及以上和最近下界。 |
| [field_dictionary.csv](../03_mean_power_association/field_dictionary.csv) | 13 | table | 逐表 C 字段与公式，详见对应项。 |
| [global_and_grouped_association.csv](../03_mean_power_association/global_and_grouped_association.csv) | 25 | family scan_group_id | 带截距加权最小二乘。权重同样用于相关和秩中点。between 按组权重和，within 先按权重去均值。n_distinct 为需求水平数或组间的组数。n_points 为实际计算点。 |
| [level_summary.csv](../03_mean_power_association/level_summary.csv) | 622 | scan_group_id demand | 同组同水平所有有效运行各列取最小值、中位数、最大值。极差百分数 = 100 × 极差 / 中位数。 |
| [queue_summary.csv](../03_mean_power_association/queue_summary.csv) | 5 | family dataset | n_positive 为至少一次正等待的运行数。Q_over_lambda 为全程 Q 与配置率之比。 |
| [repeat_differences.csv](../03_mean_power_association/repeat_differences.csv) | 942 | scan_group_id demand seed | 同组同水平同种子原值和有向差 i−j。极差基于有效重复。 |
| [repeat_session_sensitivity.csv](../03_mean_power_association/repeat_session_sensitivity.csv) | 153 | family scope variant omitted_group | 带截距加权最小二乘。权重同样用于相关和秩中点。between 按组权重和，within 先按权重去均值。n_distinct 为需求水平数或组间的组数。n_points 为实际计算点。 |
| [request_semantics_audit.csv](../03_mean_power_association/request_semantics_audit.csv) | 2,426 | run_id | Q 为总完成数或对应总 token / vLLM duration。未完成数为计划减完成。queue_status 按窗内快照。 |
| [scan_group_manifest.csv](../03_mean_power_association/scan_group_manifest.csv) | 22 | scan_group_id | 按冻结组列出所有尝试。序列以分号分隔。 |
| [scan_points.parquet](../03_mean_power_association/scan_points.parquet) | 2,424 | run_id | 主窗共同覆盖合格且 eligible_C。_within 减组均值，_condition 减同组同需求同种子均值。 |
| [variance_decomposition.csv](../03_mean_power_association/variance_decomposition.csv) | 24 | family metric component | 平方和按组、组内水平、水平内种子、重复依次嵌套拆分。各项分别除以 N−1 及总平方和。 |
| [within_between_association.csv](../03_mean_power_association/within_between_association.csv) | 12 | family scope | 带截距加权最小二乘。权重同样用于相关和秩中点。between 按组权重和，within 先按权重去均值。n_distinct 为需求水平数或组间的组数。n_points 为实际计算点。 |

## 04_temporal_analysis

| 文件 | 行数 | 定位键 | 说明 |
|---|---:|---|---|
| [association_summary.csv](../04_temporal_analysis/association_summary.csv) | 120 | family label_status window_type is_primary stream scale weighting | 逐运行先统计，再按 weighting 汇总。各指标 _n 给有效数，_pXX 为跨窗分位。 |
| [demand_endpoints_exploratory.csv](../04_temporal_analysis/demand_endpoints_exploratory.csv) | 44 | family scan_group_id planned_band scale | 按计划需求两端分层，比较波动及常量近似。 |
| [energy_consistency.csv](../04_temporal_analysis/energy_consistency.csv) | 133,672 | window_id stream scale channel | 比较 all 实测及 used 合格支持域上原生积分与分箱积分。 |
| [lag_diagnostics.csv](../04_temporal_analysis/lag_diagnostics.csv) | 94,632 | window_id scale lag_s | corr(C(t), G(t+lag_s))，正值表示 CPU 在前。仅探索，未移动时间轴。 |
| [lag_summary.csv](../04_temporal_analysis/lag_summary.csv) | 120 | family label_status window_type is_primary stream scale weighting | 逐运行先统计，再按 weighting 汇总。各指标 _n 给有效数，_pXX 为跨窗分位。 |
| [matched_windows.parquet](../04_temporal_analysis/matched_windows.parquet) | 26,936 | window_id stream scale | 将目标合格箱时间支持投回原生，change=target−native。 |
| multiscale_profiles/cpu.parquet（仅本地全量） | 4,029,209 | window_id scale bin_id | 按窗首对齐。J 为有效部分积分，W=J/covered_s，coverage=covered_s/(t1_s−t0_s)。 |
| multiscale_profiles/gpu.parquet（仅本地全量） | 4,030,524 | window_id scale bin_id | 按窗首对齐。J 为有效部分积分，W=J/covered_s，coverage=covered_s/(t1_s−t0_s)。 |
| [multiscale_profiles/paired.parquet](../04_temporal_analysis/multiscale_profiles/paired.parquet) | 492,034 | window_id scale bin_id | 按窗首对齐。J 为有效部分积分，W=J/covered_s，coverage=covered_s/(t1_s−t0_s)。 |
| [ramp_metrics.csv](../04_temporal_analysis/ramp_metrics.csv) | 72,912 | window_id stream scale | 相邻完整观测的差值及差/箱中心时差。 |
| [representative_case_registry.csv](../04_temporal_analysis/representative_case_registry.csv) | 30 | window_id rule | 事前分位选例与事后极端值按规则分列。 |
| [scale_coverage.csv](../04_temporal_analysis/scale_coverage.csv) | 109,368 | window_id stream scale | 足宽、覆盖及实际使用箱数和时长，used_fraction=used_s/duration_s。 |
| [scale_summary_all.csv](../04_temporal_analysis/scale_summary_all.csv) | 240 | family label_status window_type is_primary stream scale weighting | 逐运行先统计，再按 weighting 汇总。各指标 _n 给有效数，_pXX 为跨窗分位。 |
| [scale_summary_matched.csv](../04_temporal_analysis/scale_summary_matched.csv) | 200 | family label_status window_type is_primary stream scale weighting | 逐运行先统计，再按 weighting 汇总。各指标 _n 给有效数，_pXX 为跨窗分位。 |
| [shape_failures_over_5W.csv](../04_temporal_analysis/shape_failures_over_5W.csv) | 16 | window_id stream scale | 时长加权统计与窗内均值/中位数常量近似误差。失败表以 5 W 为诊断界。 |
| [shape_thresholds.csv](../04_temporal_analysis/shape_thresholds.csv) | 1,920 | family label_status window_type is_primary stream scale weighting metric threshold | 各门限通过量与比例。 |
| [temporal_cpu_gpu_association.csv](../04_temporal_analysis/temporal_cpu_gpu_association.csv) | 36,456 | window_id scale | 同窗时间加权 Pearson、秩相关和 CPU 对 GPU 斜率。delta 为均值常量绝对误差/两项和。 |
| [temporal_metrics.parquet](../04_temporal_analysis/temporal_metrics.parquet) | 72,912 | window_id stream scale | 时长加权统计与窗内均值/中位数常量近似误差。失败表以 5 W 为诊断界。 |
| [window_index.csv](../04_temporal_analysis/window_index.csv) | 6,076 | window_id | D 的窗口选择。嵌套窗均有独立键。 |

## 05_simplification

| 文件 | 行数 | 定位键 | 说明 |
|---|---:|---|---|
| [candidate_lock.json](../05_simplification/candidate_lock.json) | 1 | @ | 候选、用途与划分的冻结凭据。 |
| [candidate_registry.json](../05_simplification/candidate_registry.json) | 1 | @ | 候选、用途与划分的冻结凭据。 |
| [development_only.csv](../05_simplification/development_only.csv) | 22 | family scan_group_id | 仅使用主开发角色的描述量。 |
| [evaluation_metrics.csv](../05_simplification/evaluation_metrics.csv) | 192 | evaluation family candidate support weighting | 组内同口径误差汇总。coverage=n_scored/n_eval。 |
| [failure_cases.csv](../05_simplification/failure_cases.csv) | 114 | evaluation family candidate criterion | 对各候选及评价切分，按绝对误差、APE、delta 最大值定位运行。 |
| [heldout_scale_errors.parquet](../05_simplification/heldout_scale_errors.parquet) | 5,170 | evaluation candidate run_id scale | 主留出预测对同窗各箱，按有效时长加权。oracle 使用同窗箱均值，仅描述形状。 |
| [holdout_predictions_frozen.parquet](../05_simplification/holdout_predictions_frozen.parquet) | 7,632 | evaluation candidate run_id | 不含目标的预测，prediction_W=截距+各斜率乘输入之和。 |
| [metric_dictionary.csv](../05_simplification/metric_dictionary.csv) | 30 | field | 候选、评价与归一化字段说明。 |
| [normalization_summary.csv](../05_simplification/normalization_summary.csv) | 12 | family metric | 各方法的可计算数和分布。 |
| [normalized_power.parquet](../05_simplification/normalized_power.parquet) | 9,696 | window_id metric | 若授权则 ratio=numerator_W/denominator_W，公式见 formula。 |
| [offline_000076_diagnostic.csv](../05_simplification/offline_000076_diagnostic.csv) | 41 | window_id scale bin_id | D21 有效 1 s 箱。relative_s 从主窗起点计算。comparison 只标注图后选取的两个区间。 |
| [paired_contrasts.csv](../05_simplification/paired_contrasts.csv) | 156 | evaluation family candidate baseline support weighting | 同运行配对，delta_mae_W=候选 MAE−基线 MAE，负值为改善。 |
| [paired_run_errors.parquet](../05_simplification/paired_run_errors.parquet) | 6,056 | evaluation candidate baseline run_id | paired_change_W=候选绝对误差−基线绝对误差。 |
| [parameters/training_parameters.json](../05_simplification/parameters/training_parameters.json) | 1 | @ | models[] 按 fit_id 定位。常数取左中位数，线性候选以绝对误差最小拟合。 |
| [per_scan_metrics.csv](../05_simplification/per_scan_metrics.csv) | 206 | evaluation family candidate scan_group_id | 按扫描组列出实际评价与支持范围。 |
| [prediction_receipt.json](../05_simplification/prediction_receipt.json) | 1 | @ | 预测及评价冻结时间、对象数量和内容摘要。 |
| [predictions.parquet](../05_simplification/predictions.parquet) | 7,632 | evaluation candidate run_id | error_W=预测−实测。ape=绝对误差/CPU。delta=绝对误差/(CPU+GPU)。 |
| [reference_power_registry.csv](../05_simplification/reference_power_registry.csv) | 4 | reference_id | 记录参照值来源、等级与缩放授权。 |
| [scale_evaluation.csv](../05_simplification/scale_evaluation.csv) | 108 | evaluation family candidate scale weighting | 先算运行误差再按运行或会话等权汇总。 |
| [scientific_verdict.json](../05_simplification/scientific_verdict.json) | 1 | @ | RQ1 至 RQ6 分别登记结论、证据等级、关键数字及路径、范围、不确定性、替代解释和触发条件。 |
| [scoring_receipt.json](../05_simplification/scoring_receipt.json) | 1 | @ | 预测及评价冻结时间、对象数量和内容摘要。 |
| [splits/assignment.csv](../05_simplification/splits/assignment.csv) | 6,284 | evaluation run_id | condition 按升序 3、8、13…级留出。forward 和 scan 从 condition 开发集再切分。 |
| [splits/assignment.parquet](../05_simplification/splits/assignment.parquet) | 6,284 | evaluation run_id | condition 按升序 3、8、13…级留出。forward 和 scan 从 condition 开发集再切分。 |
| [splits/design_counts.csv](../05_simplification/splits/design_counts.csv) | 19 | evaluation family role | 按角色计数，区分运行、扫描组及条件。 |
| [splits/qualification.csv](../05_simplification/splits/qualification.csv) | 6,284 | evaluation run_id | 将预先角色与计量准入逐条核对。 |
| [splits/training_membership.csv](../05_simplification/splits/training_membership.csv) | 17,364 | fit_id run_id | 每个拟合实际训练成员。 |
| [support_and_thresholds.csv](../05_simplification/support_and_thresholds.csv) | 1,224 | evaluation family candidate scale metric threshold | 阈值内运行数及其权重占比。 |
