# CPU Step 1 的公开数据与复核方法

[研究报告](../reports/final_research_report.md) · [科学判定](../05_evaluation/scientific_verdict.json) · [原研究验收](acceptance_receipt.json) · [公开版文件指纹](artifact_manifest.json)

## 直接复核

在下载的 CPU/step1 目录运行下面的命令，需要 Python 3.11 或更新版本，公开表复核仅使用标准库。保留原始文件字节与换行符以核对 SHA-256。

~~~shell
python -B -X utf8 reproducibility/run.py hashes
python -B -X utf8 reproducibility/run.py verify
~~~

第一条核对公开清单。第二条还会运行 [review.py](review.py)，按运行 ID 和候选对照 CSV，从窗口时长及分区能量重算代理功率，检查模型隔离、组内与组间关联、三种权重的 36 行主要误差指标及 144 行阈值覆盖。验证未调用 GPU 预测模型。

若安装了原研究所用的 pandas 和 PyArrow，可在另存的副本执行 [export_csv.py](export_csv.py)，从原始交付的 Parquet 与扫描分组再生三份便于网页分析的 CSV。[分析宽表](../analysis_runs.csv)为一行一次运行，[完整账本](../01_data/paired_run_master.csv)保留缺失项，[逐候选长表](../05_evaluation/scored_predictions.csv)为每次运行六行。所有表中的 proxy_only 仅指顶层索引 0 与 2 的同窗代理量。

## 原研究的复现边界

这里保留了研究数据、冻结协议、拟合参数、报告、已执行的 Notebook、代码、测试和原研究验收记录。公开目录不含原始委托文件、第三方处理源码副本或本机 Git 状态逐项列表。两个历史快照用原始清单的行数和摘要替代本机文件明细。源版本及原始任务书 SHA-256 见[版本记录](../00_protocol/source_versions.json)，测量定义见[计量协议](../00_protocol/measurement_contract.json)。上游处理代码可查阅[已固定的版本](https://github.com/ml-energy/data/blob/aaf4d45b8289d96c56c0fb1ebf86dd4d57fac66c/mlenergy/data/records/runs.py)。

研究目录原名为 CPU_step1，冻结哈希中的路径均保持这一名称。历史复现和测试还依赖未全部发布的本地源数据、694 份原始元数据头、Git 对象、原始协议附件和指定环境。拥有原研究仓库及已封存的 CPU_step1 目录时，可设置环境变量 CPU_SOURCE_REPO 指向该仓库，从公开目录运行 `python -B -X utf8 reproducibility/run.py replay`，按原归档的校验清单从头重算。附加 `--with-views` 可重建图表与工作簿。单独下载公开目录可以核对发布数据，不能替代对原始主机或原始采集头的审计。

- [原环境](environment.txt) · [历史开始摘要](history_before.json) · [历史结束摘要](history_after.json) · [原研究测试日志](test_log.txt)
- [独立核算](independent_review.json) · [隔离重算](replay_receipt.json) · [图表重算](view_replay.json) · [更正说明](../reports/correction_notes/supplemental_reason.md)
- [工作簿账本](paired_run_master_verification.json) · [贡献分析](contribution_results_verification.json) · [关联分析](association_results_verification.json) · [预测评价](prediction_results_verification.json) · [Notebook 与 HTML](notebook_checks.json)
