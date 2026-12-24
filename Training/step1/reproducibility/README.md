# 离线运行与核验

工作目录固定为本阶段根。Windows 11，Python 3.12.14，主分析沿用仓库 step4 环境的 NumPy 2.3.4、pandas 3.0.1、pyarrow 25.0.1、Matplotlib 3.11.1、Pillow 12.3.0，中文字体 Microsoft YaHei。PDF 解析调用本机运行时的 Python 3.12、NumPy 2.3.5 与 pypdfium2 5.14.0，换机时可用 STEP1_PDF_PYTHON 指向等价解释器。禁用字节码缓存，图形缓存留在 .runtime 内。没有调用上游预测程序。

## 获取与重建分开

- [历史输入清单](upstream.csv)按仓库相对路径定位。NLR 的 CPU/step2/01_data/raw/dataset.zip 与登记 v2 摘要一致。初次从原始归档解析原数组的命令为 `python -B src/extract.py`，在缓存不存在时也可通过 run.py ingest 进入。主复现用现有 .runtime/nlr 的 598 份分通道数组，校验缓存索引哈希，同时回读原包元数据及全部聚合曲线。另一路直接从原包核四次作业。[许可](../sources/NLR_NOTICE.md)须随副本保留。
- S02/S03/S13 复用已封存 PDF、摘要和逐节点表。S04 按 [版本和对象](../node/objects.csv)、[索引](../node/index.csv) 从 MLCommons 的 training_results_v4.0 固定提交取得 smc-ac-power 与 smc-dc-power 的公开文件，按 Git blob 去重存入 .runtime/node/blobs。目录与政策材料见 [分支说明](../node/report.md)。S15 另需本地 A4 文件和 [双种子补件](../boards/cache.csv)，仅在需要恢复时由 tests/boards_fetch.py 获取。
- S05–S14 的原始下载在 .runtime/survey。按[获取记录](../survey/download_log.csv)中的 URL、Range、版本和 SHA-256 复查。受许可及动态入口影响，重新获取与原始缓存字节一致性不作保证。分块记录与工具入口见[分支说明](../survey/README.md)。缓存均仅供本地，未纳入可分享表。
- 获取操作不属于下列离线命令。执行包留在 Training_step1_kit，内容未改。缺缓存不得依赖网络自动回填。离线表示不用网络，仍需本地原件和依赖。

## 两条实际执行的命令

```powershell
& '..\..\step4\.venv\Scripts\python.exe' -B -u run.py rebuild
& '..\..\step4\.venv\Scripts\python.exe' -B -u run.py verify
```

第一条在新的 .runtime/replay_* 中重建各分支、汇总表、图件与独立复算，逐文件和正式目录对照。[实际重建回执](rebuild.json)保留输出摘要。它重建计算成果，不生成叙述型结论、原始协议或人工验收状态。第二条验证上游及[成品](outputs.csv)指纹、表键和计量规则、异常测试、节点检查、调查复核与执行包规定格式。使用环境变化可能导致浮点末位、字体和渲染文件指纹差异，需逐项复核。成品清单不包含自身、最终运行终端记录、缓存和执行包。判断表可从 src/decisions.py 的明确科研裁决重新导出，不能把它当作自动假设检验。

[核验边界](../audit/review.md) · [运行记录](tests.txt) · [阶段回执](receipt.json)
