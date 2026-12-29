# 续6调用接口　Cooling Step2　2.0.0

适用范围为合成情景、单区、显热、完整 IT 交流输入。保留 `formal=false`。活动冷源只有 DX 或干式间接空气 FC，每一段独占。新入口不导入 Step1 的 `cooling`。脚本在本目录运行。集成时将本目录单独加入模块检索路径，按 `cooling2.VERSION == "cooling2/2.0.0"` 核验。禁止把旧 DX 状态直接当作新版本断点。

## 1　最小单窗调用

```python
from pathlib import Path
import json
from cooling2 import Config, step

cfg = json.loads(Path("data/year_2026_01/annual_case.json").read_text("utf-8"))
model = Config(cfg, "capacity")
x = dict(site_id="CoolingDemo", start=cfg["start"], duration_s=900,
         T_out_C=-10, solar_W_m2=0, source="synthetic_winter",
         boundary="site_IT_AC_input", it_kW=500)
y = step(None, x, {"control_mode":"A"}, 900, model)
assert y["complete"] and y["cooling_operating_mode"] == "FC"
print(y["cooling_kW"], y["cooling_kWh"])
state = json.loads(json.dumps(y["next_state"], allow_nan=False))
x.update(start=state["start"], T_out_C=-9)
z = step(state, x, {"control_mode":"B", "cap_kW":8.0}, 900, model)
print(z["valid_s"], z["known_cool_kWh"], z["T1_C"])
```

首窗约 9.092353 kW、2.273088 kWh。[demo.py](demo.py) 用不同数据演示 7 s 处写盘再恢复，保留尚未花完的控制步。见[检查点](examples/cut_7s.json)和[与整窗比较](examples/report.json)。

`step(state, inputs, action, dt_s, config)` 每次只接收一个输入与指令恒定的区间。传 Config 实例可避免重复构造。直接传字典时读 `strategy`，省略则 fixed。批量调用 `simulate([(x, action), ...], model, state=None)` 返回连续生成器。以上接口均可跨任意多天。不要并行拆开同一条热轨迹。

## 2　数据契约

| 字段 | 口径与校验 |
|---|---|
| site_id, start, duration_s | 必须与站点、时区和状态完全一致。带固定偏移的 ISO 时刻，左闭右开。时长正数且与 dt_s 一致，最小 1 微秒。示例为 +08:00，不处理夏令时转换 |
| it_kW, boundary | 有限非负完整交流输入，boundary 固定为 site_IT_AC_input。含服务器和机外共享 IT，不含设施。不可把 GPU、机架与站点相加 |
| T_out_C, solar_W_m2, source | 未裁剪干球温度，日射非负，来源非空。0 日射为已知零，缺值用 None。干式模型不要求湿度 |
| available_kW | 热侧动态上限。输入和动作都给出时与 shared_capacity_kWth 取最小值。省略沿用配置。0 表示确认全停，未知停机不可补零 |
| action.control_mode | A 正常、B 限电、C 预冷，缺省 A。它是上层控制标签，具体动作需提供下两项数值，不自动生成计划 |
| action.set_C | 目标温度，缺省 24℃ 或所选配置的 normal_target_C，限可信域。切换目标不重置室温 |
| action.cap_kW | 整套制冷电功率上限，省略或 None 表示不限。瞬态爬坡可能使限额无法兑现，须查 cap_missed |
| 配置 | [原始案例](data/year_2026_01/annual_case.json)含房间、热容、两套设备与策略。DX 室内 20 至 30℃、室外 15 至 45℃ 不得放宽。FC 另验正温差、两温域与足额能力。K_scenario、a_scenario 仅用于显式工程对照，量纲为 kW/K 和 1/K |

`expected_*` 字段不参与能力或效率计算。FC 禁用时可只提供 `{"enabled":false}`。内部房间可将外墙、屋面暴露面积改为零，邻区用 `room.adjacent` 数组，逐项写 `id,U_W_m2K,area_m2,T_C`。热容模式 C0 不给倍数或实体，C1 只给 k_C，C2 只给 components，每项用 id、mass_kg、cp_kJ_kgK、alpha。多区分摊由续6管理。

## 3　末态和中断

- `next_state` 包含 version、uid、site_id、start、T_C、Q_prev_kW、mode、active、started、phase_us、remaining_kW、hold、checksum。start 指下一段起点。mode 记上次有效冷源，未启动时为配置偏好。以 JSON 原样落盘，禁用 NaN，勿舍入、删字段或只传均温。checksum 用于识别误改。
- 相同配置和策略才可续算。配置哈希覆盖整个字典，跨日不可改 start、end_exclusive 或其他元数据。分片仅切数据，不重写全程配置。None 只可在配置起点初始化。首次默认为 DX 偏好，首启不计切换。
- 5 s 原生控制周期锚定配置起点。报告截窗不发令，持续采用原热流与 COP，并从实际物理决策点累计温度。控制步内真实变化按余下时间和未用的上下行总变动额度较小者处理。只新增限额时约束原出力，已生效的限额解除时按剩余预算重算。`cap_active`、`forced_jump` 和 `ramp_limited` 均见 segments。
- 有间断要显式传空值段，或使用文件适配器按输入边界生成空段。缺测、无合法冷源、穿过室温可信边界均终止当前连续轨迹。已知前缀仍保留，后段继续输出可算 IT，绝不将未知制冷补零。站点、时间、单位冲突、重复和重叠属于输入错误，拒绝调用并保留既有成果。
- 若有独立可信热状态，可在与原控制网格对齐的时刻用 `initial(model, at, ti, previous, mode, started)` 构造重启。previous 为前一实际净移热量 kW 热，mode 为最后有效模式，started 为是否已有真实启动。若只有室温或缺前冷量与模式，则持续报缺口。不要把新的连续段拼成无缺口全年。

