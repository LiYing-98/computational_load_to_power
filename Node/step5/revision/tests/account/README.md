# B2、B3 核算与离线动作导入

[相对功率示例](ratio.json)和以下回归全部是合成输入，无实机测量，无审批或参数入库。回到 Node/step5 目录可运行

~~~text
python -B -X utf8 measurement_plan/design.py
python -B -X utf8 -m unittest discover -s tests -p test_ledger.py -v
python -B -X utf8 -m unittest discover -s tests -p test_account5r.py -v
~~~

每张明细表保留 inputs、expected、actual、reason、passed。非法浮点数以 invalid_float 记录其原始类型和值。旧版正控的 0.8 相对值现由合成清单补足契约、主机、部署、全卡和绝对参考。原有 42+110 条的预期继续由原单元测试验证。新增测试逐方法复核 parameters/registry.json 的 SHA-256 未变。

## B2　按物理服务器计一次

[核算与查询对照](gpu.csv)同时检查底层函数、字典请求及 CSV 的 JSON 分项字段。需要复核一个输入时，可在 Python 中将 ratio.json 读成字典并交给 lookup.ask。返回为条件情景，can_plan 和 formal 均关闭。核算由 [account5r.py](../../../src/account5r.py) 实现，ledger5.py 导出同一入口。以下为相对功率的最小含义。

- 顶层 target 填 N，count_unit 以 node 计，allow_scenario 明确开放条件试算。installed_gpus 与 active_gpus 和 components 内 installed、active 一致。same_boundary 为真且显式的整机、目标、基准和核算边界不可冲突。W/台基于全部实装卡，闲卡不从整机中排除。
- ratio 是 k，ratio_definition 固定为 G_target_W/G_reference_W。参考窗与预测窗可不同。numerator 和 denominator 必须绑定同一主机、部署、预测契约、卡组、W 单位与稳态时间均值口径，分别核对窗口键、有效时长以及清单。reference_window_id、reference_reading_key、reference_W 必须分别匹配分母的 window_id、reading_key、W，且 measured 为真。仅有 ratio_matched 无效。
- ratio_scope 取 all 时两侧覆盖全部实装物理卡，不接收额外的未参与卡输入。取 active 时两侧覆盖参与组，另按 inactive_gpu_ids 顺序提供目标态 inactive_W，数量和卡号必须恰为实装与参与清单的差集，并按 inactive_host_id、inactive_window_id 核对目标。ratio=2、参考 500 W、B=360 W 时，全卡及参与组加 30、40 W 闲卡分别得 1,360、1,430 W。ratio=0.8 时对应 760、830 W。仅作换算。
- ratio_contract 取 arithmetic_v1 表示给定算术情景。若选择 step8_exp_1_2，还要求提供 api 对应的外部输出和定位键。冻结 GPU 接口规定变负荷的相对请求负荷 0<ρ<1，需 observed_neighbourhood 支持。功率比 k 要求正且有限，允许超过 1。明确的参考点工况要求 k=1，ρ 省略或为 1。合成回归只验证传入值的一致性和约束，不运行模型，也不能替代原仪表或模型输出真实性审查。
- 旧版绝对值 Gt 和 G_all_W 都指全卡，不能并传。G_active_group_W 要完整补齐未参与卡。无物理编号的旧版纯算术列表约定先按参与组、再按剩余卡逐槽排列，只用于给定条件核算。有任一物理标识时要求清单、差集、主机及窗口一致。四条完整路径在同一合成工况均为 1,550 W，分别为 G+B、G+C+R、整机基准加 ΔG+ΔB、整机基准加 ΔG+ΔC+ΔR。
- [规模测试](scaling.csv)覆盖柜、台、部分开机、数量冲突和非法类型。100 台中 40 台开机，每台两项服务共用 500 W 基载，开机部分仅计 20 kW，2 小时为 0.04 MWh。关机部分须另计。

## B3　端点、动作、保证值分列

[事件回归](actions.csv)在隔离字典中逐项修改运行键、模式、部署、时间、过渡索引、掩码、来源与物理覆盖。[测量导入说明](../../../measurement_plan/README.md)给出更新后的空表及分阶段识别条件。完整在线停发的 B 从 750 降至 730 W，对应削减 20 W，R 的削减为 9 W，过渡整机电量为 1,000/3,600 Wh。缺最后完成标记或把排空段改成加载阶段时，若端点仍可比则保留瓦数，动作标志为假。离线批量接在线就绪无法构成该端点。仅缺 C 时仍可独立保留 B。恢复后不驻留模型的 S0 通过动作键回连，不要求继续运行该部署。合成完整动作与现场可兑现保证分别判定。
