# 规划试算工具与信息约束

## v6.2 校验补充

[本次程序修正](../revision_6_2/report.md)只收紧矛盾声明的处理。单条、批量和内存调用使用相同的校验规则。

- NG 为整机与全卡功率共同有效的时间，NGC 在此基础上还要求 CPU 有效。同窗内先合并受支持的声明。NGC 有效秒和覆盖率不能超过 NG。明确声明 mask_NG、mask_NGC 相同，或分项路径要求同交集时，两者须相等。仅有 mask_id 不推定同一掩码。直接 B 不要求 C，允许不同掩码的 NGC 较短或零有效秒。沿用 NG 的 95% 资格要求以及分项的严格资格。
- 交叉比较使用 duration_s 或合法起止差，换算覆盖率的容差为 1e−9。直接声明的秒数不取整也不套用这一容差。缺少时长时不推断窗口，仍核查同单位声明及原有资格。K 的标定窗和目标窗分别检查，既有授权和来源隔离不变。
- scale 各组必须互斥并覆盖所有实装卡。外层 idle_W 或 idle_kW 只能省略或提供空映射。任何非空映射（含零瓦）均拒绝。node 的 active 合法补卡规则不变。
- scale 的 B_lo_W、B_hi_W 可用 kW 表示，成对给出数值，须非负、有限且有序。B 或 C+R 落在闭区间内才可核算，相等端点合法。已知分项和整机读数只约束可行性。若仅有区间，哪怕上下限相等，也不替代主输入，返回 partial 和已知 G。未提供其余节点的功率时，仅给开机部分的功率及有依据的电量。

## v6.1 适用规则

以[修订报告](../revision_6_1/report.md)、[修订差异](../revision_6_1/errata.md)和[逐例对照](../revision_6_1/regression.csv)补充以下接口。单条、批量、内存入口共用同一组约束。

- Δ 为终点减起点，削减相反。给出 Nᵣ 与独立 ΔG 后，Gᵣ 的可行区间为 [max(0,−ΔG), Nᵣ−max(0,−ΔB下界)]。功率比另需正参考。禁止裁剪后返回。B₀、N₀−G₀、C₀+R₀ 须相容。缺拆分时按两项下降幅度分别预留基数。
- 实装卡和活动卡按物理标识核对。active 组声明的卡全部参与，all 组可含非参与卡。仅限任务卡的模型不能直接覆盖额外卡。跨组不得重复计 B。非 GPU 区间同时受同窗分项和 N−G 约束。冗余声明参与一致性检查，不给缺失主量授予资格。
- 标定和目标分窗。核对同机、部署、策略、版本、边界、时间、授权及撤销、来源隔离、有效秒与对应掩码。拒绝无法解释的嵌套证据。合法的 NG 直算 B 不强求 CPU。
- 输入冲突返回 rejected，不发布功率等数值。信息欠定时返回 partial 并保留有依据的部分。方向触零为 uncertain。所有结果的正式权限、真实动作、独立整机验证均为 False。
- 仅回放 12 点用 replay61.py。业务字段 method=replay 是历史配对 X。method=frozen 取已知部署冻结绝对值后调相对接口。method=artifact 需要真权重，接受已知键或完整 L1 事前 26 列。无自动换路。ρ=1 为定义点，ρ=0 要有待机依据，ρ>1 不外推。公开查询示例见 [frozen_P0010.json](../revision_6_1/frozen_P0010.json)。

工具在 Node/step6 的 [run.py](../run.py) 和 [核算引擎](../src/engine6.py) 中。单查、批量和 Python 调用共用 engine6.solve(request)。所有结果均无正式权限。计算可以使用冻结工件、历史配对或显式假设，不能把测试数值写入上游登记。图表中假设的 B 不作为默认输入。

## 离线单查和批量

在仓库根执行，使用研究环境中的 Python。Windows 的 JSON 请求优先使用文件输入。命令中的外部执行包目录可以替换为本次实际解压路径。批量输出限定在 Node/step6 内，先在临时目录逐条校验、序列化，再整体替换目的文件。无效 JSON 行也返回结构化拒答。输入文件需采用 UTF-8，一行一个对象，保留 case_id，严禁重复键。

