# Training_step2 网页分析指南

[决策摘要](reports/executive_summary.md) · [完整研究报告](reports/final_research_report.md) · [六个问题的结论](results/verdicts.csv) · [图件清单](figures/index.csv) · [数据字典](CSV_GUIDE.md) · [大表分片](web/index.md) · [独立复核](audit/review.md) · [验收表](audit/acceptance.csv)

**首先核对功率的分母。** 在 Kestrel 上，21 个 LoRA 作业覆盖四种规模。8 卡和 64 卡两组各 5 个作业，按作业等权，每节点四卡均值下降 221.56 W。观测卡的合计平均功率从约 4.73 kW 上升到 34.32 kW。两组的批量、观测跨度和训练过程也有差异，无法单凭这些记录回答固定工作量的节电效果。

## 可复制给网页版 ChatGPT 的提问

> 请先读决策摘要、完整报告和 results/verdicts.csv，再沿下表复核 Q1–Q6。每题给出证据文件、筛选键、样本单位、独立复算、反例和结论可支持的范围。重点核对功率的计量边界、阈值改变后分解项的方向、相同时间范围内的重构误差、保存规则缺失对训练方式对照的影响、H02 和 H03 为何受阻。区分实测结果、事后重构和事前可知输入。遇到大表请用 web/index.md 分片，说明实际读取范围与无法检查的部分。只做科研审查，先别拟合预测模型或启动新阶段。

## 从判断回到数字

|问题|优先读取|复核时要固定的条件|
|---|---|---|
|Q1　同卡任务差异|[单板报告](boards/report.md) · [逐次调用](boards/points.csv) · [图一数据](figures/FIG01.csv)|按 hardware_id 和 phase 区分独立板卡与重复调用。比较 W3–W5 在 BRD063 和 A10 的差别。|
|Q2　简化曲线|[共同范围汇总](nlr/compression.csv) · [逐作业](nlr/simplification.csv) · [图五](figures/FIG05.png)|筛选 matched、origin_s=0。同一组 334 个完整刻钟对应 5,010 个分钟箱。先逐作业按有效秒加权，再取 46 个作业的中位数。重构使用同次观测，不能作为预测误差。|
|Q3　卡数与功率|[多机作业](nlr/jobs.csv) · [状态](nlr/states.csv) · [闭合表](results/closure.csv) · [方法变动](audit/method_changes.csv)|在 full、job 下比较 LoRA-02 与 LoRA-16。核对固定和相对三档的符号，再看协议后补查的两档。低谷没有应用事件锚点。|
|Q4　时间与电量|[图四数据](figures/FIG04.csv) · [单板组均值](boards/groups.csv) · [工作量](data/work.csv)|分开 core、steady、resume。比较 W、秒和 J/日志迭代。日志迭代无法直接换算成功更新和有效词元。|
|Q5　CPU 与整机|[节点报告](node/report.md) · [分项账](results/components.csv) · [处理更正](prior/corrections.csv) · [图六](figures/FIG06.png)|整机 AC、DC、GPU 与 CPU 代理分开。含互连分摊的量避免重复相加。缺同机同步的整机、全部实装卡和全 CPU 封装证据，B、R 保持空值。|
|Q6　最少输入|[输入表](results/inputs.csv) · [输入复查](results/input_checks.csv) · [图七配对](figures/FIG07.csv) · [保存规则](results/save_check.csv)|四卡导出有 251 条，主层 122 条。90 个主层配对会共用记录。从全参到 LoRA 或 QLoRA 的 8 个负差来自未报告保存规则的 4 个 H200 组。并行字段的两种措辞不能解释为不同策略。|

## 读表与核验

