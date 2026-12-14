# C　同一会话内，需求变化能解释多少 CPU 平均功率变化？

以 NLR 312 v2 的 2,424 个共同覆盖合格主窗为样本，三个作业各有一台主机、一次会话。按同组同需求取中位数，全段 22/22 组的 CPU 代理相对极差不超过 5%，收紧到 3% 后为 20/22 组。高段分别为 22/22 和 21/22 组。有限请求和离线任务在整个已测区间就呈窄幅变化。固定时长任务随需求上升更明显，且混有运行顺序效应。

有限请求的组内 CPU–GPU 相关为 0.479，进一步控制需求和种子后为 -0.004。这与两项功率共同跟随负荷相容。离线同条件重复仍有少量关联，单次扫描的固定时长任务无法做同条件检验。是否提高留出预测精度需另看简化模型的同支持域结果。

## 1　可比性与请求语义

三族分开统计，均为 Llama-3.1-70B-Instruct。Kestrel 参考硬件为双 EPYC 9554、四卡 H100。主机名按代号报告。RAPL 顶层 0+1 的物理对应仍待验证，本文 CPU 均指该代理，子域不再相加。GPU 指同机四卡 NVML 和。两侧在共同有效区间按时间积分再除以该时长，主窗共同覆盖至少 95%。不具备匹配的待机锚点，无法计算相对 idle 的 ΔC、ΔG。也无同口径的 offload、训练或扩散对照。

组标识沿用查看功率前的[设计表](../01_data/design.csv)和[协议](../00_protocol/analysis_protocol.json)。所有组为 partially_matched。模型修订号、缓存、预热、后台占用和逐次物理拓扑仍有缺口。[组定义](../03_mean_power_association/scan_group_manifest.csv)、[全部尝试及缺失原因](../03_mean_power_association/request_semantics_audit.csv)与[队列诊断](../03_mean_power_association/queue_summary.csv)可逐项核查。

| 族 / 主机 | 尝试 → 配对 | 组数 | 扫描 | CPU 均值 ± 样本 SD (W) | GPU 均值 (W) | 图 |
|---|---|---|---|---|---|---|
| rate / Kace364318 | 200 → 200 | 2 | 1–100 req/s | 230.25 ± 2.12 | 2445.41 | [组内外对照](../figures/association/C_overview_rate.png) |
| finite / K5f81b0df8 | 1026 → 1024 | 18 | 10–1000 req/s | 244.13 ± 1.11 | 2313.15 | [组内外对照](../figures/association/C_overview_finite.png) |
| offline / Kb7756c873 | 1200 → 1200 | 2 | 25–1000 items/batch | 248.59 ± 0.58 | 2415.42 | [组内外对照](../figures/association/C_overview_offline.png) |

**rate**　同一作业按数据集分组，TP=4、bfloat16、vLLM 0.11.0、burstiness=100000、seed=0，未设客户端最大并发。N=300×配置请求率，外层调用约 320 s，取起点后第 60–240 s。计划量、扫描顺序与速率同时增加。无逐请求记录和可信全程完成结果。InstructCoder 有 59/100 次观察到等待，最小对应配置率 42 req/s，最大等待数 11692；MLPerf 有 55/100 次观察到等待，最小对应配置率 46 req/s，最大等待数 9936。队列积压是服务端等待证据，无法单独定位 CPU 或 GPU 瓶颈。

**finite**　上述在线引擎和并行精度，按数据集、输出设置和种子分组。固定 1,000 请求，三次重复。取 vLLM 报告时刻向前减执行时长，时刻分辨率 1 s。耗时包含请求尾部，未分离纯供给和排空。2 次无结果，保留在审计表。有效记录的全程完成率 8.59 至 55.99 req/s，完成数 1000–1000，平均首 token 延迟 38.46 至 1422.69 ms。1024 个有快照窗口中 0 个出现正等待。约 10 s 一次的快照会漏掉短暂排队。Q_completed、输入和输出 token/s 只描述整个客户端执行，均为事后量。

**offline**　按最大输出 token 数分组，批量与随机种子组合变化。重复沿用相同种子，输入分布和引擎细节待核。用日志中的执行起止，不从批量倒推外部请求率。

