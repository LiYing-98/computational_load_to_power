# CSV 说明与审阅索引

> **发布说明**　以下保留原研究时点的记录。公开版另见[阅读指南](GITHUB_REVIEW_GUIDE.md)、[逐文件差异](PUBLIC_SCOPE.csv)和[可读取的表格分片](web/index.md)。原始缓存与部分轨迹限本地。X09 归档内许可为 CC BY-NC-ND 4.0。

按 UTF-8（部分含 BOM）打开。ID 用文本，单位 s、W、J、kWh，比例 0 至 1，后缀 pct 为百分数。空值表示未观测、无法判断或不适用，详见 reason、missing_reason、evidence_path 或对应分支说明。各源局部硬件键仅在证据指定范围内成立。大表以[分块索引](reproducibility/table_blocks.csv)定位，计数不含表头，每块按数据记录编号。仅本地研究，不能据索引将受限轨迹公开。

## 主键与表间关系

|入口|单位与主键|如何理解|
|---|---|---|
|[版本](sources/registry.csv)、[检索](sources/search.csv)|来源版本与对象、查询|同编号可含多项计划，用 version、artifact_ref、sha256 区分。含历史检索和新增证据。定位分片见 survey/access.csv|
|[旧键](prior/run_bridge.csv)、[修订](prior/corrections.csv)|原运行键或问题编号|375 个旧键保留。prior/map_*.csv 按旧 CSV 的 source_row 对齐，首条数据为 2；记录键复核。hardware 映射在 node/R01.csv|
|[运行](data/runs.csv)、[硬件](data/hardware.csv)|run_id、hardware_id|803 个本地记录键包含 51 个 X06 事件捕获和 4 个 X09 异常时钟记录。原任务和重试见 original_job_id、attempt_id、session_id、restart_chain。S01 参与与实装为平台推定|
|[通道](data/channels.csv)、[窗口](data/windows.csv)|channel_id、window_id|以 run_id 复核关联。hardware_ids 用竖线分隔。1750 个 S15 窗含 1504 个计数器阶段和 246 个辅助轮询视图。每个 S01 作业含全段与三个裁窗。多视图不可相加|
|[工作量](data/work.csv)、[事件](data/events.csv)|work_id、event_id|应用事件可以覆盖多个节点，主机无唯一通道时 channel_id 留空。X06 为切片内事件。工作量按日志单位，合成 token 位置不是确认业务词元，计数留空不代表零|
|[时间与能量](results/time_energy.csv)|run_id、window_id、work_id|有功率不保证确认完成量。先在窗口表筛选 eligible。S01 为每节点四卡，另列 group_kWh；节点只在端口内报告，含多个观测窗口。S15b 间断标记段仅合计有效时间|
|[组件](results/components.csv)|run_id、node_id、mask_id、port|N、四卡观测与顶层代理、X09 同行 GPU 与原报封装分别登记。proxy_W 不是已确认全 CPU。无共同测量条件时 B_W、R_W 留空|
|[覆盖表](results/coverage.csv)、[逐题证据](results/question_support.csv)|问题、来源与范围|前者基础窗和分支专用筛选不可相加。独立数未知留空；后者给实际采用的统计单位。逐次删失原因看窗口及分支原表|

## 划分和指标按测量口径分表

- 任务书的 intervals、states、dips、bins、simplification 等按来源分表，分别位于 nlr、boards、node。S05 与 X09 在 survey 下以 mit_、x09_ 开头；X04 在 extension 下，以 run_id 为单窗键，bins 为宽表，whole_W、position_W、dips_W 各减 actual_W 得差值。X06 没有可积分序列，见 survey/x06_events.csv。未知事件不得由低谷代填。
- S01 的 [共同掩码](nlr/mask.csv)按 run_id 和 block 分有效区间，边界左闭右开。不同窗口与层分别算，不累计。nlr/intervals.csv 为全窗连通段，states.csv 的后缀 _s、time_share、energy_share 分母分别见 window_s、同窗能量。位置层早中晚与功率层各覆盖一次，深谷在缺测处截断。分位值只在全窗报告。nlr/channels.csv 的原文件名主机部分以代号替换，回查原包以 SHA-256 为准。设备、节点、均摊与集群分别见 devices、nodes、jobs 与 audit 表。节点表仅主机在同一全局有效掩码上的值。
- 对照表在 results、boards；S04 见 node/summary.csv、node/state_groups.csv，X04、X09 见 extension/method_pairs.csv、survey/x09_contrasts.csv。decomposition 和 closure 分别位于 results（S01）、node、boards，关联 contrast_id。差值右减左。状态占比为零时功率空白，未分解净项仍保留。upper 级口径不能混加。逐对组合会复用记录。
- 主分析按观测起点，另有偏移和可核的自然时标。S01 的 rule_id=native 是各尺度各自合格，matched 为同一完整刻钟和其 15 个合格分钟。窗口均值回填的总能量近似闭合属算术结果。segment_count 报状态表示所需的段数，不含缺测掩码成本。分箱绝对电量差合计按每条观测的设备域，无额外节点数倍乘。
- [后验输入复核](results/input_checks.csv)校正 extension/input_support.csv 中因来源措辞形成的并行伪对照。模型与卡型及方法相同未找到重复，按更粗的卡型与方法分层不能独立识别微批、累积、保存的因果效应。X04 图 7 包含双方未报告保存的同缺失字段，需与 [save_check](results/save_check.csv)一起读。

## 最短筛选路径

1. 在 [groups](nlr/groups.csv) 取 config_id 以 LoRA 开头、weighting=job、window_kind=full、rule_id=relative_binary。再查 [closure](results/closure.csv) 的 LoRA-02_to_LoRA-16-relative_binary-full-job。三档改为 relative、fixed。
2. 在 [逐箱](nlr/bins.csv) 取 run_id=N10742795、origin_s=0、kept=True、scale_s=60、representation=whole。分辨率局部见 [seconds](nlr/seconds.csv)。在 [重构](nlr/simplification.csv) 按 matched 和 origin_s=0 取跨作业中位。另查 N10743001。
3. [单板](boards/points.csv) 取 BRD063、phase=core 或 workload=W3 且 gpu_sku 取 H100、H200，再按 phase 和 hardware_id 数调用。E10 的 steady 对应保存前，resume 对应恢复后。
4. [节点](node/summary.csv) 取 port=ac、multiple=3、threshold=0.95，筛 llama2_70b_lora。原报 DC 另算，不相加。ML41/50/61 见 [增量](node/later_summary.csv)，原报 raw 端口未核，不与 AC 合并。

**历史路径约定。** sources/history.csv 原样保留 Step1 的来源字段，表中 evidence_path、source_table 等相对 Training/step1（例如 boards/summary_check.csv、sources/nlr_map.csv、survey/README.md），history_path 则沿用原仓库相对定位。当前 Step2 使用 sources/registry.csv 与各分支的 evidence_path。
