# 续6制冷子模型接入说明 · v2.1.1

本版可供离线联合回放，维持 `formal=false`。源文件在 [src](../src/)，版本 `cooling21/2.1.1`，入口 cooling21.py 的 SHA-256 为 `5863d9dadb84ce38e1f27e6bd184387cb20d2496e5146d41c50417e2b2703953`。运行时用 Python 3.12 标准库及 src/data/profiles.json。完整配置、源摘要和基准轨迹标识见[环境](../runs/02/environment.json)与[年度汇总](../runs/02/annual.csv)。

## 最小可运行示例

在 revision_2 内执行。读入的配置只适用于受控算例。服务启动时隔离同名模块，避免同一个解释器缓存旧版 cooling21。不要将任务书的检查目录加进生产路径。

```python
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path("src").resolve()))
import cooling21 as cool
from settings21 import VERSION
assert VERSION == "cooling21/2.1.1"
cfg = json.loads(Path("configs/C.json").read_text("utf8"))
c = cool.Config(cfg, "fixed")
x = dict(start=cfg["start"], duration_s=900, site_id=c.site,
         boundary="site_IT_AC_input", it_kW=150, T_out_C=14.99,
         solar_W_m2=0, source="example_only")
y = cool.step(None, x, {"control_mode":"A"}, 900, c)
assert y["complete"] and y["next_state"]["uid"] == c.uid
print(y["P_cool_kW"], y["T1_C"], y["next_state"]["fc_cap_lock"])
```

[完整示例](example.py)包含跨越第 7 秒的真实 JSON 文件保存、893 秒恢复、显式限电与热限额、批量对照及 1050 kW 后续缺口传播。在新输出目录运行。

```sh
python -B -X utf8 handoff/example.py runs/offline_example
```

可读[运行结果](../runs/02/example/results.json)、[批量输入和末态](../runs/02/example/batch.json)及[第 907 秒断点](../runs/02/example/at_907.json)。第一个 900 秒窗结束时 IT 从 150 跳至 614 kW。后窗先跑 7 秒，控制相位为 2 秒，余下 3 秒保留当前决策。纯报表边界不重复发指令、计保护或增加爬坡额度。实际天气、IT、可用上限或控制改变时按切分时点处理。

## 配置与冷源选择

- `Config(spec, "fixed" | "capacity")` 读取[验算 B](../configs/B.json)或[工程 C](../configs/C.json)。C 组 3 台各 34 m³/s 是工程假设。未改变六项物理量、原温域或硬件效率。未明确设备规模时不能直接套用。
- 两种策略均支持 `strategies.<策略>.cap_reentry_fraction`，取有限非布尔数值，0 ≤ b < 1。原配置省略时有效值为 0.005，来源 trial_default。显式输入记 explicit。独立上限 `fc.Q_limit_kWth` 可省略，省略时锁不参与。400 kW 热示例需将 C 组该项改为 400，默认 800 kW，不能只改共享上限。
- 只有实际从运行中的 FC 因独立上限不足转至能供足的 DX 才置锁。普通重入须额外有 bU 的热余量。关闭设备不清锁，真实恢复 FC 后清锁。DX 无法足额供冷时不受此附加门槛阻断。锁不改变可用冷量、COP、温差裕度或物理热输入。
- 移除只按室外 DX 15～45℃ 拦截整个模型的前置判断。在 DX 下限以下，FC 合法且有正能力但供不满时按实际量运行，原因 `fc_limited_low_ambient`。FC 禁用、超域或温差不正不得用这个分支。−10℃ 是原配置 FC 外温下界，不能裁温续算。

## 单步、迭代、批量和文件入口

| 入口 | 输入与输出 |
|---|---|
| cooling21.step(state, inputs, action, dt_s, config) | 恒定驱动窗。dt_s 和 duration_s 一致。返回字典，含 segments 与 next_state |
| cooling21.simulate(records, config, state=None) | records 是连续的 (inputs, action)。逐窗迭代，丢失热状态后后窗标为 no_restart_state |
| bridge21.batch(site, weather, it, c, end, actions=(), state=None) | 合并各表边界，逐段产生 (row, state)。显式传入动作，报表边界由上游预切分。相同驱动仍须保持时钟连续 |
| src/bridge21.py | --data 指向含 annual_case.json、site/site.json、site/weather.csv、it_hourly.csv 及可选 actions.csv 的目录，另传 --strategy、--out 和可选 --state |
| src/years21.py | 专用无动作 8760 小时回归。不会自动加载旁置动作表，不能用于证明业务响应 |

