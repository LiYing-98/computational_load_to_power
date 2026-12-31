# 站点配置和缺项计量手册

## 1　怎样建立站点变体

站点由场景 JSON 中的 `site` 指向。把 `configs/C.json`、`configs/site_C.json` 与 `configs/hosts_C.json` 一并复制到新目录。改场景的文件名可保留原业务标识，站点和主机引用按新场景所在目录解析。先用 `resolve` 核对业务、设备和起点，再用新输出目录实算。以下命令在 REV 运行，假定用户副本名为 `local/design/example.json`。

~~~powershell
python -B -X utf8 run.py resolve --config local/design/example.json
python -B -X utf8 run.py simulate --config local/design/example.json --hours 1 --out local/design/first --run trial
python -B -X utf8 run.py query --config local/design/example.json --out local/design/first --run trial --start 2027-01-01T00:00:00+08:00 --seconds 900
~~~

全量路径、用例和结论见 [站点登记表](../audit/site/register.json)、[四态测试](../audit/site/fields.json) 与 [离线回执](../audit/site/check.json)。每条轨迹的 `effective.json` 用 `site.` 前缀逐叶登记，`binding.json#site` 为送入专业层的完整结构。状态 `used` 表示向计算路径供值，`validated` 表示仅校验，`inactive` 包括未选的策略或关闭的 FC，`recorded` 为说明，`missing` 为已识别的未知输入。具体天气、负荷是否触发该设备或约束，应查时段明细的 `DX_s`、`FC_s`、`unmet_s` 等，不能从配置摘要变化推断节电。

### 迁移与锁定

- `plant.migrate(raw)` 只返回新对象和变更记录。原模板 `spec.control.initial_C` 和 `q_initial` 仅接受与 `initial.T_C` 和 `initial.Q_prev_kW` 一致的副本。迁移删去这两项及 `hold_s`、`recovery_tol_K`、`recovery_tol_kWe`。后三项在原专业路径没有运行消费者。本次迁移试验见 [migration.json](../audit/migration.json)。正常输入再手填五项均拒绝。专业层需要的两个同义初值由程序按唯一初态回填。
- `initial` 仅用于首次起算。室温须在机房温域内，前次制冷出力为 kW 热，介于 0 与公共上限。模式仅 DX 或 FC。布尔 `started=false` 要求出力为零。恢复只认已核定状态和原控制相位。热态失效后，不会按模板自行重启。
- 站点、布局、设施、设备总量及登记必须符合业务与专业层约束。单区、IT 交流口径、IT 热份额 1、工程情景、`formal=false`。起点 `spec.start` 必须与业务起点精确相同。时区 `+08:00`，ISO 8601 整秒，左闭右开。不能仅改来源标签、时区或闰日策略。
- 命名气象策略见 `src/plant.py#WEATHER_POLICY`。唯一原件为 `External/Cooling/step2/data/year_2026_01/site/weather.csv`，SHA-256 为 `0556cecfc7454778cdb0cb54d9fbaaf55ec59bc54c0578fdac5ac73014169c00`。按 2026 年合成逐时温度和太阳辐照度的月、日、小时映射，整小时保持，2 月 29 日取同小时 2 月 28 日与 3 月 1 日均值。行号、原日期和规则保存在 `weather.csv.gz`。缺行、重复、截短或换源均在摘要层被拒绝。年度恢复锁定全期气象。
- 年度 `spec.control_mode=A`，动作字典为空。动态 B/C、功率上限、设温、可用冷量和动作流均未接入。年度 `strategy` 是固定温区与按能力切换两种冷源策略选择，均可用。专业动作 B 的前缀探针仅作底层试验。

## 2　物理参数、单位和冲突

