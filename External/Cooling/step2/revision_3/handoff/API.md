# 续6接入说明 · cooling21/2.1.2

**适用范围**　可在同站、同时钟、单区显热条件下离线回放，保留 `formal=false`。续4提供制冷电功率、热平衡与状态。续6负责整站电量和损耗计量，续7的业务占比、卡时需要先转换成同一站点的完整 IT 交流输入。这里没有改动既有联合程序。

## 1　先跑一个跨日调用

从 `revision_3` 用 CPython 3.12 标准库运行。所有命令均使用尚不存在的输出目录。不要向同一进程加载多个版本的同名模块。

~~~sh
python -B -X utf8 handoff/example.py runs/joint_demo
~~~

[示例程序](example.py)把 [C 冬季模板](../configs/C_winter.json) 复制到内存，明确禁用 FC，在 −5℃、IT 500 kW 下先运行 7 秒。午夜落盘整份断点，随后 IT 变为 610 kW，限电 28 kW 共 10 秒，取消限电继续 883 秒。对照连续调用，恢复前后返回值一致。[供配电接口输出](../runs/joint_05/example/port.json)首窗制冷电功率 28.462727 kW，前 900 秒已知电量 8.759506 kWh。第 901 秒起有 3 秒缺测，随后 4 秒虽有气象但缺少断点。907 秒总电量保持空值。

最小调用保留冬季模板原始双设备配置。返回 `y` 后，先审查完整性、供冷和温度三个条件，再把可用结果送至下一环节。涉及限电或事件的时间窗还应按实际动作和边界切分。

~~~python
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path("src").resolve()))
from cooling21 import Config, step
from settings21 import VERSION
assert VERSION == "cooling21/2.1.2"
spec = json.loads(Path("configs/C_winter.json").read_text("utf-8-sig"))
c = Config(spec, "fixed")
x = dict(site_id=c.site, start=spec["start"], duration_s=900,
         boundary="site_IT_AC_input", it_kW=500,
         T_out_C=12.5, solar_W_m2=0, source="synthetic")
y = step(None, x, {"control_mode": "A"}, x["duration_s"], c)
assert y["complete"] and y["valid_s"] == x["duration_s"]
print(y["P_cool_kW"], y["T1_C"], y["unmet_s"], y["in_band"])
state = y["next_state"]
~~~

## 2　配置、驱动和字段

| 入口 | 使用方式 |
|---|---|
| `Config(spec, strategy)` | [B](../configs/B.json)、[C](../configs/C.json) 保留兼容输入。[冬季示例](../configs/C_winter.json)为单独的完整情景。选择 `fixed` 或 `capacity`。传完整配置，不能传补丁。 |
| `cooling21.step(state, inputs, action, dt_s, c)` | 驱动恒定的单个时间窗，`dt_s` 与 `inputs.duration_s` 相同。返回含 `segments`、`diagnostics` 和 `next_state` 的字典。 |
| `cooling21.simulate(records, c, state=None)` | 时间连续的 `(inputs, action)` 序列，每窗返回单步结果。缺时段要显式构造成输入缺测窗。 |
| `bridge21.batch(site, weather, it, c, end, actions=(), state=None)` | 合并天气、IT、动作区间边界，逐窗返回 `(row, next_state)`。若需更多报表边界，在表内切分并重算对应 IT 电量。 |
| `src/bridge21.py` | 文件方式。下方命令展示目录布局和参数。输出 `windows.csv`、`next_state.json` 和 `diagnostics.json`。 |
| `src/years21.py` | 专用 8760 小时无动作驱动。输入根目录保留年度模板，用 `--config` 指定完整配置并校核元数据。动作验证须通过前四个入口。 |

