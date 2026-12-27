# 离线研究原型的输入与判读

[回主报告](main.md) · [计划表](../results/plans.csv) · [请求目录](../plans/requests/) · [真实返回](../plans/responses/) · [适配器](../prototype/qa_adapter.py)

## 入口

```powershell
python -B prototype/run.py plans/requests/SD.json
'{"platform":"Kestrel_EPYC9554x2_H100x4","hosts":10}' | python -B prototype/run.py -
```

一个 UTF-8 JSON 对象对应一次请求。数字须有限，台数和作业规模为正整数，显式布尔量不接受数字代替。时长为秒，区间采用左闭右开。正常、部分、按规则拒绝分别记作 `ok`、`partial`、`reject`，均需检查 JSON。文件或运行环境错误另报 `input_or_runtime_error`，进程退出码 2。不得依赖退出码判定科学资格。研究原型不写注册表。

## 两项输入即可开始

`platform` 与 `hosts` 对应机型和同时占用的物理台数。省略 `mode` 时按 `inventory` 处理。配置库有 K384、K768、K1536 三支 Kestrel 候选，另有 XD665 两种候选、DGX_8 及两种论文八卡机型。候选只描述适用条件，不能确认逐机装机。可选 `configuration` 限定支路，无相容配置就返回缺项。仅给台数时不生成整机或电量。

[十台同构部署](../plans/requests/sd10.json)为同一时刻十个完整、彼此独立的单机任务。`deployment` 需说明 `business`、`model`、`state`、`exclusive`、`slots`、`active`、`job_nodes` 与 `independent_jobs`。当前相容状态为 active、独占，每台实装及工作槽均为 0、1、2、3。部署规模按整组划分，不能用总卡数推导部分卡节点。保留原冻结查表路径。

| 业务 | 模型 | 同一完整作业节点数 | 限定 |
|---|---|---|---|
| SD | Stable Diffusion v2 | 1、2、4、8、16 | 对应全作业规模的每卡冻结值，单机只乘四张 |
| LoRA | Llama-2 70B LoRA | 2、4、8、16 | 只有双机的一台或时间未重合时，相应部分缺项。双机和八机训练记录为取消片段 |

每台 CPU 代理为 Step5 修订 C1 业务档，只加一次。冻结 CPU 代理域为顶层 0+2，整机合计只允许使用匹配的 R_proxy。不能把设备估算通道的瓦数传入 S01。S01 对应的六个固定文件每次启动核对摘要，任一失配则拒绝，见[依赖核对](../prototype/frozen.py)。

## 时间有三种来源

1. **快照。** 没有时长时，返回功率、缺项、机型分支及每台偏 1 W 的影响。电量、未知节点小时和工期均为 null。
2. **训练量。** [仅训练量](../plans/requests/work.json)保留原单位和每作业数量，不能由 GPU 数直接推断耗时。[外部速率试算](../plans/requests/work_rate.json)要求单位一致、出处非空、整作业匹配且含开销。只对一批同时运行的相同任务使用数量除整作业速率，结果写入 `workload_trial`，不与外部日程同时传入。
3. **外部日程。** 同质请求可给 `duration_s`。逐台 S01 可用 `origin_s`、`duration_s` 和 `grid_s`，每条 `rows` 声明 `host`、`job` 与相应部署字段及起止秒。区间按真实交集 s = max(0, min(两个终点) − max(两个起点))。逐机先按边界分段，同一段相容才计入，未覆盖时间保留未知。例如[跨日换机](../plans/requests/transition.json)从第 86,100 秒开始，跨度 2,130.25 秒。日界仅改变分段，不增加能量。逐台原返回在 `original.ledger`。

## 如何读输出

| 字段 | 单位或含义 |
|---|---|
| `known_kW`、`known_kWh` | 本计划内可计冻结分项的平均 kW 和 kWh。有日程时用全计划跨度归一。机器缺项不会变成其余时间满功率运行 |
| `subtotal_kW`、`subtotal_kWh` | 仅完整物理机器贡献的小计，可为 0。必须同时查看完整台数、覆盖和未知时段 |
| `full_kW`、`full_kWh` | 全体相容且无缺项才可形成的整机总量，本次目标机保持空 |
| `unknown_hosts`、`unknown_node_h` | 对应缺项的物理台数与未能组成完整整机的节点小时。有日程时按真实覆盖统计 |
| `unit_kW_per_W`、`unit_kWh_per_W` | 缺项机器各偏 1 W 对均值和电量的影响。前者有日程时为未知节点小时 × 3.6 / 总秒数，后者为未知节点小时 / 1000 |
| `inventory_unit_*` | 全库存、全时域同时偏 1 W 的灵敏度。模拟中有完整机器时与上一行不同 |
| `scenario_*`、`trial_cases`、`workload_trial` | 条件假设，与已知项及正式参数分栏。多种试算无默认选项。无效率支持时留空 |
| `upper_kW`、`upper_kWh` | 仅限相符型号、供电与时长下的单侧规格界限 |
| `validated_*`、`approved` | 实测独立支持与批准状态，当前无整机参数获批 |
| `missing`、`reasons`、`conditions`、`parameter_ids` | 缺了什么、为何拒绝、依赖什么和追溯标识。不能仅按是否有数字筛选 |

## 独立试算路径

- [电源情景](../plans/requests/case10.json)使用 `mode=trial`，嵌入单机扩散部署、节点预算和明确点名的 `trials`。读取[分路试算](../results/psu.csv)，逐一返回限额、余量、整组容量与超界原因。`min_10` 的 10 代表电源试验负载点，不代表作业台数。
- [单侧界限](../plans/requests/one_sided.json)用 `mode=specification`，要求 DGX_H100、DGX_8、200–240 V 且调用者确认配置相符。上限超过预算不等于必然超限。
- [独立部件拼装](../plans/requests/board_complete.json)用 `mode=components`。输入假设来源、逐卡直流值、封装、memory、fabric、storage、board、cooling 五组和分路曲线。未装需给 `absent` 和依据，待核留缺，只有互不重叠、组别齐全、分路对应且实际点在曲线内才换算。[缺项样例](../plans/requests/board_missing.json)只给已覆盖直流小计。
- [异构组合](../plans/requests/mixed_budget.json)用 `mode=portfolio`，逐个完整作业、逐台累加显式情景，不能复用机器。`synthetic` 仅复用历史合成流程，不能进入冻结查表或实测标签库。
- `op=sum / dc / capacity / budget / energy` 为另设的算术入口，返回合成范围。`op=meter_check` 需逐项声明实际表计、全部入口、全部卡、独占、同状态、同钟、无复位、物理资产和封装域，且 N 与 G 的单位与起止可核对。能量数组为 [数值，J 或 Wh 或 kWh，起秒，止秒]。如缺 CPU，仅求 B；多机只保留整组均值。程序能检验声明一致性，不能鉴定外部传感器真伪。
- 适配器由验收器逐题启动，复用同一 `accounting.compute`。原始调用、返回与投影见[逐题记录](../tests/qa_raw.jsonl)，另有[改值与拒绝案例](../tests/changed.json)。
