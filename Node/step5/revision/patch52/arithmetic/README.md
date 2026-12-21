# B2 核算补丁复核

F05、F06 和 S04 的核算部分全部采用合成输入。每个输入分别经过底层 `ledger5.account`、字典 `lookup.ask`、实际编码再读回的 CSV `lookup.batch`。合法值只能是条件情景，三个入口对非法情景均不返回整机 W。单查和批查还核对状态、拒绝原因、规模功率与电量以及正式使用权限。

| 本地独立检查 | 修正前通过 | 修正后通过 | 其中合法 / 需拒绝 |
|---|---:|---:|---:|
| F05 与 GPU 契约 | 24 / 46 | 46 / 46 | 14 / 32 |
| F06 与基准分解 | 27 / 38 | 38 / 38 | 20 / 18 |
| 合计 | 51 / 84 | 84 / 84 | 34 / 50 |

[原版逐例结果](before.csv)与[补丁逐例结果](after.csv)逐行核对了输入相同。原版 33 个差异中，28 个给出了错误情景值，2 个拒绝了合法情景，另有 3 个已挡住非法输入但没有指出预期的具体原因。其中可选的外部预测键交叉校验属于新增接口能力。上述差异按测试断言计数，不能再与随包 9 项反例相加。

## F05　把外部预测绑定到同一组物理卡

原代码核对候选、卡数、功率及训练支持，但未对照外部返回中显式附带的物理身份。于是另一个主机的 g2、g3 可冒充本机的 g0、g1。修正后按 `ratio_scope` 选择实装或参与卡清单，校验去重后的物理 ID 集合，顺序任意。主机、部署、目标和参考窗、时长、作用域、契约、功率及引用键均有单字段对照。原例从三个 830 W 改为三个空值。同窗 k=1 而 ρ=0.6 的原例从 930 W 改为拒绝。同窗的真实参考点定义 ρ=1 或省略、k=1，仍得到合成的 930 W。

冻结 GPU 模块没有被更改或调用。其预测输出为候选、预测比、可空的预测 W、支持状态、警告及迁移验证状态。5.1 已由外部传入 `api.prediction_key`、`gpu_count`、`regime` 和需要时的 `relative_request_load`。5.2 沿用该方式，保留原正控。原输出没有记录的设备定位由调用方基于可回查的实验映射提供，分子、分母与物理清单须一致。若 `api` 还带有下列定位信息，必须和对应声明逐项一致。

- `host_id`、`deployment_id`、`gpu_ids`、`ratio_scope`、`ratio_contract`、`ratio_definition`。
- `window_id` 或 `target_window_id`、`reference_window_id`、`duration_s`、`reference_duration_s`、`unit`、`statistic`。
- `reference_reading_key`、`reference_W` 或 `measured_reference_power_W`。还可在 `components.prediction_key` 提供独立的预测定位键，与 `api.prediction_key` 交叉核对。

未经约定的附加映射字段应先在调用端明确含义，不做猜测。当前冻结接口若给出迁移验证状态，仍须为 `not_yet_validated`。程序不检查外部档案真实性，缺独立预测键时也不能另行证明该键所指档案的来源。该限制与原情景用途一致，不产生规划许可。

参考 500 W、B 为 360 W 时，k=0.8 的全卡和参与组路径分别为 760、830 W。参与组只补一次闲卡 30 W 与 40 W。k=2 时仍得 1,360、1,430 W。变负荷仅要求 0 < ρ < 1，功率比 k 允许超过 1。

## F06　每个分项必须能独立承担下降量

原代码在未知 C、R 基准分配时仅检查合计功率，另一项等额上升会掩盖不可能的下降。令 C 的基准下限为 max(0, −ΔC)，R 的基准下限为 max(0, −ΔR)。两项下限之和不得超过 B。满足此式时，剩余额度可在两项间分配，因此该条件也是充分的。

