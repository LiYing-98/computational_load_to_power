# 复现与移交说明

本目录保留外部执行包验收回执、独立复跑的步骤与差异、运行依赖与正式清单。送审稿只读。复跑写入新目录，原版、当前工作树及本轮已归档回执均不作为临时输出。

## 1　按用途选择材料

| 目的 | 需要的材料 | 入口 |
|---|---|---|
| 审阅报告、图件与留存响应 | 整个本地审查包 | [报告](../reports/main.html) 和 [索引](../examples/index.csv) |
| 试算与切换历史档位 | 自含 HTML，无外部请求 | [离线页](../reports/decision.html) |
| 核验审查包完整性、合成计算、精确容量 | 本审查包与 Python 3.12 标准库 | [核验器](../src/verify_delivery.py) 和 [主入口](../prototype/run.py) |
| 调用历史分项 | 另需 [pins.py](../prototype/pins.py) 内六项准确字节 | [命令与示例](../reports/interface.md) |
| 复跑正式研究和回归 | 原执行包、原版 260 件、历史 72 件、研究环境 | [复跑入口](../src/replay.py) |
| 从原始档复查 | 再加既有原始压缩档、调度分片、索引及 Step5 表 | [原档复算](../src/raw.py) |
| 重新排版 | 正文、图件、样式、排版依赖及本机浏览器 | [阅读版生成](../src/reader.py) 与 [打印检查](../src/print.cjs) |

路径以 revision 为起点。不要在压缩包的预览窗口中运行。所有命令以启用断言的 Python 3.12 执行，禁止使用 -O。脚本永远不需要输入凭据。只处理本地材料，不联网获取缺项。

## 2　先检查已交付文件

```powershell
python -B src/verify_delivery.py
python -B prototype/run.py examples/requests/capacity_10.json
```

核验器比较 [正式文件清单](files.csv) 中的相对路径、字节数和 SHA-256，复查表格、交付链接、试卷、字段差异、关键计算、原始缺项和回执。清单不收自身及根目录 .runtime 临时物，不将审查 ZIP 自身装回归档。清单摘要由核验器单列。内容完整性核对不代替外部签名或物理计量验证。

## 3　准备固定版本

