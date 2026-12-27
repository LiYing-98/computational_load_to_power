# 训练节点离线规划程序使用说明

适用版本为 Training / step6 / exp_2。只需 Python 3.12 标准库、[程序](../prototype/run.py)所在目录和同级 results 下的 [frozen.csv](../results/frozen.csv)、[registry.csv](../results/registry.csv)、[rails.csv](../results/rails.csv)、[scale_windows.csv](../results/scale_windows.csv)。可以离线运行，无需访问历史仓库、研究执行包或原始数据。输入结构已由程序约束，参数审批由科研负责人另行决定。

## 1　最快的三个入口

在成果根目录打开 PowerShell，先将 Python 3.12 的命令或路径赋给 $python。位于其他目录时将 $out 指向本次成果根目录。下列命令不改写成果。

```powershell
$python = 'python'
$out = (Resolve-Path '.').Path
$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = '1'
Get-Content -Raw -Encoding UTF8 "$out/examples/requests/sd10.json" | & $python -B "$out/prototype/run.py" -
Get-Content -Raw -Encoding UTF8 "$out/examples/requests/bounds_X.json" | & $python -B "$out/prototype/run.py" -
Get-Content -Raw -Encoding UTF8 "$out/examples/requests/idle_10_0.json" | & $python -B "$out/prototype/run.py" -
```

| 想知道什么 | 请求 | 读哪一列 |
|---|---|---|
| 无现场量，预算能留多少 | [sd10](../examples/requests/sd10.json) | [返回](../examples/responses/sd10.json)中 known_W 为 2711.191545… W，frozen_limits.Rp_fill_W 为 288.80 W。scenario 为空。 |
| 已选设备和电源，但其余项未定 | [bounds_X](../examples/requests/bounds_X.json) | [返回](../examples/responses/bounds_X.json)中每个 bounds 的 options 给共同分瓦区间。桥接取零时冻结 X 为 17.44–125.44 W，前 24 刻钟为 31.38–40.03 W。仅是可行额度。 |
| 主动试算设备与剩余项 | [idle_10_0](../examples/requests/idle_10_0.json) | [返回](../examples/responses/idle_10_0.json)中 scenario.node_W 约 2911.67 W，十台约 29.117 kW，900 秒约 7.279 kWh。history 中 120 格过线 0，135 格过线 1。 |

命令尾部的 `-` 表示从标准输入读取一份 UTF-8 JSON 对象。标准输出为一份 UTF-8 JSON，推荐直接传递原始字节并以十进制解读。不要用格式化后的瓦数重新判断边界。返回码 0 表示完成应答，须另查 status 和原因。缺少 `-` 会退出并显示调用方法。

## 2　先解释结果，再填写假设

所有实际调用用 `"op":"plan"`。kind 可取 profile、envelope、schedule、meter、bias。默认 profile。实际分支禁止 synthetic 字段。重复 JSON 键、非有限量、数量用小数、用字符或布尔表示数字、字段错配、缺少必需字段均可能拒绝。数字为基本单位，W、秒、台数、作业数、比例，不写百分号或单位字符串。

| status | 使用方式 |
|---|---|
| partial | 保留可解释的小计、门槛、单项或缺口。不得把部分值当全量。 |
| scenario | 给定情景下的估算。仅作条件分析。 |
| ok | 在声明的计量口径下可作算术分解。待原始记录复核。 |
| anomaly | 负差保留，回查通道、时钟、单位。 |
| reject | 读取 reason 修正输入。同域资料缺失时保持空缺。 |

正常规划回复分别给出已知分项、情景量、缺项和警示。measured_W、validated_W、validated_kWh、approved_parameter、normal_completion 均为空，approved 和 verified 始终为 false。grade 表示当前输出等级，threshold_grade 或分支 grade 表示假设等级。情景返回 C，无整机依据时为 UNSET。JSON 的 null 或未提供字段均不得补 0。功率是节点侧输入，不含机房 PUE、外部网络及制冷。

## 3　profile　从任务与部署开始

```json
{"op":"plan","configuration":"SD-01","jobs":10,"budget_W":30000,"compare_history":true}
```