## 4　输出与汇总

| 字段 | 续6使用方式 |
|---|---|
| complete, valid_s, reason | 完整性和有效前缀。missing_input、no_valid_mode、room_outside、no_restart_state 分别指输入缺失、无接替、可信温域中断和未恢复 |
| P_cool_kW / E_cool_kWh | 完整窗平均电功率与电量，别名 cooling_kW / cooling_kWh。只送入供配电一次。绝不再叠加含 IT 的小计 |
| known_cool_kWh | 有效前缀的电量，valid_s 为零时前缀积分为零，整窗电量仍为空 |
| Q_cool_kW / Q_cool_kWh | 完整窗平均净移热与热量，不进入电功率合计 |
| DX_s、FC_s、E_DX_kWh、E_FC_kWh、Q_DX_kWh、Q_FC_kWh | 按实际运行秒数积分的前缀分量。其余有效秒数为停冷。P_DX_kW、P_FC_kW 是整窗电功率贡献 |
| COP_DX、COP_FC | 对应累计移热除以同期累计电量，分母为零时为空。上卷汇总仍用总量比 |
| control_mode、cooling_operating_mode | 上层 A/B/C 与末次有效 DX/FC 分开。停冷保留后者，需结合时长、末态 active 和 segments 判读 |
| T0_C、T1_C、T_min_C、T_max_C、in_band | 有效前缀的初末温与极值。无前缀时留空。温带合规与可算性独立 |
| shortfall_kWh、heat_deficit_kWh | 分别为请求缺口、净负荷高于实际移热的正差积分，均为 kWh 热 |
| first_out_s、out_band_s、stop_s | 相对当前窗起点的首次越带时刻、越带秒数和停算时刻，未发生则时刻为空 |
| segments、failure | 实际分段和失败判据。start_s 为窗内相对秒数。含热源分项、请求、能力、阈值、实际出力、控制原因、保护和启停。repeat 大于 1 仅用于完整稳态步，duration_s 已为整段长度，不得再乘 repeat |

窗口内若有模式变化，按时长和分量汇总，不能用末模式覆盖整窗。上卷时优先累计电量，完整窗功率用电量乘 3600 再除秒数，缺口须将该上卷窗标为不完整。气象、IT 或动作突变时由续6切窗并顺序传回末态。

## 5　文件批量与旧入口迁移

```sh
python -B demo.py --out demo_new
python -B bridge.py --data demo_new/batch --strategy capacity --out bridge_new
```

`bridge.py` 读取同目录 annual_case.json、site/site.json、site/weather.csv、it_hourly.csv 及可选 actions.csv。IT 文件名沿用执行包，可接受变长段。文件字段见[小样例](examples/batch)。气象只能在其声明区间内保持。站点 ID 由配套元数据绑定，若气象另给 site_id 必须一致。文件入口要求 thermal_id 等于新 case_id。带 `--state 文件路径` 可从有效断点起跑，此时各输入均从断点开始，终点沿用相同配置。程序按所有实际边界合并时钟。上层可再增加报告边界。

执行包年度生成器不带 site.json，`run.py` 用同一目录配置绑定站点，严格核对 8760 条气象和 IT，输出刻钟、小时与月份。它是规定年度验证入口。可变时标用 `bridge.batch` 或 `simulate`。所有入口默认拒绝覆盖已有输出。

1. [旧版和 R1a](legacy.md)走 facility.preflight 与 _thermal。保留 DX_DAY_V1、96 窗、15 至 45℃ 和旧模型版本校验。新增模板才分流至双工况入口。
2. 本地 R1b 由 planning.py 调 jp_site.Site.step。续6后续需登记独立版本，解除新分支单日约束，按天气与业务真实边界传入完整站点 IT。把 DX 单域的预检改为先验站点、时序及数据，再由 Step2 根据实际室温、请求与冷源判定可用性。不能把两域并集直接当作可算判据。
3. [R1b 样例对账](review/r1b.json)读取原站点、天气、原生分段的 it_kW 和初始室温与前冷量，在受控适配层显式指定 DX 记忆。该回放不改变 R1b 自身注册表。续7继续管理业务安排，续6负责持久化、站级功率和供配电。
