# 续6联合功率接入说明

## 1　模块、配置和边界

修订版位于 `External/Cooling/step2/revision/`，在本目录启动独立 Python 3.12 进程或将本目录放在该服务的模块搜索路径首位。运行时仅依赖标准库及随附配置。用 `cooling21.Config`、`cooling21.step`、`cooling21.simulate` 和 `bridge21.batch`，由 `settings21.py` 解析配置。版本 cooling21/2.1.0。完整配置文件、策略和配置标识见[年度对照](runs/01/年度策略对照.csv)。生产路径不导入历史模块。配置中 `formal=false`，单区显热，供候选模型离线试算。

续6原先若在进入子模型前按 DX 的 15～45℃ 一刀切拦截，应改为校验干球、日射来源、时区和时段，再交给本版分别核验 DX 与 FC。14.99℃ 可以由 FC 接替，仍须核对正温差、室内 20～30℃、设备域、容量与控制状态。低于 −10℃ 等无合法路径时接受缺口并传播。不能把 14.99℃ 改写成 15℃。不替换原联合程序，不更改续7业务。

## 2　物理参数与选型

复制[具名表样例](examples/selected.json)的完整配置即可调用。下列仅为其中的 fc 子对象，表中提供五个基础量，规模由调用方明确给出。

```json
{
  "kind": "equivalent_dry_indirect_air_net_sensible",
  "enabled": true,
  "room_domain_C": [20,30],
  "outside_domain_C": [-10,25],
  "Q_limit_kWth": 800,
  "parameter_source": "physical",
  "profile": "dry_plate_3x34",
  "unit_m3_s": 34,
  "n_enabled": 3
}
```

| 原输入或场景 | v2.1.0 规则 |
|---|---|
| 合成设计点、K、a、旧预期字段 | 禁止作为输入。启用 FC 时提供六项物理量。禁用时可不提供六项 |
| 效率和空气物性 | epsilon_net、eta_eq 在 (0,1]。rho_kg_m3 用 kg/m³，cp_J_kgK 用 J/(kg·K)。也可显式给 cp_kJ_kgK，不能同时给两种单位。房间 cp_kJ_kgK 单独填 |
| 风量和压降 | Vmax_m3_s 或 Vmax_m3_h，或 n_enabled 乘 unit_m3_s 或 unit_m3_h。总量与分台同时给须一致。两侧合并 dp_eq_Pa 配套 eta_eq，按一侧实际风量 |
| 配置来源 | [手填](examples/manual.json)、[选表](examples/selected.json)、[逐项覆盖](examples/override.json)、[缺项拒绝](examples/missing.json)。显式值优先。[具名表](data/profiles.json)和[证据](evidence.md)区分空气物性及设备工程假设 |
| 策略 | fixed 取 center_C=17、half_band_K=1，进入不高于 16℃，退出不低于 18℃。capacity 仅以可用能力和裕度判定。entry_margin_K 各为 2，进入要足额且满足裕度，保持只复核足额和相应保持条件 |
| 历史 initial | 只迁移已知 DX、对齐起点且包含 T_C 与 Q_prev_kW 的初值。历史断点不能转作本版续态 |
| 原热模型 thermal_id | 完成显式初值迁移后将站点 thermal_id 指向 cfg["case_id"]。保留 site_id、时区和热分数一致，去掉旧 initial 和旧路径 |

[年度工程配置](data/C.json)明列三台各 34 m³/s 与物性，便于独立计算。调真实设备时更新原始输入和参数证据，单独创建新配置并重跑，不沿用旧 uid。选表不会自动估计启用台数。

## 3　时钟、输入与恢复示例

下例在修订目录按顺序执行。设定 5 s 控制，输入按左闭右开表示，不把温度、功率、状态按报表步重置。每个 step 窗内驱动恒定，真实变化点先切段。时刻带 +08:00，允许微秒精度。

```python
from pathlib import Path
from datetime import timedelta
import json
from cooling21 import Config, step, initial, simulate
from bridge21 import batch, map_initial
from years21 import read, readrows

cfg = read("examples/selected.json")
c = Config(cfg, "fixed")
def x(t, length, to=16):
    return dict(start=(c.t0 + timedelta(seconds=t)).isoformat(), duration_s=length,
                site_id=c.site, boundary="site_IT_AC_input", source="example",
                T_out_C=to, solar_W_m2=0, it_kW=500)
a = dict(control_mode="B", cap_kW=110, available_kW=780)
first = step(None, x(0, 7), a, 7, c)
saved = json.dumps(first["next_state"], allow_nan=False)
other = step(json.loads(saved), x(7, 8), a, 8, Config(cfg, "fixed"))
assert other["next_state"] == step(None, x(0, 15), a, 15, c)["next_state"]
rows = list(simulate([(x(0, 7), a), (x(7, 8), a)], c))
assert rows[-1]["next_state"] == other["next_state"]
```

报表在第 7 秒切开，第二控制步只用了 2 s。序列化整个 next_state，包括模式记忆、前出力、步相位、保持量和爬坡信息。不要重造精简状态，也不要改变下一行起点。传 None 仅供配置起点使用，使用配置声明的初温和初始化规则。保留校验字段，拒绝损坏、换策略、换站、跨版本或时间不符。

