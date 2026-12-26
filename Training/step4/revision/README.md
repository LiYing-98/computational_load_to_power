# Training_step4 专项修订　训练 GPU 功率规划与误差诊断

**[网页版 ChatGPT 分析入口](GITHUB_REVIEW_GUIDE.md)** · [中文主报告](reports/main.md) · [小表和分片](web/index.md) · [按问题查数据](results/decisions.csv) · [公开复核程序](review.py)

公开版保留原研究结果、图件和流程。下文的 `run.py verify` 和干净重放面向原工作区，依赖未公开的本地材料。在本目录使用 `python -B review.py` 可仅凭公开副本核对文件、抽取表、分片及核心统计。原输入清单中的缓存路径已替换为代号，详见[公开版与本地版逐项对照](PUBLIC_SCOPE.csv)。科研审查稿仍待审查。

**科研审查稿**　[主报告](reports/main.md) · [结论表](results/decisions.csv) · [修订前后](results/changes.csv) · [模型与调用目录](registry/models.csv) · [验收](audit/acceptance.csv) · [复现](reproducibility/README.md)

按既定设备和外部日程估算训练 GPU 条件负荷。主层 46 次 S01 和 122 份 X04，另 129 份受限记录仅作历史登记。原 Step4 文件保持只读。研究状态 `completed`，待负责人审查，未冻结、未部署。

| 审查问题 | 报告 | 主要数据入口 |
|---|---|---|
| R01　未知、跨刻钟和接续 | [原型修订](reports/r01.md) | [窗口](results/r01_windows.csv) · [续算](results/r01_replay.csv) · [接口](plans/README.md) |
| R02　扩散均值与形态 | [扩散诊断](reports/r02.md) | [逐作业](results/r02_jobs.csv) · [逐窗](results/r02_windows.csv) · [代表敏感性](results/r02/summary.csv) |
| R03　LoRA、QLoRA | [微调分类](reports/r03.md) | [配对](results/r03_pairs.csv) · [共同窗](results/r03_windows.csv) · [增量](results/r03_method.csv) |
| R04　配置使用及回退 | [筛选审计](reports/r04.md) | [字段](results/r04_fields.csv) · [误差](results/r04_errors.csv) · [填报与取值](results/r04_save.csv) |
| R05　哪些模型可用 | [规划选型](reports/r05.md) | [参数](registry/parameters.csv) · [调用结果](results/r05_calls.csv) · [年度](results/r01/annual.csv) |

另见[图件和数据键](figures/index.csv)、[同支持比较](results/comparisons.csv)、[目标隔离](audit/isolation.csv)、[独立复算](audit/rechecks.csv)、[未决问题](audit/issues.csv)。执行包 templates 下 16 个 CSV 均保留原相对位置、文件名和规定字段，可按表头读取，部分表尾追加支持及追溯列。CSV 为 UTF-8，空白表示缺值、不适用或无支持。R04 的 before_save、B3_plan、B3 分别对应保存之前、原预案、实际程序。相同对象在多层或敏感性表反复出现，不能跨层累加。

## 本地运行

在本目录使用已安装的项目 Python 3.12.14。PowerShell 可沿用工作区既有解释器。示例不会启动训练、下载或连接外部服务。

~~~powershell
$py = '../../../step4/.venv/Scripts/python.exe'
& $py -B run.py verify
& $py -B run.py preflight
& $py -B run.py r04
& $py -B run.py all
& $py -B run.py independent
~~~

`verify` 只核对成果及保护清单。`preflight` 复查两个固定副本和分组。`r01` 至 `r05` 可分别重跑，R05 使用本次已复核的 R02 作业表和 R03 评分表。`all` 先预检，再按任务顺序重建、独立核算和逐文件比对。`independent` 将既有结果复制至独立输出路径，只调用独立测试并核对各项结果。每次自动创建 `.runtime/` 下新目录，可用 `--out .runtime/新的目录名` 自定义。为避免覆盖，已有非空目录会拒绝。`compare --out .runtime/已有完整重放目录` 可重新核对。保留完整本地历史、工作区原始测量授权和仓库外的执行包目录是本地严格复现的条件，详见[依赖和阻塞处理](reproducibility/README.md)。

**只运行一个规划示例**可直接用本目录的修订生成器、参数表和计划，不需要接入实测数据。以下为新入场 16 卡 LoRA，首个刻钟整组约 7.6077 kW、1.9019 kWh。

~~~powershell
& $py -B src/plan_generate.py --plan plans/catalog/S01_LoRA_16_headless_S.json --registry registry/parameters.csv --out .runtime/example16
~~~

[实算原表](results/catalog/S01_LoRA_16_headless_S/pool_900.csv) · [状态与评分说明](plans/README.md)。研究示例只含 GPU 分项，不能用作全机或设施侧总量。

## 数据归属

S01 依据 Vercellino 等 Dataset of Generative AI Workload Power Profiles，DOI [10.7799/3025227](https://doi.org/10.7799/3025227)，归属 DOE/NLR/ALLIANCE。复制或再使用相关数据请保留[完整原声明](audit/NLR_NOTICE.md)。X04 依原项目归属 Wang 等 [LLM-PowerTrace](https://github.com/systems-power-review/AI-power-trace-explorer)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 标注。本次衍生处理为筛选、配对、同窗积分、误差分解、字段复算及图示。合成题、规划日历及事后诊断均与实测分开。原始受限通道未复制到正式成果。
