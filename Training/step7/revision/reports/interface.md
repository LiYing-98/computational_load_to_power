# Step7 专项修订版离线接口

**快速判断**　只想看到原始功率并检查是否超过参考值时，用 `check`。明确要假设每卡有上限且作业持续时间、相位、CPU 和部署均不变时，才用 `cap`。缺少机内其余功率条件时仍可核 G、Cp 与 K。完整整机 N、整批电量及库存电量各自要求相应覆盖。

## 1　运行方式

从本修订版根目录出发，拷贝 [prototype](../prototype/) 与 [parameters](../parameters/) 到同一父目录，即可独立运行。只依赖 Python 3.12 标准库，保持断言和原文件字节。每次读取一个 UTF-8 JSON，标准输出只给一个 JSON。下面的 PowerShell 操作在新建的空目录中执行三个调用，第三次另导出明细。

```powershell
$Root = (Get-Location).Path
$Run = Join-Path $Root 'prototype/run.py'
$Fresh = Join-Path ([IO.Path]::GetTempPath()) ('step7r-run-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $Fresh | Out-Null
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = '1'
Push-Location $Fresh
Get-Content "$Root/examples/G01.json" -Raw -Encoding UTF8 | python -B $Run -
Get-Content "$Root/examples/check600.json" -Raw -Encoding UTF8 | python -B $Run -
Get-Content "$Root/examples/G06.json" -Raw -Encoding UTF8 | python -B $Run - --out tables --case-id SD02
Pop-Location
```

在 Bash 或其他支持输入重定向的终端中可执行以下命令。导出到尚不存在的目录。

```sh
python -B prototype/run.py - --out new-output --case-id SD01 < examples/G13.json
```

- `--out` 只适用于 series。未指定时仍有完整的 JSON 作业事件、限值来源和约束判据。指定后另有 11 张 CSV。`--case-id` 只在导出时作为行标签，不影响计算。
- `scenario` 表示外给条件下在运整批可算，`partial` 表示仅部分可算，`reject` 返回原因和空的 summary。业务拒绝时进程也可正常退出，调用方须先检查 status。approved、verified 均保持 false。有效 series 和 duration 请求返回程序版本 `Step7/revision-1` 与参数来源版本 `Step7/eb61b7c2`，七张计算表逐件校验 [SHA-256](../parameters/version.json)。
- 原静态 plan、trial、label 沿用既有接口，不接受此次的 gpu_limit 扩展。已给档位可做水平筛查。仅给卡数时返回相容候选，LoRA-02 和 LoRA-08 提示只有取消记录。缺独立工作量、吞吐或质量证据时不推断正常完工。
- 审查时可以执行 `python -B src/build_engine.py --base WORK/base --out NEW_RUNTIME`。将 WORK/base 换成执行包核验通过的 272 件基准目录，将 NEW_RUNTIME 换成修订目录与基准之外的新路径。该命令校验基准并从原件复制参数和静态程序，另取本轮 run、flow、ledger 和 gpu_limits 四个模块，生成 16 件可运行文件及 runtime_files.csv。该步骤用于归档复核，直接运行无须任何历史目录。

## 2　输入与分项

### 时长与部署

若有确定的有效任务量和有独立依据的全组端到端速率，可先调用 duration。下例只检验量纲，返回 600 秒。

```json
{"op":"duration","configuration":"SD-02","work":6000,"unit":"samples","group_rate":10,"rate_unit":"samples/s","basis":"合成全组速率，含启动和等待"}
```

单位可选 samples、steps 或 tokens，速率须为同量纲每秒。未给速率时总时长为空。若 `rate_scope=body`，先给主体时长，另须 startup_s、pause_s、overhead_basis 及 nonoverlap 为 true，才可计入不重叠开销。端到端速率不能重复加算开销。总时长不能自动证明期间一直独占在运。任务量未知时直接用 series 已知日程。