- 单站点、单区间按带 UTC 偏移的左闭右开时钟传递。示例为 +08:00，5 秒控制步。每表按时间严格有序且无重叠。站点表明确 `site_id`、`thermal_id=case_id`、`formal=false`，热转化比例与配置一致。
- IT 交流输入 `it_kW` 的边界固定为 `site_IT_AC_input`，已含机外共享 IT。批量表还提供 `evidence`。若附带 `it_kWh`，按实际时长检验。天气表使用原始干球温度 `T_out_C`、`solar_W_m2` 和 `source`。所有时段须带 `start`、`duration_s`。
- 设备的 `outside_domain_C` 分别作用于 DX 和 FC，是真实气温闭区间。仅 DX 运行效率与对应温升、限电换算使用 `max(T_out_C, dx.cop_min_outdoor_C)`。缺省值 15℃ 取自 [兼容设置](../src/data/compatibility.json)，显式空值会被拒绝。额定参数保持原值。实际应用前校核温升、设备运行范围和性能。
- `fixed` 用 `center_C ± half_band_K` 和热能力判定方向，半宽为零时等号允许进入，超过才按温度退出。两策略各自读取 `entry_margin_K` 和 `cap_reentry_fraction`。`capacity` 按实际请求与温差换热能力判断，设备限制优先。二者热能力均不足时用同一前态、剩余爬坡量和限电分别试算，再提交一次出力。
- 动作标签 `control_mode` 取 A、B、C，分别用于基准、限电和设点场景。实际控制由 `cap_kW`（电）、`set_C` 和 `available_kW`（热）传值。天气和动作热限额取更小者，热限额整列省略表示无外加上限，显式空值表示未知，零表示已知全停。限电遇到爬坡下限可能未完全执行，核对 `cap_missed`。
- `diagnostics.parameters` 提供输入值、有效值、单位、来源和适用条件，`notices` 提示域间缺口或门槛被覆盖。段内 `T_out_C` 为真实气温，`T_out_eff_C` 仅在 DX 实际运行时有值。窗表 `T_out_eff_C` 表示该窗 DX 使用的有效气温，不对 FC 秒数加权。另有 `uid`、`cop_floor_C`、`cop_floor_source` 与按先后去重的 `mode_reasons`。需要原生时序时读取 `segments` 中的 `reason`、`DX_status`、`FC_status`、`trial_DX_kW`、`trial_FC_kW`、`selected`、`mode` 与 `event`。

文件例采用 [实际输入目录](../runs/joint_05/routes/fixed_custom/input/)，其 `annual_case.json` 仅表示该时段的完整配置。同目录的 `site/site.json`、`site/weather.csv`、`it_hourly.csv` 和可选 `actions.csv` 以真实时长为准。分段续算时，保留原配置起点，移除 `site.initial`，按 `state.start` 裁剪各输入表。在非原始 IT 边界处分段后需重算各段电量。

~~~sh
python -B -X utf8 src/bridge21.py --data runs/joint_05/routes/fixed_custom/input --strategy fixed --out runs/joint_file
python -B -X utf8 src/bridge21.py --data runs/joint_05/routes/fixed_custom/restart/input --state runs/joint_05/routes/fixed_custom/restart/input/resume.json --strategy fixed --out runs/joint_restart
python -B -X utf8 src/years21.py --data ../revision/runs/03/qa_year --config configs/C_winter.json --strategy fixed --out runs/joint_year
~~~

## 3　接续与供配电计量

1. 首次调用可在配置起点传 `state=None`。旧联合算例的 DX 两字段初态仅能用 `bridge21.map_initial` 显式建立新起点，且需将站点的 `thermal_id` 重新绑定至对应模型。已运行的旧版断点不能按两字段降级移交。策略、配置或版本改变后，须从可信起点重放。
2. 每次存取整份 `next_state`，包含版本、站点、时钟、`uid`、模式、活跃状态、温度、上一出力、`phase_us`、`remaining_kW`、`hold`、容量锁、低温受限标记与 `checksum`。不得重算或拼造其中字段。跨午夜、跨月也延续控制相位。报表切点沿用暂存决策，瞬时事件只计一次。降额或限电变化属于新驱动，沿用剩余爬坡预算。
3. `complete` 为真且 `valid_s` 等于请求时长时，以 `P_cool_kW`（等于 `cooling_kW`）作为唯一制冷电功率分支。其时长积分等于 `E_cool_kWh`（等于 `cooling_kWh`）。别名、风机电耗、分模式电量与 `Q_cool_kW` 热功率都不能再次加到供配电负荷。示例中的 `electrical_port` 只返回一个标量或空值。
4. 输入缺测、无合法冷源或越过模型室温边界时，查看 `reason`、`failure`、`valid_s`、`stop_s` 与 `known_cool_kWh`。全窗电功率、电量和续算状态置空，不能用已知电量除以原时长。缺口后 `no_restart_state` 持续，需补齐数据并从可信断点重放。已知零供冷仍按热平衡演算至边界。
5. `shortfall_kWh` 表示请求短缺，`heat_deficit_kWh` 为正的热量缺口，`signed_heat_kWh` 是带符号蓄热。三者按热量解释。核查 `unmet_s`、`thermal_short_s`、`double_short_s`、`fc_limited_s`、`capped_s` 与 `ramp_limited_s`，重叠时长不可相加。切换、保护和置锁事件分别统计。温度合规还要核对 `in_band` 与 `out_band_s`。顶层 `first_out_s` 和子段 `window_first_out_s` 均相对调用窗，子段 `first_out_s` 相对子段起点。

## 4　本轮接口证据与版本区分

运行 [接口复验](../tests/joint/run.py) 需要项目内同级 `revision`、`revision_2` 和 `JointPower/step1/revision_1_1` 原始交付文件。回放读取已归档的站级 IT、气象与初态，未执行训练、推理、业务排程或供配电程序。单独运行 `handoff/example.py` 不依赖这些历史交付件。

~~~sh
python -B -X utf8 tests/joint/run.py runs/joint_review
~~~

