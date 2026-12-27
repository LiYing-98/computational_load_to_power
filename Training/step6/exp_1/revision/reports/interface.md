# 离线规划入口与字段判读

[主报告](main.md) · [试算页](decision.html) · [32 组请求及响应](../examples/index.csv) · [复跑](../reproducibility/README.md)

## 1　使用方法

在修订目录打开命令行，使用启用断言的 Python 3.12。主程序只用标准库。路径指向 UTF-8 JSON 单对象，也可给 `-` 从标准输入读同一对象。脚本按自身地址查配置，命令行工作目录可变。示例中的 `python` 可换成项目现有解释器。

```powershell
python -B prototype/run.py examples/requests/capacity_10.json
python -B prototype/run.py examples/requests/ac_proxy.json
python -B prototype/run.py examples/requests/inherited_SD.json
python -B prototype/run.py examples/requests/rails_10_0.json
python -B prototype/run.py examples/requests/migration.json
Get-Content -Raw -Encoding UTF8 examples/requests/decimal_precision.json | python -B prototype/run.py -
```

最后一项请求只有 ASCII 字符。传含中文 JSON 时推荐文件参数，以免旧终端重编码。一个请求只返回一个 JSON 对象。输入不合法、资料摘要变化、正常结果、部分结果均退出 0，分别读 `status` 为 reject、ok、partial 等。文件不存在、不可读或外部依赖无法运行时退出 2，返回 input_or_runtime_error。输入禁止重复键、非有限数、布尔台数、未知设备数量的零填补和异域相加。程序不写注册表。

冻结入口只读六个历史输入，根目录含 Training。原位默认从修订目录向上四级寻找项目根。独立解压时可显式设置 `EX1_FIXED` 为同版本根。指定错误不回退。六件为 Step6 revision 下的 prototype/scenario.py 和 prototype/src 中的 base.py、meter.py、planner.py，另有 Step4 revision/registry/parameters.csv 与 Step5 revision/registry/applicability.csv。逐件摘要见 [pins.py](../prototype/pins.py)。这些依赖仅用于真实历史分项及旧分支。试题、复审包、浏览器及运行缓存均不参与规划。

## 2　主入口的证据分层

| 字段 | 内容与边界 |
|---|---|
| known_kW / known_kWh | 冻结或可计的已知分项。可能仅覆盖部分机时，先读原始台账。没有整机电源损耗。 |
| scenario_kW / scenario_kWh | 明确声明的条件试算。多情景查看 trial_cases，不能累计。输入端总量已含当次转换。 |
| full_kW / full_kWh | 需要全机完整口径。当前真实计划均为空。 |
| validated_kW / validated_kWh | 需要独立实测验证。本轮空。 |
| upper_kW / upper_kWh | 仅匹配设备的厂商上限，不能当运行均值。 |
| psu_loss_included | true 指对应可算合计已含损耗，false 指当前只有明确未含损耗的已知分项，null 指无总量或不适用。多候选时逐项读。 |
| measurement | 目标、分组、CPU 域、适用边界和证据说明。已知项的标志与整机情景分开。 |
| history_warnings | 影响的作业、每作业台数、历史次数、完成数、缺机与中文用途限制。空数组不证明已验证。 |
| approved / independently_verified | 本轮输出均不能转为审批或独立验证通过。纯合成题的适配器只按原约定投影三项。 |

原版 `original.ledger`、`representative_block` 整体保留。无可核整机分量时，旧 subtotal 的零只是可加集合为空的算术起点，不等于设备零功率。历史 coverage 根据浮点机时回算，个别记录会有小于 10⁻¹⁵ 的尾数。核实测覆盖读 measurement.verified_inlet_nodes 和 verified_inlet_node_h。零表示此类证据数量为零。

## 3　计量和合成

调用 [完整封装](../examples/requests/ac_full.json)、[代理](../examples/requests/ac_proxy.json)、[缺 CPU](../examples/requests/ac_B.json)、[多机](../examples/requests/ac_group.json)、[负差](../examples/requests/negative.json)。均为假表和构造数据。

