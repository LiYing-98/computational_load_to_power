# 公开版独立复核

在 CPU/step3 目录使用 Python 3.10 或以上版本执行下列命令。仅使用标准库，无需网络或任何原始归档。请保持下载文件的原始字节，Git 自动转换换行符会导致逐字节哈希不一致。

```text
python -B reproducibility/review.py
```

脚本检查[公开清单](public_manifest.json)中的 SHA-256、相对链接和关键统计。它从审计表重建六组代理和三组新旧论文汇总，检查两张网页表、文献归一化、参考成员及 D0 准入结果。清单不含自身及目标目录原有的 test.txt。三个 Notebook 在公开裁列表上执行，需安装 [研究环境](environment.txt)中列出的 pandas、NumPy 和 IPython。打开后从首格顺序执行即可。

## 完整研究和公开文件的关系

- [本地研究验收](acceptance_receipt.json)及[独立审查](independent_review.json)记录完整研究时点，公开回执省略工作区身份和原有变更明细。完整研究的文件数、输入哈希及测试数量只对应本地冻结版本。candidate_lock.json、cohort_manifest.json 和各份独立审查结果中保留的原始哈希用于溯源。
- 公开包提供报告、图表、结果表、准入索引、条件参考接口、两个汇总工作簿及裁剪后的分析 Notebook。运行主表保留 8,883 个主键和分层，未通过描述筛选的功率留空。TokenPowerBench 删除原始嵌套域、原始逐通道读数及其他遥测明细。论文表保留研究所需的条件事实和计算结果。
- 任务书、作者联系草稿、原始档案、外部代码、受限输入、含原字段的审计工作簿、完整构建脚本及本机工作区记录未发布。源清单中的归档路径、原始字段字典及完整报告提到的本地复算命令仅作溯源。公开复核无法重建原始传感器记录。
- 许可、修改说明和上游来源见[署名与使用范围](../00_protocol/upstream_license_and_citation.md)及[版本索引](../01_sources/source_registry.csv)。WattGPU+ 的派生筛查数据按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 标注。NLR 的原始许可全文保留。
