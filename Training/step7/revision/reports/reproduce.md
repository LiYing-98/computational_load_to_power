# 复现、版本差异与独立复核说明

## 输入与运行

单独使用原型见[接口](interface.md)。重建研究表图和复跑原测试需本次专项执行包解压目录 K、含原 Step7 审查 ZIP 与 Step1 原表的仓库 REPO。本机从指定 ZIP 解压后先读 START_HERE.md，按正式任务书及 ALERT、GPU、HISTORY、SOURCES 执行。原执行包只用作数据、脚本和回归来源。

在 revision 根目录运行下面的 PowerShell 示例。仅需把 K 改为外部解压目录，若审查包单独解压，另指定 REPO。使用装有研究绘图库的 Python 3.12，保留断言。W、NEW 事前均不存在，位于仓库外且相互独立。执行各步后如有异常须先保存回执并定位，不复用输出目录。

```powershell
$K = (Resolve-Path (Join-Path $HOME 'step7r-kit')).Path
$REPO = (Resolve-Path '../../..').Path
$J = (Get-Location).Path
$P = 'python'
$W = Join-Path ([IO.Path]::GetTempPath()) ('step7-fixed-' + [guid]::NewGuid())
$NEW = Join-Path ([IO.Path]::GetTempPath()) ('step7-run-' + [guid]::NewGuid())
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
git -C "$REPO" status --short
& $P -B "$K/tools/prepare.py" --repo "$REPO" --work "$W"
& $P -B "$W/prior/tools/check.py" --self-test
& $P -B "$K/tools/check_gpu.py" --self-test
& $P -B "$K/tools/check_history.py" --self-test
& $P -B "$J/src/rebuild.py" --work "$W" --kit "$K" --repo "$REPO" --out "$NEW" --compare --acceptance
& $P -B "$K/tools/prepare.py" --repo "$REPO" --work "$W" --finish
git -C "$REPO" status --short
```

其中 rebuild.py 一条命令完成表图重建、数值初筛、字节对比和回归。去掉 --acceptance 可只重建并筛查。没有 Step1 原表时可去掉 --repo，以卡通道索引替代，来源证据会降级。跨环境若图像、字体或元数据不一致，应保留 comparison.csv 的差异，另作数值复核。去掉 --compare 只生成结果，不能据此声称字节一致。

本机 Windows 11 AMD64、Python 3.12.14，研究环境 Matplotlib 3.11.1、NumPy 2.3.4、Pillow 12.3.0、FreeType 2.14.3，使用 Microsoft YaHei。见[环境与字库](../audit/redraw/environment.json)、[新增图](../audit/new_graph_fonts.csv)和[历史专题图](../audit/hist_graphics.json)。原型及包内验收器只用标准库。未联网调度硬件。

## 复算链

|程序|输入与独立性|复现产物|
|---|---|---|
|[build_engine.py](../src/build_engine.py)|核对基准 272 件，将保留项和本轮四个模块装到新目录。run 增版本和异常入口，flow 按作业应用情景，ledger 分窗积分和告警，gpu_limits 新增来源、值域和逐段留痕。原 core、legacy、plan、schedule 未改|NEW/runtime 与[16 项变更清单](../audit/runtime_files.csv)|
|[units.py](../src/units.py)|Step1 原表逐行对索引。按单卡、单机、同组台数核对各单位。SD 分块值已含四卡|card 系列表、configuration、power_units|
|[budget.py](../src/budget.py)|由原 shift_1800 日程与模板独立积分，再用逐秒前缀和核对。另按原 W4 构造三块限值例|shift 系列表、cap_blocks、三幅图及两份错峰输入|
|[history.py](../src/history.py)、[hist_charts.py](../src/hist_charts.py)|锁定预测事件、原掩码与同窗观测。先作轨迹，再评分。保存[明细摘要](../audit/hist_detail_sha256.json)后再核原主表|hist 系列表、四图、25 项历史取数|
|[cross.py](../src/cross.py)|另取原 independent_folds、Step4 模板、Step5 掩码和 Step6 host_q。直接沿有效区间切分相位并对同窗逐机值求平均，未调用修订原型或主路评分|[514 条对照](../audit/cross_cells.csv)及[独立汇总](../audit/cross_values.csv)。其中 54 条取消组的额外年龄移动只在此留存|
|[reconcile.py](../src/reconcile.py)|按 run_id、method、age_s、start_us 核对有效微秒和功率。按证据与行键重新筛选聚合，核对 25 项历史和 5 项错峰，再读复审诊断表|[460 行绝对差](../audit/paired_cross.csv)，预测 K 最大差 4.9×10⁻¹³ W。[行键检查](../audit/key_check.csv)含主算、按键、另一算法三列。[外部对照前摘要](../audit/before_inspection.json)|
|[redraw.py](../src/redraw.py)|固定九份图源，另验点位、轴和字体。上轮 Linux 记录、本机原版 121 项复演和修订版重绘分开|[原版复跑命令和逐图记录](redraw.md)。原版 Windows 回执及初次绘图记录为过程证据|
|[exercise.py](../src/exercise.py)|空目录运行标准输入与导出两种方式。含精确等号和两侧、M0 至 M3、缺项、回退、异常输入、条件交叉|[35 题](../tests/boundary.csv)及[原始请求响应](../tests/boundary_raw.json)，其中 17 题另核导出与无导出响应一致|
|[collect.py](../src/collect.py)|读取正式回执，重新以物理机和重叠秒估算约束下界。对账日程响应和各导出表摘要|NEW/receipts，对应[正式回执](../tests/official/)|

