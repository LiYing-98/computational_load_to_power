# Training_step4　按资源计划生成训练 GPU 分时功率

**[网页版 ChatGPT 审查指南](GITHUB_REVIEW_GUIDE.md)**　[中文主报告](reports/main.md)　[网页分片与关键摘表](web/index.md)　[验收表](audit/acceptance.csv)　[公开版复核](review.py)

这里保留 Training_step4 全部正式研究结果及复现程序。下文的本地环境、原始缓存和完整重建命令适用于原研究工作区。公开副本可直接在本目录运行 `python -B review.py` 核对清单、分片和关键统计，使用 `python -B run.py verify` 核对科研文件。输入清单对原始缓存与包内定位采用代号，程序、结果及图表保持原值。[发布对照](PUBLIC_SCOPE.csv)及[本地原清单](reproducibility/local_outputs.csv)列出差异。公开资料不足以重新提取全部逐卡观测。正文按科研审查稿阅读。

**科研审查稿 · 路线 B**　[主报告](reports/main.md)　[逐档选择](results/fit/choices.csv)　[反例图](figures/index.csv)　[验收](audit/acceptance.csv)　[复现凭据](reproducibility/README.md)

只有 GPU 配置和外部日程也能运行。先指定测量边界和每次作业的编组，再选择持续在运、入场或换批。LoRA 入场保留一次启动修正，扩散保留显著阶段情景。现有证据覆盖训练 GPU，不含任务完工、服务器或设施侧。无现场实测的年度结果只作规划情景。

## 从本目录快速试算

Windows 已有环境为仓库根目录 `step4/.venv`，该目录属于早期 GPU 工程，这里只借用解释器。执行以下 PowerShell 命令前位于本研究目录 `Training/step4`。使用新输出名可保留既有试算。

~~~powershell
$py = "../../step4/.venv/Scripts/python.exe"
$env:PYTHONUTF8 = "1"
$env:MPLCONFIGDIR = Join-Path $PWD ".runtime/mpl"
& $py -B src/plan_generate.py --plan plans/demo.json --registry registry/parameters.csv --out .runtime/quick
& $py -B src/plan_evaluate.py --intervals .runtime/quick/intervals.csv --observed plans/synthetic_observed.csv --out .runtime/quick_eval
& $py -B run.py verify
~~~

[示例计划](plans/demo.json)不含工作总量或真实终点。16 张 H100 一小时生成两个事件，GPU 合计 9.288925 kWh。评价端另接一份**合成**观测测试接口，主口径 4 个合格刻钟、3,597 个有效秒。示例评分不计入科研误差。参见[计划字段、续算和其他调用](plans/README.md)与[候选库的适用范围](registry/README.md)。

## 在空目录复算科研数据

复算使用 Python 3.12.14、NumPy 2.3.4、pandas 3.0.1、SciPy 1.18.1、Matplotlib 3.11.1、Pillow 12.3.0，Windows 11 与微软雅黑字体。程序不联网、不执行工作负载。运行前须已有同一授权仓库的 Training/step1–3 及修订材料，尤其是 `../step1/.runtime/nlr/*.npz` 的 598 份通道缓存、`../step2/survey/x04_curves.csv`、Step3 的原始作业、有效支持、时序窗口、分段表和图集。仅有公开文件无法重造原高频观测。

~~~powershell
& $py -B run.py rebuild --repo ../.. --out .runtime/independent_run
& $py -B run.py verify-local --repo ../..
~~~

第一条在本目录 `.runtime` 下新的空子目录先核对分组，再生成共同网格、拟合、重构、规划、复核、图件与决策。比较本次正式计算产物和复现副本。第二条还要保留项目仓库外的原任务包解压位置，用于核查完整保护清单。已有数据的查阅与接口示例不依赖该包。完整命令、缺件处理、失败定位及检查范围见[复现说明](reproducibility/README.md)。

## 从报告追到作业和时间窗

| 查证内容 | 入口 |
|---|---|
| 版本、分组及观察先后 | [协议](audit/protocol.md)、[分组](audit/splits.csv)、[锁定摘要](audit/lock.json)、[目视复看](audit/view.md)、[补检及修正](audit/supplement.md) |
| 工作量、来源、测量域与字段角色 | [297 份作业](results/jobs.csv)、[644 条字段统计](results/fields.csv)、[686 条观察](results/observations.csv) |
| 同作业能保留什么 | [形态与删减](reports/shape.md)、[同窗分数](results/shape/scores.csv)、[实际分支](results/shape/branches.csv) |
| 有限信息可预测什么 | [四档检验](reports/fit.md)、[预测](results/predictions.csv)、[供体](results/donors.csv)、[逐作业](results/scores.csv)、[刻钟](results/windows.csv)、[配对](results/comparisons.csv) |
| 历史阶段是否可复用 | [阶段与机制](reports/transfer.md)、[代表与能量](results/transfer/sealed.csv)、[案例分钟](results/case_minutes.csv)、[先结束上限](results/prior_transfer/scores.csv) |
| 时域、同步、卡时与缺项 | [规划报告](reports/planning.md)、[计划](plans/schedule.csv)、[参数](registry/parameters.csv)、[分项](results/pool.csv)、[年度刻钟](results/plan/B1_365d_900.csv) |
| 复核与限制 | [检查结果](audit/rechecks.csv)、[隔离](audit/isolation.csv)、[问题](audit/issues.csv)、[264 项决策](results/decisions.csv) |

验证折的估计见 [fit/registry](results/fit/registry.csv)，与正式情景候选库分开。从预测的 registry_id 查折参数，donors_key 关联供体表的 prediction_id，windows_key 关联逐窗的 prediction_id。相同结果共用窗以避免重复。所有尺度分区在 [S01](results/fit/windows_S01.csv.gz) 和 [X04](results/fit/windows_X04.csv.gz)。另有[细尺度分档表](results/fit/fine_summary.csv)。0 代表可见全段，1s 仅用于 S01，X04 用 export_interval。切片之间不可累加。

S01 归属 Vercellino 等，Dataset of Generative AI Workload Power Profiles，DOI 10.7799/3025227，DOE/NLR/ALLIANCE。保留[原声明](audit/NLR_NOTICE.md)。X04 依据[前期来源记录](../step3/README.md)来自 Wang 等 [LLM-PowerTrace](https://github.com/systems-power-review/AI-power-trace-explorer)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 标注。本研究进行筛选、分组、积分、分段和误差比较。原始缓存及临时网格不随正式结果复制。历史结论保持原状，本稿等待科研审查。