原版为 [1e31b26c](https://github.com/LiYing-98/computational_load_to_power/tree/1e31b26cc431bbc728cb63afc2c4b4684bbdd304/Training/step6/exp_1)。历史为 [3594842b](https://github.com/LiYing-98/computational_load_to_power/tree/3594842b6bf56b4bacf3132141eb6897805cb55c)。原版和本地 HEAD 分开记录。[初始状态](../audit/begin.json) 和 [结束状态](../audit/end.json) 只登记本轮目录外工作树的状态摘要与计数。918 件历史文件另核内容。原有 12,728 条删除、3 条修改和 121,522 条未跟踪记录不纳入本轮变更，不执行还原或清理。

**原树比较的独立说明。** 结项时同一筛选下，原有 134,253 条记录全部保留，新增 228 条均为无关目录 External/Cooling/step1 的未跟踪路径。仓库初末状态严格相同的检查因此退出 1，状态 REVIEW 保留。分支和提交未变，260 件原版与 72 件选定历史输入、原位文件起始版本、918 件保护文件和 4 个原始输入逐件内容通过。详见 [首次观察与路径差集](../audit/status_notes.json) 和 [结项回执](../audit/end.json)。没有把无关目录的内容收入本次成果或清理这些文件。

[332 件输入](../audit/inputs.csv) 分两组。exp 路径从原版 exp_1 开始，fixed 路径从含 Training、Node、cluster 的历史根开始。expected 为核定字节，local 为原工作树字节。两个不同的 Node 报告从预存的历史只读副本取得，未改本地。首次本地基线退出 1 的记录保留在 [首次核查](../tests/baseline_local.json)。72 件固定版复验和 12 份旧计划见 [固定版回执](../tests/baseline_fixed.json)。

用户要求将修订放进原版的 revision 子目录。旧版递归核验器额外检查未列文件，直接在包含本修订的父目录运行会报告新增内容。首次新增正式文件前已在 [原目录](../tests/verify_local.json) 通过，其后从 260 件逐件等字节副本 [再次通过](../tests/verify_copy.json)。复跑器只复制清单中的原版文件，既不删除工作区新增项，也不改旧核验器。

## 4　一条命令复跑

在本机原位的 revision 目录，将 Kit 参数指向提供的 ZIP 或其解压根即可。下方第一条为[快捷入口](run.ps1)，默认执行原档和界面核查。可用 -PlanOnly 只预检路径。已解压的独立送审副本应同时指定 -Project 为本地项目根。

```powershell
& ./reproducibility/run.ps1 -Kit "专项修订执行包的完整路径"
```

需要逐项指定输入时，可以直接在本机原位的 revision 目录执行以下等价命令。以下准备语句没有写入历史目录。若在其他机器，给出相同材料的绝对路径并将解释器改为已备好的 Python 3.12。外部只读副本若已齐全，直接把 fixed 指向它即可，省略 alternate。每次使用新的 Dest。

```powershell
$Stage = (Get-Location).Path
$Project = (Resolve-Path "../../../..").Path
$Workspace = Split-Path -Parent $Project
$Exp = Split-Path -Parent $Stage
$Python = Join-Path $Project "step4/.venv/Scripts/python.exe"
$Kit = $env:EXR_PACKAGE
$Alternate = Join-Path $Workspace ".runtime/Training_step6_exp_1_a582860a/fixed"
$Dest = Join-Path $Workspace ("exp1_check_" + (Get-Date -Format "yyyyMMdd_HHmmss_fff"))
$env:NODE_PATH = Join-Path $HOME ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"
& $Python -B src/replay.py --kit "$Kit" --dest "$Dest" --exp "$Exp" --fixed "$Project" --alternate "$Alternate" --project "$Project" --raw --browser
```

请在启动前将 Kit 设为原执行包的绝对路径或完整解压根目录，也可通过 EXR_PACKAGE 指定。脚本核验 ZIP 与 25 项包内文件摘要，每个固定输入先查主位置，只有准备研究副本时允许按同一 SHA-256 去备用位置寻找。运行中的主入口使用 EX1_FIXED，显式指定不存在、空白或摘要有误均不回退。临时目录已有文件即停止。工程外全新目录或修订目录下 .runtime 的新子目录均可用于复跑。

**没有原始档时** 可省略 --raw，此时仍运行主机衍生表的独立复核，不声称重新验证原档。**没有浏览器时** 可省略 --browser，此时保留 Node.js 的公式检查，不能将它称为实际交互复验。两种省略都会在 summary.json 标明。完整模式本轮已运行。

## 5　环境与回执

- 研究环境为 Windows、Python 3.12.14 和 [库版本](requirements.txt)，图件使用 Microsoft YaHei。不同系统字体或绘图版本有可能改变图形字节。实际研究没有因归档需要重装库。
- Node.js v24.16.0 用于页面算术。交互使用 Playwright 1.62.1 和 Edge 159.0.4402.78，网络关闭。可用 EXR_BROWSER 指定本机兼容浏览器。只验证了本机 Edge，390 像素窄屏是浏览器视口模拟。
- 原档可选项需要仓库根下 CPU/step2/01_data/raw/dataset.zip、Training/step1/.runtime/nlr/index.csv、Training/step6/exp_1/.runtime/302_202509.part 和 Training/step5/results/meter/host_windows.csv。原始资料未重复分发。[文件摘要与完整计数](../tests/raw.json) 可供对账。
- 复跑结果在 Dest 下。run 是本次再生材料，exp 和 fixed 为独立输入。summary.json 汇总状态，steps.json 保存命令、应有退出码、实得退出码和输出，comparison.json 逐件对照。旧版诊断新增检查预期退出 1，其余常规步骤预期退出 0。计量拒绝和环境测试按各例约定核对。
- 完整复跑按原版复现、修订前收发、计量、先画曲线、分路和时序、终态和容量、独立复算、页面、随包试题、对比、补充反例、算例、边界、可移植性、原始档和真实交互顺序执行。科研复算不使用复审批改值生成数据。执行包给出的 29 项及 HPE 点只在交叉核对环节使用。
- 原始数据、许可和引用见 [署名说明](../audit/NOTICE.md)。封存配置的 catalog、base_boundary、base_known_groups、base_psu 是对应原表原字节。trial_inputs 仅含旧工况条件，输出由分路算法计算。source_points 与 provenance 是候选原件的手工核实数据，单独核对来源版本。

## 6　保留首轮问题与纠正

[首次命令记录](../tests/initial_commands.json) 区分本地资料不同和对旧版有意执行新规则的诊断。[最初回归](../tests/initial_diff/regression.json) 保留两处跨午夜覆盖率尾数差。隔离旧小数环境后再次执行，通过 [复验](../tests/checked_diff/regression.json)。门槛和完整试题保留中间回执，tests 根下是定稿标准位置。

- [第一次](replay01/summary.json) 与 [第二次](replay02/summary.json) 的自动状态均为 REVIEW。除记录时间外，各有一个桌面全页 PNG 的哈希不一致。两次与最初截屏相比均只有 (650, 934) 处红色通道相差一级。该位置恰在原截图视口高度处。文字、36 步交互、表格、页面与取值均一致。保留 [逐像素复核](replay02/diagnosis.json)，没有放宽图像原字节判定。
- 截图时临时扩展视口高度到整页，单帧捕获后恢复原视口。原 1366 和 390 像素宽交互流程及断言不变。[第三次](replay03/summary.json) 包括分瓦反算，通过 27 步，161 件中 159 件逐字节相同，两件仅 UTC 时间改变。
- 移植性补查发现，短解压路径下顶层外部位置已指定仍会触发父目录索引异常。修正后 [4 个路径条件和 32 组文件实调](../tests/portable.json) 通过。[修正前](../tests/pre_portability/trigger.json) 与 [修正后收发](../tests/post_portability/exam_receipt.json) 分别保留。[12 份文件比较](../tests/path_review.json) 只变更路径解析模块摘要及运行时间。原始日志和题目判据未变。
- [定稿完整复跑](replay04/summary.json) 包括路径测试、原始档和真实交互。全部 28 步达到预期，比较 162 件，其中 160 件原字节一致，两件仅 UTC 时间不同。[命令和退出码](replay04/steps.json) 与 [逐件比较](replay04/comparison.json) 分开保存，重要程序另核源码和回执摘要。[更正总表](../audit/corrections.csv) 记录各次处置。

## 7　外部原工具复验

以下脚本位于原执行包的解压根。若使用上述复跑目录，以下命令使用新文件名，不覆盖送审稿。需要保持该目录完整。测试入口是在本机修订版，EXP 和 FIXED 从独立目录读取。

```powershell
$K = Join-Path $Dest "package"
$EXP0 = Join-Path $Dest "exp"
$FIXED0 = Join-Path $Dest "fixed"
$env:EX1_FIXED = $FIXED0
$Proof = Join-Path $Dest ("manual_" + (Get-Date -Format "yyyyMMdd_HHmmss_fff"))
New-Item -ItemType Directory -Path "$Proof" | Out-Null
& $Python -B "$K/qa/check.py" --run "$Stage/prototype/qa_adapter.py" --save "$Proof/answers.json"
& $Python -B "$K/tools/gate.py" "$EXP0" "$FIXED0" "$Stage/prototype/run.py" "$Proof/gate.json"
& $Python -B "$K/qa/check.py" --answers "$Proof/answers.json"
& $Python -B "$K/tools/check.py" --exp "$EXP0" --handoff "$Stage"
```

如果以已解压目录为 Kit，K 就用原解压根。[正式试卷实调](../tests/exam_receipt.json) 三条命令及 [交付检查](handoff.json) 应均退出 0。原 15 道题只投影既有约定字段。107 项主入口检查另行执行，含 124 次调用。**R03 的独立性由逐窗明细、原档与图表复核，不从命令行题数推导。**

## 8　重新排版

正文和观察、修订预案为研究文本，不能由数字脚本自动代写。需要再生网页或 PDF 时，在复跑的 run/reports 中加入本稿 main.md，保留已生成的图件。只在这一份新副本中执行以下命令。第三步使用带 [打印核验依赖](print_requirements.txt) 的 Python。打印件包含五份外部原件的链接，局部证据文件从网页版打开，PDF 不携带本机文件路径。

```powershell
& $Python -B "$Dest/run/src/reader.py"
node "$Dest/run/src/print.cjs"
& $PdfPython -B "$Dest/run/src/pdf_qa.py"
```

[浏览器版面检查](../tests/print.json) 记录五种宽度、正文面积及页面摘要。[打印后检查](../tests/print_text.json) 核验 A4 尺寸、20 个章节标题和页脚、来源地址。本机打印文件可能带生成时间，另机重印不要求 PDF 文件逐字节一致。归档中的真实报告按正式清单核验。
