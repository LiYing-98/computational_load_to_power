# 时序结果字典

## 键、单位与样本

- 窗口表 window_index.csv 通过 run_id 与 window_id 回到 ../01_data/window_power.parquet，再用 session_id 查 ../01_data/timeseries。family 的 rate / finite / offline 分别表示固定时长在线、有限请求在线、离线推理。主窗 is_primary 与外层、内段、启动分别统计。label_status 为 proxy_only，CPU 指两个 RAPL 顶层通道 0 与 1 之和，GPU 指四张 H100 的 NVML 合计。
- multiscale_profiles 文件夹按 cpu、gpu 各自可观测域和 paired 共同可观测域分表。按 run_id、window_id、scale、bin_id 定位，每次从零开始编号。t0_s、t1_s 为相对本窗起点的左闭右开秒区间，回到原始会话须加对应的 start_s。scale_s 以秒表示固定尺度，native 用会话有效采样起点间隔中位数作说明，每段真实长度以端点差为准。native 双域配对不具备可靠亚秒时间分辨率。
- _J 为有效区间上的积分，_W 为积分除以 covered_s，空支持功率留空。coverage 为覆盖秒数与该段实际时长之比。coverage_conditional 标记覆盖不全，full_width 标记足宽，valid 要求足宽且覆盖率至少 95%。eligible_distribution 要求该箱有效且本窗同尺度合规箱数 ≥5。delta_allowed 仅在授权 paired 表使用，且分母须正。bin_id 不等同于独立样本编号。
- scale_coverage.csv 的 n_intervals 包含短尾箱，n_full_width 为足宽数，n_at_90、n_at_95、n_at_100 为足宽箱在相应覆盖规则下的合规数。n_bins 采用 95% 规则，n_complete 采用 100%。n_conditional_bins 为合规但覆盖不足 100% 的数量。duration_s 为全窗时长，covered_s 含尾箱实测，lost_s 为原始缺测，used_s 仅合规箱实测，used_fraction 为 used_s / duration_s。tail_s 为短尾箱的时间长度，可能和缺测重叠。
- energy_consistency.csv 的 channel 指被核对的域。raw / binned 为原始与分箱，all / used 为全部实测时间与合规箱实测时间。abs_error 为对应积分的绝对差 J。
- representative_case_registry.csv 按 case_id 查图册与选例规则。同一真实窗口可命中多条规则。planned 是事前规则选例，post_hoc_extreme 用事后极值，criterion_value 分别为无量纲 CV、绝对爬坡 W/s 或极差 W。

## 功率统计

temporal_metrics.parquet 按窗口、stream 和 scale 列出单域统计。状态 no_qualified_bins 无合规箱，mean_only 只有一个合规箱，endpoints_only 有 2 至 4 箱，distribution 至少 5 箱。first_W 与 last_W 取首末合规箱，endpoint_change_W 为末减首，不视为连续爬坡。空白代表证据不足或公式不适用，不是零。

|字段或前后缀|定义|
|---|---|
|mean_W、std_W|按有效秒加权均值及总体标准差，方差除以权重和|
|p5_W 至 p95_W、median_W|加权经验分布首次达到指定累计权重比例的观测值，median 为 P50。等权偶数样本取下中位数|
|minimum_W、maximum_W、range_W、p95_p5_W|实测最小、最大、极差及 P95 减 P5|
|cv、range_relative、p95_p5_relative|分别用标准差、极差、分位跨度除以正的本窗本域均值|
|peak_mean、p95_mean|最大值或 P95 除以正均值|
|oracle_mean、oracle_median|同窗同尺度观测均值、中位数为常量中心，属于已知真值时的形态参照|
|mae_W、p95_abs_W、rmse_W|按有效秒加权的绝对偏差均值、绝对偏差 P95、均方根偏差。mae_relative 为 MAE 除以正均值|

全部相对值用小数存储。ramp_metrics.csv 取连续全覆盖区间对，按对数等权，不跨事件边界。n_adjacent 为配对数，n_positive、n_negative 不含零差。W 表示后项减前项，Wps 表示再除以实际区间中心时刻差。up / down / abs 取正、负、绝对三个序列，先对大小取 P95 或最大值，再给 down 恢复负号。abs_max 对应的 t_s 为后一个区间左端秒数。无对应方向时留空。

## 关联与汇总

- temporal_cpu_gpu_association.csv 用共同覆盖区间的有效秒数加权。pearson 为逐窗同步线性相关，spearman 为中间累计权重秩的加权相关。slope_W_per_W 为代理对 GPU 的带截距斜率。per100_W、per1000_W 为斜率扩大 100、1000 倍后的代理 W 变化，解释时需同时看 cpu_range_W 和 gpu_range_W。n_pairs 至少 5，paired_s 为共同有效秒。near_constant 表示任一域未达到 min_range_W 门槛，too_few_bins 表示箱数不足，no_subsecond_joint_resolution 表示缺少亚秒共同分辨率。oracle_center_W 为共同秒数加权代理均值 b。至少 5 个正分母时，δ = abs(C−b)/(C+G)。delta_mean、delta_median、delta_p95、delta_max 依次为时间加权均值、中位数、P95 及最大值。
- lag_diagnostics.csv 另按 lag_s 区分偏移。corr(C(t),G(t+τ)) 为正偏移时先读到 CPU。拒绝跨缺口、阶段边界及部分覆盖箱，限制在单次运行。minimum_pairs 为 30 和完整箱数的 80% 向上取整之较大者。outside_active、sync_not_verified、irregular_grid、scale_above_5s、too_few_overlaps 分别表示阶段、时钟、不规则采样、尺度和重叠数不足。peak 取合法最大有符号相关，平局优先绝对偏移小，再优先偏移较小者。
- scale_summary_all.csv、association_summary.csv、lag_summary.csv 分别汇总单域、同步和偏移。n_candidates 为候选窗口数，n_runs 为进入该统计的运行数，n_sessions 为会话数，n_bins 为相应运行中的合规箱数，n_identified 和各指标的 _n 为实际可估数量。weighting 为 run 时运行等权，为 session 时会话等权、会话内运行等权。_mean、_p10、_p50、_p90、_p95 为按该权重计算的跨运行统计。滞后表中 r_zero、r_peak、r_diff、peak_s 分别指同步相关、最大相关、两者差值和峰值偏移下有效配对秒数。
- matched_windows.parquet 和 scale_summary_matched.csv 逐次匹配目标有效时间与对应原始区间。native_、target_、change_ 分别表示同一有效支持的原始值、目标值和后者减前者。shape_thresholds.csv 为多档阈值敏感性，n_pass 为小于等于阈值的运行数。demand_endpoints_exploratory.csv 为分组端点事后对照。shape_failures_over_5W.csv 单列 1 s 主窗均值常量 MAE 超过 5 W 的实例。
