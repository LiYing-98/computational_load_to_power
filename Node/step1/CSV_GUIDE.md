# CSV 分析说明

UTF-8 编码，首行是字段名，建议按 utf-8-sig 读取。保留空值、原始模型字符串及分组键。功率 W，能量 J，时间 s。下标 pct 为百分数。分级和分母以[计量矩阵](02_measurement/grade_matrix.csv)和[数量核对](02_measurement/count_reconciliation.csv)为准。各表的行数不能相加作为硬件样本数。

## S02　[analysis_literature.csv](analysis_literature.csv)

- summary_id 唯一标识论文 v2 工况。按 model、deployment 分开，按 req_s 升序。output_tokens_per_s 记录输出吞吐。每行对应论文报告的 3 个 300 s 窗的汇总，不能拆成 3 次独立观测。
- N_W、G_W、C_W、D_W 分别为 BMC 整机、全卡、CPU、DRAM。R_G_W = N_W − G_W，R_GC_W = R_G_W − C_W，other_calc_W = R_GC_W − D_W。closure_gap_W 为重算 other 与论文展示 other 的差，最大绝对值 1 W。grade_G、grade_GC 指差额证据等级。reported 表示仅有汇总。
- [差分表](04_dynamics/matched_changes.csv)按 to_id 减 from_id。8 个相邻比较与 8 个相对首档比较共享 2 对，只有 14 种不同配对。差分百分比的分母为整机变化，请先核对分母和符号。

## N02　[analysis_windows.csv](analysis_windows.csv) 与 [analysis_node_1s.csv](analysis_node_1s.csv)

- 窗口表为本地 3,319 行账本中的 7 段 MLPerf 记录，按 run_id 一对多关联秒表。8 条来源记录中 N02_03 与 N02_01 重复，见[来源索引](04_dynamics/supplement/mlperf_source_rows.csv)。4 段 Server、3 段 Offline，不能据此认定有 7 台不同主机。
- N_W 是 WT500 三路交流输入和在测试时间段上的积分均值，N_reported_W 保留来源结果。duration_s 合计 16,588.715 s。R_G_W 和 R_GC_W 留空，blocked 表示不具备分解条件。禁止填零。
- 秒表的 elapsed_s 为每个完整秒起点相对于该段起点的秒数，首个起点可能有小数。按时间排序，每个 run_id 单独画线。N_W 为线性插值后该秒的能量除以 1 s。仅保留完整秒，均值对应[多尺度表](04_dynamics/temporal_metrics.csv)的 complete_mean_W。含两端零头的全段均值对应 all_valid_mean_W。
- [同一覆盖时段的波动对照](04_dynamics/supplement/matched_native_minute.csv)基于表计时钟的完整分钟。minute_id 是各段从 0 开始的表计分钟编号。按 run_id、minute_id 分组，只保留恰有 60 行的分钟。首个完整秒未必位于整分钟，直接每 60 行分组会错位。N02_08 仅 9 个完整分钟，未给出配对波动指标。

## S03　[analysis_dram.csv](analysis_dram.csv)

- ML.ENERGY 文本任务 694 行中，321 行 B200 缺少相关域。373 行 H100 中 274 行进入稳定集，99 行未纳入此表。run_id 为运行键。D_proxy_W 为 DRAM 域代理，P_GPU_W 为该运行 GPU 总功率，均无对应的独立节点总表。
- max_num_seqs 是并发上限。Q 为请求速率估计，Q_tok 为输出 token 速率，均不可当作外部到达率。先按 scan_group_id 与 max_num_seqs 对同档重复取算术均值，得到[271 个档位](03_characteristics/dram_levels.csv)，再在[36 个组](03_characteristics/dram_by_scan.csv)内计算极差。主分析取 scan_tier 为 primary 的 31 组，共 260 次运行、257 档。

## 其他来源和情景

[混合负载对照](reports/N01_acme.md)仅公布匿名汇总和图。[错位统计](04_dynamics/supplement/shift_summary.csv)合并 S08 的 9 条域外轨迹，3 行代表不同的偏移假设。[聚合算例](05_reference/aggregation_checks.csv)中的复制或分布情景均为算术检验。未测得的节点外功率保持未知。
