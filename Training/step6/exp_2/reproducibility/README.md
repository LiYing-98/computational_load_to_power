# 复现、交付边界与版本说明

本说明以 Training/step6/exp_2 为成果根目录，称为 OUT。研究仓库根目录称为 REPO。KIT 指本次执行包解压后含 START_HERE.md 的目录。所有脚本都要在正常 Python 3.12 下运行，启用断言且不写字节码。复跑始终选仓库外的新目录，避免覆盖正式表、验收回执和历史输入。

## 一　按可用资料选择复核层次

| 层次 | 输入 | 范围 |
|---|---|---|
| 直接阅读 | [中文 PDF](../reports/main.pdf)、[正文链接](../reports/main.md) | 30 页报告、12 张图、29 个表格。单看 PDF 可读主要结论。打开 Markdown 可跳转本地底表。 |
| 运行示例 | Python 3.12 标准库和交付目录 | [程序说明](../reports/interface.md)。只读查表，不依赖旧代码或任务包。 |
| 本地复核 | Python 3.12 标准库和交付目录 | 审查派生量、归属、支持、门槛、情景、程序回执与文中数字。不会重新采集原始档案。 |
| 完整重算 | 原始传感器及调度月分区、历史资料、既有计算环境 | 重新读取原件、制图、调用程序并独立核对。须使用对应本地数据。 |
| 执行包核验 | 原执行包和 Python 3.12 | 由原题检查器复验存档，另可重新调用 32 题。 |
| PDF 排版 | Node.js、marked、Playwright、本机无界面 Edge | 只从正式 Markdown 与同级图件排版，无需访问网页。 |

## 二　环境与输入

复核环境为 Windows 11、两个 Python 3.12.14 解释器。完整研究使用仓库已有 step4/.venv。原档读取用 NumPy 2.3.4、pandas 3.0.1 与 PyArrow 25.0.1，绘图为 Matplotlib 3.11.1、Pillow 12.3.0、FreeType 2.14.3、Microsoft YaHei。另一个独立安装的 Python 复验程序与 PDF。固定版本、工具、入口摘要见 [environment.json](environment.json)。未在冻结阶段安装软件或生成缓存。

- 执行包 Training_step6_exp_2_研究执行包.zip，SHA-256 为 `104f38823306eafbc47b30e7af16e2508d6120c3bd8d54787aa84c18ebee9ed5`。31 个成员中 30 个列于自带清单。两版任务书及执行细则用于界定任务与控制。执行包、第三方论文、传感器压缩档与调度原件均不复制进 OUT。
- 历史输入 [pins.csv](../audit/pins.csv) 按路径逐件复核。历史 72 件对应 3594842b，exp_1 原版 260 件对应 1e31b26c，revision 333 件对应 31365270。原版和修订版在路径上嵌套，不在混合树上运行历史的严格目录校验。
- [绑定表](../audit/bindings.csv)为本轮提取的 18 项关键记录。[计划路径](../audit/old_paths.csv)为十份旧部署输入。另由 [extract_controls.py](../src/extract_controls.py)从固定表单独提取 GPU、CPU、逐路点和五个旧案例供独立核算。旧结果只作对照。
- 完整原档取自 REPO 下 `CPU/step2/01_data/raw/dataset.zip`、`Training/step1/.runtime/nlr/index.csv`、`Training/step6/exp_1/.runtime/302_202509.part`。对应摘要及月分区成员指纹在 [raw.json](../tests/raw.json)。另读 exp_1 的 tests/raw_recheck.json、audit/jobs.json 和 results/host_quarter.csv 做交叉核验。若只拿到发布快照，通常需改用本地表格路径。资料授权见 [NOTICE](../audit/NOTICE.md)、[权利说明](../audit/rights.md)。
- 公开原件与查询见 [来源](../audit/sources.csv)、[查询](../audit/queries.csv)、[实际访问](../audit/retrieval.csv)。外部网页可能更新。本地复跑使用已存的必要读值与核读记录，不重抓网页。手工读表和原始发布的真实性不能由复跑程序代替。

首次定位时先将执行包暂存解压到本轮目录内的 .runtime。读到 START_HERE 的目录要求后，即把执行包整体移到仓库外的独立工作目录，后续第三方原件、核验临时文件和复跑副本均放在仓库外。本轮成果中没有残留 .runtime、执行包或外部工具原件。历史目录未用来暂存。

## 三　直接运行和核对

