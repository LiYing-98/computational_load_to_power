# 独立科研复审入口

**审查对象**　External_Cooling_step1 · 本地程序 1.0.0 · 研究执行版 v1.0 · 待复审。可先看[中文报告](../report.md)、[验收摘要](acceptance.json)和[15 分钟步长复核](../results/limit_01/bounds_15.csv)。所有本地路径相对于成果根目录，原任务包单独存放。

## 1　建议先复算的四个问题

1. **边界是否一致。** 从 [上游记录](upstream.json) 核 14 列、96 窗和 13,151.139919 kWh。复算 P_pair=it_kW＋P_cool_kW。关注风机、电源损耗、照明与配电的计量边界，核查 [缺口案例](../results/local_01/connection.json) 是否禁止发布整日值。
2. **热平衡与校准是否成立。** 审查实际步初温度、12/10 K 温差、净显冷口径和闭式升温。检查 [额定登记](../data/ratings.csv) 与 [比热依据](../results/evidence_01/references.json)。范例回代不能用作预测精度依据。
3. **能否立即限电。** 先看 [首步](../results/ramp_01/first_step.csv) 与 [功率切换](../results/run_01/switching.csv)。按 30 kW 热/s 复算 10% 电上限。C 在 2.5 秒步长出现首步未达。1.25 和 0.625 秒时 B、C 的 5% 档也首步失败。判断实际服务是否允许提前预告、延时或按窗平均须另有合同及设备证据。
4. **预冷改变的是何种指标。** 交叉检查 [事件与恢复](../results/run_01/phase_balance.csv)、[同限额比较](../results/run_01/pre_vs_direct.csv)、[电量差分解](../results/effects_01/electric_effects.csv)。全日差额需含预冷及日末前全部恢复电量。观察期结束、受限后缩短、未恢复须分别判定。

## 2　验收矩阵

下表均为本次实际运行结果。命令退出码均为 0。原包是独立裁判，正式模型、批处理与自测均不读取检查器和答案。[执行环境及退出记录](acceptance.json)与[原包及冻结范围保护记录](protection.json)可交叉核对。

| 项目 | 预期及覆盖 | 实际及偏差 | 原始回执 |
|---|---|---|---|
| 原件和自检 | 摘要和冻结轴一致，定义完整 | 27 项、96 窗、50 定义匹配，未检实现 | [材料](materials.log) |
| 单组件 | 31 个合法和 19 个拒绝 | 50/50，失败 0，绝对 1e-7 或相对 1e-8 | [初检](component_01.json) · [正式](run_01/probe.json) |
| 5 秒配对 | 69,120 步、384 窗、4 策略 | 1,734,968 项通过，绝对 1e-6 或相对 1e-9 | [主日](run_01/day.json) |
| 原包柔性审计 | 273 个唯一键、14 个字段 | 全部匹配，只审汇总与主事件 | [网格](run_01/flex.json) |
| 同程序重跑 | 两个全新目录，逐文件比对 | 45/45 一致，含压缩字节及完成清单，三份原包回执也逐字节相同 | [重复性](repeat.json) · [复跑日志](check_run_02.log) |
| 自有回归 | 几何、物理域、时间轴、续算、控制与恢复 | 37/37，含 60.3 秒、短窗、跨整点、非整步事件和窗内极值 | [逐项日志](tests_01.log) |
| 故障与对照 | 异常保留、禁止补零和裁温 | 29/29 符合预期，包括故意越域、缺冷和晚发截尾 | [断言和输入](../results/faults_01/faults.json) |
| 本地 IT 交接 | 两条完整输入及一条缺口输入 | 完整两路最大差 0 kW，缺口仅前 40 窗 | [回执](../results/local_01/connection.json) |
| 独立复算 | 两档各 273 键、压力 1 键 | 13,675 项通过，最大数值差小于 3.74e-11，按原单位 | [复算](independent_01.json) |
| 逐案回放 | 三类动作含成功与受限 | 每键 17,280 步，7 组均一致 | [命令和实绩](../results/replay_01/checked.csv) · [转折处](../results/replay_01/turning_points.csv) |
| 诊断 | 5 与 2.5 秒全网格，主日再细化两次 | 日量温差通过诊断线，23 个可行判断改变，保留完整失败行 | [变化](../results/run_01/grid_resolution.csv) · [15 分钟补测](../results/limit_01/diagnostic_15.csv) |
| 程序入口 | 简化与详细、单步与逐窗、单键 | 4 段 Python、7 条命令可运行，三份窗表完全相同 | [接口](examples.json) |
| 独立现场精度 | 另需目标机组和机房观测 | 合格非额定点 0，MAE 和相对误差均未估计 | [来源和限制](../data/evidence_review.csv) |

