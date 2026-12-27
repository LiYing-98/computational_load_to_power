# Training_step5 · 训练业务 CPU 功率研究

**GitHub 审查入口**　[网页版分析指引](GITHUB_REVIEW_GUIDE.md) · [中文主报告](reports/main.md) · [六页摘要 PDF](reports/brief.pdf) · [验收表](audit/acceptance.csv) · [334 个刻钟对照](web/quarters.csv) · [成对增益](web/gains.csv)

本次发布包含本地 229 件研究交付物的对应版本，以及辅助核查的小表、程序和清单。可在下载的本目录运行 `python -B review.py`，只需 Python 标准库。`reports/review.html` 请连同目录下载后离线打开。GitHub 网页可直接读 Markdown 和 CSV。原文中未发布、未推送等说明记录的是研究验收时状态，此次按授权公开供审查，未冻结结论。

[公开清单](PUBLIC_MANIFEST.csv) · [逐件对照](PUBLIC_SCOPE.csv) · [原交付清单](web/local_files.csv) · [完整 DOE/NLR/ALLIANCE 数据声明](audit/NLR_NOTICE.md)。原有 `test.txt` 与研究无关，未计入本次清单。下文原版科研环境、原始流复算和历史回执说明针对授权工作区。公开版路径已做隐私处理，详见指引。

**已完成本阶段可执行工作，待科研负责人审查。** 状态 `completed_with_blockers`。本批支持 Kestrel 参考配置下的逐节点双顶层 RAPL 代理。仅知平台时 250.11 W/节点，已知业务时优先采用 LoRA 260.30 或扩散 241.56 W/节点的条件常值。主对照为严格先结束历史的 43 次共同作业，刻钟 MAE 11.41 → 6.01 W/节点。候选库与逐折估计分开。

需要单文件审查时，打开[六页科研摘要 PDF](reports/brief.pdf)。前五页列结果、风险与试算边界，末页含来源和完整声明。

**从[本地审阅页](reports/review.html)开始**，用浏览器打开并保持目录相对位置，可切换 46 次作业、8 种历史约束、查看五种主要模型及 23 张原图。该页不请求外部数据，外部文献只在点击时跳转。无本地脚本支持时直接读[中文主报告](reports/main.md)。

| 审查问题 | 文件入口 |
|---|---|
| 计量、形态、复用主机与因素 | [实测分析](reports/observations.md) · [全图索引](figures/index.csv) · [计量公式与查数](reports/metric_guide.md) |
| 时间顺序、同样本收益、失败案例 | [验证报告](reports/validation.md) · [模型摘要](results/summary.csv) · [逐项判断](results/decisions.csv) |
| 公开数据与后续最小实测对照 | [证据报告](reports/external.md) · [来源](audit/sources.csv) · [完整数据声明](audit/NLR_NOTICE.md) |
| 计划如何算、哪些不得估 | [接口说明](reports/interfaces.md) · [参数库](registry/candidates.csv) · [合成计划结果](plans/summary.csv) |
| 验收与阻塞 | [10 项验收](audit/acceptance.csv) · [复核](audit/rechecks.csv) · [状态](audit/status.json) · [缺口](audit/unresolved.csv) · [失败与修复](audit/issues.csv) |
| 历史边界和执行顺序 | [版本核对](audit/inheritance.md) · [事前登记](audit/protocol.md) · [读图记录](audit/reading.md) · [输入可见性](audit/fields.csv) |
| 追溯文件和数据 | [表主键、行数和分母](audit/tables.csv) · [受保护输入](reproducibility/protected.csv) · [交付摘要](reproducibility/files.csv) |

## 最小使用

打开 PowerShell 并进入本目录。`$py` 指向已有只读科研环境，也可改为本机等价解释器。只运行原型需要 Python 标准库、本目录的 `src/common.py`、`src/planner.py` 及 `registry/candidates.csv`，不需要遥测、图形依赖或联网。

```powershell
Set-Location -LiteralPath 'Training/step5'   # from the repository root
$py = '../../step4/.venv/Scripts/python.exe'
& $py -B -X utf8 src/planner.py plans/example.json
```

示例是四卡单机扩散 900 秒，返回 `ok`，约 0.241562 kW 和 0.0603905 kWh。`plans/requests.json` 是 19 个独立计划，覆盖合法、部分、缺参和冲突，数组要逐项检查状态。实际应用须先确认每机四卡参考条件、任务类型与节点去重。明确非参考配置不能按默认估计。仅有功率时总电量留空，部分已知不可把小计当作完整合计。

## 在原授权环境从空目录重现全部数值

正式成果在当前目录。复跑只写入全新 `.runtime` 子目录，结束后和正式成果比较。初次研究用已存在的本地只读资料，不执行任何训练、在线推理、采集或生产程序。部分原始授权数据与发布回读不随报告分发，只有公开主分支的克隆无法完成全部独立原始流复算。

