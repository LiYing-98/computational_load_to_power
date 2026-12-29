# 制冷 Step 1 v1.0.2 只读回放

标准日 A、B、C 均完整覆盖 24 小时。与本地 [第 4 批结果](../step1/revision/results/run_04/) 的 51,840 条原生步、288 个刻钟窗和 3 行策略指标逐字段相符。逐步功率、窗均功率和各窗末温的最大绝对差均为 0。五项动作试验通过，其中两项零动作全过程与独立 A 一致。

另用 Step 2 两种策略禁用 FC 后分别重算三轨。两次各对照 51,840 个 5 秒步和 288 个刻钟窗。制冷窗均功率最大绝对差为 2.84×10⁻¹⁴ kW，窗末温差为 0。跨模式传态与全年独立复算另行验收。以下功率、电量均限合成情景，电侧小计只含完整 IT 交流输入与制冷整机用电。只有原版严格回放中的可行请求有合格调节量，不能据此承诺现场容量。

## 版本与实际接口

使用过往发布时保留的本地 Git 对象，按任务书给出的提交号核对，不依赖在线分支当前指向。对每个目标文件运行等价于 `git ls-tree -r <提交号> -- <仓库相对路径>` 与 `git hash-object --no-filters <本地文件>` 的逐字节核对。提交、对象库、逐文件 Git blob 标识与判定见[版本证据](review/upstream.json)。核对范围限表内文件，没有切换版本、重跑联合业务或修改调用方。

