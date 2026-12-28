# External Cooling Step 1 v1.0.2 调用说明

适用范围为站点交流输入、单区传统风冷与合成情景。数据接口保持 `formal=false`。所有相对命令以当前 `revision/` 为根，使用独立的 Python 3.12 进程即可。不要把父目录的旧 `cooling` 与此处同名包放进同一解释器。适配器检测到已加载的异版会明确报错。普通模型、输出与独立复算只使用标准库。

## 1　最小预测调用

```python
from cooling import Model, step, simulate, windows, observations, summarize
from cooling.batch import load_case

series, cfg, schedule, info = load_case(template="demo")
model = Model(cfg)
daily = simulate(series, model, extra_cuts_s=(50401,))
quarter = list(windows(daily))
bill = summarize(daily)
assert bill["complete"] and len(quarter) == 96
print(bill["E_cool_kWh"], bill["E_pair_kWh"])
print(list(observations(daily)))
```

`load_case(template="demo")` 显式选择 [DX_DAY_V1](examples/day.json)。`load_case(path="configs/interior.json")` 读取[自定义配置](configs/interior.json)。二者互斥。可传 `it_path`、`weather_path` 代替配置中的源文件。配置相对于声明文件解析，`input_root` 控制输入文件和日程路径。`Model` 预编译常量，逐条轨迹单独保存状态。

```python
from cooling import steady, step
from cooling.batch import load_case

_, cfg, _, _ = load_case(template="demo")
cfg["control"]["initial_C"] = 24.25
inputs = dict(it_kW=500, T_out_C=35, solar_W_m2=0)
point = steady(dict(inputs, T_C=24), cfg)
state = None
for _ in range(2):
    w = step(state, inputs, {}, 900, cfg)
    if not w["complete"]:
        print(w["reason"], w["valid_s"], w["known_cool_kWh"])
        break
    print(w["P_cool_kW"], w["E_cool_kWh"], w["T1_C"])
    state = w["next_state"]
```

稳态示例在 24℃ 得到 129.25875 kW 制冷电输入。跨窗示例的两窗末温约为 24.001569 和 24.000010℃。`step(state, inputs, action, dt_s, config)` 只用于整窗内外部输入和控制指令不变的情形。真正的输入或动作变点应按发生时刻分段，或用 `simulate` 和 `paired`。报告细分请用 `windows`，以免以人工分段代替真实控制时钟。

| 参数或返回值 | 含义 |
|---|---|
| state | 初始为 None。续算时传回完整 next_state，含 T_C、Q_prev_kW，分别为 ℃ 和 kW 热 |
| inputs | it_kW 为完整 IT 交流输入，T_out_C 为室外温度，solar_W_m2 为日射，可选 available_kW 为 kW 热 |
| action | 空字典采用正常目标，可含 set_C 和 cap_kW。绝对限电为 kW 电 |
| dt_s 实参 | 本次调用的总秒数，精度到微秒。按 control.dt_s 自动细分，末步取余 |
| dt_s / refine_dt_s 配置 | 内部步长为有限正数，上限为 min(30 秒、restore_tau_s、C/总热导)，零热导时略去换热项 |
| T0_C、T1_C、T_min_C、T_max_C | 窗初与最后已算状态，以及全窗端点极值 |
| Q_cool_kW、P_cool_kW、P_pair_kW | 已知部分时间加权的平均移热量、制冷电功率和小计电功率。cop 为步初 COP 的时间均值，整窗比值效率另由移热积分除电量求得 |
| last_Q_cool_kW、last_P_cool_kW | 最后计算步的真实冷量与电功率。峰值看 peak_step_cool_kW |
| known_cool_kWh、known_pair_kWh | 已计算前缀能量。只有 complete=true 时才返回完整窗 E_cool_kWh 和 E_pair_kWh |
| in_band、end_in_domain | 首项取所有子步，第二项看末态。越带保留历史，越效率域保留原温度并停止 |
| first_*_s | 本次调用内的相对秒。状态越带记首次不合格端点，控制约束记失效步起点 |

`steady` 给定真实室温，处理静态热负荷、净制冷量、缺冷和制冷输入，不包含时间调度。`adapter.probe` 提供 `cop / heat / capacity / advance / plant / aggregate` 六类原组件。`advance` 是已知净热流时的物理积分，含温控反馈的跨窗预测请调用 `step`。

## 2　输入、缺项与外部连接

```python
from cooling import load_csv
from cooling.batch import load_case
from connect import attach

_, config, _, meta = load_case(template="demo")
upstream = load_csv("data/it_day.csv")
weather = load_csv("data/weather.csv")
rows, summary = attach(upstream, weather, meta["clock"], config)
assert len(rows) == len(upstream) == 96
assert all(not row.get("center_kW") for row in rows)
```