| 字段 | 含义、来源与缺省 |
|---|---|
| gpu_type、working_cards | 只知型号与全部工作卡数可先用 [type_count](../examples/requests/type_count.json)。H100 或 H100 SXM 80GB 只作候选筛查。card_level_if_matched_W 以完整匹配为前提。四卡集中一机和四机各一卡的总数相同。 |
| configuration、platform、workload | 由用户确认完整冻结任务、平台和部署后择档。档名见[九档](../results/frozen.csv)，后缀为每作业台数。指定档位即声明 Kestrel_EPYC9554x2_H100x4、每机四卡全开、同一作业独占，业务名称由档位关联。另给平台或业务必须相符。型号相同不足以跨平台。 |
| installed_per_host、active_per_host、state、exclusive | 默认依档为 4、4、active、true。已知不符必须如实覆盖，部分卡、驻留、共享或闲置不推整机。未知部署时先只给型号等线索。 |
| jobs、working_cards | 正整数独立作业数，不给 jobs 只报单台和每作业台数。若另给总工作卡数须等于 jobs × 每作业台数 × 4。 |
| hardware | K384、K768 或 K1536，由用户确认或明确假设。不填时列候选，程序不按库存分配。不代表盘型和实装已核。 |
| duration_s | 外给同时占用时长，须为正。不提供则无计划电量。给定也不表示正常完工。 |
| workload_amount、workload_unit | 外给任务量和可选单位。只留输入，不假设吞吐率。 |
| budget_W、reserve_W | 批预算为正。预留须有预算，按每个在运节点计交流 W，默认 0。仅用于限额，不计入电量。 |
| compare_history | 默认 false。仅 SD-01 且给出 jobs 和预算可设 true，返回与规划分列的历史压力对照。 |
| scenario | 可不给，默认只报已知分项、限额及缺项。给出时见下表。 |

known_W 为 G_W + Cp_W。known_batch_kW、known_kWh 由全部在运节点及外给秒数计算。G 为 Step4 冻结档，Cp 为 Step5 的业务共用代理。parameter_ids 可对照 [GPU 摘录](../audit/g_table.csv)和 [CPU 摘录](../audit/c_table.csv)。LoRA-02、08 警示 NO_COMPLETED_RUN，其余也限历史可见在运条件。没有从任务量推导的完工时间或正常全程电量。

## 4　显式条件与容量

每个 scenario 必填 model、非空 basis，记录采用依据及其假设。除 M3 外 cpu_domain 固定为 `RAPL_top0+2_proxy`。所有增量按单台 W 填写。

| model | 其他必填项 | 含义 |
|---|---|---|
| M3 | B_W | N = G + B。B 含 CPU 及电源损耗，不再另加 CPU 或效率。 |
| M0 | Rp_W | N = G + Cp + Rp。不能传完整封装差额。 |
| M1 | a_W、b | N = G + Cp + a + bG，b 无量纲。仅外给假设，未拟合。负的合并差额拒作计划值。 |
| M2 | bridge_W，加一组负载和一种供电方式 | 有符号桥接量分配到 12 V。设为 0 也是显式假设。不能同时给两种负载或两组效率。 |

M2 负载二选一。直接提供非负 U_W，或给 [bundle_id](../results/bundles.csv) 对应的 branch_id 和非负 X_W。后一种要求外层 hardware 匹配。U0 仅为指定盘组与双网卡的条件小计，X 包括内存、主板、机内互连和散热等余项。后缀 max 为网卡规格压力。其他直流有效投入为 U_W + bridge_W 或 U0 + X_W + bridge_W。单一效率 eta 取 (0,1] 的比例值，按总输出除以效率。逐路方式填写以下全部字段。

```json
{
  "op":"plan","configuration":"SD-01","hardware":"K768","jobs":10,
  "budget_W":30000,"reserve_W":0,"duration_s":900,"compare_history":true,
  "scenario":{
    "model":"M2","basis":"指定网卡与盘型，未知负荷和供电仅为敏感性试算",
    "cpu_domain":"RAPL_top0+2_proxy","bundle_id":"K768.S38.idle.typical",
    "X_W":40,"bridge_W":0,"family":"HPE","count12":1,"count54":2,
    "voltage_V":230,"equal_split":true,"other_ac_W":0
  }
}
```

family 取 HPE 或 Delta，count12 和 count54 为实际投入并按同路均分的电源数量，只考察 1+2 或 2+4，电压 230 V。other_ac_W 为单台额外备用及辅助交流量，只计一次。未知时不要默填 0。曲线外返回 out_of_curve，保留可查部分。loss_W 只含所建电源转换损耗。node_W 已含其他交流量，B_cond_W 和 Rp_cond_W 是对应的条件差额。

- capacity 中 within 判断指定作业数，max_jobs = floor[预算 / (每作业台数 × (节点功率 + 预留))]，max_hosts 只算整作业，margin_W 是批预算剩余。frozen_limits 是均分后减预留的预算门槛。先按未舍入数判定，再把非负上界向下取分瓦。dc_range 给逐路支持内冻结 X 或 U 的区间。额外直流与交流预留分开。
- history 的 full 为 5 个含尾有效均值，hour、rolling、q15 为同一组前六小时的 30、105、120 窗，all_q 为全部 135 个合格刻钟。分别查看 supported、unknown_windows、over_supported、fit_all。historical_energy_kWh 只计历史一份，滑动窗不求和。不可与外给计划的 scenario_kWh 相加。

## 5　envelope　只问余量，不猜值