以下按 PowerShell 编写，在 OUT 打开。使用标准库复核时可把 $py 改为可用的 Python 3.12，不要加 -O。每次重新开始请重新生成 $tmp。例子只写入仓库外的临时目录。

```powershell
$out = (Resolve-Path '.').Path
$repo = (Resolve-Path '../../..').Path
$py = Join-Path $repo 'step4/.venv/Scripts/python.exe'
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('training-exp2-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $tmp | Out-Null
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'
$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Get-Content -Raw -Encoding UTF8 "$out/examples/requests/sd10.json" | & $py -B "$out/prototype/run.py" -
& $py -B "$out/src/independent.py"
& $py -B "$out/src/verify_stability.py"
& $py -B "$out/src/verify_report.py"
& $py -B "$out/src/verify_delivery.py"
```

独立主复算从逐项明细重建期望值，不导入被核模型或运行原题求答案。只读运行时对照正式回执，新增回执的 --write 模式只在新副本内使用。预计 76 组 146672 项零失败。追加状态复算检查 3888 组和 36 项试点计数，正文抽查程序比较 18 个章节的 462 个表格数字。交付核验检查目录内链接、图件、CSV、程序语法、审批、模型评分空列、复跑输出与清单。最终目录内不得混入手工输出。

若仅需重放 [145 个请求](../examples/index.csv)，先创建一个仓库外空目录再逐个调用。输入中 duplicate_key.txt 和 nan.txt 是故意无效的 JSON，须按原始字节传入。业务拒绝在应答的 status 和 reason 中体现。

```powershell
$cwd = Join-Path $tmp 'empty'
New-Item -ItemType Directory -Path $cwd | Out-Null
& $py -B "$out/src/replay.py" "$cwd"
```

## 四　从头重算

```powershell
& $py -B "$out/src/rebuild.py" "$tmp/tables" --no-images
& $py -B "$out/src/rebuild.py" "$tmp/complete" --repo "$repo" --raw
```

两行可单独执行。第一行在没有旧仓库时使用归档摘录、资格回执和已核的原流派生量，仅需标准库。第二行从旧仓库重新绑定数据，读原档并绘图。可追加 --second 和另一 Python 3.12 可执行文件的绝对路径，用其隔离重放案例。只加 --repo 而不加 --raw 时重新查表并沿用已存的原流派生量。未加 --no-images 时需 Matplotlib 和可用中文字体。

[rebuild.py](../src/rebuild.py)会拒绝已存在的输出目录。各阶段将输出放在新建的 rebuild 子目录，步骤日志和 compare.json 放在本次复跑目录。逐项比较新生成文件与交付值，缺项或字节不一致即返回非零。使用不同字体、平台换行或数值库时，须另查是否只影响渲染、浮点末位或文本换行，不能改容差掩盖差异。目录输入数量取决于随附辅助程序，复核分母只计重新生成的文件。

| 顺序 | 程序 | 产物与独立性 |
|---|---|---|
| 1 | bind、legacy、extract_controls | 保留旧档基线及原计划，抽取时逐件核对固定摘要。 |
| 2 | raw_audit、observe | 从 312 与 302 重建共同有效秒、校核调度键和原始曲线。研究执行时先记录 [全段观察](../audit/observation.md)。 |
| 3 | evidence、bouza、parts | 读作业与工况表，按同源去重，展开部件、适用范围、旧参数和候选键。 |
| 4 | capacity、align、verify_clock、sensitivity | 逐窗反求和供电对照。自然时钟补充按全局交集，独立程序另读逐条记录。重算时可先建立共同时间底表。 |
| 5 | examples、replay | 用新入口真实调用和隔离重放。第二次从空目录启动，比较退出、标准输出、错误信息、工作目录副作用。 |
| 6 | plates、decisions | 生成其余 11 张图，见 [图件索引](../figures/index.csv)。 |
| 7 | independent、verify 系列、stability、verify_stability | 从原资料及独立提取复算。多状态区间用另一套连续根和整数分瓦核对。 |

两次成功回执分别为 [完整重算](../tests/full_rebuild.json) 的 386 项、[本地复跑](../tests/local_rebuild.json) 的 344 项。两者都从新目录重建，生成的文件字节全部相同。完整路径 18 步、本地路径 10 步，退出码与错误输出均为零。PDF、检索台账、手工报告和历史快照不计入重新生成的分母。

## 五　原执行包复核

