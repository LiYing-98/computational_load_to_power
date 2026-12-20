# 查询与字段说明

以 Node/step3 为工作目录。Python 3.12 标准库可查整机与差额。输入输出均采用 CSV 或 JSON。若只给部分字段，按已给字段筛选，必须核实条件分支，不能将分支相加。

~~~shell
python -B -X utf8 lookup.py --input examples/planning_cases.csv --output results/my_answers.csv
python -B -X utf8 lookup.py --json '{"target":"N_b","state":"reported_idle","boundary":"as_reported","reference_id":"N06","units_on":1000}'
python -B -X utf8 lookup.py --json '{"target":"B_b","state":"reported_idle","boundary":"as_reported","reference_id":"S06"}' --analogy
~~~

提供目标、状态、测点和设备身份。unit 可取 node、node_equivalent、rack、enclosure、layout。as_reported 显式允许按记录原端口展示，禁止隐式折算。--analogy 可对指定记录展开 T4 假设，或在无匹配时按同卡同板同数量跨型号给出列明供体的整机场景。合成测试数据不进入生产查询。请参阅 [规划示例](../examples/planning_cases.csv)、[正式查询](planning_answers.csv)、[有条件试算](conditional_answers.csv) 和 [复核说明](../reproducibility/README.md)。

## 核心字段字典

| 字段 | 解释 |
|---|---|
| seed_id、target_id、reference_id | 检索方向、冻结需求和原始观察键。空 seed 表示历史或清单外。合并表用 reference_id，原阶段卡供体用 parameter_id，二者即使同名也分表匹配 |
| physical_config、platform_id、family、independence_cluster | 配置、平台、实验族及更保守的来源渠道。F09/F13 与 S05/S05g 各合并配置。N01、N02 和 F07 同平台。来源没有实物序列号时不宣称代表独立机器数 |
| source_id、url、locator、details、limitations | 原始索引、链接、定位、配置补充与限制。历史 source_id 回连 inputs/node2/source_register.csv。GPU 和 CPU 原材料只读 |
| scope、unit、cards、cpu_count、dram_GB | 对象域、物理计数单位、装卡数或 APU 数、CPU 数、内存容量。MI300A 是封装及内嵌内存。计算柜另见 node_count、npu_per_node。最大支持不代实装 |
| state、source_state、confirmed_state、N_port | 查询态、原文含义、已证状态和传感器边界。review 与 unknown 不能转换交流输入。吞吐平台、吞吐及 TDP 不充作空闲标签 |
| raw_observation、N_b_W、planning_W | 原文及原单位、规范 W、就近取整 W。整数只供展示，小计始终以未取整值算。low_W 与 high_W 是双侧范围，lower_exclusive_W 是严格下界，空白不作 0 |
| grade、evidence_type、estimate、value_kind、search_status | 适用档、证据性质、估算标记、数值种类、检索状态。A/B/C/D 分别同条件、近似、假设、无点。M0 命中也可能来自厂商工具，先读证据类别。隔离模型不进规划覆盖 |
| can_use_Nb、can_use_N0、can_derive_B、can_connect_gpu | 原态有可用整机点，严格裸空闲，可靠差额，可与 GPU 绝对值衔接。最后两项不能仅由可算术作差推出 |
| G_b_W、C_b_W、DRAM_W、G_port、CPU_port | 原报全卡和分项读数及通道。另查 CPU_scope、DRAM_scope 的覆盖依据。说明性分项并不意味着同一统计时长 |
| B_method、B_b_W、R_b_W | T1/T2 为有证据的同步推导，T3 为汇总说明，T4 为假设，T5 为不能分离。正式列只容纳可靠推导 |
| B_summary_W、R_summary_W、after_DRAM_summary_W | 非卡差额、扣 CPU 后余额、另扣独立内存后的余额。source_table_ 开头的列保留专题摘录原口径。model_only_ 开头的列隔离拼和模型 |
| method、donor_id、parameter_id、mid_W、lower_exclusive_kW | 查询路径、供体与上游参数、原态中心、条件下界。subtotal_kW 是同配分支小计，禁止跨分支叠加 |
| level、input_json、resolved_config、missing、next | 清单层级、原始筛选、命中配置、缺项和建议。masking.csv 为库内遮蔽，不能视为独立预测 |
| n、weight、error_W、MAE_W、MedAE_W、P90_W、bias_W、MAPE_pct | 分母、权重、估计减实测、绝对误差均值和中位数及 90 分位、有符号均值、平均绝对相对误差百分数。没有独立点时留空 |



## 专项修订用法

[修订结论与验证范围](../reports/revision.md) · [统一分析表](../analysis_reference.csv) · [认证主机复核](../reports/host_revision.md)

执行 `python -B -X utf8 lookup.py --input examples/rack_cases.csv` 可复查 4 例、5 个分支。指定 unit=rack、target=N_b、state=reported_idle、boundary=AC_input。node_count 是每柜节点数，npu_per_node 是每节点加速器数，units_on 是开机柜数。单柜值已包含柜内节点。信息不足时列互斥分支。数值字段须用约定单位，psu_W 采用 W，dram_GB 采用 GB。接受原单位后缀和规范千位分组。数量需为整数，未知值不满足指定数值。

非 GPU 参数以 reference_id 对照来源。单服务器整机输入和全卡观测应同机、同态、同窗。G_cards 只计核实后的物理卡或模组，G_state 要与整机状态一致。T1 使用 aligned_intervals 和对齐均值或时间加权均值，T2 使用 mean_same_weights 和同权均值、能量除时长或时间加权均值。整机实测和全路供电、全卡测点、统计定义及差额闭合均通过并取得推导资格后，才允许写入 B_b_W。can_connect_gpu 另需同功率域模型对接资格。接口 eligible 跟随 can_connect_gpu，interface_gap 解释不可接入的原因。N0 独立审核。B_summary_W 仅为 T3。T4 需显式启用 --analogy 并指定引用，不能填入正式列。formal_ids 表示可靠差额记录，connectable_ids 是具备对接资格的子集，conditional_ids 仅指向假设表的 parameter_id。

