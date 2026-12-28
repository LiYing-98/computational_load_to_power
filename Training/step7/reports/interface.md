# Training Step7 离线规划原型

在 S01 对应的 Kestrel 双路 EPYC 9554、每台四卡 H100 SXM 80 GB 上，按同一作业独占整台、四卡全部在运计算。SD 为 Stable Diffusion v2，LoRA 为 Llama-2 70B 微调。后缀指每次作业的台数。日程推算采用同档同质节点，不能代替实测逐机差异。

## 运行

复制同级的 [prototype](../prototype/) 与 [parameters](../parameters/) 两个目录即具备完整运行环境。使用 Python 3.12 标准库，保持断言开启。程序每次读一个 UTF-8 JSON 对象，标准输出只有一份 UTF-8 JSON。示例从交付根目录出发，随后切到一个全新的工作目录。

```powershell
$Step7 = (Get-Location).Path
$Run = Join-Path $Step7 'prototype/run.py'
$Work = Join-Path ([IO.Path]::GetTempPath()) ('train7-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $Work | Out-Null
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = '1'
Push-Location $Work
Get-Content -LiteralPath "$Step7/tests/blackbox/A01.in" -Encoding UTF8 -Raw | python -B "$Run" -
Get-Content -LiteralPath "$Step7/tests/blackbox/F05.in" -Encoding UTF8 -Raw | python -B "$Run" - --out F05 --case-id F05
Get-Content -LiteralPath "$Step7/examples/calendar/mixed_2028.json" -Encoding UTF8 -Raw | python -B "$Run" - --out mixed_2028 --case-id mixed_2028
Pop-Location
```

`--out` 只用于 `series`，须指定尚不存在的目录。`--case-id` 是 CSV 标签，不参与计算。可在 Bash 下用 `python -B prototype/run.py - --out /path/to/newdir < examples/calendar/mixed_2028.json`。完整的独立目录复测步骤见 [验收说明](../tests/engine.md)。

先检查 `status`。业务拒绝也正常退出。`reject` 有原因，`partial` 需检查缺项，`scenario` 表示外给条件成立时的结果。新接口的 `approved`、`verified` 恒为 false。数值用 JSON 数字，数量和卡槽用整数。拒绝重复键、未知字段、非有限量、布尔量冒充数值、单位不符及非法数量。时间单位为秒，功率 W，电量 kWh，1 kWh 合 3 600 000 W·s。JSON 的 null 和 CSV 的空格位表示缺值。零表示有依据的零。

## 路线 A　任务量换算

```json
{"op":"duration","configuration":"SD-02","work":6000,"unit":"samples","group_rate":10,"rate_unit":"samples/s","basis":"合成全组端到端吞吐，仅供算术验收"}
```

返回 `summary.duration_s=600`。工作量单位还可为 steps、tokens，速率单位随之改为 steps/s、tokens/s。工作量与全组速率均须为正，提供速率必须给出非空依据。已给端到端速率时禁止重复叠加启动和等待。无匹配速率保留 `RATE_UNKNOWN` 与空时长。以 [A01](../tests/blackbox/A01.in)、[A02](../tests/blackbox/A02.in) 对照。

```json
{"op":"duration","configuration":"SD-02","work":6000,"unit":"samples","group_rate":10,"rate_unit":"samples/s","rate_scope":"body","basis":"合成主体吞吐","startup_s":12.5,"pause_s":5,"overhead_basis":"合成启动和暂停，均在主体外","nonoverlap":true}
```

指定 `rate_scope=body` 时，`summary.body_duration_s` 为 600。另需启动秒数、暂停秒数、依据、明确互不重叠，齐全时条件总时长为 617.5 秒。缺任一项或未声明互斥，仅保留主体时长并提示 `OVERHEAD_UNKNOWN`。合成例只检验量纲和计算，速率、工作量、进度、重试及训练质量均需调用方核实。取消档保留 `NO_COMPLETED_RUN`。

将确认过的运行区间按秒填入 `series` 的作业和部署。不要向上取整到下一秒或下一格。只有明确属于四卡独占在运的时段可按在运模型积分，暂停、等待、驻留等应单列状态。外部给出的墙钟时长本身不能证明全段耗电或正常完工。

## 路线 B　给档位或部署

先列出编组候选，再确认配置。下面两次请求分别用于候选筛查与单台条件核算。

```powershell
'{"op":"plan","gpu_type":"H100","working_cards":8}' | python -B prototype/run.py -
'{"op":"plan","configuration":"SD-01","jobs":10,"duration_s":900,"budget_W":30000,"reserve_W":0,"compare_history":true,"scenario":{"model":"M3","B_W":245,"basis":"分尺度诊断假设"}}' | python -B prototype/run.py -
```