```python
# 已对齐输入的逐日落盘与下一日恢复。首次示例使用新文件名。
day = step(None, x(0, 86400), {}, 86400, c)
file = Path("day1_new.json")
with file.open("x", encoding="utf8") as f:
    json.dump(day["next_state"], f, allow_nan=False)
tomorrow = step(read(file), x(86400, 900), {}, 900, Config(cfg, "fixed"))

# 显式迁移两字段初态。真实接入先核对热模型、时间和边界。
old = dict(thermal_id="DX_DAY_V1", site_id=c.site,
           initial=dict(T_C=24.25, Q_prev_kW=24))
seed = map_initial(c, old)
site = dict(thermal_id=c.case, site_id=c.site, timezone=c.offset,
            formal=False, conditioned_zones=1)
gap = step(seed, x(0, 5, None), {}, 5, c)
assert gap["E_cool_kWh"] is None and gap["next_state"] is None
# 仅演示缺口后有独立可信外部状态的情形，以下数值为人工提供。
fresh = initial(c, x(5, 5)["start"], 24.2, 80, "DX", True)
after = step(fresh, x(5, 5), {}, 5, c)
```

缺口处停止自动续算。有补齐的驱动时，优先从最后一个完整断点重放。没有补齐的驱动时，只能在控制网格边界、取得独立热状态后另开有效段，原缺口仍记缺失。缺少可确认的前冷量或模式时不能自行假设。批量输入须切到断点起点，去掉旧 site.initial，避免与 state 冲突。跨断点的 IT 行按新时长重算 it_kWh。

```python
d = Path("examples/file_case")
spec = read(d / "annual_case.json")
model = Config(spec, "fixed")
records = list(batch(read(d / "site/site.json"), readrows(d / "site/weather.csv"),
                     readrows(d / "it_hourly.csv"), model, spec["end_exclusive"],
                     actions=readrows(d / "actions.csv")))
for row, state in records:
    print(row["start"], row["P_cool_kW"], row["valid_s"])
```

文件入口示例由 [demo21.py](demo21.py) 生成。运行以下命令可另建一套，并输出 windows.csv 和 next_state.json。命令行续跑使用 `--state` 加完整 JSON 路径。

```sh
python -B -X utf8 demo21.py demos/new
python -B -X utf8 bridge21.py --data demos/new --strategy fixed --out demos/new_out
```

驱动列见[天气](examples/file_case/site/weather.csv)、[IT](examples/file_case/it_hourly.csv)及[动作](examples/file_case/actions.csv)。同一类输入按时间顺序排列，不可重叠、重复。动作表先在上游合并为互斥分段，冲突不得靠行覆盖，文件入口只映射规定列。气象 source、IT evidence、site_id、boundary 必须真实可核，IT 用 kW 交流输入，附带的 kWh 必须能由时长积分复得。天气和动作的 available_kW 都是净热上限，与配置共享上限取最小值。未设该列即没有额外限制，显式空值为未知，数值 0 为确认停冷。电侧 cap_kW 与热侧限额不能相加。A 为基准，B 用电侧上限，C 用 set_C 表达温控动作。control_mode 作标签，实际按显式的 cap_kW 和 set_C 施加约束，不会自动生成动作。调用方须给出明确动作字段，并核对 cap_missed、实际移热和热状态。

## 4　输出和站级计量

- step、simulate 给出每窗字典。batch 逐段产生 (row, state)，文件结果另存末态。完整窗 P_cool_kW 与 cooling_kW 相同，E_cool_kWh 与 cooling_kWh 相同。用电按电功率与实际秒数积分。Q_cool_kW 是热侧净移热，不能传给 PSD 作为电力需求。
- 优先检查 complete、valid_s、known_cool_kWh、reason、next_state。无效整窗的功率和电量为空，保留已知前缀，缺口时长按 duration_s 减 valid_s。后续缺少可用热状态时连带标记。已知停冷照常积分，若仍有余冷则依实际净移热计电。
- 用 mode_end、switches、protections、first_out_s、out_band_s、shortfall_kWh 及子段事件审核退出和保护。first_out_s 相对当前窗起点，起点已越带为 0，无越带为空。报表聚合先还原绝对时刻。
- 完整 IT 包含服务器及机外共享 IT。全站只计一次完整 IT、一次制冷输入及其他边界明确的负荷。整套 DX 和 FC 输送电耗已含，不能再加风机功率。缺口不得置零，不允许用前缀电量除以全窗时长。

## 5　已验收范围

[联合回放原始结果](runs/01/joint/closure/summary.json)及[映射说明](history.md)保留两种策略。2 h、24 h、含 14.99℃ 的 24 h 和 72 h 制冷用电分别为 10.380681、174.316861、168.998731 和 521.096630 kWh。低温 24 h 中仅前 8 h 和旧程序可比。72 h 以 290 段映射 288 窗，两次日界恢复。持续 −10℃ 的附加 72 h 反例只覆盖 6610.938 s，禁止外推整段。

可进行已声明参数和温域内的离线模拟及联调。工程配置仅供情景估算。续6仍要验证全站计量、缺口传播、别名去重、功率与电量闭合，并批准新版本启用。设备整机与现场留出数据均未取得，不能用于正式场站预测、承诺节能或调度保证。