|路径|可编辑范围及处理|生效位置和适用条件|
|---|---|---|
|`plan`|全站共享 `total_kW` 或 `groups` 二选一。后者分 network、storage 和 rack_it。每类可填非负 kW 合计或非空设备数组|External IT 1.0.1。未提供的组保留未知。未登记年度 `plan.profile` 时不可要求专业模板替代|
|设备行|全站唯一 id，非负整数 count，device 或 unit_W 二选一。仅网络自填单耗可显式声明 optics_excluded，并在为真时提供 extra_optics_W|目录每类各一条范例。查库值按原边界使用。0 台与未知台数不同，单耗未知或缺光模块增量保留可知小计|
|`spec.room`|长宽高 m，空气体积 m³ 不超过几何体积，墙屋暴露面积 m² 不超过几何面积。体积和暴露面积省略时按原几何推导，显式值不自动按比例放大|settings21.Config._building。传热系数 W/(m²·K)，换气次数 1/h，空气密度 kg/m³，比热 kJ/(kg·K)，辐射等效面积 m² 与有效比例相乘|
|`spec.mass`|C0 仅空气，C1 乘不小于 1 的 k_C，C2 逐项输入唯一 id、mass_kg、cp_kJ_kgK 和参与比例 alpha|C0/C2 不并用 k_C，C0/C1 不叠加组件。热容影响温度演进及回温请求|
|`spec.dx`|非负整数启用台数。单台额定热功率、电功率均正，单位 kW。可用制冷量不得超过启用额定总量。室内与室外温域为递增两端点 °C，额定内外温和蒸发冷凝温差需满足专业热力条件|DX 净显热、含配套设施、PLF 为 1。台数控制核准上界，单改台数不会自动改变已定可用制冷量。室外运行下界与 COP 计算下界分离，cop_min_outdoor_C 省略按 compatibility.json 取 15 °C|
|`spec.fc`|enabled 控制是否启用。正启用台数与单机风量配套，或仅给总风量。m³/s 与 m³/h 不能重复声明。总量与单机乘台数同时给出时必须一致。若关闭，仍检查档案合法性|干式间接自然冷却。密度 kg/m³、比热 J/(kg·K) 或 kJ/(kg·K)、压差 Pa、净有效度和效率共同确定换热与风机耗电。命名档案 dry_plate_3x34 不代填安装规模，允许显式覆盖。独立硬件上限 Q_limit_kWth 可省|
|`spec.shared_capacity_kWth`|公共可用热功率上限，非负|与所选专业分支限制共同生效。当前等效 DX 已含配套功耗，FC 按风量压差及效率核算输送功耗。没有单独水泵电功率旋钮|
|`spec.strategies`|fixed 和 capacity 两组均提交。固定策略有中心温度 °C 和半带宽 K，二者各有进入裕度 K、回切比例 [0,1)|仅选择策略参与决策。回切比例缺省为 0.005，无量纲。只有实际达到 FC 硬上限后锁定、满足相关温差和 DX 条件时，回切裕度才可能改变结果|
|`spec.control`|正常目标温度、场景温度带 °C，回温时间常数 s，爬坡 kW 热/s，实际步长 dt_s 与稳定性复核步长 refine_dt_s|步长须可精确表示至微秒，受专业最小时间尺度上限约束。refine_dt_s 只校验，不改变运行步长。求解器可用 repeat 压缩完全相同的稳态步|
|`aux_kW`|非负固定辅助电功率或显式 null。照明强度 W/m² 乘面积再转 kW，叠加 other_sensible_kW 不应超过明确的辅助电输入|辅助电量只计一次，室内显热进入热平衡。单改灯光热量不会重写辅助电量。面积法未透传。辅助未知且室内热量明确时制冷可继续|
|`eta_IT`、`eta_nonIT`|各自取 (0,1]，单位 1|双支路供配电。分别作用于 IT 和制冷加辅助。逐段独立核对入口与损耗。0.95、0.98 仅为现有样例|

## 3　首小时审计和错误追踪

下表采用 C 兼容配置原封存的服务器输入，设施专业函数、分项积分和窗口重新执行。各案例独立起算。辅助为零一行含台数未知，照明及其他室内显热同步为零。有效秒按分项分别计算。