首例中 SD-01 两作业、SD-02 一作业和 LoRA-02 一作业都相容。指定业务或作业数可缩小候选。即使只剩一项也不自动立项。选择配置即声明逐机满配在运，若缺作业数仅保留单台分项。给足作业数和时段后可核算整批。`candidate_profiles[].history_warnings` 对 LoRA-02 和 LoRA-08 提示全取消。第二例的冻结差额在 `scenario.Rp_cond_W`，历史分窗的最小值、负差格数和警示分别在 `history[].min_Rp_W`、`negative_Rp_windows`、`warning_codes`。`compare_history` 仅支持 SD-01，须给作业数和预算。压力复制只作条件对照。原有 `profile`、`schedule`、`bias`、`meter`、`envelope` 保留在 `op=plan` 下，历史输入与回执见 [兼容测试](../tests/legacy_calls.jsonl)。

若已有日程，以下是最少输入。可省 `gpu_mode` 和 `cpu_mode`。完整例子见 [F05](../tests/blackbox/F05.in)、[多机混合](../examples/calendar/mixed.json)、[错峰](../examples/calendar/shift_1800.json)。

```json
{
  "op":"series","platform":"Kestrel_EPYC9554x2_H100x4",
  "midnight_date":"2027-01-01","utc_offset_min":480,"start_s":0,"end_s":900,
  "inventory":["h1"],
  "jobs":[{"job":"A","configuration":"SD-01","start_s":0,"end_s":900}],
  "deployments":[{"job":"A","host":"h1","start_s":0,"end_s":900,
    "state":"active","exclusive":true,"active":[0,1,2,3]}]
}
```

返回 `partial`。单台 900 节点秒，已知分项均值 2711.1915450016316 W，电量 0.6777978862504079 kWh。整机输入、整机电量及预算结论仍空。

| 字段 | 校验与用途 |
|---|---|
| inventory | 非空且唯一的物理机标识清单。每个作业及部署都要有实际归属。物理机在同一时间只能出现一次。 |
| midnight_date、utc_offset_min | 当地基准日零点，固定时差整数分钟，−720 至 840。全程不切夏令时。 |
| start_s、end_s | 相对基准日零点的左闭右开区间，计划从基准日内开始，最长 366 天。每个作业在计划内，每个部署在所属作业内。可给非整秒。若指定 grid_s，此接口固定为 900。 |
| jobs | 每项唯一 job 和 configuration。多台作业的所有台共享作业时钟。可给 age_s、gpu_mode、cpu_mode、representative、hardware、scenario。 |
| deployments | 允许乱序、迁移、跨日和跨年。相同部署记录去重。同机交叠、超出库存、规模超配拒绝。active 为实装槽号清单 0 至 3。状态可为 active、wait、resident、idle、unknown。缺机、部分卡、非独占、状态不支持时整组该段不进入完整支持。 |
| hardware | 作业内存分支 K384、K768 或 K1536。盘组由设备组合标识决定。已知内存或盘组跨作业冲突触发 HARDWARE_CONFLICT。盘活动改变不算更换盘组。 |
| budget_W、reserve_W、per_host_limit_W | 可选整批同期预算，给定后可填每在运台的非负预留，省略按零。单机正限额单独核对。限额和预算比较均含预留，功率及电量均不含预留。 |

### 选择时序

[参数追溯](../audit/engine_parameters.csv) 逐项列明原表、取数范围和摘要。程序只读 [参数版本](../parameters/version.json) 所列七表，每次调用检查 SHA-256。模型限于规划情景。历史评分另取严格先结束的供体。

- 同档 F 与同业务 C1 为缺省。支持 SD-01/02/04/08/16 及 LoRA-02/04/08/16。前者取 [frozen](../parameters/frozen.csv) 的每卡值乘四，后者每机只加一次。SD-01 的旧静态表 G 比十进制每卡乘四小 0.0000000000001 W，见 wire_delta_W。静态回放保留旧值，新时序依照每卡乘四。二者各自按未舍入值判断。
- `age_s` 是作业在该记录开始时已有的实际运行年龄。缺项为未知，零表示确认新启动。分片或另一次提问需继续传入实际年龄。程序无跨请求状态。单次日程中迁移、部署中断、跨格、跨年都不重启时钟。若实际暂停会改变有效训练年龄，需要外部重新确认续段起点。
- LoRA 的 H 仅适合已越过启动的外部确认，明示年龄小于 d 时拒绝。S 按每卡 H−3600e/d 起步，在 d 秒后回 H，d=e=0 时直接用 H。C3B300 在 300 秒切换。两者独立。系数见 [lora](../parameters/lora.csv)。
- SD 的 matched、blocks 须指定 [profiles](../parameters/profiles.csv) 中与档位吻合的代表。前者使用首块和平台，后者按序使用 [templates](../parameters/templates.csv) 中的 300 秒值。两者均为单机四卡 W4。用尽按 fallback_W4 继续，`template_fallback_s` 记录作业层面的外推秒数。无代表则退回 F，规模错误则拒绝。
- 需要年龄却缺年龄时，相应分支退回 F 或 C1 并提示 START_UNKNOWN。代表由外部根据可用信息明确指定。不能看目标功率或实际时长后挑选。

