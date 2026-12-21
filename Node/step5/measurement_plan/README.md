# 同机三态与连续调档联合补测

此处交付排程、空表、离线验算程序。没有启动服务器、改变策略或采集新实测。若只能补做一次，优先在一台已获授权、能同步接入全部交流馈线、四张实装 H100 SXM 及两颗 EPYC 9554 的服务器上完成主实验。若无全封装测点，保留整机与全卡试验，先测 B。两路 CPU 只见一路时不准入 R。

## 实验目的和预算

[主实验](schedule.csv)沿用 Node_step4 的 45 行排程，脚本在找到上游排程时逐项核对七个原字段。每轮的三个块各自重新启停服务。顺序为低中高、中高低、高低中。每块先测 E0 裸空闲，再测 E1 预热就绪，运行 E2 低、E3 中、E4 高中的指定一档。停止发流并排空后测 E5，卸载、冷却并恢复后台后测 E6。每块五个 300 秒稳定窗。三轮总计 13,500 秒，即 3 小时 45 分钟，仅含稳定观测。另记预试、过渡、恢复和重试的时间与能量。

先固定机器、传感器固件、功率上限、线程及绑核、NUMA、策略、风冷或液冷条件、模型版本、实例、精度、张量并行、缓存和提示集。记录任务长度、到达过程及其种子。按 Step4 的设计，在独立预试中分级提高目标到达率，以 120 秒内无拒绝、队列无持续增长且满足项目时延约束的最高已测档为参考。没有给定时延条件时仅报告观测。主试取参考请求率的 20%、50%、80%。保留绝对档位。各额外部署或卡数可共同承受的档位须另锁定。若刷新过慢、温升未平或漂移接近拟识别差值，先按预试确定延长稳态规则再开始正式实验。

[扩展排程](extensions.csv)与[时间成本](cost.csv)逐项给出名义预算。三轮重复仍然是一台物理主机的证据。

|优先问题|扩展窗|可识别量和控制条件|
|---|---:|---|
|是否受重启和余热影响|42|每轮各做一次低中高中低、高中低中高，每个序列均从 E1 就绪到 E5 排空。轮间交错先后，共 30 个 S2、12 个 S1。每个序列内保持同一次常驻。以成对同档差与跨档差比较滞后。|
|减少参与卡会怎样|45|E7 的 1、2、4 卡每轮轮换，容量允许时固定同模型、精度、实际需求及拓扑。逐卡记录实装四卡，连带改变的 TP、CPU 线程或 NUMA 单列联合效应。|
|共享节点是否可以相加|27|E8 每轮测裸空闲、A 单独就绪、B 单独就绪、共同就绪、在共同常驻下仅发给 A、仅发给 B、同时发给两者及恢复后的 E5、E6。实例实际参与卡逐项记录，不按实例数叠加基载。|
|异日或换机还能复用吗|45 + 45|第一台同部署另日保留整天，第二台同型号同部署保留整机。固定主机后再换部署或策略，不能同时归因于硬件、日期与策略。|
|离线批量缺少 S1|27|三轮各测三批量，每档 E0、任务、E6。保留真实批大小和整任务时长，300 秒仅为计划预算。短任务完整积分，禁止拼成长稳态。|

E8 常驻交互为共同就绪减两次单独就绪再加裸空闲。请求交互为并跑减两次单跑再加共同就绪。两组公式分别在 B、R 同一有效边界下计算。实际同机交互未经验证时，不外推到规划方案。附[补点优先级](priorities.csv)与[四卡 H100 相关需求](demand_links.csv)。相关需求仅作选机线索，未取得新命中。

## 输入与生成

从 Node/step5 目录运行。第一行只生成设计和模板，后续填表应在本目录下另建现场输入副本，输出目录须尚未存在。程序不向设备发送请求。

~~~text
python -B -X utf8 measurement_plan/design.py
python -B -X utf8 -m unittest discover -s tests -p test_ledger.py
python -B -X utf8 measurement_plan/analyze.py --input measurement_plan/session_in --out measurement_plan/session_checked
~~~

未收到实测前只运行前两行。第三行展示现场数据的导入方式。用独立目录填入以下七张表，均为 UTF-8 CSV。使用 host_id、session_id 共同标记一次主机会话。记录 ISO 8601 带时区时间、原始钟和偏移校正依据。布尔量填 True 或 False。缺失不可填零。程序核算和人工资格审查相互独立，导入结果不会自动写入参数库。