- `align(it_rows, weather_rows, *, site, series, start, duration_s, evidence)` 接受 UTF-8 CSV 经 `load_csv` 读取的行或字典序列。`start` 为带 UTC 偏移的 ISO 时间，时间戳以实际秒对齐。重复、重叠、异站点、异序列和冲突口径拒绝。跨日使用同一明确时间原点。
- [IT 投影](data/it_day.csv)的 14 列为 site、series、slot、start、duration_s、spatial_level、boundary、server_kW、shared_kW、it_kW、it_kWh、shared_status、combined_it_status、external_formal。要求站点 AC_input、完整共享状态、IT 分项与电量闭合、情景来源。真实零值可以计算。partial、缺值、已拒绝及间断均不允许跨缺口推演。供配电、辅助和中心总功率不得由本模块补值。
- [天气输入](data/weather.csv)包含 site、series、start、duration_s、T_out_C、solar_W_m2、evidence。可选 available_kW 全列关闭时用配置值，任一行声明后每个区间都须明确填值。空白、布尔、非有限或负值无效，0 表示停机。额定上界由所选模型核验。字典和 CSV 规则相同。
- `declared_total(rows, *, site, series, start, duration_s, boundary="site_IT_AC_input", complete=True, evidence="synthetic_scenario")` 表示调用时必须显式传齐这些关键字。仅用于合成总量对照。每行用相对 start_s、duration_s、it_kW、T_out_C、solar_W_m2、evidence 和可选 available_kW。漏键或间断直接抛 ValueError。
- `attach` 在输入副本中填充 cooling_kW 和本地制冷、小计、温度与状态。若断点落在原窗内，仅完整映射的输入窗得到窗均功率。已知前缀能量见摘要。后续行不删除、不回填、不自动重启。`connect.py` 直接读冻结 IT 文件，默认定位到同仓库 External/IT/step1，外部环境请传绝对 `--it-root`。

## 3　离散策略、时钟与严格回放

```python
from cooling import Policy, candidate, paired, metrics, replay, windows, observations
from cooling.batch import load_case

s, c, m, _ = load_case(template="demo")
b, pre = [candidate(m, k, .10, 15) for k in ("B", "C")]
pair = paired(s, c, [b, pre], output_periods_s=(900, 11), extra_cuts_s=(50401,))
a = pair["A"]
print(metrics(a, pair["C"], pre))
strict, stat = replay(a, pre)
print(stat["first_limit"], stat["feasible"], stat["qualified_min_kW"])
print(list(observations(strict)))
print(list(windows(strict, 13.7, include_cuts=True))[-1])
```

| 接口 | 语义 |
|---|---|
| prepare / integrate | 构建只依赖物理输入和内部步长的基准网格。有效动作起止单独切分当前策略。相对上限读取同一 prepare 生成的基准 |
| paired | 自动建立 A，对其余命令逐个生成完整施令轨迹。禁止重名和替换 A |
| simulate | 单策略，可传自定义 Policy。相对上限自动运行 A |
| windows(run, period_s=None) | 默认按原 IT 槽聚合。支持任意正微秒周期，包括未预声明的周期，完整保留短尾窗 |
| observations(run, at_s=None) | 读取 extra_cuts_s 或临时指定时刻的状态。缺口后为 unavailable。另用 windows(..., include_cuts=True) 将边界写入分段报表 |
| metrics(base, run, event_policy) | 按给定准备与事件区间算主策略温度、电量、削减、反弹和状态。应传与该轨迹相符的事件时钟 |
| candidate / evaluate_flex / replay | 单键构造、严格多键摘要、严格单键轨迹与摘要。首次失败步留存，在步末撤令 |
| envelope | 只从标记可行的键形成按时长、比例或功率分组的离散包络，不外推 |

### v1.0.2 的边界与失效字段

整数微秒钟保留真实输入变点和动作时刻。每个原生步由内部计算步长和外部恒定输入区间共同确定。步初按原生步全长决策。动作边界按真实区间交集推进温度和能量，不改写已发生的流量。额外报表切点不更新控制器。无作用指令也有自己的交付窗口，不能因没有目标变化而漏计。

- **步内限额**　仅新增电上限时沿用当前保持的负荷、请求与 COP，按实际限额和剩余爬坡额度限幅。未触发的限额和不变的 PRE 目标沿用原预测。真实设定值改变或有效限额解除时，读取切点温度与上一实际冷量，面向当前原生步末重新决策。新决策可用的爬坡时长取剩余原生时长和未用额度折算时长两者中的小值。无强制降容时，单步各次冷量变化绝对值之和最多为速率乘原生步长。
- **主策略**　`metrics` 记录完整施令过程，直至计划结束或物理停算。**严格扫描**　`replay` 与 `evaluate_flex` 保留首个失败段，在该段末撤令。撤令时刻见 `release_s`。失败段不计入持续下界。基准失效、缺失输入、未确认恢复等情形均不返回合格容量。未设方向的自定义电上限只表达控制约束。
- **首限**　`first_limit` 与 `failure_s` 来自同一事件。先比较时间，基准失效按 A 自己的原生步定时。同一步依次看基准无效、效率域、温带、强制降容、爬坡与上限冲突、持续交付。没有更早故障且期末仍未确认恢复时，记 `unrecovered` 和期末时刻。时间指首个失效步的起点或无数据时的首个缺口，不能据此推断阈值穿越的精确时刻。
- **停止**　两个摘要增加 `stop_s`，提前停算时与 `stop_reason` 配套。正常覆盖完毕即为空。`summarize` 保留 `first_stop_s`、`first_out_of_band_s` 与 `first_domain_exit_s`，后两项报告实际不合格端点。已知前缀与完整周期电量严格分列。恢复时长按各自撤令后首次连续合规区间的起点计。