- [运行表](data/runs.csv)的 803 个键包含截段、单点、重试等记录。[窗口表](data/windows.csv)的 4,171 个键包含同一作业的多个重叠视图。先用 run_id 关联来源，再选 window_id、端口和掩码。各分支和统一表含同一批记录，不能相加。
- 网页若只显示部分行，请按[分片清单](web/parts.csv)的 first 至 last 连续读取，首尾均含。各片保留表头，每片最多 2,000 条记录。完整表和分片二选一。原文入口可直接打开[摘要](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Training/step2/reports/executive_summary.md)、[完整报告](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Training/step2/reports/final_research_report.md)和[逐题表](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Training/step2/results/verdicts.csv)。
- 需要数值复核时，在本目录用 Python 3.9 或以上运行 `python -B review.py`。它只读公开文件，核验指纹、分片逐字段一致性、主键、图件、历史回执、图七、分解与分钟和刻钟误差。`python -B science_checks.py` 单独输出 5 种分解与逐尺度误差。两者只用标准库。完整原始复算另需[原环境与缓存](reproducibility/README.md)。
- [逐文件差异](PUBLIC_SCOPE.csv)覆盖[原阶段 236 个封存文件](reproducibility/outputs.csv)以及该清单自身、核验日志和最终摘要。[公开清单](PUBLIC_MANIFEST.csv)登记实际公开字节数和 SHA-256，排除清单自身及原目录已有的 test.txt。原始清单、报告和[执行回执](reproducibility/receipt.json)中的“未发布”记录的是研究验收时点。本次公开整理在验收之后进行。30 项通过，H02、H03 受阻。

## 发布处理与来源

1. 保留各分支研究报告、作图数据、七组 PNG 与 SVG、实证统计、来源、方法、代码、测试和复核回执。数据源许可见[来源表](sources/registry.csv)与[计量说明](sources/context.md)。不附用户的执行包、外部原始归档、运行缓存和私有映射。输入文件路径部分换序号，受限标识留空。原始报告提到的本地路径供追溯。
2. S01 的分域、对齐、积分、分箱和组间对照基于 Vercellino 等的 [NLR 数据](https://data.nlr.gov/submissions/312)，保留 [DOE/NLR/ALLIANCE 许可和署名全文](sources/NLR_NOTICE.md)。节点去重与统计见 [Newkirk 等的 KiltHub 数据](https://doi.org/10.1184/R1/29067572.v1)和 [MLCommons Training](https://github.com/mlcommons/training_results_v4.0)，版本与提交见[节点登记](node/registry.csv)。
3. [MLSys·im S15a](https://github.com/prawalpokharel/mlsysim-serverless-gpu-energy-raw/releases/tag/v1) 和 [S15b](https://github.com/harvard-edge/cs249r_book/tree/b50b788ba87a2174233c394bf052b8ff214a83cb/mlsysim/paper/data) 只提供研究结果。S15b 的 6,603 个逐秒值留本地，另给[逐窗口有效秒加权均值及逐秒总体标准差](web/s15b_seconds_summary.csv)和[灵敏度分析](boards/sensitivity.csv)。事件表隐去 S15b 原始定位。
4. X04 取自 Jiansheng Wang 等的 [LLM-PowerTrace](https://arxiv.org/abs/2610.38315) 与[展示项目](https://github.com/systems-power-review/AI-power-trace-explorer)，公开训练筛选、四卡重积分与[配对分析](extension/method_summary.csv)，逐点四卡导出留本地。X06 由 Simone Gargiulo、Gabriel Kulp 的 [H200 数据集](https://huggingface.co/datasets/simgar/h200-power-workload-traces-10MHz_5s)选取训练组并重算事件和周期。X04、X06 和 KiltHub 资料依 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名。选样与处理见[补充调查](survey/report.md)。
5. S05 参考 Siddharth Samsi 等的 [MIT Supercloud Dataset](https://arxiv.org/abs/2108.02037) 与 [DCC](https://dcc.mit.edu/data/)。X09 参考 Ahmed Abdelaziz、Abdullah Azhar Al-Obaidi、Hany E.Z. Farag 的[数据集](https://doi.org/10.6084/m9.figshare.31654879.v1)和[论文](https://doi.org/10.1038/s41597-026-07496-6)。X09 目录许可字段为空，原包 LICENSE 明列 [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/)，与 S05 数据采用同一许可。两者公开独立研究统计和匿名核查信息，隐藏对象定位，逐箱与逐谷时序均留本地。见 [S05 窗口统计](survey/mit_windows.csv)、[S05 重构指标](survey/mit_simplification.csv)、[X09 窗口统计](survey/x09_runs.csv)与 [X09 重构指标](survey/x09_simplification.csv)。各来源权利归原权利人。
