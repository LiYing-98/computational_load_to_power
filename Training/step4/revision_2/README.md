# Training / Step4 / revision_2　训练 GPU 功率预测第二次专项修订

**[网页版 ChatGPT 分析入口](GITHUB_REVIEW_GUIDE.md)** · [中文主报告](reports/main.md) · [主要指标](web/scores.csv) · [逐窗小表](web/windows.csv) · [公开复核](review.py)

本目录是第二次专项修订的公开审查副本。原文和回执中的“未发布”记录研究完成时的状态，科研结论仍待负责人审查。下文完整重放依赖原工作区。仅有本目录时可用 Python 3.10 或以上运行 `python -B review.py` 复核核心统计和[文件清单](PUBLIC_MANIFEST.csv)。[逐件对照](PUBLIC_SCOPE.csv)说明公开副本与 889 个正式文件的对应关系。

**completed，待科研负责人审查。** 请先读[中文主报告](reports/main.md)与[分项验收](audit/acceptance.csv)。修订仅涉及历史代表选择、规划输入与评分校验和直接关联回归。正式产物均在本目录，未改动第一次修订、参数库或生产程序。`.runtime/` 仅用于独立重放和缓存，不属于正式成果。

## 阅读顺序

| 核查目的 | 入口 |
|---|---|
| 为什么 7 次改选改变了共同 11 次的结论 | [专题报告](reports/M.md) · [四作业同窗图](figures/m_common32.png) · [数据](results/m/plot.csv) · [全体候选](results/m/history.csv) · [50 项选择](results/selection.csv) |
| 查某作业或卡档的数值 | [逐窗](results/paired_windows.csv) · [逐作业](results/paired_jobs.csv) · [样本与权重](results/cohorts.csv) · [10 条离线目录](results/catalog_delta.csv) · [共同组分解](results/m/contributions.csv) |
| 旧记录如何处理、怎样识别拒绝 | [接口说明](reports/IB.md) · [新旧实跑](results/cases.csv) · [额外边界](audit/ib_extra.csv) · [试题核验](audit/case_verdict.json) |
| 复核原日程、守恒及局限 | [回归专题](reports/REG.md) · [历史同口径](results/regression.csv) · [独立检查](audit/reg_independent.csv) · [单窗诊断](results/reg/scale0_roundoff.csv) |
| 核对原始状态、执行日志与重放 | [预案](audit/protocol.md) · [登记](audit/registration.csv) · [命令](audit/commands.json) · [独立重放](audit/independent.json) · [按键](audit/keys.csv) · [按文件](audit/compare.csv) · [交付状态](audit/status.json) · [文件清单](audit/outputs.csv) |

表头沿用任务包模板并扩充字段。CSV 按 UTF-8 读取，编号视为字符串。表内 `evidence` 相对本目录，`protected.csv` 中 `project_path` 相对仓库上一级项目根目录。`frozen` 标识原始复现分支，`corrected` 标识本次提交审查的版本。`same25` 是留一全体，`same11` 是可配对的留一子集，`prior11` 是其同窗先结束对照。三组不能累加。W4 表示每节点四卡 GPU 合计 W。整组 kW、整组电量与四卡数值分列。同一版本的 `group_abs_kWh` 和 `abs_group_kWh` 字段为列名兼容保留，数值相同，只读其中一项。多尺度、覆盖率或起点的同段结果也不可累加。

## 环境与固定输入

以下命令均从 `Training/step4/revision_2` 执行。使用仓库根目录 step4 下已有的工程 Python 3.12.14，NumPy 2.3.4、pandas 3.0.1、SciPy 1.18.1、Matplotlib 3.11.1、Pillow 12.3.0、Git 及本机中文字体。不要关闭断言。离线阅读报告和结果表不依赖运行环境。完整重放依赖本地研究工作区，不是独立数据包。