使用同一站点、单区显热、带时区的左闭右开区间。原样例为 +08:00。site.thermal_id 必须显式选择 case_id。天气用室外干球℃、日射 W/m²、来源和真实时长。完整 IT 交流输入已含机外共享 IT，按实有秒数核对 kW 与 kWh，不另加分项。动作表区间互斥，A 基准、B 限电、C 设点控制。标签不自动产生动作。给出 set_C、cap_kW（电）和 available_kW（热）的实际值。天气与动作的热限额同共享及设备约束取最小值。热限额列省略表示没有额外约束，显式空值表示未知，0 表示已知全停。

## 状态迁移与故障处理

1. 仅配置起点允许 state=None，读取声明初态。跨日、跨月、切窗时传整份 next_state，不回填 24℃。含版本、配置 uid、站点、时钟、mode、started、active、T_C、Q_prev_kW、phase_us、remaining_kW、hold、fc_cap_lock、fc_limited 和 checksum。模型统一输入数值表示后再封装，不能删除或更改字段。拒绝旧版、时间冲突、换策略、改比例或损坏断点。
2. 已知为 DX 的旧两字段初值 (T_C, Q_prev_kW) 只可用 bridge21.map_initial 显式创建新起点。它不能恢复历史容量锁或未完成步。切换前应从可信的起点重放。批量恢复移除 site.initial，把时序剪裁到 state.start，重新计算跨断点 IT 段的电量。
3. 输入缺失、无合法冷源、预计越出 20～30℃ 时停止。最后一段只算至边界。完整断点缺失后优先补齐输入并从可信断点重放，或在控制边界取得外部可信完整热初态另开轨迹，原缺口仍未知。过冷时没有供暖模式。

## 输出与计量

| 续6需独立检查的判断 | 读取方法 |
|---|---|
| 是否算完 | complete 且 valid_s 等于目标时长。中断查看 reason、stop_s、known_cool_kWh。整窗电量、功率和 next_state 均为空 |
| 是否满足请求 | 完整窗中检查 unmet_s 和 shortfall_kWh。heat_deficit_kWh 为正净热差，signed_heat_kWh 才是带符号净蓄热，均为 kWh 热 |
| 室温是否合规 | 先查完整性，再查 in_band、out_band_s、first_out_s、T_min_C、T_max_C。未覆盖区间不计作合规 |

- fc_cap_lock 是末段锁状态，fc_lock_sets 和 fc_lock_clears 为置位和解除次数。fc_limited_s 为唯一合法 FC 能力低于请求的时长，可与 ramp_limited_s 和 capped_s 重叠。fc_limited_entries 记实际进入限能力段的次数，fc_limited_takeovers 仅记其中从运行中 DX 接替的次数。与 switches、protections 分开核对，不能相加。held 控制段跨窗时不重复计事件。
- 顶层 first_out_s 仍相对报表窗起点。按本轮逐原生步核验规则，segments 内 first_out_s 相对子段起点，原相对本调用窗的时标另存 window_first_out_s。直接读取旧子段字段的程序请改用后者。小时、月级报告需根据事件物理时刻减去目标窗起点。已越带记 0，未越带为空。
- P_cool_kW 和 cooling_kW 是同一整套制冷电功率，E_cool_kWh 和 cooling_kWh 是相同电量。仅将一个电功率字段传给 PSD 一次，不能再加输送功率或 Q_cool_kW。已知前缀电量不能除以原窗时长冒充全窗功率。
- 614 kW 主步完整且合规，仍有 330 秒请求未满足。950 kW 主步完整但越带。1050 kW 在 654.937834 秒停止，下一窗不能重置续算。另见[带动作与缺测样例](../runs/02/joint/summary.json)和[业务覆盖条件](business.md)。

续6应在原联合程序中另做业务资格、状态传播、站级用电和 PSD 去重验收。续4未改动续6、续7及上游冻结模型。