NEW/product 下为本轮生成的 results、figures、examples、tests 及部分 audit。其余登记、文字报告、原始许可、初次失败与审图记录均保留过程版本。每次验收读取[锁定版本](../audit/kit.sha256)中的工具。三项[比较器自检](../tests/self_checks.json)不计为程序验收。

## 正式验收与失败定位

如需单独测试交付版，在上面的 prepare 后、finish 前可运行以下命令。每次使用新的 TEST 目录。负对照只对原版启用。年度大表由原归档各计划重建，不在 ZIP 重复存储。

```powershell
$TEST = Join-Path ([IO.Path]::GetTempPath()) ('step7-test-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $TEST | Out-Null
$ENTRY = Join-Path $J 'prototype/run.py'
& $P -B "$K/tools/check_alert.py" --entry "$W/base/prototype/run.py" --out "$TEST/old_alert" --baseline
& $P -B "$K/tools/regress.py" --work "$W" --entry "$ENTRY" --out "$TEST/regression" --annual
& $P -B "$K/tools/check_alert.py" --entry "$ENTRY" --out "$TEST/alerts"
& $P -B "$K/tools/check_gpu.py" --entry "$ENTRY" --out "$TEST/gpu"
& $P -B "$K/tools/check_history.py" --file "$J/audit/landmarks.csv" --out "$TEST/history"
& $P -B "$J/src/collect.py" --source "$TEST" --out "$TEST/receipts"
```

原始执行目录保留完整回执。交付副本中命令仅留文件名、参数和返回码。tests/official 下的 gzip 文件解压后为 JSON，键为相对路径，值为保留换行的 UTF-8 文本。old_alert、alerts 和 gpu 可查看请求、期望、输出或导出明细。另保留原 39 题和 21 份日程的响应。年度原始导出文件按 [cal_run](../tests/official/cal_run.json) 核摘要，[逐尺度核对](../tests/official/cal_verify.csv)给出行数和最大差。全部数值检验中的小数对照阈值只用于比较两种表示，判限不使用误差带。

### 告警案例的分歧

- A2 两类皆超，A7 到 A9 见主报告。A3 保留部分期间内已证的事件违规，A4 的首尾残段不构成完整刻钟。A6 同台事件违规，错开后的完整刻钟单机通过。C10、C11、C19 分别控制完整、部分、全缺交流条件。
- C12 单台已知半窗折全窗 1405.596 W，超过 1300 W。C13 两台交替各占半窗，下界各 1405.596 W，不能认定某台刻钟超过 2200 W，事件则可单独证明。C14 两台同期已达 5622.383 W，超 5000 W 批限，另有一台未知，单机仍未决。
- C15 首刻钟超限，整点小时下界 702.798 W，不能跨尺度传递。C16 各完整窗均可证明。C17 给确认部署的两台各计 40 W 预留，批下界 2891.192 W，单机下界最大 2851.192 W。缺 N 的机器只贡献适用预留，预留不进入电量。C18 首整点小时 2108.394 W 不足以证明超出 2300 W，第二个滚动小时 2811.192 W 已超。

### 过程记录

1. 原版 10 例失败及其差异详见[负对照](../tests/official/old_alert_result.json)。正式修订版未用负对照模式。新旧响应的完整电量、峰值及缺项状态在相同原请求上复核。核[两次专项输出](../audit/engine_repeat.csv)时包括空标准错误文件。
2. 开发时，单跑补测缺少错峰表，改由 budget 先生成。其后记录导出行时重复写入 case_id，改为核对原导出键。首次历史画图补齐年龄选项，按实际范围调整坐标轴。均未改试题、原始参数、样本或判据。
3. 故障夹具仅改临时副本，主动更新副本摘要以隔离数值校验。初版对负值和 NaN 均拒绝，但后者只返回解析器错误。[初版回执](../tests/precheck/boundary.csv)与[改后回执](../tests/boundary.csv)均保存。最终版在核实表摘要后先核 GPU 源值，异常统一给出 GPU_DATA_INVALID、源表、行及字段，计算形成的异常另在事件端检查。补测相应增加断言。正常参数和数值均未变。
4. 交付版从本地入口及新目录重建入口各跑正式套件，[回执比较](../audit/receipt_repeat.csv)不忽略不同的输出。程序与参数的版本分开，approved 和 verified 未置真。查[输入与改动](../audit/workspace.json)、[固定件结束核验](../audit/finish.json)和[许可](../audit/provenance.md)。

## 校验交付包

本地 review/files.csv 按 revision 相对路径列字节和 SHA-256。SHA256SUMS 列审查包与清单摘要，使用相同目录下的文件名。解压后可用 `python -B src/package.py --check 路径` 复核，路径指外部含 ZIP 和两份清单的原 review 目录。验证只读，不要求解压目录名固定。