**限制清单**　可执行验收未发现失败项。5 秒网格有 132 个不可行请求，2.5 秒有 155 个，另 1 个网格外压力例失败。共 288 条，按批次分开列在 [constraints.csv](constraints.csv)。这些是物理与控制试验结论。原始表保留成功行与失败行，持续为零时没有虚构实绩。原始缺项及异常判定另见 [faults.csv](../results/faults_01/faults.csv)。

## 3　离线复现

先从复审包进入 `External/Cooling/step1`。以下示例选用新位置 `work`，不更新已交付目录。每个输出名只能使用一次。原始命令中的实际批次号见 [首轮日志](batch_01.log)、[次轮日志](batch_02.log) 和各检查同名日志。

```sh
python -B verify.py
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 examples/call.py
python -B -X utf8 study.py --out work/reproduction
python -B verify.py --compare work/reproduction
python -B -X utf8 independent.py --exports work/reproduction --out work/independent.json
python -B -X utf8 failures.py --out work/faults
python -B -X utf8 evidence.py --out work/evidence
python -B -X utf8 replay_cases.py --exports work/reproduction --out work/replay
python -B -X utf8 diagnose.py --exports work/reproduction --out work/ramp
python -B -X utf8 limit_15.py --exports work/reproduction --out work/limit
python -B -X utf8 explain_balance.py --exports work/reproduction --out work/effects
python -B -X utf8 figures.py --exports work/reproduction --out work/figures
```

`verify.py` 做归档摘要和回执核查，不重新求解。--compare 为严格同环境字节比较，Python 版本、压缩库或换行转换变化可能导致摘要变化。使用原始 ZIP 解压可保留换行。跨环境复核请同时使用下列数值审计，勿用摘要差异推断物理误差。`independent.py` 使用储热状态和解析平衡前缀，单独从冻结输入重建全部 5 秒与 2.5 秒请求，仅适用于指定标准配置。

[单键表](../results/replay_01/checked.csv) 给出全部七条命令。新增回放的压缩文件是当次实际计算的 A 与策略轨迹，读取见 [API](../API.md)。例如下列两条分别复现温带首限及首步爬坡冲突。

```sh
python -B run.py --template demo --replay C1 B 0.10 60 --out work/thermal
python -B run.py --template demo --refine --replay C1 C 0.10 15 --out work/ramp_conflict
```

## 4　另备原件时的核验

只有下列连接试验需要 IT 仓库。默认只读相邻的 `External/IT/step1`。已提供 [联调输出](../results/local_01/connection.json)，没有将 IT 实现带入复审包。若另有原目录，可执行 `python -B -X utf8 connect.py --out work/local`。

原包检查器版本和原始 ZIP 摘要分别见 [protection.json](protection.json)、[upstream.json](upstream.json)。从成果根目录取得绝对路径后转到原件的 step1 目录。示例适用 PowerShell，`$Kit` 应指向含 check_all.py 的解压原件目录，原件只读。正式回执保存在 [首轮](check_run_01.log)、[次轮](check_run_02.log)。两轮分别使用 results/run_01、results/run_02 和 review/run_01、review/run_02。

```powershell
$Module = (Get-Location).Path
Push-Location -LiteralPath $Kit
try {
    python -B -X utf8 check_all.py
    python -B -X utf8 check_all.py --adapter "$Module/adapter.py" --exports "$Module/results/run_01" --out "$Module/work/kit_review"
} finally {
    Pop-Location
}
```

`check_all.py` 顺次执行 kit、probe 自检、组件适配、day、flex。验收脚本不随成果分发。复核同一导出时可按 [run_02 组件](run_02/probe.json)、[run_02 主日](run_02/day.json)、[run_02 网格](run_02/flex.json) 中记录的适配器及导出哈希定位。

## 5　交付边界与变更

- 冻结模型保持只读。原有开发分支存在预先未提交的变更，执行前后 Git 已跟踪状态摘要一致。核验了 1,155 个上游及历史资料文件，范围见 [保护记录](protection.json)。没有切换分支、回退、提交、推送或修改上游。
- 本阶段仅新增单区热工、设备与控制、时序对齐和离线柔性计算。未改预测界面。代码和输入映射见 [变更清单](changes.md)。八张 SVG 及底表说明见 [图件索引](../figures/README.md)。
- [SHA256SUMS.txt](SHA256SUMS.txt) 路径从成果根目录起算。清单不含自身、ZIP 和交付后读回记录。复审包收录完整 run_01，另附第二轮同一结果的全部回执及哈希。没有携带原执行包、无关工作区文件、私有路径、临时渲染或缓存。
- 对网页端可直接提供整份独立科研复审 ZIP。建议先读本页与报告，再运行独立程序审查物理与计量假设。需要复验原包时，单独提供原始研究执行包。
