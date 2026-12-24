# Training_step1　训练任务功率与电量

**供网页版 ChatGPT 分析**　[阅读指南及分析请求](GITHUB_REVIEW_GUIDE.md) · [大表分片](web/index.md) · [公开清单](PUBLIC_MANIFEST.csv) · [公开复核](review.py)

本目录保留阶段报告、数据表、图件、源码和验收材料。公开副本已隐藏少量作业标识和第三方原始读数。验收回执中的发布状态指原研究完成时点，公开版差异见[发布说明](GITHUB_REVIEW_GUIDE.md#公开版与原阶段的差别)。

**先核实完成的工作量和阶段时长。** Qwen LoRA 两款卡的对照中，较低功率对应更高的每记录迭代电量。NLR 双节点训练的两类任务在整个记录和中间 80% 的功率高低次序相反。两项证据都不支持把单一平均功率直接移用于规划。

[决策摘要](reports/executive_summary.md) · [完整研究报告](reports/final_research_report.md) · [研究判断](results/verdicts.csv) · [验收表](audit/acceptance.csv) · [复核记录](audit/review.md)

![三量对照](figures/F03.png)

图中为单卡合成视觉任务的计量段，仅用于检验功率、时长与电量的关系。LLM 记录另见[同板对照](figures/F02b.png)与[多机负荷](figures/F02.png)。

## 阅读顺序

1. [机理、真实更新和工作量](reports/mechanism.md)，[字段字典](data/dictionary.csv)。
2. [统一表阅读说明](CSV_GUIDE.md)，[来源](sources/sources.csv)，[运行](data/runs.csv)，[窗口](data/windows.csv)，[论文统计](data/literature.csv)。
3. [NLR 数据对账](nlr/paper_check.csv)，[单卡](boards/report.md)，[节点](node/report.md)，[其他公开来源](survey/README.md)。
4. [图表索引](figures/index.csv)，[逐目标覆盖](results/coverage.csv)，[后续建议](reports/next_step.md)。

研究成果含 375 行运行或调用记录、6,081 窗，计数存在嵌套。B 与 R 均无合格同步实测。本阶段不拟合模型、不重跑推理、不改历史工作区，也不包含后续研究。原始缓存、主机映射及执行包不用于再发布。NLR 数据来自 DOE/NLR/ALLIANCE，见[许可与署名](sources/NLR_NOTICE.md)。

## 公开版复核

用 Python 3.9 或以上运行 `python -B review.py`，仅需本目录下的公开文件。请保留原始字节和换行。

## 原研究环境的离线复核（需要本地数据与执行包）

从本目录在 PowerShell 使用项目已有环境。重建会新建隔离目录，保留正式结果。

```powershell
& '..\..\step4\.venv\Scripts\python.exe' -B -u run.py rebuild
& '..\..\step4\.venv\Scripts\python.exe' -B -u run.py verify
```

[复现范围、依赖与缓存](reproducibility/README.md) · [验收回执](reproducibility/receipt.json)