1. **环境**　Windows AMD64，Python 3.12.14，NumPy 2.3.4、pandas 3.0.1、SciPy 1.18.1、Matplotlib 3.11.1、Pillow 12.3.0，Microsoft YaHei 字体，Git 2.53.0.windows.3。[环境回执](reproducibility/environment.json)列固定版本。不要使用优化模式，断言用于验收。单线程、固定顺序，随机种子 51226 仅用于扰动测试。编制审阅页另用 mistune 3.3.4 和 beautifulsoup4 4.15.0，查看不需要安装。检查 HTML 的本地测试使用 Node.js、Playwright 和独立临时 Edge 环境，详见[实测回执](reproducibility/review.json)。
2. **执行包**　原件 SHA-256 为 `0b228f7149a22684caa4641e1c773dc66447cf58ffad34ebd760642e959403d2`。仓库父目录下 `.runtime/Training_step5_kit_0b228f71/Training_step5` 含 START_HERE、正式任务书、模板及 13 道校验题。不同工作区可设置 `STEP5_KIT` 指向同版本已解压目录，精确复现建议保持相对目录结构和包文件不变。
3. **固定工程与资料**　以仓库根为基准，`Training/step4/revision_2/.runtime/publish2/readback` 含 [109def48](https://github.com/LiYing-98/computational_load_to_power/tree/109def48e2e59bc60dfc8ef0436b5484fecfddc2) Git 树。读取 35 项的实际位置见[对应表](audit/versions.csv)。另需 `Training/step2/nlr`、`Training/step1/nlr`、`Training/step1/.runtime/nlr`、`CPU/step2/01_data/raw/dataset.zip`、`Training/step2/.runtime/survey` 的 X09 授权资料、前阶段校验清单与回读、硬件档案。工作区相对路径以 protected.csv 和[两份论文](audit/external/other_protected.csv)为准。S01 使用 312.v2，包 SHA-256 为 `dcad6de800fb565d850b163902e2eddae48aabd1ed1c7336f9a1cdaf3012f137`。
4. **权限和缺项**　S01 请保留[原许可及归属](audit/NLR_NOTICE.md)。X09 的原包标有 CC BY-NC-ND 4.0。外部来源适用各自条款。本目录供本地研究和审查，未附这些第三方原始包，未获再分发权的素材不要复制外发。若缺历史对象、仪表原始流、字体或特定版本，记录受影响项目，不以自造标签替代。严格逐字节复现会在依赖不符时停在相应检查，已有派生表、报告及最小原型仍能独立审查。读者可先只做下面的 `--verify`。本轮已实际取得复算所需历史资料，缺口指更严格的外部验证条件。

```powershell
$env:STEP5_KIT = (Resolve-Path '../../../.runtime/Training_step5_kit_0b228f71/Training_step5').Path
& $py -B -X utf8 tests/delivery.py --verify
$destination = '.runtime/recheck_' + [Guid]::NewGuid().ToString('N')
& $py -B -X utf8 run.py --out $destination
Get-Content -LiteralPath (Join-Path $destination 'reproducibility/replay.json') -Encoding UTF8
```

入口拒绝非空目录及越界路径。每次创建新的输出位置，建议预留 500 MB 以上临时空间。不要把单个提取、拟合或评分脚本直接用于正式目录。`run.py` 负责隔离输出，按顺序执行预检、原始流重算、绘图、候选锁定、隔离、评分、计划、独立核验及数值比较，遇非零退出码即中止并保留当前日志。事前预案、人工读图、网页检索、正式文字与当时的时间戳原样保留，不能用复跑伪造事前登记。

本机最终一轮 26 步共约 255 秒。[命令、退出码和日志](reproducibility/commands.json)中 `KIT` 和 `OUT` 分别指执行包和临时输出根。首次复跑末步因环境 JSON 字段排列不同而失败，保留[初次记录](reproducibility/first_attempt.json)。统一顺序后[核心批次复跑](reproducibility/core_replay.json)通过，再纳入秒块补查和判断核对。最终 [151 项比对](reproducibility/replay_files.csv)中 148 项逐字节一致。两份工作区回执各自在本轮核对前后状态，跨轮不要求运行时刻和实时 Git 指纹相同。预测锁定回执只排除生成时间。[26 张表按键复核](reproducibility/replay_numbers.csv)检查 155,274 行、429,790 个数值和 95,027 对缺项，最大绝差为零。另有[不调用主估计和评分函数的独立校核](tests/independent.py)。

### 授权本地原版的交接复查

```powershell
& $py -B -X utf8 "$env:STEP5_KIT/examples/check.py" tests/actual.json
& $py -B -X utf8 "$env:STEP5_KIT/tools/check.py" --handoff .
& $py -B -X utf8 src/review.py
& $py -B -X utf8 tests/delivery.py --verify
```

`tests/delivery.py --verify` 仅用标准库按本目录清单回读全部正式文件，排除临时区和清单自身。`src/review.py` 默认只读比对审阅页。`--write`、`tests/delivery.py --build` 和 `src/dictionary.py` 用于本阶段编制交付件，常规复查无需运行。摘要由 `src/brief.py` 结合正式参数、得分与图件生成本地排版源，`tests/print_brief.cjs` 用带 Playwright 的独立离线浏览器导出，`tests/brief_check.py` 用 pypdf 6.21.4 和 pypdfium2 5.14.0 核对页数、文本、关键数值和数据声明。见[PDF 回执](reproducibility/brief.json)。数据复跑不重新排印 PDF，文档排版时间并非科研输入。

交付检查结果见[记录](reproducibility/handoff.json)。交付前未执行 Git 提交、推送或冻结，不修改历史数据及生产预测程序。
