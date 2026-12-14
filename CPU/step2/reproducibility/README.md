# CPU_step2　公开版复核与重建

## 快速核对公开结果

在下载的 CPU/step2 目录运行以下命令。两项检查只依赖 Python 3.11 或以上的标准库，不下载数据，也不拟合模型。

~~~text
python run.py verify
python reproducibility/review.py
~~~

第一条命令对照[公开版文件清单](artifact_manifest.json)验证 SHA-256，第二条从[分析主表](../analysis_runs.csv)、[逐条预测](../05_simplification/scored_predictions.csv)和[代表窗 CSV](../CSV_GUIDE.md)重新计算功率、分箱及评价指标。CSV 中有些记录因缺少可比训练支持而不能评分。详见[公开版核对记录](public_checks.json)。

## 公开版与研究原件的区别

验收回执和阶段指纹对应原研究。发布时新增便于阅读的数值视图及标准库检查程序，保留已冻结的计量门、主结果、模型和全部图件。完整 CPU/GPU 高频单流与原始 ZIP 未上传，源成员清单内的文件名及原始节点标记来自上游公开数据。论文和第三方程序请按[外部证据](../reports/external_evidence.md)的原始链接查阅。工作区历史详细状态、原任务书只在研究本机保留。公开版的校验范围见[版本对照](release_scope.json)。部分本地脚本、测试和工作簿索引指向上述仅本地对象。历史快照与清单中的源哈希仍用于对照，不意味着每个上游文件都在本仓库内。

## 真实执行和覆盖

- 本地历史前后快照含 Git HEAD、排除本阶段新增文件后的完整状态及选定历史依赖。当前 CPU/step1 的冻结清单、历史 GPU 报告和历史公开子集都核过。仓库根部的课题认知文档按 history.py 指定的历史提交只读调取。原来的改动保留。这两份状态文件仅限本地。
- [首次隔离重建](replay_receipt.json)在临时目录用同一 ZIP、契约、固定候选锁、来源回执、必要的 CPU/step1 表和生产脚本重跑设计、六条原生流、服务快照、全部窗口、计量门和 B。历史公开子集交叉检查在原工作目录单独运行。对确定性产物比较哈希。
- [C 与 E 隔离重算](replay_ce.json)从固定的 A 及 D 配对表重新生成 C 数值与 E 登记、参数、预测和评分。登记、参数及回执含新 UTC 时间，这些 JSON 及其引用哈希会变化。分别核验引用文件后剥离变化的时间及相应引用哈希再检查语义，其他数值表逐文件比较。没有根据复算结果调参。
- [独立 A–C](independent_abc.json)只取若干原始文本窗口，以双指针重算有效交集、能量、均值，并复算主窗中位数、状态差、全部扫描组的相对极差及组内斜率。另按原始发布算法重建了 2,426 个官方总功率序列，见[求和检查](../01_data/upstream_reproduction.csv)。
- [独立 D–E](independent_de.json)基于 A 原始通道映射和 D 支持区间，复算全部代表窗口的时序及可辨识关联。在冻结样本上核查常量、线性绝对误差拟合最优性、有效预测、评分、配对差、失败记录和分尺度误差。该过程不复用原生产函数。没有重采硬件、全量二次独立重建 D、独立复现整套历史研究或证明仪表物理准确度。
- [测试](test_log.txt) · [汇总复核](independent_review.json) · [Excel](workbook_checks.json) · [离线笔记](notebook_checks.json) · [图件](../figures/source/render_checks.csv) · [最终验收](acceptance_receipt.json) · [全量文件指纹](artifact_manifest.json)

## 原始来源和位置

默认路径为 01_data/raw/dataset.zip。可将 NLR_ARCHIVE 环境变量设为同版本 ZIP 的绝对路径用于计算。预期 SHA-256 为 dcad6de800fb565d850b163902e2eddae48aabd1ed1c7336f9a1cdaf3012f137。先核对[资源和下载回执](../01_data/acquisition_receipt.json)、[许可与引用](../00_protocol/upstream_license_and_citation.md)与[来源表](../01_data/source_manifest.csv)。原始包已保存在原研究本机。若在另一机器缺失且获准获取相同资源，预先创建 01_data/raw，在有网络的独立副本运行 python scripts/acquire.py 取官方 v2。若版本、大小或指纹变化，应先核验再用。该入口不获取参考文献和历史项目。授权预算与本次实际下载量见回执，浏览器和检索系统的传输封装不计为本地资料正文。

## 从独立目录重建分析

以下命令会写文件，仅在空白复算副本执行。复制 scripts、tests、00_protocol、01_sources 和相邻 CPU/step1 所需只读表。公开 CSV 快速复核无需这些依赖。准备同名的各阶段目录、01_data/timeseries、04_temporal_analysis/multiscale_profiles、05_simplification/splits、05_simplification/parameters、reports、notebooks、figures 及子目录、reproducibility、.runtime。提供原包、archive_inventory.csv 与 archive_receipt.json。对于既有下载，直接沿用 acquisition_receipt.json、source_manifest.csv 和原始来源档案。若需重建来源登记，scripts/source.py 还需原 .runtime/parts/requests.jsonl、参考文件及脚本查证记录。该脚本不下载。保留旧验收回执作比对，不把旧评分表输入拟合。

```text
python scripts/design.py
python scripts/simplify.py register
python scripts/sensors.py
python scripts/windows.py
python scripts/gate.py
python scripts/upstream.py
python scripts/state.py
python scripts/association.py
python scripts/temporal.py calculate --jobs 3
python scripts/temporal.py summaries
python scripts/timeplots.py
python scripts/temporal.py report
python scripts/simplify.py forecast
python scripts/simplify.py score
python scripts/simplify.py report
python scripts/simplify.py figures
python scripts/charts_ab.py
python scripts/report_ab.py
python scripts/verdict.py
python scripts/dictionary.py
python scripts/figure_review.py
python scripts/notebooks.py
python scripts/workbooks.py build
python scripts/workbooks.py check
python scripts/review_abc.py
python scripts/review_de.py
python -m unittest discover -s tests -v
```

多进程数量只控制会话并行度，可调为 1。时间窗、资格与模型协议须保持原样。完整高频单流的再生成需要校验通过的原 ZIP。原研究还运行了 scripts/replay.py 和 scripts/replay_ce.py 进行同环境隔离比较。前者需要 ZIP 和历史 CPU/step1 的历史表。使用新副本时须相应变更绝对的原始包定位。scripts/history.py before 与 after 仅适合在原有 Git 布局做新的前后核对，不可覆盖历史回执。

工作簿用本机 Codex 的 Node、Artifact Tool 和容器检查工具，入口读取 CODEX_RUNTIME_ROOT、SPREADSHEET_TOOLS 或按 workbooks.py 的约定定位。字体使用 Microsoft YaHei 和 DejaVu Sans。四份笔记本在本机内核执行，导出为离线 HTML，不读取远程图件。跨版本字体、内核元数据、表格压缩、浮点求解和图像编码可能改变字节。核对时优先检查样本身份、单位、覆盖和数值。最终签收脚本 scripts/finalcheck.py 依赖已产生的回执和人工图件检查，本地 verify 无这些额外运行时要求。

## 许可与分发

原始 NLR 数据由 DOE/NLR/ALLIANCE 提供，完整许可与署名随原包和本研究提供。其他来源保留各自条款。本目录为经筛选的公开分析版本。使用或复制时须保留[完整声明](../00_protocol/upstream_license_and_citation.md)。