`Bb` 直给和 `Nb−Gb` 推导使用同一判定。若提供一项基准则推出另一项，提供两项时先核对闭合，再以实际分配检验目标态。未知分配时仅给合计，Ct、Rt、Rb 留空。输入数值按其十进制表示做精确有理运算，避免把 0.3−0.1−0.2 当成负数。没有给可行性条件增加容差，超界 10⁻¹⁰ W 的反例仍拒绝。原有基准分项闭合容差保留为 10⁻⁹ W。

B 为 100 W，ΔC、ΔR 为 −300、+300 W 时，原来的三个 570 W 均清空。同一基准改为 −100、+100 W 后，三个入口仍为 570 W。两项同时下降至合计零时，整机保留 GPU 的 470 W。

## 命令与复算

独立小测使用 Python 3.12.14。运行前将 5.1 的 `src`、`tests`、`measurement_plan` 和 `lookup.py` 复制到临时目录中的 Node/step5，仅补入[新增测试](../../../tests/test_arithmetic52.py)。先记录[原版回执](before.json)，再修正[核算实现](../../../src/account5r.py)，以同一测试在修订副本记录[局部修订回执](after.json)。回执中的散列对应当次执行版本，整包验收另见上级目录。逐例命令只写标准输出，由外层保存为 UTF-8 BOM、LF 换行的 CSV。

| 从 Node/step5 执行 | 退出码 | 结果 |
|---|---|---|
| `python -B -X utf8 tests/test_arithmetic52.py --evidence` | 原版 1，补丁 0 | 84 例 |
| `python -B -X utf8 -m unittest discover -s tests -p test_arithmetic52.py -v` | 0 | 2 个方法 |
| `python -B -X utf8 -m unittest discover -s tests -p test_ledger.py -v` | 0 | 1 个原方法 |
| `python -B -X utf8 -m unittest discover -s tests -p test_account5r.py -v` | 0 | 4 个原方法 |

原方法会生成测试明细，故在另一个补齐 `examples`、`parameters`、`scope` 的临时副本运行。复算生成的 `revision/tests/account/` 下 gpu.csv、ratio.json、scaling.csv 及 `tests/ledger_results.csv` 均与 5.1 版逐字节相同。

## 补充穷举

以下只读代码在 Node/step5 下由 `python -B -X utf8 -` 执行，退出 0。对整数基准逐一枚举全部整数分配，独立检验是否有可行解。下限和上限都为整数，故可行实数区间非空时必含整数。两条基准路径共 31,768 次，13,644 次允许，18,124 次拒绝。四张卡的所有有序二元组及全排列共 36 次，26 次允许，10 次拒绝。未计入上表的 84 个子例。

```python
import sys
from itertools import permutations, product
sys.path[:0] = ['tests', 'src']
from test_account5r import account, api_result

n, a = 0, 0
for b, dc, dr in product(range(8), range(-9, 10), range(-9, 10)):
    feasible = [c for c in range(b+1) if c+dc >= 0 and b-c+dr >= 0]
    for base in (dict(Bb=b), dict(Nb=100+b, Gb=100)):
        d = dict(base, Gt=100, dC=dc, dR=dr)
        for c in [None, *range(b+1)]:
            ok = bool(feasible) if c is None else c in feasible
            result = account(d if c is None else dict(d, Cb=c))
            assert result['accepted'] is ok
            assert result['Nt'] == (100+b+dc+dr if ok else None)
            if c is None:
                assert result['Ct'] is result['Rt'] is None
            elif ok:
                assert result['Ct'] == c+dc and result['Rt'] == b-c+dr
            n += 1
            a += ok
print('B / N-G', n, a, n-a)

n, a = 0, 0
for scope in ('active', 'all'):
    d = api_result(scope)
    group = set(d['numerator']['gpu_ids'])
    for ids in permutations(d['physical_gpu_ids'], len(group)):
        d['api']['gpu_ids'] = list(ids)
        ok = set(ids) == group
        result = account(d)
        assert result['accepted'] is ok
        assert result['Nt'] == ((830 if scope == 'active' else 760) if ok else None)
        n += 1
        a += ok
print('GPU', n, a, n-a)
```
