# External_PSD_step1 接口约定

## 1. 可独立调用的入口

在成果目录下提供 `psd.py` 或 `psd/__init__.py` 二选一。将成果目录加入 Python 导入路径后即可执行 `import psd`。建议注明 `__version__`。不得在导入时运行研究脚本、加载其他研究阶段或读写结果文件。

```python
def point(it_kW, cooling_kW, other_aux_kW, *, eta_IT=0.95, eta_nonIT=0.98) -> dict:
    ...

def series(rows, *, eta_IT=0.95, eta_nonIT=0.98) -> dict:
    ...
```

三项都是负荷用电端的有功功率。计算不依赖数据来自手工输入、外部程序或电表。参数在一次调用内固定，覆盖参数只影响当次调用。默认值为情景假设。

| 输入 | 合法类型与数值 |
|---|---|
| `it_kW`、`cooling_kW`、`other_aux_kW` | 非负、有限的 Python `int` 或 `float`，或显式 `None` 表示未知。每项都必须传入。 |
| `eta_IT`、`eta_nonIT` | 有限实数，`0 < eta <= 1`。类型限 `int` 或 `float`。省略采用默认，显式 `None`、0、95 等均拒绝。 |
| `rows` | 非空列表，按时间升序，每项为一个字典，且仅含下文五个键。 |

布尔值、数字字符串、空字符串、NaN 及无穷值均不得作为数值。即使相应支路负荷为零或未知，仍须检验效率。非法数据以 `ValueError` 或 `TypeError` 拒绝，说明字段及原因。不得截断、改写输入或返回伪造的完整结果。

## 2. 单点结果

`point` 返回普通字典，必须含下列各键。允许补充字段。结果用内置数值类型，缺项用 `None`。导出 JSON 时对应 `null`。

| 字段 | 规则 |
|---|---|
| `status` | 三项全给为 `complete`，否则为 `partial`。 |
| `missing_fields` | 按 IT、制冷、辅助的顺序列出缺失的输入字段名。完整时为 `[]`。 |
| `center_kW`、`supply_loss_kW` | 入口总功率和其中的供配电损耗，单位 kW。任一负荷未知，两者都留空。 |
| `supply_efficiency` | 三项末端功率和除以入口功率。部分可算或入口为零时留空。 |
| `it_supply_loss_kW`、`cooling_supply_loss_kW`、`aux_supply_loss_kW` | 每个已知分项按所属路径求损耗，该分项未知时留空。 |
| `known_center_kW`、`known_supply_loss_kW` | 仅对已知分项求入口小计和损耗小计。完整时等于两项核心输出，全部未知时两项均为空。已知项全为零时两项均为零。 |

以下例子只展示需核对的字段。

```python
import math
import psd

p = psd.point(950, 180, 16)
assert math.isclose(p["center_kW"], 1200)
assert math.isclose(p["supply_loss_kW"], 54)
assert math.isclose(p["supply_efficiency"], 0.955)

a = psd.point(950, 180, None)
b = psd.point(950, 180, 0)
assert a["missing_fields"] == ["other_aux_kW"]
assert a["center_kW"] is None and a["supply_loss_kW"] is None
assert math.isclose(a["known_center_kW"], b["center_kW"])
assert b["status"] == "complete"
```

## 3. 时序窗口及汇总

每行输入含 `start`、`duration_s`、`it_kW`、`cooling_kW`、`other_aux_kW`。时间起点为带 UTC 偏移量的 ISO 8601 秒级字符串，如 `2026-01-01T00:00:00+08:00`。时长为正整数秒，不接受浮点数或布尔值。窗口左闭右开，允许不等长和跨日。下一窗口起点须恰好等于上一窗口终点。

重复、乱序、重叠、断档、非法日期、无时区、缺键、多键、非法负荷等均拒绝整批输入。需要表达已知时段内负荷缺失时应保留该行并传 `None`。请勿自动排序、填零、插值或向前填充。

`series` 返回 `{"rows": [...], "summary": {...}}`。

- `rows` 按原顺序保留每行的全部输入字段及原值，追加 `point` 的全部输出，以及 `center_kWh` 和 `supply_loss_kWh`。功率是该窗平均值，电量为相应功率乘 `duration_s / 3600`。缺项窗两项电量留空，其他窗口照常计算。
- `summary` 按下表输出。全期效率按末端总电量除以入口总电量计算。不得把各窗效率作算术平均。

| 汇总字段 | 规则 |
|---|---|
| `status` | 所有窗口完整才为 `complete`，否则为 `partial`。 |
| `row_count`、`complete_windows` | 总窗数和完整窗数。全零窗也是完整窗。 |
| `duration_s`、`covered_duration_s` | 全期总秒数、完整窗口累计秒数。 |
| `center_kWh`、`supply_loss_kWh` | 所有窗口完整时为全期两项电量，否则均为空。 |
| `supply_efficiency` | 全期完整且入口总电量大于零时才有数值。 |
| `complete_center_kWh`、`complete_supply_loss_kWh` | 只累计完整窗。没有任何完整窗时留空，完整窗均为零时返回零。 |

## 4. 适配层与模型分离

读 CSV 时先校验列数，时长转为整数，非空负荷转为数值，仅将负荷列空单元格转为 `None`。输入适配层负责确认单位、计量点与时间对齐，若外部项目使用 W，先除以 1000 并注明转换。输入不得同时包含 IT、制冷分项和二者的小计。若外部数据有其他业务列，适配层先显式选列再向核心传参。

本阶段不加入服务器台数、任务类型、室外温度、COP、机房面积等上游模型变量。外部程序可以在以后把三项预测结果按同一时间窗传入本模块。