```text
python -B -X utf8 Node/step6/run.py single --input Node/step6/examples/profile_P0010.json
python -B -X utf8 Node/step6/run.py single --input Node/step6/examples/profile_P0123.json
python -B -X utf8 Node/step6/run.py batch --input ../node6_kit/checks/inputs.jsonl --output Node/step6/tests/kit_outputs.jsonl
python -B -X utf8 -m unittest discover -s Node/step6/tests -p test_engine6.py -v
```

single 也支持 --json 后接一个 JSON 字符串。商业规划人员可从下列请求开始。卡组、部署和 B 均为演示假设，P0010 的部署特征由已锁定的参考键获得。实际完整特征输入见 [P0010 配置](../examples/profile_P0010.json) 与 [P0123 配置](../examples/profile_P0123.json)。

```json
{"op":"node","host_id":"planned-01","deployment_id":"layout-01","state":"S2","boundary":"AC_input","installed_ids":["0","1","2","3"],"active_gpu_ids":["0","1","2","3"],"scope":"all","anchor":{"method":"artifact","ref_id":"P0010","level":"L1","rho":0.5},"B_W":500,"B_source":"planning assumption","count":100,"hours":8760}
```

本例不填实测参考 N、G、B 或目标功率。输出预测组功率约 3,054.928 W，给定假设 B 后单台约 3,554.928 W。相同比例下 P0123 单卡示例为 581.291 W 和 1,081.291 W。去掉 B 可保留 G，再由规划者填写 B_lo_W 与 B_hi_W。下列示例仅使用账面假设，活动组做一次比值计算，未参与卡逐张补齐。

```json
{"op":"node","host_id":"plan-A","deployment_id":"service-1","state":"S2","boundary":"AC_input","installed_ids":["10","11","12"],"active_gpu_ids":["11","12"],"gpu":{"host_id":"plan-A","deployment_id":"service-1","gpu_ids":["12","11"],"scope":"active","source":"predicted","reference_W":625,"regime":"variable_load","rho":0.4,"k":0.9,"support_status":"observed_neighbourhood"},"idle_W":{"10":21.5},"B_W":415}
```

该情景组功率 562.5 W，实装合计 584 W，整机 999 W。删除 idle_W 则返回 partial，保留组功率和闲卡缺口。未参与卡的数值必须对应同一 S2 运行态，不能直接搬用 S0 裸空闲或 S1 驻留待机。ID 仅表明请求中的映射，工具无法独立认定现实主机或证明外部预测档案的真伪。

## 输入与计算字典

|op 或字段|处理方法与范围|
|---|---|
|node 的 anchor|method=artifact 调用冻结工件，支持完整 L1 features，或 ref_id 和层级。method=frozen 查已有绝对预测记录再调用功率比。method=replay 接收 pair_id、level，以历史实测吞吐比复算并标记 X。模型依赖列于同目录 anchor_sources.csv。不能在 anchor 中挂接任何实测瓦数。|
|ρ 和 k|指定 rho，或给 plan_req_s、capacity_req_s 与 capacity_source。只有计划率无容量时给比例网格和缺项。ρ=0 须另外取得待机或空闲依据，ρ>1 按过载保留缺口。ρ=1 为 backlogged_reference，k=1。变负荷只有 0<ρ<1 且在 observed_neighbourhood 时返回组功率，允许 k>1。接口外不改用其他模型。|
|node 的 gpu|与 anchor 互斥，给定 reference_W、source、scope、gpu_ids、host_id、deployment_id、rho、regime、k 与 support_status。source=measured 时为 X 条件对照，source=predicted 时按声明做情景。仅给外层 G_W 时解释为全实装合计假设。scope=all 不重复加闲卡。scope=active 的 idle_W 用物理卡号作键。|
|服务与时间|service 填 opening、requests、accepted、rejected、failed、completed、closing 非负整数。起初在途加接纳减失败和完成等于期末在途，接纳加拒绝等于请求数量。可选 peak 检查库存下限及初值加接纳的上限。声明 start_s、end_s、duration_s 及 valid_NG_s、coverage_NG 等时核对秒数和 95% 门槛。时刻使用精确十进制输入，不通过大浮点时间差推断支撑。未处理原始动作流，拒绝负差时长、掩码矛盾与自行授权。|
|B 与 C、R|优先 B_W；也可给 C_W 与 R_W，route 可指定 direct 或 split。冗余值须在 0.000001 W 内闭合。单组 N、G 仅能使用同一交集；直接 B 允许缺 C。B_source、C_source、R_source 可明确标注依据，默认用户假设。summary 只用于冗余检查，不能替代缺失组件。|
|区间与规模|B_lo_W、B_hi_W 在给定 G 下计算 N_lo_W、N_hi_W，与已知分项的非负约束取交集。G_lo_W、G_hi_W 分开记录，仅在明示 rectangular=true 时合并矩形边界。count 为同型运行台数，hours 为小时数，输出 power_kW 和 energy_MWh。未指定小时数的电量留空。|
|decompose|B0_W、dC_W、dR_W、G_W。可用 N0_W、G0_W 给出基准 B；已知 C0_W 或 R0_W 先恢复分配并按实际约束检查。未知时只核实下降量下限之和不超过 B0，不编造唯一分项。|
|interval|N_ref_W、G_ref_W、k_all、dB_lo_W、dB_hi_W 用于有参考条件的区间试算。也可只给有 dG_source 的 dG_W 和 ΔB 区间，保留可得的变化与反向削减。触零、跨零为 uncertain。|
|条件 K 对照|仅在 interval 内指定 calibration。与外层同一 host_id、deployment_id、policy、boundary、version、time_scale_s 和参考瓦数，早期 start_s、end_s 不得超过 target_start_s，parent_ids、reading_ids 不得包含 target_parent、target_reading。仅作算术和隔离检查，用户声明不产生正式授权。|
|endpoint|给 S02 v2 的 from_window、to_window。校核上游原始摘要、部署和物理边界。ΔN=末−初，削减为−ΔN，保留反向和负值。原报 IPMI 均值不能推得发令时延或保证收益。|
|scale|groups 每项给独立物理 ids 和组功率 W，组之间不交叠且并集等于 installed_ids。每台 B 只加一次，0≤n_on≤n_all。开机部分 on_kW 单列；未提供其他节点 other_W 且其数量非零时 fleet_kW 留空。|
|bias|同型 count 台、hours 小时的持久误差 persistent_error_W 折算 energy_error_MWh。前后误差 from_error_W 与 to_error_W 之差折算 cut_error_kW，不默认独立抵消。|

