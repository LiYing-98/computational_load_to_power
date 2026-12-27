# 调用与数据约定

工作目录为 `External/Cooling/step1`。Python 使用 UTF-8 文本，CSV 逗号分隔、十进制点号、空单元格表示未给出，布尔量用小写。功率 kW，显热功率 kW 热，时间 s，能量 kWh 或 kWh 热，温度 ℃，温差 K，热容 kJ/K。仅设置正式模型工作目录为 Python 导入路径，无须安装本项目。

## 1　四类调用

以下示例可依次在同一个 Python 进程中运行。[examples/call.py](examples/call.py) 提供可直接执行的版本。模型配置可传完整字典或已校验的 `Model` 对象，后者避免重复校验静态参数。

```python
from cooling import (Model, steady, step, simulate, summarize, windows,
                     paired, prepare, integrate, candidate, evaluate_flex)
from cooling.batch import load_case
from cooling.flex import primary_policies

s, cfg, schedule, meta = load_case(template="demo")
model = Model(cfg)
x = dict(it_kW=500, T_out_C=35, solar_W_m2=0)
fixed = steady(dict(x, T_C=24), model)
first = step(None, x, {}, 5, model)
second = step(first["next_state"], dict(x, it_kW=700), {}, 5, model)
print(fixed["P_cool_kW"], second["T1_C"])  # 129.25875, 24.00829187396...
```

`steady` 给出 required_kW、available_kW、Q_cool_kW、unmet_kW、heating_need_kW、maintainable 等。`step` 接受可选动作 `set_C`、`cap_kW`，后者是电功率上限。可选输入 `available_kW` 是本步热侧可用容量。初态为 None 时只初始化一次，之后传回 `next_state` 的 T_C 和 Q_prev_kW。须检查 end_in_domain、in_band、forced_jump、cap_missed。若步末越域，保留越域温度并停止。低层接口不自行切分调用者传入的时长。

```python
a = simulate(s, model)
info = summarize(a)
if not info["complete"]:
    raise ValueError(info["reason"])
source_windows = list(windows(a))
hours = list(windows(a, 3600))
runs = paired(s, model, primary_policies(schedule))
print(info["E_pair_kWh"], len(source_windows), len(hours))  # 16143.72069..., 96, 24
```

`simulate` 返回一条轨迹，`paired` 先运行 A 再为每个独立动作生成轨迹。`windows` 默认按输入 IT 窗分组，给定周期时以起始时刻为锚重聚合。要新增输出边界，在 prepare、simulate 或 paired 的 `output_periods_s` 中加入周期。任意非整步边界可用 `extra_cuts_s` 传给 prepare 或 simulate。时间轴按整数微秒对齐，末步使用真实长度。调用者提供逐窗功率，程序不重建窗内观测。

```python
p = [candidate(schedule, "B", 0.10, 15),
     candidate(schedule, "C", 0.10, 15),
     candidate(schedule, "PRE", 22.5, 15)]
base = integrate(prepare(s, model, p))
outcomes = evaluate_flex(base, p)
for row in outcomes:
    print(row["strategy"], row["feasible"], row["delivered_min_kW"], row["first_limit"])
```

B、C 的 request 为 A 同刻电功率的削减比例，PRE 的 request 为调温目标 ℃。三类均从 14:00 开始，duration_min 为分钟。自定义动作使用 `Policy(mode="custom", event_start_s=65.3, event_end_s=95.8, cap_kW=120)`，时刻相对本段起点。绝对上限与 reduce_fraction 互斥。计算相对上限必须使用同一网格的 A。自定义全日四策略请在配置中更新 modes.json 的 pre_s、event_s 及策略值，持续时长必须被时间轴覆盖。

## 2　预测主程序最小接法

```python
from connect import attach
from cooling import load_csv

raw = load_csv("data/it_day.csv")
weather = load_csv("data/weather.csv")
new_rows, state = attach(raw, weather, meta["clock"], cfg)
print(new_rows[0]["cooling_kW"], new_rows[0]["P_pair_kW"], state["complete"])
```

`attach` 按正常控制 A 生成新字典列表与摘要，保持源记录顺序与原键。只填原表的空 cooling_kW，新增 cooling_kWh、P_pair_kW、E_pair_kWh、温度极值、结束温度、cooling_formal、cooling_status、cooling_reason。保留 IT 状态，未补 supply_loss_kW、other_aux_kW、center_kW，不能把 IT＋制冷小计二次加上 IT。禁止回填至原文件。对已含下游结果的行主动拒绝或停止。

真实本地 v1.0.1 导出联调见 [连接回执](results/local_01/connection.json)。原生 `connect.py` 命令默认读取仓库同层 `External/IT/step1`，可用 `--it-root` 指定该根目录。离线复审包中的内存示例直接使用随附的 14 列投影即可。

## 3　替换 IT、气象和建筑参数

| 文件 | 必要信息 |
|---|---|
| [标准 IT](data/it_day.csv) | site、series、slot、start、duration_s、spatial_level、boundary、server_kW、shared_kW、it_kW、it_kWh、shared_status、combined_it_status、external_formal |
| [天气](data/weather.csv) | site、series、start、duration_s、T_out_C、solar_W_m2、evidence。可追加 available_kW，一旦提供，每个区间均须有效 |
| [阶跃](data/step.csv) | start_s、duration_s、it_kW、T_out_C、solar_W_m2、evidence。只用于显式申明完整合计的合成试验 |
| [热工参数](examples/day.json) | room、mass、plant、control 以及输入路径、情景来源 |
| [情景外层](configs/demo.json) | model、input_root、clock、origin、notes。clock 给出预期的站点、情景、带偏移量开始时间、总时长和天气证据 |