[完整请求](../examples/requests/bounds_K768_HPE.json)把 configuration、hardware、jobs、budget_W、family、count12、count54、voltage_V、equal_split、other_ac_W 放在顶层，不给 scenario。可选 reserve_W、compare_history、bundle_id 和 bridge_W。不选盘组就枚举该分支所有互斥路径。

bounds 每个尺度先报无支持窗数、总追加直流负荷下限与上限、共同连续交集，再对每个组合返回分瓦可用区间。未给桥接时 variable 为 X+Δ，有符号合量允许为负。给桥接时 variable 为 X，约束非负。以 options.nonempty 和 low_W、high_W 为准。连续无交集、至少一窗无支持点和无分瓦点须分开看。低端来自曲线覆盖，不是设备最低功耗。没有可行点时不可延伸曲线。

## 6　schedule　按外给部署时间表核算

参见[错峰](../examples/requests/mixed_900.json)、[换机](../examples/requests/run_migration.json)、[缺机](../examples/requests/run_LoRA_one_named.json)、[跨日](../examples/requests/run_midnight_real.json)和[部分占卡](../examples/requests/run_four_spread.json)。程序接收外给日程，不生成排程，也不推断设备实际空闲功耗。

| 层次 | 字段约束 |
|---|---|
| 顶层 | 指定 platform、midnight_date（YYYY-MM-DD）、utc_offset_min（固定时区偏移分钟，−720 至 840）、start_s、end_s、inventory、jobs、deployments。可给 budget_W、reserve_W、per_host_limit_W、grid_s。分机限额需配合预算。 |
| 时间 | 全部用相对基准日当地零点的累计秒，左闭右开。起点在基准日内，最长 366 天，可跨日，不自动处理夏令时。网格默认 86400 秒，至少 60 秒且整除一天。部署、作业切点与网格共同分段。 |
| inventory | 不重复的物理机标识列表。须可容纳每段应占台数。未分配机器不自动计零或推待机。 |
| jobs | 对象列表。每条给唯一 job、configuration、start_s、end_s。可另给 hardware、scenario。使用同一作业的冻结单机分项。 |
| deployments | 每条给 job、host、start_s、end_s、state、exclusive、active。active 为不重复的 0 至 3 槽位数组。state 取 active、idle、wait、resident、unknown。独占以布尔值表示。完全重复项仅计一次，重叠冲突拒绝。 |

每个 slices 中 physical 逐机列在用槽、空闲槽或未知。只有作业所需各机全部到齐且独占四卡活动才计该段。换机见 moves。days 按当地日界，jobs 给各作业覆盖量。missing_node_s 计应到未映射，unsupported_node_s 计已映射但不适用，partial_job_support_node_s 计同作业受牵连的其余台秒。三者之和是 unknown_known_node_s。unknown_scenario_node_s 还含已知分项齐备但缺情景的时间。outside_jobs_node_s 单列库存中超出需求部分，不与缺机相抵。

known_covered_kWh 和 scenario_covered_kWh 是有支持的合计。只有完整覆盖才给 plan 电量。scenario_inventory_kWh 还要求无计划外库存机时。planned_scope_W 只针对本段所有应在运作业。within_batch 和 within_per_host 独立判断，已有完整片段超限可报 false，其余覆盖不足时不能报 true。混合作业不按同质公式推最大作业数。网格只作分段，不将短段峰值称为平均刻钟。

## 7　meter、bias 与验收分支

- [仅 N、G](../examples/requests/decl_B_only.json)的 record 含 N_W、G_W、proof。proof 必须声明 node_boundary=ac_inlet、quantity=active_power，且 all_inlets、all_cards、same_host、same_window 都为 true。2998−2450 得 548 W，只报 B。若同时给 C_W 和 C_domain，package 对应 R_W，proxy 须在顶层补 proxy_id=RAPL_top0+2_proxy，对应 R_proxy_W。声明需要回查原流，程序不写入实测库。负差返回 anomaly。
- [全年](../examples/requests/annual_full.json)和[部分占用](../examples/requests/annual_partial.json)输入 hosts、signed_error_W，加每台 hours 或合计 occupied_node_s，二选一。正号为估计偏高。误差 MWh = 单台偏差 W × 实占节点秒 / 3600000000，不能以平均绝差代替偏差。年度上限按 8784 小时检查。
- 合成验收单独使用 op 为 trial 或 label 且 synthetic=true。trial 比较声明的同质部署，接受完整封装或代理域。label 检查同机、同窗、全部进线及实装卡声明。它们共用功率、容量和声明分解函数。不得拿合成值替代观测。见 [32 项原始回执](../tests/gate.json)。
- 完整 [145 个调用索引](../examples/index.csv)列输入、响应、退出码和摘要。[批量重放说明](../reproducibility/README.md)给出不覆盖原结果的操作方法。