1. [主机](hosts.csv)每一主机会话一行。count_unit 填 node，active_feeds、physical_gpu_ids、physical_socket_ids 都填 JSON 字符串数组，如 ["A","B"]。实装卡与插槽数要与数组一致。按物理键映射各传感器，禁止把同槽别名、虚拟卡、子域、总值当作独立设备。填写 host_proof、topology_id、topology_source、policy、background_list、sync_proof 和 clock_log。service_source 指向核验过的服务日志，action_source 指向核验过的动作记录。两者先在主机表独立登记。independent_N 表示独立全路输入仪表，independent_domains 表示 GPU 与封装计量域可分离。不明时不能勾选。
2. [测点](channels.csv)每路交流输入、每张板卡、每个封装分别一行。quantity 填 N、G 或 C，meter_boundary 依次为 AC_input、board、package。physical_device_id 填核实的物理标识，保留 mapping_proof 与 source_id。此版本只自动导入上述三个独立顶层域。parent_domain、derived_from 均应留空；明确来源和测量边界后 verified 才可为真。禁止组功率与单卡重复输入。meter_kind 可为瞬时 instant_W、右时戳对应前一区间平均 mean_end_W 或累计 counter_J，native_unit 分别为 W、W、J。记录 sample_ms、实际 refresh_ms、响应时间、分辨率、误差、clock_source 和 offset_ms，校正后时刻为原时刻加 offset_ms。每路 max_gap_s 按采集协议设定；计数器声明 modulus_J 时须给出可证的 max_W。
3. [读数](readings.csv)逐路逐次填写，raw_locator 指向原件。quality_flag 正常填 ok，已证实单次回绕的结束读数填 single_wrap。跨复位、存疑多次回绕、无效值、超过允许间隔的段均剔除，瞬时读数仅在两端有效的区间内线性积分。计数差和区间均值剪裁时假设该区间功率恒定。保留原始计时与仪表精度，不能依靠加密插值人为改善响应。
4. [窗口](windows.csv)每个稳定段或过渡段一行。填写 window_id、run_id、block_id、部署、policy、topology_id、service_mode、计划请求率 plan_req_s 或离线 batch、start_utc 和 end_utc。同一会话不重叠。kind 填 stable 时另填 expected_state 为 S0、S1 或 S2。kind 填 transition 时 expected_state 同填 transition，另填 phase 和 action_id。过渡阶段独立登记，不混入稳定窗服务日志。过渡能量独立核算。不要预填推导值或使用资格。
5. [服务事件](measurement_log.csv)按稳定窗划分首尾相接的短区间。utc_time 与 end_utc 表示区间，键须与窗口一致，event_source 可查，quality_flag 为 ok。request_count、new_accepts、completion_count、rejection_count、failed 默认填写区间增量，queued、in_flight、decoding 填写区间峰值。计数均为非负整数。另记录发送、接纳、完成、失败、等待、时延及服务器状态。engine_loaded、resident、warm、ready、stable、background_clean 应在所认证时段内持续成立或持续不成立，overlaps_call 为区间内是否出现调用。S0 要求无引擎及驻留，S1 要求在线、已预热并就绪，两种状态都须确认无新请求、积压、在途、解码和客户端交叠。S2 需有实际接纳、完成和明确计划。检查迟到、积压趋势及服务质量后才可另行批准。
6. [对照](pairs.csv)指定 pair_id、from_window、to_window、shared_baseline_id。contrast 可为 load、request、total、shift、stop、unload、close，依次表示 01、12、02、22、21、20、10。实测时间顺序保留，正削减为前值减后值。模板内 reverse_cutB_W 和 reverse_cutR_W 仅预留，未进行独立反向动作时不得填为实测返程削减。跨重启的档位另作独立运行记录，禁止拼接成连续调档。连续调档必须同部署、不同计划档，配对填 from_rate 和 to_rate。动作按 host_id、session_id、block_id、run_id、deployment_id 绑定两端。event_source 与主机动作来源一致，event_block 为本次导入内唯一动作键，transition_ids 按时序列出动作起止之间的各窗，以空格分隔。包含中间 S1 时需一并列入。所报动作 Wh 覆盖指定期间，包括其中真实待机的能量，可按 phase 回查。
7. [动作里程碑](milestones.csv)按主机、会话、实验块、运行、原部署、event_block 和 milestone 填写 utc_time、event_source 及 quality_flag。from_window、to_window 必须回连本动作两端。同一动作不能混用来源，quality_flag 要求 ok。停发需 stop_send、last_completion、empty_ready。卸载需 begin_unload、engine_unloaded、background_restored。运行至卸载要有上述六项。测不全时仅保留可核的端点差，完整记录才给出实际用时和能量。没有时限承诺。

另附[分项与环境记录](environment.csv)。DRAM、进风温度、风扇转速和功耗、PSU、网络及存储分别填设备、量纲、仪表时钟和响应时间。独立 DRAM 可从同窗 R 单独拆出，包内部分不能再次扣除。仅有转速或流量不折算功率。热惯性分析先在第一轮选择滞后，再用其他轮的升降载和同档回程验证，避免在留出上重选。该附表不进入自动 N、G、C 求和。

## 服务计数与结转

沿用原模板时，每行对应一个短区间。按请求作出接纳或拒绝决定的时刻计入该段，共用同一请求集合。接纳与拒绝互斥，二者之和必须等于请求数。接纳后的成功完成与失败互斥。拒绝不能再次记入 failed。若客户端发送和服务端决策分属不同区间，须先依请求标识对齐，不能把未决发送直接当作同段决策量。