### 可选的整机情景

`scenario` 是作业内的对象。必须含 `model` 及非空 `basis`。M0 至 M2 同时要求 `cpu_domain="RAPL_top0+2_proxy"`。以下 N 均指单台服务器所有交流进线的有功合计，机外供配电、制冷和共享网络不在范围内。

| model | 其余字段与单机计算 |
|---|---|
| M0 | Rp_W 含机内损耗。N=G+Cp+Rp。 |
| M1 | 有来源的 a_W、b。N=G+Cp+a+bG，逐段检查差额非负。 |
| M2 | U_W 和有符号 bridge_W。若给设备组合，则改给 bundle_id、对应的 hardware 和 X_W，以 [registry](../parameters/registry.csv) 的 U0 加 X 作为 U。指定 0<eta≤1 时 N=(G+Cp+U+bridge)/eta。|
| M3 | B_W 含 CPU 与机内损耗。N=G+B。B<Cp 时保留负的 Rp 并提示 B_BELOW_CPU_PROXY。|

M2 曲线法省略 eta，填 family 为 HPE 或 Delta，count12 与 count54 按 1+2 或 2+4，voltage_V 为 230，equal_split 为 true，另给 other_ac_W。每台每段的 G 均分到 54 V，Cp+U+bridge 均分到 12 V。按 [rails](../parameters/rails.csv) 的测定范围线性插值效率，折算交流后只加一次额外辅助交流。任一路越界标 OUT_OF_CURVE 并保留已知分项。固定效率例见 [P03](../tests/blackbox/P03.in)。

## 理解输出

- `jobs[]` 列输入、档位台数、模型编号、有效分支、回退和覆盖。`summary` 汇总整段。每台实物的逐段状态、相位、G、Cp、K、N、Rp、B、单机判断在 `hosts.csv`，只列有部署记录的区间。没有映射的预期节点秒在总账。
- `event.csv` 按部署及模型变化切分。`q15.csv` 为完整自然刻钟，`hour.csv` 为完整整点小时，`rolling.csv` 为每刻钟推进的完整小时。滚动表只比较，不能相加。两端残段另见 `q15_tail.csv` 和 `hour_tail.csv`。`day.csv`、`month.csv`、`year.csv` 按本地日历边界切分，含两端不足整期的实际覆盖部分。`start_s`、`end_s` 始终相对同一零点。
- 计数单位均为节点秒。expected = known + missing + unsupported + partial_job_support。后者指不完整作业中本机符合但其余部署不齐的部分。inventory = expected + outside_jobs，unassigned = outside_jobs + missing，unknown_scenario = expected − scenario，unknown_inventory = unknown_scenario + outside_jobs。
- `known_covered_kWh` 累计已覆盖的 K，`scenario_covered_kWh` 累计已覆盖的 N。无覆盖则空。`scenario_plan_kWh` 要求全部预期作业有 N，`scenario_inventory_kWh` 还要求全部库存有 N。只有明确无作业的空档对在运贡献零，空闲库存功率未知。单台未给 N 不影响同窗 K 计量。
- `n_q15` 等为完整格数，`n_known_q15` 和 `n_usable_q15` 分别要求格内在运 K 和 N 完整，含确认无作业的格。`scenario_peak_W` 为同期事件峰值，`scenario_q15_peak_W` 为完整自然刻钟的最高均值。缺作业覆盖不报告相应全计划峰值。不能将各机异时峰值相加。
- `summary.within_budget` 仅比较整个时域的平均值。整批逐段、逐刻钟、逐小时、滚动小时分别看 `within_event`、`within_q15`、`within_hour`、`within_rolling`，单机事件看 `within_per_host`。各期按本期每台在运 N 加本期预留积分，再除本期实际宽度。未给限额、缺覆盖或无完整窗时不报通过，已有完整超限窗可报 false。`event_excess_s`、`q15_excess_s`、`hour_excess_s` 只统计有依据的超限时长。重叠滚动只统计 `rolling_excess_windows`，分母为可用窗。
- 读入十进制数后以有理数运算并判断预算，JSON 有理数按 45 位有效数字输出，CSV 按 34 位。反算上限按旧规则向下取至 0.01 W。边界复核请直接保留输入字节，避免先转双精度改变比较结果。