- [固定基线](https://github.com/LiYing-98/computational_load_to_power/tree/9afea29b65aca4823067b1ca5a07508b08e1d879/Training/step4/revision)为 `9afea29b65aca4823067b1ca5a07508b08e1d879`。实际分支 `codex/mlenergy-phase6-step8` 的 HEAD 为 `fff442288570957431b7394fbb74d5a543d927fd`，保留工作区已有改动。另从 `../revision/.runtime/release_revision/readback` 核实固定提交，并核对第一次修订本地清单、公开清单和上游文件。直接读取项目内的对应输入，[预检](audit/preflight.json)所列 130 项全部为 PUBLIC 匹配。
- 用户执行包已独立解压在 `../../../../.runtime/Training_step4_revision_2_kit_ceb81968`，包含 START_HERE、任务书、SHA256SUMS、inputs、examples、templates。压缩包 SHA-256 为 `ceb819686d2223ab016ef328bda294f486430bc7eb6391bc61e6380835ebee78`。完整重放还需原相对位置的 Step3、Step4、第一次修订及[保护清单](audit/protected.csv)列出的文件。缺少这些资源时不能把单份目录当作完整重放环境。
- [工作区开始](audit/begin.json)与[结束](audit/end.json)均只排除本次目录，核对分支、提交、外部工作区状态及依赖。[初查](audit/start.json)来自旧辅助程序，排除范围不同，仅留作过程记录。保护清单含上游 2,991、第一次修订 714、固定版副本 857 和执行包 21 个文件。预案登记时间取本机文件创建时间，仅作本地记录。
- S01 引用 Vercellino 等，Dataset of Generative AI Workload Power Profiles，DOE/NLR/ALLIANCE，DOI 10.7799/3025227。保留[完整声明及使用条件](audit/NLR_NOTICE.md)。本轮没有另取原始遥测或重新拟合。

## 统一重放

~~~powershell
$py = '../../../step4/.venv/Scripts/python.exe'
& $py -B run.py verify
& $py -B tests/delivery.py
& $py -B run.py all --out .runtime/review_all
& $py -B run.py independent --out .runtime/review_independent
~~~

`verify` 只读核对正式文件与保护清单，`tests/delivery.py` 检查交付证据。`all` 在新的空目录中依次预检、回放旧例、封存修订预测、出图、评分、回归、独立复算、复查历史和对账。首次研究在出图与评分之间[人工读图](audit/m_visual.md)，自动重放保持相同先后顺序。`independent` 复制待审结果到独立目录再从上游复算，不重新拟合或选样。只需一项时可用 `preflight`、`m`、`ib`、`reg` 作为动作，输出位置省略时自动命名。`compare --out .runtime/review_all` 对已有完整重放再次按键核对。

重放输出须为本目录 `.runtime/` 下的新位置。重复执行请更换目录名。逐键核对覆盖 20 表，逐文件对账覆盖计算生成的数据、图及确定性回执。时间、命令记录、人工撰写材料、程序源文件和交付清单不要求由计算程序再生成。`audit/outputs.csv` 自身免列，其余正式文件均列名称、字节数与 SHA-256。

## 规划接口最小示例

~~~powershell
$py = '../../../step4/.venv/Scripts/python.exe'
& $py -B src/plan_generate.py --plan ../revision/plans/catalog/S01_LoRA_16_headless_S.json --registry ../revision/registry/parameters.csv --seed 2412 --out .runtime/demo_generate
& $py -B src/plan_evaluate.py --intervals .runtime/demo_generate/intervals.csv --observed results/ib/corrected/I01_calendar/observations.csv --group g --clock calendar --out .runtime/demo_score
~~~

该例使用 500 W 合成观测。自然钟、原点 0、覆盖率 0.95、900 秒档应得 4 窗、3,600 秒，身份 `verified`，整组 MAE 8,788.924684 W。仅检验程序。每个调用使用新的独立输出目录，拒绝时读取错误并停止，不沿用旧产物。

使用本目录 [生成入口](src/plan_generate.py) 与[评价入口](src/plan_evaluate.py)调用修订版。仅追溯旧版时改用 `../revision/src/` 下同名入口并指定不同的临时输出。M 的旧路径调用原 `r02.py`，[修订路径](src/m.py)用精确中位距离重建相同折。旧版缺参保留未知，B0 业务矛盾须更正，物理身份不足按实际覆盖披露。旧相位、偏移及其他未重算结果只能标注原版本。