在线两族均无逐请求发送、接纳、超时、丢弃和窗口边缘积压的完整记录，无法核对到达减完成减丢弃与积压变化。配置率、客户端全程完成率、服务端快照速率各自保留，不能相互代填。

## 2　从全段到高段

每个水平保留所有运行，以功率中位数代表该水平。相邻差为后减前，相对差以前值为基。高段保留最大需求一半及以上，并纳入不超过该边界的最近一级。至少三水平且最大值达到最小值两倍才检验经验平坦度。相对极差为各水平中位数极差除以其中位数。表中原值范围同时纳入所有重复。斜率单位为 W/(req/s) 或 W/(items/batch)。

| 族 / 段 | 需求区间 | 水平数 | CPU 相对极差 % | 原值相对极差 % | 末减首 W | CPU 斜率 | ≤3 / 5 / 10% 组数 |
|---|---|---|---|---|---|---|---|
| rate / full | 1–100 | 100 | 3.90 至 4.40 | 3.90 至 4.40 | 2.63 至 7.90 | 0.0343 至 0.0440 | 0 / 2 / 2 |
| rate / high | 50–100 | 51 | 2.89 至 3.32 | 2.89 至 3.32 | 2.35 至 7.67 | 0.0399 至 0.0641 | 1 / 2 / 2 |
| finite / full | 10–1000 | 19 | 0.59 至 1.58 | 1.22 至 2.93 | 0.59 至 2.90 | -0.0014 至 0.0015 | 18 / 18 / 18 |
| finite / high | 500–1000 | 6 | 0.05 至 0.96 | 0.35 至 1.64 | -2.34 至 0.72 | -0.0038 至 0.0011 | 18 / 18 / 18 |
| offline / full | 25–1000 | 40 | 0.52 至 0.54 | 1.66 至 4.73 | -0.52 至 -0.10 | -0.0005 至 -0.0004 | 2 / 2 / 2 |
| offline / high | 500–1000 | 21 | 0.26 至 0.29 | 0.86 至 1.17 | -0.55 至 0.11 | -0.0003 至 0.0001 | 2 / 2 / 2 |

所有原始运行直接比较，≤3% 的组全段 19/22，高段 21/22。22/22 组同时有正、负相邻差。rate 两组的高段仍有上升，MLPerf 在 3% 下未达到平坦标准。finite 末级相对首级均为小幅正变化，offline 则在 GPU 有显著幅度变化时 CPU 端点几乎不变。原值最高的 offline_000076 为 259.15 W，已保留。阈值只描述观测幅度，不能把平坦度解释为 CPU 资源饱和或生产场景等效。

[逐水平分布](../03_mean_power_association/level_summary.csv) · [全部相邻差和斜率](../03_mean_power_association/adjacent_differences.csv) · [全段与高段阈值](../03_mean_power_association/demand_response_summary.csv) · [逐运行主表](../03_mean_power_association/scan_points.parquet)

## 3　相同样本下的平均功率关联

组内分别减去本组 CPU 和 GPU 的算术均值。组间以本组有效运行数加权，另报组等权。同条件分析再固定需求和 seed，仅保留有重复的条件。带截距斜率为加权协方差除以 GPU 加权方差。原始和中心化后分别检验跨度，小于 max(1 W, 对应未中心化功率中位数的 1%) 时不报系数。两点仅比较端点，三点仅探索。每族均仅一会话。表中每 1,000 W 为斜率换算，已超出实测变化跨度，不能外推。