[复验总表](../runs/joint_05/summary.json)与 [28 条子进程命令](../runs/joint_05/commands.json)记录源码摘要及本轮证据。数据均为人工情景。功率、电量等连续量容差为绝对 10⁻⁶ 或相对 10⁻⁹，状态、事件和模式精确比对。三类接口试验的最大逐段热残差为 5.48×10⁻¹¹ kJ。

| 证据 | 对照及观察 |
|---|---|
| [四入口](../runs/joint_05/routes/summary.json) | 两策略共 12 组，核对 2340 个窗表值。DX 独立运行，真实外温 −11.5℃，下限 −12.25℃。COP 下限 10.75→15→10.75℃，首窗电功率 30.620526→45.493352→30.620526 kW。改 DX 下限为 −11.25℃ 时首窗无合法冷源。 |
| [分割与重启](../runs/joint_05/cuts/summary.json) | 两策略共 10 组。8 秒与 6+2 秒在第 5 秒有一次切换和置锁，累计只记一次。原 v2.1.1 这组对照的 hold.row 有 5 个瞬时字段不同，新版第 8 秒及第 10 秒末态均逐字段一致。7+893 秒、分钟锁定恢复、跨日跨月改变限电和设点也逐项一致，累计量最大数值差 2.22×10⁻¹⁶。 |
| [状态拒绝](../runs/joint_05/mismatches/summary.json) | 变更 DX 或 FC 温域、硬件、效率下限、蒸发温差、策略、旧版本、损坏断点、中段缺少断点共 9 项拒绝。原配置原断点续算通过。 |
| [缺口与温度时标](../runs/joint_05/gaps/summary.json) | 8 组。1050 kW 阶跃后窗首次越带 160.169703 秒，在 654.937834 秒触及 30℃，仅保留 18.457125 kWh，供配电接口为空。950 kW 首次越带 223.720540 秒但仍有效 900 秒。全停试验有效 900 秒、电量为零。 |

[联合输入对照](../runs/joint_05/archive/summary.json)包含历史 R1b 与 JointPower 1.1 两种来源，分别在 B、C、C 冬季的两种策略下回放 artifact、mixed、weather_gap，共 36 条短时轨迹。按输入版本记录结果，表内制冷电量均为 kWh。

| 输入版本及模型 | artifact 2 h | mixed 24 h | weather_gap 24 h |
|---|---:|---:|---:|
| R1b，C，两策略 | 10.380681 | 174.316861 | 170.186515 |
| JointPower 1.1，C，两策略 | 10.376063 | 174.306702 | 170.176309 |
| JointPower 1.1，C 冬季固定策略 | 10.376063 | 174.306702 | 168.881244 |
| JointPower 1.1，C 冬季能力策略 | 10.376063 | 174.306702 | 170.176309 |

- JointPower 1.1 实际执行规则为 `JP-rho-2/planning_continuous_v1`，复算前核对了交付摘要和 new_A、new_B 的分段表一致性。mixed 与 weather_gap 各有 98 段，完整 IT 交流输入均为 366.961897 kWh。历史 R1b 为 367.008137 kWh，版本间电量差包含驱动变化。
- weather_gap 的 08:00 至 09:00 有 14.99℃ 的有效天气。旧 DX 链从 08:00 起越出原设备温域，只有前 28800 秒可比。这里从原初态回放至 86400 秒，未补造未知天气。冬季固定策略在 14.99℃ 保持 DX，能力策略改用 FC。见[固定策略明细](../runs/joint_05/archive/C_winter/fixed/JP_1_1/weather_gap_fixed.csv)和[能力策略明细](../runs/joint_05/archive/C_winter/capacity/JP_1_1/weather_gap_capacity.csv)。真正缺测的试验见上表。
- 另从原 `revision/kit/reference/JP72_fixture.zip` 回放 JP72。B、C 两策略共四条，每条 290 个输入段、288 个 15 分钟窗，各 521.096630 kWh，两次跨日恢复与连续结果一致。另设 −10℃ 的低负荷反例在 6610.937764 秒停止，不计整段电量。

开发期间 [首轮](../runs/joint_01/summary.json) 的无状态负例在时钟检查先报 `missing or repeated interval`，自编断言原来只找状态相关词，现按每项真实预期精确核对报错。[第二轮](../runs/joint_02/summary.json) 发现 Python 元组与读回 JSON 数组直接比较失败，现将内存诊断也经 JSON 序列化再逐项核对。第 3、4 轮分别确认文件和旧事件对照，第 5 轮使用同一候选版本完整复验。原始失败记录保留。

**后续确认**　真实全年业务覆盖、同站同步气象与初态、设备及场站实测精度、整站资格与损耗去重仍需续6、续7和现场数据支持。本次仅验证制冷模型入口、状态恢复及单支路输出。待科研审查。