适用域为 Kestrel 双路 EPYC 9554、每台 4 张 H100 SXM 80 GB，整台四卡由同一作业独占。档位后缀为每份作业所占台数 m。SD 对应 Stable Diffusion v2，支持 01、02、04、08、16。LoRA 对应 Llama-2 70B，支持 02、04、08、16。作业内同质、限值相同。混合板型、逐物理卡差别、限值中途变化及跨平台迁移均无本轮依据。

| series 字段 | 含义 |
|---|---|
| platform、inventory | 平台值固定为 Kestrel_EPYC9554x2_H100x4，库存为唯一物理机标识数组。 |
| midnight_date、utc_offset_min | 当地基准日 YYYY-MM-DD 和固定时差分钟整数，范围 −720 到 840。 |
| start_s、end_s | 相对该日零点的秒数，可为小数，左闭右开，从基准日内开始，最长 366 天。若给 grid_s 则须为 900。 |
| jobs[] | job、configuration、start_s、end_s 必填，另可给 gpu_mode、cpu_mode、age_s、representative、hardware、scenario、gpu_limit。作业标识唯一。 |
| deployments[] | job、host、start_s、end_s、state、exclusive、active。支持部署须 state 为 active、exclusive 为 true 且槽位为 0、1、2、3。缺机、部分卡、不独占、等待及驻留等状态会使该段整个作业不计入完整支持。完全重复映射去重，重叠占机拒绝。 |
| budget_W、per_host_limit_W、reserve_W | 分别为整批、单机限额和每台在运预留。限额正数。指定整批预算后才可另给非负预留。预留从不计入电量。 |

### 参数口径

1. 缺省使用全段常值 F+C1。F 与 LoRA 主体 H、启动 S 从平均单卡 p 起算。LoRA 的 S 首段每卡为 H−3600e/d，d 秒后为 H，d=e=0 时直接用 H。H 仅在外部确认已过启动时使用。LoRA 可另选 CPU 的 C3B300，首 300 秒与后续使用独立水平。
2. SD 的 matched 取首块和平台，blocks 按原 300 秒块顺序读取。两者都须外部指定同档 representative，用尽接 fallback，不循环。模板、平台和回退均为 W4，先除以四核对每卡。age_s 为作业在自身左端已有的运行年龄，0 表示新启动。缺年龄或代表时按原规则回退并提示。迁移、换窗和跨年不重置年龄。
3. 采用的平均单卡量乘四为单台 G，部署完整时整组为 mG。K=G+Cp，每台仅计一次 RAPL 顶层 0+2。SD-01 旧静态 G 比每卡值乘四小 10⁻¹³ W。原静态值与时序换算各自保留，不用容差调整判断。
4. 作业内可给 scenario，model 与非空 basis 必填。M0、M1、M2 还需 `cpu_domain="RAPL_top0+2_proxy"`。N 指服务器全部进线有功，含机内损耗，不含机外设施。未给假设时保留 K、N 为空。

| 方法 | 原始 G 和采用 G 分别计算单台 N |
|---|---|
| M0 | G + Cp + Rp_W，给定非负固定差额。 |
| M1 | G + Cp + a_W + bG，各段差额都须非负。 |
| M2 固定效率 | (G + Cp + U_W + bridge_W) / eta，其中 0 < eta ≤ 1。可用 bundle_id、X_W 和匹配的 hardware 代替 U_W。 |
| M2 分路 | 不填 eta。给 family 为 HPE 或 Delta，count12、count54 为 1、2 或 2、4，voltage_V 为 230，equal_split 为 true，另给 other_ac_W。12 V 分担 Cp+U+bridge，54 V 分担 G。逐路折算后仅加一次其他交流项，任一路超域则该侧 N 留空。 |
| M3 | G + B_W。B 已含 CPU 与机内损耗。若 B<Cp，保留负差额并提示。 |

hardware 表示内存分支 K384、K768 或 K1536。候选盘组通过 bundle_id 给出。固定内存、盘组跨作业冲突拒绝，盘活动切换不构成硬件冲突。