|探针|已知共享 kWh|已知 IT kWh|IT 完整秒|入口完整秒|有效前缀或完整入口 kWh|
|---|---:|---:|---:|---:|---:|
|原值|1.760330|13.360560|3600|3600|15.005264|
|网络台数未知|0.696600|12.296830|0|0|无|
|网络 0 台|0.696600|12.296830|3600|3600|13.826752|
|后半小时网络台数未知|1.228465|12.828695|1800|1800|7.502632|
|辅助为零|0.696600|12.296830|0|0|无|
|辅助未知|1.760330|13.360560|3600|0|无|
|专业动作 B 限制 0.1 kW|1.760330|13.360560|3600|423.708733|1.694411|

`x_kWh` 是完整量，缺项时为 null，CSV 留空。`known_x_kWh` 为已有贡献小计，`x_valid_s` 为该分项可完整核定的秒数。入口与损耗只能在全部支路可核定时共同积分。子项有效时段不相交时，哪怕辅助与 IT 都各自有效 1800 秒，入口依然可能为零有效秒。缺项时不计算正式整期 PUE、负荷率、均值及峰值。供冷请求未满足、热态能否延续、室温越带各自判定。

从 `summary.json` 追查月、日、小时与刻钟的 `missing`。其 JSON 字符串按缺失分项键记录首次缺失时刻、原因、事件起点、原始偏移秒，ISO 时间显示到微秒，最后一项保留原小数秒。用 `query --diagnostic` 回读未核定结果的事件段，并沿 `effective.json` 查到输入及专业来源。缺项前可靠断点可作为后续重算起点，正式 API 禁止修改原锁定身份后强行续算。跨月、前态失效及回放试验见 [独立证据](../audit/site/partial/)，其中 repaired 是设施层隔离重算。实际修订版年度入口的独立缺项短窗见 [API 记录](../audit/site/api/checks.json)。辅助未知案在 450 秒处暂停并恢复，网络台数未知案没有可用热态，未生成有效断点。

## 4　复验和交接

在 REV 运行下列命令。第一条不需权重，仅依赖 Python 标准库，按原始回执重建几何、热容、设备及分支能量，逐窗对照各层结果，并执行五个定向破坏副本测试。第二条验证提交给外部审查工具的七组共 35 窗。第三条在具备原工程时复算 B 兼容轨迹的首个供冷不足事件。

~~~powershell
python -I -S -B -X utf8 tests/site_verify.py
python -I -S -B -X utf8 JointPower_step2_revision_执行包/controls/check_partial.py audit/partial_windows.json
python -B -X utf8 tests/site_shortage.py --reproduce audit/site/shortage/compat750/minimal.json
~~~

顺序重建脚本为 `tests/site_old.py`、`tests/site_fields.py`、`tests/site_partial.py`、执行包的 `check_partial.py`、`tests/site_api.py` 和 `tests/site_verify.py --record`。通过 `tests/runner.py` 依次写入 site_old、site_fields、site_partial、site_control、site_api、site_build 命令回执。改动相关源码或证据后，旧回执不能再作通过依据。

上轮 revision 的初次补测遇到三类测试问题。零照明案例沿用了原热态身份，专业层拒绝，改成每个独立情景先完成输入再初始化。配置探针复制嵌套数组缺失隔离，已改为深复制，避免不同用例互相影响。稳态片段行数不等于真实控制步数，按专业 repeat 累计后确认 5 秒与 1 秒步长分别执行 180 与 900 步。拒绝原因也逐项匹配实际专业诊断。上轮原件保存在同级 revision 的 audit/site/initial_failure.json。本轮设施重测及前置件调整另见[本轮问题记录](../reports/issues.md)。

B 年度不足事件交接给续4时，一并提供 `episodes.csv` 的请求、实际出力、爬坡率、剩余时长和热量差，以及 `minimal.json` 的前态、气象、服务器输入与期望末态。优先检查事件落在 5 秒控制周期最后 1 秒时，剩余时间可用的爬坡增量。不要把 `short_kWhth` 当作入口电量缺失或据此直接判定设备容量不足。
