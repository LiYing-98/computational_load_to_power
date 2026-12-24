# Training_step2　训练负荷的功率水平、阶段时长和曲线简化

**供网页版 ChatGPT 分析**　[阅读指南与分析提问](GITHUB_REVIEW_GUIDE.md) · [完整报告](reports/final_research_report.md) · [大表分片](web/index.md) · [差异清单](PUBLIC_SCOPE.csv) · [文件校验](PUBLIC_MANIFEST.csv)

本页为研究验收后单独整理的公开版。原阶段的日志、回执和报告保留当时的发布状态。原始数据包和部分细粒度记录只在本地保存。校验本目录用 `python -B review.py`，仅需 Python 标准库。请保留原文件换行。

**核心发现**　在 21 个 Kestrel LoRA 作业中，从 8 卡到 64 卡，按节点均摊的四卡功率下降 221.56 W。按深谷与其余时段分两档，两种判据下占时变化均贡献约 −170 W。若细分高位和过渡，水平项方向会随阈值改变。事件因果和跨站点适用性仍缺证据。

[决策摘要](reports/executive_summary.md)　·　[完整科研报告](reports/final_research_report.md)　·　[下一步建议，待审](reports/next_step.md)　·　[逐题判断](results/verdicts.csv)

![规模与分解](figures/FIG03.png)

## 审查顺序

1. [协议](audit/protocol.md)、[补充方法](audit/method_changes.csv)、[来源与计量](sources/context.md)、[R01–R05 更正表](prior/corrections.csv)。
2. [数据字典与关键筛选](CSV_GUIDE.md)、[按题支持](results/question_support.csv)、[运行](data/runs.csv)、[窗口](data/windows.csv)、[分项](results/components.csv)。[公开大表分片](web/index.md)按记录号定位。
3. [多机作业](nlr/jobs.csv)、[贡献分解](results/decomposition.csv)、[分钟与刻钟](nlr/compression.csv)、[单板](boards/report.md)、[整机](node/report.md)、[公开资料补查](survey/report.md)、[X04 反例分层](results/save_check.csv)。
4. [图表索引](figures/index.csv)、[输入需求](results/inputs.csv)、[独立复核](audit/review.md)、[逐项验收](audit/acceptance.csv)、[复现说明](reproducibility/README.md)、[执行回执](reproducibility/receipt.json)。

## 交付边界

30 项行动通过。H02、H03 未取得同机、全实装卡、同步整机和完整封装的相应交集，B 和 R 不可核算。原始归档、私有时标与缓存材料限本地使用。已对比历史指纹，未改写 Step1 和其他历史研究，未拟合预测模型、实机训练、重跑推理或发布。等待研究负责人审查。

### 原阶段离线重建（需完整本地研究环境和未公开输入）

```powershell
& '..\..\step4\.venv\Scripts\python.exe' -B -u run.py rebuild
& '..\..\step4\.venv\Scripts\python.exe' -B -u run.py verify
```