- `op=meter_check` 要求 proof 提供 source、唯一物理资产 assets、node_boundary=ac_inlet、quantity=active_energy。all_inlets、all_cards、exclusive、time_aligned、same_state、meter_reset_absent、physical_meter 必须为布尔真。C 存在时 counter_domain 与 energy.C_domain 同为 package、RAPL_top0+2_proxy 或明确对应的 proxy_ 域，不得混用。无 C 时 counter_domain 为空。
- energy 内 `op=energy`，hosts 与资产数相等，每路为 [非负电量, J 或 Wh 或 kWh, 起秒, 止秒]。N、G 必填，C 可缺。按实际共同区间提供，不可用相同长度代替相同起止。含缺口的累计量应按真正相同、连续的有效片段分别输入后按秒合并。多台只报组级，host 字段留空。若只有 N 与 G，values 只有 mean_B_W。负差保留并告警。程序核对声明逻辑，无法鉴别实物真伪。
- `op=sum` 是合成全卡与 B 或同域 C、R 配对。`op=dc` 是显式完整直流负荷与单一效率的合成换算。`op=energy` 是独立合成算术。这三个分支均为 synthetic_only，不可从这里取得真实标签。

## 4　精度和部署

[十台回填](../examples/requests/capacity_10.json) · [九台回填](../examples/requests/capacity_9.json) · [极近邻点](../examples/requests/decimal_precision.json) · [负上限](../examples/requests/deficit.json) · [误差预算](../examples/requests/tolerance_3.json)

```json
{"op":"capacity","limit_W":30000,"planned_hosts":10,"hosts_per_job":1,"known_per_host_W":2711.1915450016313,"trial_R_W":[288.79,288.80,288.81]}
```

K 含每台交流预留。H、K、r 保留十进制原文。理论值 limit_R_W 为展示近似，limit_R_exact 为有理数，display_R_W 四舍五入到分，executable_R_W 为向下取分的十进制字符串。可直接作为上例列表元素回填，也可按同一十进制字面量传入。字符串只接受非负且恰有两位小数的执行值，普通输入用 JSON 数字。执行值为 null 时不得把空值改成零。room_exact 保留精确有理余量。possible 和 max_hosts 是代数输出，须合读 physical_trial 与 physical_possible。只接收完整作业块。H/(m×(K+r)) 先向下取整再乘 m。K+r 必须为正。

`op=budget` 按声明的分项带符号偏差算电量偏差。raw_allow_R_W 是可为负的剩余误差容限，absolute 上界和带符号抵消须分开看。50 W 与可部署上限无代换关系。时长未知用 null。

## 5　规划分支

| 模式 | 使用方法 |
|---|---|
| inventory 或省略 mode | 物理总台数 hosts，单作业规模 deployment.job_nodes。多组须 independent_jobs=true。明确状态、全卡槽位、任务和机型。仅给台数不推业务、时长或电量。 |
| S01 | 按物理机、作业和时段给 rows。保存原始台账，GPU 按卡，CPU 与剩余项按同机同段一次。缺机、错峰不补齐。 |
| minimal / synthetic | 分别保留旧版最小信息和显式虚构算例。字符串含 LoRA 不触发真实档限制。 |
| trial | 嵌套单机四卡扩散的明确部署。limit_W 为整批预算，reserve_W 为每台交流预留。列表可用原五种 ID 或下文动态声明。 |
| components | 各设备与分路必须互斥，显式曲线、额定和均分。若给电压，逐路同时给 input_V、curve_input_V、rail_V、curve_rail_V。未给时只作原合成算术，不认定电气适配。 |
| specification / portfolio | 分别保留匹配设备上限与明确同域的手工组合情景。每台只进一个作业组。 |

trial 中可放 `{"family":"HPE","other_dc_W":150,"count12":1,"count54":2,"equal_share":true,"input_V":230}`。family 支持 Delta、Delta_nominal、HPE。投入组合只接受 1+2 或 2+4。通用自定义曲线末点不得高于额定。仅内置且经核验的 Delta 54 V 原始 3,003 W 点可辅助内插，负载仍不得超过 3,000 W。未知时仅在 conversion.covered_AC_W 给可核小计。禁止将 U 加至已含损耗的 R_proxy。见 [无预留条件](../examples/requests/rails_10_0.json)、[预留条件](../examples/requests/rails_10_40.json)及[分路缺证](../examples/responses/components_False.json)。

LoRA 2 台、8 台的 history_warnings 包含 NO_COMPLETED_RUN。已知时段可计分项，时长未知时不给正常完工推断，交付程序会阻止用这些档位的用户速率直接生成正常全程试算。见[跨日换机](../examples/requests/migration.json)与[缺证速率](../examples/responses/rate_block.json)。

## 6　页面操作

离线打开 [decision.html](decision.html)。示例是单机四卡扩散、10 个作业和 30 kW。U 和含损耗差额默认均为空。页面只接受普通十进制数，最多 30 位小数，作业数最高 100 万。选择相邻档、点击回填、再提高 0.01 W 可以观察边界。负上限禁用回填。切换作业档会清空差额与 U。对比分路与误差容限均单独计算。页面不采集设备数据，也不写任何输入。