五个事件计数按段加总，排队、执行中、解码三个峰值各自取全窗最大值。源日志给出累计表读数时，可在输入副本加列 `count_mode`，同窗每行填 `cumulative`，五项事件数填该段末读数。该窗首段另填 `request_count_start`、`new_accepts_start`、`completion_count_start`、`rejection_count_start`、`failed_start`。后段接前段末值，显式起值须相符。程序先逐段求差，再做平衡检查。起值缺失、读数回退或窗内口径混用均拒绝。默认 `interval` 行不填这些起值。

在途结转包含已接纳尚未结束的排队和执行请求。期末结转等于期初在途加本段接纳，减本段成功完成和失败。期初和期末均非负，且不能超过排队与执行峰值之和。解码属于执行过程，不再累加。可在服务日志副本增加 `in_flight_start`、`in_flight_end` 两列。相邻短段直接结转。同主机会话、实验块、运行、部署、模式下首尾相接的有效稳定窗也直接结转，显式填值须与推算一致。存在过渡、断档或切换运行时不自动衔接。没有可用前段时，沿用原模板相当于声明期初无积压，有在途须据实填期初值，未知时应补证后再导入。峰值不能替代期初存量。

例如前窗接纳两项、完成一项、结转一项，后窗新增接纳两项并完成三项，期末归零。两个窗口均可满足平衡。跨段完成合法，单个无新接纳的短段可消耗前段结转。独立稳定窗仍须符合原 S2 活动证据。检验不通过时窗口标为 unconfirmed，原因见 exclusion，相关配对不产生动作。

## 动作识别修订

端点先按分量独立判定。B 使用 N∩G，R 使用 N∩G∩C。必须同机、同会话、同实验块、同运行键、同计量边界、同策略、同拓扑且时间有序。在线服务只接受 online、online_timed、online_finite，离线批量没有在线待机路径。常驻状态核对部署与服务模式。恢复后的裸空闲可将 deployment_id 留空、service_mode 填 bare，但 action_id 必须指向该次卸载。所有过渡窗及动作期间的中间就绪窗也将 action_id 填为配对的 event_block。

|动作|里程碑顺序|覆盖两端间隔的阶段|
|---|---|---|
|停发排空 stop|stop_send → last_completion → empty_ready|drain|
|就绪后卸载 close|begin_unload → engine_unloaded → background_restored|unload、restore，按卸载完成时刻分段|
|运行后恢复裸空闲 unload|停发三项后接卸载三项|drain，若就绪后等待则包含实证 S1 窗，再接 unload、restore|
|连续调档 shift|change_level → level_stable|shift，不能用同档重复或重新加载代替|

首标记对齐起点窗结束，末标记对齐终点窗开始。各段按时间顺序首尾相接，关键阶段时长为正，所需测点全程有效。单个稳态窗达 95% 门仍不足以确认过渡段完整。endpoint_comparable 表示端点可比，observed_event 表示该分量具备完整动作证据。动作有缺口时只保留可比的端点差，delay_s、last_completion_s、recovery_s、transition_Wh 等留空并写入 reason。存在实测动作时，delay_s 为首末标记间隔，recovery_s 为引擎卸载至后台恢复的时长，transition_Wh 为动作期间整机电量，B_transition_Wh、R_transition_Wh 分项另列。R 相关量限有完整封装覆盖的 R 行。approved 始终为假，guaranteed_cut_W 始终留空。明细见[修订合成回归](../revision/tests/account/actions.csv)。

在各通道校时后的共同有效段内，瞬时功率按两端线性插值，区间均值和能量差换算的功率保持分段常数。整段平均值用于功率与电量积分。判定负差时，分别计算 B、R 的左右端点。两端非负时负时长为零，两端非正且至少一端严格为负时计入整段。异号时，按负端绝对值占两端绝对值之和的比例计入段长。缺测不补零。累计结果见 `negative_s_NG` 与 `negative_s_NGC`。仅 R 出现负差或缺封装数据时，B 仍可独立认定。详见[5.2 合成验证](../revision/patch52/events/README.md)。

## 导出与保护

程序保留逐段有效性及积分，输出 windows、intervals、pairs、sensitivity、drift 五张表。N∩G 与 N∩G∩C 各自积分。分项比较只使用后者重算 B。主阈值 95%，另报 90%、99%、各类 GPU 或 CPU 仪表正负一个实际刷新周期、首尾各去掉 10% 的结果。负差及缺口原样可查，交由人工排查。前后基线在同实验块内按中心时刻线性插值，同时给出两种单边参考及方向翻转。剩余项缺证时仍可保留非卡合计。

[测试明细](../tests/ledger_results.csv)含执行包 42 个与新增 110 个合成案例。执行包未明示的已核实物理清单、时窗及边界仅由测试适配器补足。扩展用例在内存中构造两馈线、两板卡、两封装及服务日志，直接调用导入、配对和过渡积分程序，覆盖缺路、别名、复位、错位、状态缺证、错误端点和权限撤销。合成样本不进入任何科研表。
