# CPU_step2 网页分析用 CSV

以 [analysis_runs.csv](analysis_runs.csv) 为入口，每行对应一个真实推理主窗。数据来自 [NLR 312 v2](https://data.nlr.gov/submissions/312)，由本研究处理，原始数据归属 DOE/NLR/ALLIANCE。使用或复制时请保留[署名和完整许可](00_protocol/upstream_license_and_citation.md)。这些表是公开结果视图，不包含原始作业日志和本地路径。

## 可直接阅读的结果

|文件|数据行|唯一键|口径|
|---|---:|---|---|
|[analysis_runs.csv](analysis_runs.csv)|2,424|run_id|推理主表。含部署、需求、实测、运行内波动、主划分与主留出预测。主分析先读此表。|
|[01_data/run_master.csv](01_data/run_master.csv)|2,426|run_id|全部调用和主窗资格。两条缺少执行边界者记录在 reason 列。|
|[05_simplification/scored_predictions.csv](05_simplification/scored_predictions.csv)|7,632|evaluation run_id candidate|各评价方案、候选、支持标记与误差。无支持的预测和误差留空，须核对 scored。|
|[04_temporal_analysis/primary_cpu_scales.csv](04_temporal_analysis/primary_cpu_scales.csv)|14,544|run_id scale|每主窗 CPU 单流原生与 1、5、10、30、60 s 的时长、波动、爬坡及本窗均值近似误差。cv 是比例，按 status 和 n_bins 判断支持。分位数取经验分布左逆。|
|[04_temporal_analysis/case_windows.csv](04_temporal_analysis/case_windows.csv)|25|case_id|图册中 25 个不同窗口的定位、选例依据及同窗功率，含 2 次启动。每个案例只出现一次。|
|[04_temporal_analysis/case_bins.csv](04_temporal_analysis/case_bins.csv)|3,916|case_id scale bin_id|25 案例共同观测的 1、5、10、30、60 s 分箱，保留尾箱和无效标记，按 scale_s 筛选。|
|[04_temporal_analysis/case_finite_cpu_native.csv](04_temporal_analysis/case_finite_cpu_native.csv)|7,057|case_id sample_index|在线有限请求的 CPU 原生观测间隔，含 9 个案例。时间相对于各案例窗口起点。|
|[04_temporal_analysis/case_finite_gpu_native.csv](04_temporal_analysis/case_finite_gpu_native.csv)|7,057|case_id sample_index|在线有限请求的 GPU 原生观测间隔，含 9 个案例。时间相对于各案例窗口起点。|
|[04_temporal_analysis/case_offline_cpu_native.csv](04_temporal_analysis/case_offline_cpu_native.csv)|2,931|case_id sample_index|离线批量的 CPU 原生观测间隔，含 7 个案例。时间相对于各案例窗口起点。|
|[04_temporal_analysis/case_offline_gpu_native.csv](04_temporal_analysis/case_offline_gpu_native.csv)|2,931|case_id sample_index|离线批量的 GPU 原生观测间隔，含 7 个案例。时间相对于各案例窗口起点。|
|[04_temporal_analysis/case_rate_cpu_native.csv](04_temporal_analysis/case_rate_cpu_native.csv)|18,690|case_id sample_index|在线定时的 CPU 原生观测间隔，含 9 个案例。时间相对于各案例窗口起点。|
|[04_temporal_analysis/case_rate_gpu_native.csv](04_temporal_analysis/case_rate_gpu_native.csv)|18,690|case_id sample_index|在线定时的 GPU 原生观测间隔，含 9 个案例。时间相对于各案例窗口起点。|

## 从主表开始

1. 以 family 分开计算。rate 为在线定时调用的内部 180 s 候选段，finite 为有限请求的近似执行窗，offline 为离线执行窗。三种模式各自只有一次会话和一台不同主机。host_id 为匿名编号。主机、模式和会话效应无法分离。slurm_cpus 表示调度资源。label_status 全部为 proxy_only。
2. cpu_W 是两个 RAPL 顶层通道的功率和，gpu_W 为同机四卡 NVML 总和。未核实逐台处理器的物理封装覆盖。core 通道可能重叠，不能再次相加。主表中两项均以实际共同支持的 valid_s 为分母。cpu_J 和 gpu_J 只覆盖这些秒数。coverage 为 valid_s / duration_s，cpu_share 为 cpu_W / (cpu_W + gpu_W)，不能解释为整机份额。cpu_gpu_ratio 的分母仅为 gpu_W。
3. 主表 cpu_cv 及分位数按主窗内共同有效时间计算。cpu_own_W 和 gpu_own_W 分别取各自流有效时间。cpu_own_cv_1s 等按 CPU 单流独立计算，cpu_own_n_bins_1s 等给出实际支持，cpu_own_oracle_mean_mae_W_1s 以本窗已知均值描述曲线，属于事后形态诊断。CV、覆盖率、份额、ape 和 delta 均为小数，展示百分比时乘 100。空白表示未观测、不适用或支持不足，不能按零填补。
4. 在线 demand 是计划 lambda_config（req/s），离线是 batch_size。Q_completed 是完成吞吐量（req/s），Q_tok_in 与 Q_tok_out 为 token/s。没有逐请求的实发或接纳时间。运行先按 scan_group_id 比较，同组同需求条件可取中位数，避免将不同数据集、输出策略和种子混作一组。不同的主机与模式不能合并估计单一斜率。
5. 按 condition_role 分离 1,929 次开发与 495 次主留出。pred_*_W 仅给主留出且拟合适用的预测。M0 是本模式开发集的下中位数，B_group 为各扫描组的开发下中位数。M2 组内按计划速率拟合，离线不存在该模型。M3 使用同窗实测 GPU，M3_group 按扫描组加入实测 GPU，M3_adjusted 在 M2 上再加入实测 GPU。GPU 输入只支持运行后条件映射。主表可溯源至 [全部调用](01_data/run_master.csv) 的 run_id 和 window_id。

## 留出与支持范围

[预测明细](05_simplification/scored_predictions.csv) 中 evaluation=condition 是主评价。同一需求水平的不同数据集、种子和重复均留在同侧。forward 与 scan 都只使用主开发部分，分别检查同会话后段与未见扫描组。forward 允许相同配置在不同时间重复，repeated_condition_in_training 已标明。不同评价中同一运行可能多次出现，不能把所有行拼成独立样本。independent_session 均为 False。

scored=True 表示有真实预测和配对指标。support_status 为 in_range 或 extrapolation 时可评分，后者需另查输入训练范围。unsupported_unseen_scan 和 unsupported_small_training_response 表示相应拟合缺乏支持，保留行和空预测。error_W 为预测减实测，ape 为绝对误差除以 cpu_W，delta 的分母为 cpu_W + gpu_W。同一评价内比较模型时以共同有预测的运行 ID 为准。

## 查看时序

案例索引中的 start_s、end_s 为相对会话跟踪起点的秒数。每个原生 CSV 及配对分箱的 t0_s、t1_s 均改以当前案例窗口左端为零。原生记录包含与窗口相交的完整区间，首行可略小于零，末行可略超过 duration_s。积分时按窗口和时间箱交集截断，跳过 valid=False，禁止跨缺口补值。CPU 值取能量前向差分，GPU 值取四个设备各自 mW 转 W 后前向保持。CPU、GPU 实际采样异步，不能按行号配对。sample_index 只用于单一会话和单一流内索引。quality_flags 位标记中 1、2、4、8、16、32 分别指缺口、非正间隔、负值、非有限值、零值和单通道超过上游 800 W 诊断阈值。core_invalid 单列处理，限诊断。

[配对分箱](04_temporal_analysis/case_bins.csv) 按共同有效时长 covered_s 计算。选择 valid=True 取得足宽且覆盖至少 95% 的箱。eligible_distribution=True 还要求同窗口该尺度至少五个合格箱。有效箱少时勿估计波动。case_type 区分预选与事后极值。典型 D10 为在线定时，D16 是服务启动等待，D21 是离线异常。启动单独观察，不作待机参考。

## 公开复核

在本目录运行 `python reproducibility/review.py`，仅需 Python 3.10 以上标准库。程序核对运行、预测、分组及代表曲线的数值关系，重算按运行等权且 support=full 的评价值，并与 [汇总表](05_simplification/evaluation_metrics.csv) 和 [状态表](02_state_power/hardware_session_summary.csv) 比对。此检查不能重新取得仪表数据或独立证明物理域覆盖。