标准 A 正常运行。B 需要 reduce_fraction，C 还需要 pre_target_C 和非空准备区间，D 需要 event_target_C，PRE 单独指定增载目标。标准扫描由 `cooling.flex.scan_policies` 构造，目标温度在配置域内校验。自定义例 `Policy("limited",0,65.3,95.8,cap_kW=120)` 使用绝对制冷电上限，不与相对比例混用。严格柔性评价还须声明上调或下调方向。

`summarize` 的 status 指计算覆盖状态。`metrics` 另报 data_complete、physical_complete、baseline_valid、temperature_ok、no_forced_jump、request_met、recovered、feasible、first_limit 和 failure_s。只有合格时才取 qualified_shed_kW 或严格结果的 qualified_min_kW。未确认恢复时仍可保留已观察的 delivered_min_kW 作为诊断。duration_bound_s 是完整合格段的长度。right_censored 表示成功覆盖申请时长。recovery_s 为解除到首个合格区间起点的等待，recovery_confirmed_s 再加 300 秒。

## 4　固定周期与三种判定

```python
from cooling import fixed_pair, response_metrics
from cooling.batch import load_case
from cooling.flex import primary_policies

s, c, m, _ = load_case(template="demo")
runs = fixed_pair(s, c, primary_policies(m)[:2],
                  control_s=5, dt_s=.625, extra_cuts_s=(50401,))
r = runs["C"]
print(response_metrics(r))
print(list(r.observe()))
print(next(r.windows(11, include_cuts=True)))
```

`fixed_run` 支持单条命令，`fixed_pair` 使用同一控制周期、步长和初态独立生成配对 A。H 和 h 各自显式输入，0 < h ≤ H，H 不超过内部保护上限。要求已声明实际爬坡率。IT 或天气改变时按物理边界更新热方程，真实动作或容量变化可中断控制周期，普通观测不触发额外控制。容量强制跳变单独记录且不通过综合判定。本轮 96 窗变点均与 5 秒控制周期一致。

- `cycles` 保存每个周期的目标与实际首末冷量、起始 COP、同期 A 均值、上限、移热量和电量。`parts` 含各积分子步。`observe` 和 `windows` 在爬坡内按解析面积读取温度与能量。`state_at` 和 `energy` 属于内部低层方法，时刻单位为整数微秒。
- `response_metrics` 只对相对限电配对轨迹评估。onset_excess_kW 是到达瞬间超限量。max_excess_* 与 raw_ok_* 按对应起评秒数的剩余事件区间计算。mean_margin_kW 为允许均值减实耗均值，正数代表余量。mean_ok 和 ok_* 同时要求基准、物理、温带、恢复合规。缺数据时原始判定可为空，gate_reason 给出不可用原因。
- 5 秒案例的 rebound5_kW 是解除后至日末的最大正控制窗均功率差。其他周期看 control_rebound_kW。恢复按连续合格控制窗累计至 hold_s。固定周期考核失败不提前撤令。

## 5　逐步诊断与精度

| 列名 | 判别依据 |
|---|---|
| capacity_limited | 原热请求超过当步可用量，保留旧语义 |
| at_capacity | 实际移热达到当步可用量，停机时也可成立 |
| ramp_limited | 施加电上限前，热侧爬坡使实际可取值偏离容量内的请求 |
| actual_ramp_kWth_s / at_ramp | 实际冷量差除以从决策点至原生步末的时长，及该等效速率是否达到边界。由未来切点拆短的观测段不重定分母 |
| forced_jump | 容量突降使最低可达冷量仍高于可用量。优先执行物理上限 |
| cap_commanded / cap_active / cap_missed | 有电上限指令、该上限确实降低热侧输出、实际电功率仍超上限 |
| Q_short_kW / heat_deficit | max(显热负荷−实际移热,0) 与正缺口标记，含主动蓄热过程 |

CSV 采用 UTF-8、英文逗号和小写布尔值。空值表示无适用量或未知，须结合状态解释。kW、kWh 指电侧，热侧以 Q、kWth、kWhth 或 kJ 标示。时间按相对零点秒或带偏移 ISO 时间表达。比较保留未舍入浮点值，专项功率与温带容差分别为 10⁻⁶ kW 和 10⁻⁶ K。合成参数没有现场预测误差证据。