| 族 / 口径 | 运行 / 组 | GPU 跨度 W | CPU 跨度 W | Pearson | Spearman | W/W | 每 100 W | 每 1,000 W | 状态 |
|---|---|---|---|---|---|---|---|---|---|
| finite / pooled | 1024/18 | 487.63 | 7.87 | 0.504 | 0.494 | 0.00510 | 0.510 | 5.102 | descriptive |
| finite / between | 1024/18 | 146.90 | 1.64 | — | — | — | — | — | near_constant |
| finite / within | 1024/18 | 496.32 | 7.60 | 0.479 | 0.292 | 0.00498 | 0.498 | 4.984 | descriptive |
| finite / within_condition | 1024/18 | 287.68 | 6.16 | -0.004 | -0.065 | -0.00014 | -0.014 | -0.139 | descriptive |
| offline / pooled | 1200/2 | 886.84 | 12.75 | 0.063 | 0.099 | 0.00019 | 0.019 | 0.192 | descriptive |
| offline / between | 1200/2 | 19.25 | 0.05 | — | — | — | — | — | only_endpoints_or_less |
| offline / within | 1200/2 | 886.84 | 12.70 | 0.061 | 0.102 | 0.00019 | 0.019 | 0.186 | descriptive |
| offline / within_condition | 1200/2 | 395.87 | 9.93 | 0.221 | 0.140 | 0.00250 | 0.250 | 2.502 | descriptive |
| rate / pooled | 200/2 | 822.11 | 10.32 | 0.394 | 0.321 | 0.00359 | 0.359 | 3.587 | descriptive |
| rate / between | 200/2 | 69.88 | 0.25 | — | — | — | — | — | only_endpoints_or_less |
| rate / within | 200/2 | 836.03 | 10.15 | 0.408 | 0.323 | 0.00375 | 0.375 | 3.754 | descriptive |
| rate / within_condition | 0/0 | — | — | — | — | — | — | — | no_repeated_cell |

分组散点保留弯折和多值关系。rate 在高 GPU 功率端仍有 CPU 离散，finite 全程完成率还同时受执行时长和输出量影响。比值的分母直接含 GPU，不能把同比值的变化当作独立的 CPU 机理。组间样本不足或 CPU 跨度过小，均不据此推断跨组斜率。

[分布与各组系数](../03_mean_power_association/global_and_grouped_association.csv) · [组间与组内分解](../03_mean_power_association/within_between_association.csv) · [逐运行图索引](../figures/association/figure_index.csv)

## 4　重复、波动来源与不确定性

相同种子和需求视为一个重复条件。每个条件的运行数与配置数分开记录。平方和按组间、组内需求水平间、同水平种子间、同种子重复内依次分解。只有一个种子或无重复时对应分量不可辨识。rate 的需求项吸收了时间和重复误差。

| 族 | 重复条件 | 重复极差中位 W | 重复极差最大 W | CPU 平方和构成 %（按上述顺序） | 留组斜率 | 时长加权 | 水平中位数 |
|---|---|---|---|---|---|---|---|
| rate | 0 | — | — | 0.4 / 99.6 / — / — | 0.316 至 0.435 | 0.375 | 0.375 |
| finite | 342 | 1.41 | 6.16 | 17.7 / 30.7 / — / 51.6 | 0.488 至 0.515 | 0.523 | 0.509 |
| offline | 400 | 0.14 | 9.93 | 0.2 / 26.3 / 49.4 / 24.1 | -0.001 至 0.041 | 0.017 | — |

后三列单位均为每 100 W GPU 对应的 CPU 变化 W。会话等权在各族内与运行等权一致。离线水平中位数的功率跨度过小，不报告相关斜率。追加探索性核查时每次剔除一个完整重复条件，其他条件的中心化保持不变。finite 的条件内 Pearson 为 -0.020 至 0.005，offline 的条件内 Pearson 为 0.172 至 0.500。离线关联对个别重复条件敏感。单一会话内运行和扫描组共享主机与后台，均不视为独立会话，无法估计会话间差异。独立簇不足八个，不做自举区间。

[同种子重复差](../03_mean_power_association/repeat_differences.csv) · [嵌套平方和](../03_mean_power_association/variance_decomposition.csv) · [各权重、重复、留组结果](../03_mean_power_association/repeat_session_sensitivity.csv) · [逐条件影响](../03_mean_power_association/condition_influence.csv) · [字段与公式](../03_mean_power_association/field_dictionary.csv) · [运行脚本](../scripts/association.py)

## 5　逐组图册

散点为真实运行均值，竖线为同水平最小到最大值，连线仅连接观测中位数。在线有限请求额外展示实际吞吐量和输入输出量。每组输入总量固定，无法估计组内输入总量效应。两通道编号没有逐机 socket 核验。