## 3　R03 平均单卡检查和显式限功

`gpu_limit` 只放在 `series.jobs[]` 中。下例给出一个对象，完整输入见 [G06](../examples/G06.json)。

```json
{"mode":"cap","configured_W":600,"basis":{"configured_W":"合成规划条件，全程同构同限值，W/卡"}}
```

- 不给对象时输出 mode 为 off，保留原始预测。传入对象但省略 mode 时默认为 check。输入只接受 check 或 cap。若无来源，check 提示 GPU_LIMIT_UNKNOWN，cap 拒绝。不给对象与传空对象的行为不同。
- 按 enforced_W、configured_W、tdp_W 排序取首个可用字段，分别指同期同域实际生效值、配置值或明确条件、板级厂商参考。值必须为 W/卡的正有限 JSON 数字。basis 对象按给定键逐项提供非空出处，所有低优先级值也要核。数值不一致提示 GPU_LIMIT_DIFFER。拒绝未知键、重复键、非法单位字段及布尔量。外部负责核实文字所述来源、适用板型、时段与单位，程序无法从一段说明自动认证这些事实。
- 每个有依据的作业事件按原始平均单卡值与 L 严格比较。大于时发 GPU_LIMIT_EXCEEDED，等于时不触发。check 不改原值。只有 cap 且超出时采用 L 并发 GPU_LIMIT_APPLIED。作业和顶层均有 warning_codes。异常原始量拒绝，不自动填零。每卡平均不能证明各物理卡都满足限制。无硬件写入，也不自动补 700 W。
- 原值、采用值各自重算 K 与 N。主表、预算、峰值和能量取采用值。时长、相位、供体和 CPU 固定。缺机段保留区间及原因，功率留空，不计超出或实际调整时长。M2 原始侧与采用侧的超域分别见 raw_N_reason、used_N_reason，不能互相替代。
- JSON 的 `jobs[].input` 是全部请求，包括各来源依据。`jobs[].gpu_limit` 记录 mode、source、limit_W、reason。covered_s、missing_s 为作业秒，exceeded_s 是原预测超出的秒数，applied_s 是实际截断的秒数。无可用限值或无部署支持时，超出时长未知。raw_job_G_kWh、used_job_G_kWh 为已覆盖区间整作业 GPU 电量，各自只乘一次 m。segments 每行对应一个作业事件，导出时与 gpu_limits.csv 同源。可查相位、每卡、单机、整组 GPU、Cp、K、两侧 N 与缺项原因。

### 可复核的数值

| 输入 | 模式 | 使用中的整组 GPU 电量 (kWh) | 整组条件 N (W) | 5700 W 批限 |
|---|---|---:|---:|---|
| [G01](../examples/G01.json) | off | 1.208038 | 5715.276 | 超限 |
| [G03](../examples/G03.json) | 仅参考 700 W，默认 check | 1.208038 | 5715.276 | 超限 |
| [check600](../examples/check600.json) | 600 W，check | 1.208038 | 5715.276 | 超限 |
| [G06](../examples/G06.json) | 600 W，cap | 1.200000 | 5683.124 | 通过 |

[G13](../examples/G13.json) 采用 N10742937 前三块和 M1。单台四卡原均值 2249.935 W 小于 2400 W，第三块 2538.661 W 仍要调整。只截第三块的 300 秒，GPU 电量由 0.562484 降至 0.550929 kWh。第三块交流输入由 3114.090 变为 2961.562 W，仍超过 2850 W 单机限额。结果只描述该固定日程，不推出训练速度、完工电量或可承诺节能。

## 4　R02 约束与缺失值

对每个窗口分别累积各台已覆盖 N 的瓦秒，另加入适用预留，再除以**窗口全宽**。只给完成四卡在运部署的节点秒加预留。部署完整但 N 未知时，预留已知，功率仍未知。缺机、不支持或连带不完整的部分不作为已知贡献。整批对同期作业叠加，单机先在同一物理机内积分。下界不会填入完整功率、余量或电量。