同一功率字段可改用以 _kW 结尾的名称，组功率 W 也可改用 kW。不得在同一对象中重复给出两套单位。缺失用 JSON null，布尔值和数字区分。status 为 scenario、conditional、diagnostic、partial 或 rejected，结果另含信息模式、来源、公式、原因与单位。rejected 时所有功率、规模和电量为空；partial 时保留可辨识的部分。已知完整 B 区间但未选点值时，仅返回区间。全部路径 formal=false，observed_event=false，无时延、保证削减或过渡电量。本工具未实现原始事件识别。

## 独立测试

### 补充核对的输入边界

- 工件学习的是参与卡组功率。用 anchor 且 scope=all 时，实装与参与集合须相同。若另有实装闲卡，应选 scope=active 并逐卡申报。外部声明已覆盖全实装的 gpu 仍可使用 scope=all。映射不全但有可计算组值时，仅在 unmapped_group_W 保留未定位瓦数，不计入 G 或 N。
- 同窗外层、gpu、summary、service 联合复核证据编号、主机、同窗功率与请求计数。峰值同义字段须一致，排队峰值和解码峰值不能大于已声明的总在途峰值。变负荷的参考窗与目标窗须不同。计划率与容量同时用于核对 ρ 时，需给出独立容量来源。
- K 的 calibration 若声明资格、覆盖秒数、掩码、分项或服务计数，均按标定窗单独核对。可在单个 target_parent、target_reading 外另给 target_parent_ids、target_reading_ids，须包含各自主键且与标定来源无交集。scale 的每组 scope=all 表示覆盖全实装，scope=active 表示该组参与集合。组内不得重复添加 B、C、R。

### 测试覆盖

[引擎测试](../tests/test_engine6.py)共 12 个方法。320 组随机基准采用独立枚举分配，96 组拆分服务检查卡组顺序、并集与重复计量，120 组随机区间检查反序、方向和端点；另核对 100 ms 与 95% 边界、卡数、身份、别名、结转、峰值、撤销、实测锚点注入、两组反向原报、可信与条件对照、真实工件超支持和缺容量。随机分组种子按 62026、62027、62028 固定。开发初测发现未知外层标签、跨组身份和清晰的独立 B 支撑边界需要补充检查，修正后 12 个方法全部通过。批量输入 53 条与外部预期逐字段核对一致。程序不读取预期输出或投影摘要。