| 扫描组 | 运行数 | CPU 端点差 W | GPU 端点差 W | 高段 CPU 极差 % | 高段 GPU 极差 % |
|---|---|---|---|---|---|
| [finite_InstructCoder_L1024_S0](../figures/association/C_finite_InstructCoder_L1024_S0.png) | 57 | 0.59 | 225.35 | 0.34 | 0.41 |
| [finite_InstructCoder_L1024_S1](../figures/association/C_finite_InstructCoder_L1024_S1.png) | 57 | 1.09 | 235.96 | 0.54 | 0.36 |
| [finite_InstructCoder_L1024_S2](../figures/association/C_finite_InstructCoder_L1024_S2.png) | 57 | 2.08 | 207.81 | 0.27 | 1.36 |
| [finite_InstructCoder_L256_S0](../figures/association/C_finite_InstructCoder_L256_S0.png) | 57 | 2.85 | 413.31 | 0.30 | 1.78 |
| [finite_InstructCoder_L256_S1](../figures/association/C_finite_InstructCoder_L256_S1.png) | 57 | 2.83 | 408.83 | 0.14 | 2.01 |
| [finite_InstructCoder_L256_S2](../figures/association/C_finite_InstructCoder_L256_S2.png) | 56 | 2.90 | 381.66 | 0.20 | 2.08 |
| [finite_InstructCoder_L512_S0](../figures/association/C_finite_InstructCoder_L512_S0.png) | 57 | 1.73 | 353.25 | 0.46 | 0.35 |
| [finite_InstructCoder_L512_S1](../figures/association/C_finite_InstructCoder_L512_S1.png) | 57 | 2.09 | 342.67 | 0.05 | 0.39 |
| [finite_InstructCoder_L512_S2](../figures/association/C_finite_InstructCoder_L512_S2.png) | 57 | 2.22 | 329.13 | 0.58 | 1.57 |
| [finite_MLPerf_L1024_S0](../figures/association/C_finite_MLPerf_L1024_S0.png) | 57 | 1.44 | 247.89 | 0.29 | 2.79 |
| [finite_MLPerf_L1024_S1](../figures/association/C_finite_MLPerf_L1024_S1.png) | 57 | 1.33 | 249.77 | 0.18 | 2.27 |
| [finite_MLPerf_L1024_S2](../figures/association/C_finite_MLPerf_L1024_S2.png) | 57 | 0.86 | 234.13 | 0.96 | 1.67 |
| [finite_MLPerf_L256_S0](../figures/association/C_finite_MLPerf_L256_S0.png) | 57 | 1.76 | 428.58 | 0.08 | 0.96 |
| [finite_MLPerf_L256_S1](../figures/association/C_finite_MLPerf_L256_S1.png) | 57 | 1.67 | 392.49 | 0.33 | 2.69 |
| [finite_MLPerf_L256_S2](../figures/association/C_finite_MLPerf_L256_S2.png) | 56 | 0.85 | 394.58 | 0.40 | 1.46 |
| [finite_MLPerf_L512_S0](../figures/association/C_finite_MLPerf_L512_S0.png) | 57 | 1.19 | 379.94 | 0.33 | 0.35 |
| [finite_MLPerf_L512_S1](../figures/association/C_finite_MLPerf_L512_S1.png) | 57 | 1.53 | 398.87 | 0.18 | 1.78 |
| [finite_MLPerf_L512_S2](../figures/association/C_finite_MLPerf_L512_S2.png) | 57 | 1.76 | 338.17 | 0.14 | 2.14 |
| [offline_L1024](../figures/association/C_offline_L1024.png) | 600 | -0.52 | 669.48 | 0.26 | 3.81 |
| [offline_L512](../figures/association/C_offline_L512.png) | 600 | -0.10 | 677.54 | 0.29 | 5.69 |
| [rate_InstructCoder](../figures/association/C_rate_InstructCoder.png) | 100 | 2.63 | 720.31 | 2.89 | 3.02 |
| [rate_MLPerf](../figures/association/C_rate_MLPerf.png) | 100 | 7.90 | 675.94 | 3.32 | 2.87 |