1. 已给限额时，已知下界严格越过限额即返回 false。其他缺项返回 null。范围完整且未超过时才为 true，等号不超限。未给限额或没有相应完整窗口时返回 null。
2. 同尺度摘要优先保留任何已证超限。没有此类窗口且该尺度有未知时仍为 null。不同尺度或两种约束之间不相互传递判断。判断使用精确有理数，JSON 中的有理数及 CSV 分别按 45 位、34 位有效数字输出。不要先转浮点数再做等号测试。
3. `status=partial` 与已证超限可同时出现。整批有 N 缺项时，完整的 scenario_plan_kWh、scenario_avg_W、margin_W 和整批峰值留空。scenario_covered_kWh 仅给已覆盖 N 的电量。scenario_inventory_kWh 还要求全部物理库存完整覆盖。未分配库存的空闲电量未知。

| 范围 | summary 整批字段 | summary 单机字段 |
|---|---|---|
| 全时域均值 | within_budget | within_per_host_total |
| 最细事件 | within_event | within_per_host |
| 完整自然刻钟 | within_q15 | within_per_host_q15 |
| 完整整点小时 | within_hour | within_per_host_hour |
| 每刻钟推进的完整滚动小时 | within_rolling | within_per_host_rolling |

`summary.budget_audit` 按 total、event、q15、hour、rolling 分组。batch_first_excess、host_first_excess、first_unknown 分别定位首个已证批限违规、单机违规和 N 不完整窗。窗口给出 start_s、end_s、违规机名 over_hosts、batch_lower_W、host_lower_W、已覆盖 N 折到全窗的贡献、适用预留、缺项节点秒和原因。无单机限额时不算 host_lower_W。summary 顶层 over_hosts 指全时域均值，检查事件段应读 budget_audit.event。更详细的逐窗机器和分项见导出表。

各尺度 windows 为相应完整窗口数，complete_N_windows 要求在运 N 完整，batch_proven_over 和 host_proven_over 分别计已证超限窗，batch_unknown 和 host_unknown 计未知窗。未设限的计数为空。有缺项时 excess_s 和 excess_windows 只描述已证部分，零不能推断整段合规。滚动小时仅给次数，不累加时长和电量。任意连续 900 秒的滑动检验由本次研究脚本另算，不改变 rolling 字段。

交叉核验可直接运行 [原始](../examples/joint_off.json)、[检查](../examples/joint_check.json)、[显式限功](../examples/joint_cap.json)。两项约束均为 2800 W，第二台没有 N。第一台从 2811.192 W 变为 2741.562 W，前两份响应两类判定均为 false，第三份两类都为 null。三份完整 N 总电量始终未知。

## 5　导出与复核

- hosts.csv 逐部署机器和事件给出采用值、相位及单机判定。gpu_limits.csv 每作业每事件一行，不按台数重复。未部署的预期时段仍保留缺项原因。时间均左闭右开。
- event.csv、q15.csv、hour.csv、rolling.csv 的 within_budget 和 within_per_host 对应本窗。over_hosts 为 JSON 数组文本。reserve_avg_W 为按预期台数算的原计划预留，applicable_reserve_W 为约束下界中有部署依据的部分。covered_N_contribution_W 不是整批估计。q15_tail.csv、hour_tail.csv 保留两端残段。day.csv、month.csv、year.csv 按当地日历切分并含观察范围内的残段。
- 节点秒检查采用 expected = known + missing + unsupported + partial_job_support，inventory = expected + outside_jobs，unassigned = outside_jobs + missing，unknown_scenario = expected − scenario，unknown_inventory = unknown_scenario + outside_jobs。JSON 的 null 和 CSV 空字段表示未知或不适用。已覆盖电量只有在相应覆盖为正时才给出数值，库存空档不当作活动作业。
- 研究原始量、历史评分与此原型的合成情景分开解释。权限来源和原始资料需与 [总报告](main.md) 一同核阅。
