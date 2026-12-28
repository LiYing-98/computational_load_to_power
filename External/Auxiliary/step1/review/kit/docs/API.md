# 数据与程序接口

## 1. 交付对象

在 `External/Auxiliary/step1/auxiliary.py` 提供独立的纯计算函数。核心只需这个文件，放入任意调用程序都不需要目录外配置。不使用 `aux.py` 作为文件名。研究脚本、参数选择、PSD 对接和绘图与核心计算分开。

```python
def point(*, fixed_kW=None, area_m2=None, q_W_m2=None) -> dict:
    ...

def series(windows, *, fixed_kW=None, area_m2=None, q_W_m2=None) -> dict:
    ...
```

所有输入参数只对当次调用有效。核心函数不接收 IT 负荷、气象、机柜数或运行时刻作为功率驱动量。统一用内置 int、float 的有限值，拒绝布尔值、字符串、不合理的负值、NaN 和无穷值。面积给定时须严格大于 0，功率及密度允许 0。不修改调用者的对象。无效输入抛出 TypeError 或 ValueError 并说明字段，勿静默清洗。防止计算结果溢出或产生非有限数。

## 2. 单点调用规则

先校验所有非 None 参数。以下规则自上而下匹配。允许附加解释字段，输出中数值均为内置数值，未知均用 None。

| 条件 | mode | status | other_aux_kW |
|---|---|---|---|
| fixed_kW 已给定，含 0 | fixed | complete | fixed_kW |
| 固定值未知且面积与系数齐全 | area | complete | area_m2 × q_W_m2 / 1000 |
| 其他合法缺项，包括仅有 q=0 | unknown | partial | None |

```python
import auxiliary as aux
assert aux.point(fixed_kW=0, area_m2=1000, q_W_m2=1)["other_aux_kW"] == 0
assert aux.point(area_m2=2000)["other_aux_kW"] is None
print(aux.point(area_m2=2000, q_W_m2=2.45))  # 人工单元测试，4.9 kW
```

简化输入的上层用法写入 `example.py`。用户若提供固定功率，不必提供面积。否则先查站点与适用范围。仅有可用且适用的推荐系数时，演示如何复用面积并传入该系数；情景系数须由调用方明确选取。没有可用系数时，直接告知缺项。上层保留证据编号、参数用途、单位、投运范围及来源。程序不应要求最终用户输入逐台清单。

## 3. 时序

`windows` 为非空列表，每项为严格包含 `start` 与 `duration_s` 的字典。时间为带 Z 或 ±HH:MM 偏移的 ISO 8601 秒级字符串，如 `2026-01-01T00:00:00+08:00`，拒绝省略秒、小数秒、无时区或非法日期。时长为正整数秒。按绝对时刻连续，左闭右开，可跨日、不同窗长。重复、逆序、缺口、重叠、缺键、多键或非法时长须拒绝整批。未知功率仍需验证时间轴。

返回 `{"rows": [...], "summary": {...}}`。所有窗口使用同一组输入。投运范围发生变化时分段调用。

- rows 逐行保留原时间字符串及秒数，追加单点三字段及 `other_aux_kWh`。窗电量等于窗平均功率乘秒数除以 3600。
- summary 至少包含 `status`、`duration_s` 和 `other_aux_kWh`。时长为总秒数。完整时电量按时长累计，未知时状态为 partial，功率和电量均为空。
- JSON 中未知值写 null，禁止非有限数字。随包合成输入的固定模式在 96 窗内恒定，单个算例无需每 15 分钟重新估参。

## 4. 冻结接口兼容

冻结参照为 LiYing-98/computational_load_to_power 提交 `463e5e2450dd4a1a503fd4b1826075ba4e56d3cd`。优先以项目现有工作树核对当前文件，记录路径、版本、差异。不要回退本地分支，不执行上游研究脚本。参考材料如下。

- [PSD 模型源码](https://github.com/LiYing-98/computational_load_to_power/blob/463e5e2450dd4a1a503fd4b1826075ba4e56d3cd/External/PSD/step1/psd.py) 与 [接口说明](https://github.com/LiYing-98/computational_load_to_power/blob/463e5e2450dd4a1a503fd4b1826075ba4e56d3cd/External/PSD/step1/docs/API.md)。兼容检查仅调用 `psd.point`、`psd.series`。脚本按 LF 统一换行后比对原始 SHA-256，原始字节摘要另记入回执。
- [Cooling v1.0.2 单区模型](https://github.com/LiYing-98/computational_load_to_power/blob/463e5e2450dd4a1a503fd4b1826075ba4e56d3cd/External/Cooling/step1/revision/cooling/model.py) 中 `floor_m2` 为单区面积。确认与投运主机房范围一致后才可复用。`light_W_m2` 与 `other_sensible_kW` 是热负荷相关量，均不能当作 q 或独立电功率。
- [机外 IT 复审目录](https://github.com/LiYing-98/computational_load_to_power/tree/463e5e2450dd4a1a503fd4b1826075ba4e56d3cd/External/IT/step1/revision) 仅核对边界。

同一站点、同一时间窗，只投影以下五列送入 PSD。I 为完整 IT 设备交流输入，C 为制冷整机电输入，禁止传入冷量或 IT 与制冷小计。`other_aux_kW` 覆盖该栏，旧值不能再加一次。

```python
# r 为辅助模块返回的一行，I 和 C 已按同站同窗对齐
psd_row = dict(start=r["start"], duration_s=r["duration_s"],
               it_kW=I, cooling_kW=C, other_aux_kW=r["other_aux_kW"])
```

未知传 None，PSD 只给已知小计，完整中心功率和损耗留空。真实零传 0。读取 `center_kW` 即入口总功率，其中已含 `supply_loss_kW`。实际线路如有不同，报告限制，保持本阶段规划口径。
