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

1. [主机](hosts.csv)每一主机会话一行。count_unit 填 node，active_feeds、physical_gpu_ids、physical_socket_ids 都填 JSON 字符串数组，如 ["A","B"]。实装卡与插槽数要与数组一致。按物理键映射各传感器，禁止把同槽别名、虚拟卡、子域、总值当作独立设备。填写 host_proof、topology_id、topology_source、policy、background_list、sync_proof 和 clock_log。independent_N 表示独立全路输入仪表，independent_domains 表示 GPU 与封装计量域可分离。不明时不能勾选。
2. [测点](channels.csv)每路交流输入、每张板卡、每个封装分别一行。quantity 填 N、G 或 C，meter_boundary 依次为 AC_input、board、package。physical_device_id 填核实的物理标识，保留 mapping_proof 与 source_id。此版本只自动导入上述三个独立顶层域。parent_domain、derived_from 均应留空；明确来源和测量边界后 verified 才可为真。禁止组功率与单卡重复输入。meter_kind 可为瞬时 instant_W、右时戳对应前一区间平均 mean_end_W 或累计 counter_J，native_unit 分别为 W、W、J。记录 sample_ms、实际 refresh_ms、响应时间、分辨率、误差、clock_source 和 offset_ms，校正后时刻为原时刻加 offset_ms。每路 max_gap_s 按采集协议设定；计数器声明 modulus_J 时须给出可证的 max_W。
3. [读数](readings.csv)逐路逐次填写，raw_locator 指向原件。quality_flag 正常填 ok，已证实单次回绕的结束读数填 single_wrap。跨复位、存疑多次回绕、无效值、超过允许间隔的段均剔除，瞬时读数仅在两端有效的区间内线性积分。计数差和区间均值剪裁时假设该区间功率恒定。保留原始计时与仪表精度，不能依靠加密插值人为改善响应。
4. [窗口](windows.csv)每个稳定段或过渡段一行。填写 window_id、run_id、block_id、部署、policy、topology_id、service_mode、计划请求率 plan_req_s 或离线 batch、start_utc 和 end_utc。同一会话不重叠。kind 填 stable 时另填 expected_state 为 S0、S1 或 S2。kind 填 transition 时另填 phase，例如装载、预热、升载、停接排空、卸载、冷却或恢复。过渡能量独立核算。不要预填推导值或使用资格。
5. [服务事件](measurement_log.csv)按稳定窗划分首尾相接的短区间。utc_time 与 end_utc 表示区间，键须与窗口一致，event_source 可查，quality_flag 为 ok。request_count、new_accepts、completion_count、rejection_count、failed 为区间累计整数，queued、in_flight、decoding 为区间最大数量。另记录发送、接纳、完成、失败、等待、时延及服务器状态。engine_loaded、resident、warm、ready、stable、background_clean 应在所认证时段内持续成立或持续不成立，overlaps_call 为区间内是否出现调用。S0 要求无引擎及驻留，S1 要求在线、已预热并就绪，两种状态都须确认无新请求、积压、在途、解码和客户端交叠。S2 需有实际接纳、完成和明确计划。检查迟到、积压趋势及服务质量后才可另行批准。
6. [对照](pairs.csv)指定 pair_id、from_window、to_window、shared_baseline_id。contrast 可为 load、request、total、shift、stop、unload、close，依次表示 01、12、02、22、21、20、10。实测时间顺序保留，正削减为前值减后值。跨重启 shift 单列，调档必须同部署、不同计划档。停发或卸载时在 event_block 记录动作键，transition_ids 按时序列出动作起止之间的各窗，以空格分隔。包含中间 S1 时需一并列入。所报动作 Wh 覆盖指定期间，包括其中真实待机的能量，可按 phase 回查。
7. [动作里程碑](milestones.csv)按 block_id、event_block 和 milestone 填写 utc_time 及 event_source。停发需 stop_send、last_completion、empty_ready。卸载需 begin_unload、engine_unloaded、background_restored。运行至卸载要有上述六项。测不全时仅保留可核的端点差，完整记录才给出实际用时和能量。没有时限承诺。

另附[分项与环境记录](environment.csv)。DRAM、进风温度、风扇转速和功耗、PSU、网络及存储分别填设备、量纲、仪表时钟和响应时间。独立 DRAM 可从同窗 R 单独拆出，包内部分不能再次扣除。仅有转速或流量不折算功率。热惯性分析先在第一轮选择滞后，再用其他轮的升降载和同档回程验证，避免在留出上重选。该附表不进入自动 N、G、C 求和。

## 导出与保护

程序保留逐段有效性及积分，输出 windows、intervals、pairs、sensitivity、drift 五张表。N∩G 与 N∩G∩C 各自积分。分项比较只使用后者重算 B。主阈值 95%，另报 90%、99%、各类 GPU 或 CPU 仪表正负一个实际刷新周期、首尾各去掉 10% 的结果。负差及缺口原样可查，交由人工排查。前后基线在同实验块内按中心时刻线性插值，同时给出两种单边参考及方向翻转。剩余项缺证时仍可保留非卡合计。

[测试明细](../tests/ledger_results.csv)含执行包 42 个与新增 110 个合成案例。执行包未明示的已核实物理清单、时窗及边界仅由测试适配器补足。扩展用例在内存中构造两馈线、两板卡、两封装及服务日志，直接调用导入、配对和过渡积分程序，覆盖缺路、别名、复位、错位、状态缺证、错误端点和权限撤销。合成样本不进入任何科研表。