| 核对对象 | 本地文件与发布文本、代码、数据的比对结果 |
|---|---|
| [Cooling 466652b](https://github.com/LiYing-98/computational_load_to_power/tree/466652b3e2d18ebb42453099a380461c6457c90d/External/Cooling/step1/revision) | 24 项逐字节一致。含 API、参数、修订报告、示例、时序源、模型包、单元测试和第 4 批对照表 |
| [JointPower 9945bdf](https://github.com/LiYing-98/computational_load_to_power/blob/9945bdfded764e3910944d83623a4272ef364c8f/JointPower/step1/facility.py#L67-L106) | 原版 facility.py 和 study.py 均一致。R1a 的 facility.py 与原版一致 |
| [本地另存的 R1a、R1b 发布版本 d6d05cc](https://github.com/LiYing-98/computational_load_to_power/tree/d6d05cc2a2bb8415f1a3cfd49d70b430d49e51c8/JointPower/step1/revision) | R1a 的 facility.py、study.py 和 R1b 的 jp_site.py、planning.py 及接口说明一致。README 有三处发布说明差异，涉及复审链接、auxiliary.json 命名映射及本机路径脱敏，调用代码相同 |

原版 [facility.py](../../../JointPower/step1/facility.py) 和 [R1a](../../../JointPower/step1/revision/r1a/facility.py) 的 `predict` 执行 `preflight`，按 96 个自然刻钟预检站点、气温和时间。独立进程中的 `_worker` 调 `_thermal` 完成 `cooling.align → simulate → summarize → windows`。天气超出 DX 室外域时，旧预检会在调用模型前拒绝。

R1b 的 [planning.py](../../../JointPower/step1/revision/planning.py) 第 107、63 行构造并调用 [jp_site.Site](../../../JointPower/step1/revision/jp_site.py)，按真实事件和气象边界分段。第 178 行执行 `cooling.step(state_in, env, {}, dt, self.model)`。它限定 UTC+08:00 单自然日、DX_DAY_V1、A 策略，传递 T_C 和 Q_prev_kW，先按 15～45℃ 拦截气温，遇缺口清空热状态。这三条旧路径均指定 `External/Cooling/step1/revision` v1.0.2。续6接入 Step 2 时，应更新预检和调用绑定，保留 IT、气象及断点校验，将冷源域交给双工况判据，并跨日传回完整状态。只替换函数名会使合法的冬季 FC 在入口处被拦截。

## 从原始输入运行

在 `External/Cooling/step2/` 使用独立解释器。首次生成且目录尚不存在时运行第一行。已有本批结果时仅运行第二行，新证据将写入 `review/legacy_01/repeat_01/` 或下一空号，原证据保留。

```sh
python -I -B -X utf8 legacy.py
python -I -B -X utf8 legacy.py --repeat
```

本批为 Windows CPython 3.12.14。原[二次专项修正报告](../step1/revision/review/v102/report.md)记载使用 CPython 3.12.16。两次计算的版本按各自证据记录。[回放脚本](legacy.py)只导入 `../step1/revision/cooling`，检查实际模块位置和版本号，禁写字节码，未调用旧版批量写入程序。18 个上游文件的 SHA-256 在运行前后一致，详见[验收摘要](review/legacy_01/summary.json)。复现需要完整的本地 `step1/revision/`，含第 4 批的 `trace.csv`、`windows.csv`、`metrics.csv`。摘要中的检查路径均相对于该上游目录。

读取 [demo 配置](../step1/revision/configs/demo.json)引用的[模型参数](../step1/revision/examples/day.json)、[动作表](../step1/revision/examples/modes.json)、[IT 输入](../step1/revision/data/it_day.csv)和[天气](../step1/revision/data/weather.csv)。用 `load_case(template="demo")` 和 `paired` 重跑三轨，输出[逐窗记录](review/legacy_01/windows.csv)和[事件指标](review/legacy_01/metrics.csv)。原文件只用作生成结果后的核对对象，未参与决策。

比较采用未舍入值。模式、窗号、状态及时间精确匹配。数值容差取 10⁻⁶ 绝对差与 10⁻⁹ 相对差中较宽者。任务书 A 日展示电量另用 10⁻⁵ kWh 绝对差。摘要 `vs_run_04` 保留各字段最大绝对差、首个差异和最多 10 项超差样本，`boundaries` 保存事件前后原始段、发令前最大差和严格判定。出现异常时写入错误并返回非零退出码。

## 标准日及动作定义

起点为 2026 年 1 月 1 日 00:00，UTC+8。每个输入窗 900 秒，内部 5 秒更新一次。每轨均为 17,280 步、96 窗。室温和目标初值均为 24℃，前冷量按首步平衡，等效热容 30,150 kJ/K，回正时间 180 秒，爬坡上限 30 kW 热/秒。三轨 IT 均为 13,151.139919 kWh。A 的三项电量与任务书展示值相比最大绝对差为 2.60×10⁻⁷ kWh。

| 轨迹 | 制冷电量 kWh | IT 与制冷小计 kWh | 室温范围 ℃ | 末温 ℃ |
|---|---:|---:|---:|---:|
| A 常规 | 2,992.580776 | 16,143.720695 | 24.000000～24.000000 | 24.000000 |
| B 限电 | 2,991.273328 | 16,142.413247 | 24.000000～25.335743 | 24.000000 |
| C 预冷加限电 | 3,000.148637 | 16,151.288556 | 22.500000～24.793316 | 24.000000 |

复核 Step 2 的 DX 轨迹时，用同一组 IT、气温与日射先独立算 A。B、C 在 [50,400, 51,300) 秒将制冷电上限设为 A 同一原生步电功率的 90%。C 另在 [46,800, 50,400) 秒将目标降到 22.5℃，随后恢复 24℃。全程传递末温及实际移热量。按 `mode,slot,start` 对齐，检查 `duration_s`、`P_cool_kW`、`P_pair_kW`、`T_end_C`、`in_band` 及电量。此处 `mode` 指 A/B/C 策略，三轨冷源均为 DX。C 事件少用 4.910937 kWh，准备阶段多用 11.004884 kWh，恢复阶段多用 1.473914 kWh，日净增 7.567861 kWh。

## 步内发令与零动作

按[上游测试](../step1/revision/tests/test_real_edges.py)构造额外阶跃，前 60 秒 IT 500 kW，随后 3,600 秒 IT 700 kW，室外 35℃，无日射，冷量上限 800 kW 热。直接调用严格 `replay`。回放脚本独立求两条时钟在整数微秒上的区间交集，按保持功率积分，在交点内插温度，核对整段共同历史。五例发令前的电功率、热负荷、移热量、温度与累计能量差均为零。

| 试验 | 实际判定 |
|---|---|
| 原日第 50,400.1 秒限电 10%，持续 900 秒 | 合格削减 15.043098 kW，第 51,300.1 秒解除 |
| 阶跃第 61 秒限电 10% | 第 61 秒识别爬坡冲突，第 65 秒撤令，合格量为空 |
| 阶跃第 60 秒请求削减 0%，持续 3 秒 | 全过程与 A 一致，合格量为空，持续下界 0 秒 |
| 阶跃第 61 秒同目标 24℃ 预冷，持续 3 秒 | 全过程与 A 一致，合格量为空，持续下界 0 秒 |
| 阶跃第 60 秒请求削减 5%，持续 3 秒 | 合格削减 8.3379375 kW，覆盖 3 秒 |

第 61 秒的冲突是预期负例。第 60 秒已耗尽本原生步的升降额度，发令不得改写已过去的 1 秒。零请求和同目标预冷保留空值与零持续下界，正请求对照验证真实响应仍能识别。

## Step 2 的 DX 单工况回归

有上游回放证据后，在同一目录执行下列命令。已有 `review/dx_01/` 时仅运行第二行。新结果进入该目录下下一空号的 repeat 子目录。

首批完成后，Step 2 源码有更新。已按更新后的配置校验与模型代码[重跑验收](review/dx_01/repeat_01/summary.json)，实核记录中的源码与输入摘要，结果通过。[重跑窗口表](review/dx_01/repeat_01/windows.csv)与首批逐字节一致。

```sh
python -B -X utf8 dx_compare.py
python -B -X utf8 dx_compare.py --repeat
```

[对照程序](dx_compare.py)以[年度配置](data/year_2026_01/annual_case.json)的机房、热容、DX 与控制参数逐项对照原日，内存中禁用 FC，改用原日站点、时间和驱动，分别按 fixed 和 capacity 调用 Step 2。电上限来自各自新算的 A，该事件窗的 A 子步恒定。对每个重复段先确认步首末温及进出热流完全相同，才还原为 5 秒步与上游第 4 批逐步核对。原始步的制冷功率、移热量、请求、效率、设定值、限额、温度、约束状态及时间等所检字段完全相符。新轨迹全程均为 DX，无切换、无保护接替。

两个策略的[摘要](review/dx_01/summary.json)与[逐窗数据](review/dx_01/windows.csv)显示，首次非零差出现在 A 的第 0 窗。原版先积分再换回 IT 均功率得到 528.7576290496853 kW，新版直接用保持输入 528.7576290496852 kW。窗内积分与稳态段合并的浮点运算顺序有别，窗均小计功率最大差为 2.27×10⁻¹³ kW，窗末温、窗内最高与最低温差均为零，所有判据通过。本节覆盖标准日对齐动作。前节的严格容量属于旧版判据，不向 Step 2 引入容量承诺。