- 复制 [详细配置](configs/interior.json) 后按实际机房填写，给新情景独立 id 和 notes，保留 formal=false。model 可内嵌或指向相对该文件的完整模型。input_root 相对外层文件，IT、weather 和 schedule 相对 input_root。命令行 --it、--weather 路径以当前工作目录解析，优先于模型路径。--refine 用 refine_dt_s 替换 dt_s。实际配置与输入 SHA-256 记入 effective.json。
- 选择 --template demo 或 --case 二者之一，无默认模板。仅在场景时钟相同的情况下直接覆盖两份 CSV，若站点、时区、情景名、总时段或证据改变须同时改外层 clock。模型支持不同 IT 和天气步宽。时间窗左闭右开，缺项可见，IT 的 slot 必须为非负唯一整数。
- 冻结接口限定 site、AC_input、两状态 scenario、external_formal=false。分项之和与合计、电量与功率须同时匹配。partial 和 not_connected 不能代替完整 IT，rejected、矛盾或未知状态不得转为有效。有真实实测新状态时须先制定明确上游映射，本版不会默认放行。不得将实测标为情景。
- `declared_total` 只用于合成试验，必须显式指定 boundary="site_IT_AC_input"、complete=True、evidence="synthetic_scenario"。不接收冻结缺项行。`align` 可对内存字典列表作同样的时间和口径核对。
- 切换热容时完整替换 mass。C0 两个扩展字段均为 null，C1 仅给 k_C≥1，C2 仅给 components。有效几何与毛值不同时补 geometry_note。使用 zone_id 和 zone_shares 时检查单区份额与总量，禁止重复分配。邻区温度独立输入，已含日射的边界启用 solar_in_boundary 并将额外日射项置零。
- `prepare` 和 `paired` 默认的 900 秒、3,600 秒输出边界从本段起点计，不自动按本地自然整点分桶。跨整点自然小时需要把相应边界显式传入。改变切步序列会改变爬坡离散化，配对比较需保持一致。

## 4　常用命令

```sh
python -B examples/call.py
python -B run.py --template demo --out work/day
python -B run.py --case configs/interior.json --out work/interior
python -B run.py --template demo --it data/it_day.csv --weather data/weather.csv --baseline --out work/only_A
python -B run.py --template demo --refine --out work/paired_fine
python -B run.py --template demo --replay C1 B 0.10 15 --out work/key_B
python -B run.py --template demo --refine --replay C1 C 0.10 15 --out work/key_C_fine
```

`run.py` 用于指定情景或单键。完整批量网格用 `study.py`。回放只对显式 demo 开放，写 effective.json、result.json 和两条压缩轨迹。命令退出 0 表示轨迹跑完，不能代替 `feasible`。未完整覆盖时退出 1，格式、配置和路径错误一般退出 2。`--baseline` 支持短时段，只写 A 的状态、窗表和压缩轨迹。

## 5　读表与异常

- `trace.csv` 按策略、相对秒记录。T0_C、T1_C 为步初末，Q_load_kW、Q_req_kW、Q_cool_kW 分别为净得热、原始请求、实际移热。Q_short_kW 取正的热缺口，含主动蓄热。capacity_limited 表示未限幅请求高于可用量，可能与限电并存，不能直接等同于恒温供冷不足。
- `windows.csv` 与 `hourly.csv` 按实际秒数求电量和平均值。step_peak_kW 是子步峰，P_cool_kW 是窗均。逐步 COP 不做算术平均反推电量。`state.json` 的 ok、complete 主要描述覆盖，另看超温、缺口和限额标志。
- `metrics.csv` 固定动作执行到期。最小、平均和峰值削减为 A 减策略。pre_delta、recovery_delta、day_delta 为策略减 A，event_reduction 为 A 减策略。recovery_s 对应连续 300 秒合格区间起点。未恢复为 unrecovered。constraint 表示控制约束失效。
- `flex.csv` 在失败步结束解除指令。用 strategy、mass_mode、direction、request、duration_min 唯一识别。constraint 表示首限之前完整时长，right_censored 表示仅观测到至少该时长。可行时保留实际交付，未能维持全事件时将交付留空。未恢复时周期差留空，失败和截尾皆保留。D 属四策略比较，不进入网格。
- 缺窗、空值与缺分项标 incomplete，非法数值、冲突和越效率域标 invalid 或拒绝。若能保留前缀，输出 known_* 及有效时长，全段指标留空。状态必须沿连续时间传递，跨缺口重启需另开情景并给定独立可靠的期初值。

无损读取压缩轨迹可用标准库 `gzip.open("results/run_01/refined/trace.csv.gz", "rt", encoding="utf-8", newline="")` 传给 `csv.DictReader`，或用下列命令写到新文件。

```sh
python -B -c "import gzip,shutil; a=gzip.open('results/run_01/refined/trace.csv.gz','rb'); b=open('fine_trace.csv','xb'); shutil.copyfileobj(a,b); b.close(); a.close()"
```