将 $kit 设为另行解压的原包绝对目录。$out 仍指正式成果。以下命令可在保留所有回执的前提下复核，--save 的参数须为全新的文件名。原包工具和合成答案不在本次离线程序目录内。

```powershell
& $py -B "$kit/tools/check.py"
& $py -B "$kit/qa/check.py" --self-test
& $py -B "$kit/qa/check.py" --verify "$out/tests/gate.json"
& $py -B "$kit/qa/check.py" --run "$out/prototype/run.py" --save "$tmp/new-gate.json"
& $py -B "$kit/qa/check.py" --verify "$tmp/new-gate.json"
& $py -B "$kit/tools/check.py" --repo "$repo" --before "$out/reproducibility/before.json" --save "$tmp/current.json"
& $py -B "$kit/tools/check.py" --out "$out"
```

原包检查器返回 0 表示所选检查通过，2 表示需要审查，1 表示失败。历史工作树与交付核验必须分开解释。首次回执 [gate_01](../tests/gate_01.json) 仅追溯，最终以 [gate](../tests/gate.json) 为准。执行包验收只检查归档结构和合成题，不能替代科研审查。

定稿使用 `python -B "$kit/tools/manifest.py" "$out"` **只生成一次** [files.csv](files.csv)，随即执行 --out。正式目录已有清单时不要再生成。需要核验旧清单用 --out 或 verify_delivery.py 即可。最后控制台结果留在仓库外和本次答复，避免自引用。

## 六　版本、工作树与变更范围

原分支 codex/mlenergy-phase6-step8，原 HEAD 为 fff442288570957431b7394fbb74d5a543d927fd。目标目录当时无已有文件。保留原 12731 条已跟踪差异，未切换、提交、推送、重置或整理其他工作。全量 Git 状态快照经排除本目录后，未跟踪文件名集合在 External/Cooling/step1/revision 下同期增加 240、减少 17，未读取或修改该研究。其余目录状态无增减。Git 短状态集合与已跟踪名称状态均相同。这里只发布[数量和摘要](worktree.json)，不复制其他工作名录。名称状态比较不替代内容校验。

- [初筛](snapshot0.json) 与 [正式开始](before.json) 相同。初筛工具日志见 [kit_baseline](kit_baseline.json)、[开始记录](kit_before.json)。[结束核查](after.json)与开始逐项一致，受保护文件变化为 0。
- 本机 Node/step3/reports 下 host_analysis.md 第 87 行及 revision.md 第 45 行与指定 3594842b 版各差一行，为此前公开复审表述差异。[两份摘要](diff.json)保留原始比较。本机 663 EXACT、2 DIFFERENT，返回 REVIEW。两份都没有参与本轮数值取值。
- 在仓库外另组固定版本，只读使用本机既有副本，按 pins.csv 所列路径与 SHA-256 验证。两份差异按预定摘要另取，未替换工作树。固定版[开始](fixed_before.json)、[结束](fixed_after.json)均 665 EXACT。原工具[固定版记录](kit_fixed.json)和[两次结束结果](kit_after.json)包含退出状态。复核人可从匹配提交或既有归档取得相同字节，在仓库外保持相对路径重新检查，不需要切换当前分支。
- 新增范围仅本次 OUT 内的研究台账、摘要分项、派生结果、候选表、程序、图件、案例、报告和测试资料。上游 47 个参数的处理见 [prior_map.csv](../results/prior_map.csv)。原始执行包和上游文件均未写回。[失败与更正](../audit/failures.csv)逐项记录版本、受阻与复跑情况。

## 七　重新排版 PDF

已提供具目录与可搜索中文的 [PDF](../reports/main.pdf)，无需重新生成。若在已配置 marked 17.0.5、Playwright 1.62.1、Node.js 24.16.0 和 Edge 的环境复现排版，保证模块可解析。默认使用 Windows 常规 Edge 安装位置，其他位置可设 EDGE_PDF_EXE。输出指向新文件，打印窗口不访问外部站点或个人资料。

```powershell
node "$out/src/render.cjs" "$tmp/another-report.pdf"
```

[排版回读](../tests/pdf.json)记录 A4 页面、标题、正文中文、图数与布局检查。使用 PDFium 逐页渲染并查看，复核密集表格和公式。PDF 文件含生成元数据，复印以正文与版面核对为主。数值来源仍为 [Markdown](../reports/main.md) 和 [报告数字回执](../tests/report.json)。
