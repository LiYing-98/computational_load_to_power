# Training_step1 网页分析指南

**研究结论有两条值得先复查。** Qwen LoRA 的 H200 相比 H100，平均板卡功率低 12.57%，每记录迭代电量高 7.90%。每种卡型只观测到一块板，各有三次调用。NLR 双节点作业中，扩散任务与 LoRA 的四卡功率中位差在共同观测期为 +50.18 W，换成中间 80% 时为 −38.55 W。比较前需要固定工作量定义、设备范围和时间窗。

[决策摘要](reports/executive_summary.md) · [完整报告](reports/final_research_report.md) · [图件目录](figures/index.csv) · [全部大表分片](web/index.md)

## 可直接交给网页版 ChatGPT 的分析请求

> 请先读本目录的决策摘要、完整研究报告和逐题判断表，再用统一主表与来源分表独立复核。重点检查 Qwen LoRA 的功率和单位迭代电量排序、NLR 双节点对照的窗口敏感性、节点证据去重，以及 B 和 R 的计量缺口。逐项列出依据文件、筛选键、计量边界、样本单位与反例，区分可支持的结论和证据不足的推断。遇到截断请使用 web/index.md 的连续分片，列明实际读到的文件和缺失范围。不要把重复调用当作独立硬件，不要混加重叠时间窗或不同端口。

## 从结论回到证据

|核对内容|优先读取|容易影响结论的条件|
|---|---|---|
|问题与结论|[逐题判断](results/verdicts.csv) · [可研究目标](results/readiness.csv) · [覆盖](results/coverage.csv)|本阶段是测量与比较研究，未训练预测模型|
|统计单位|[表格说明](CSV_GUIDE.md) · [字典](data/dictionary.csv) · [来源](sources/sources.csv) · [运行](data/runs.csv) · [窗口](data/windows.csv)|375 行运行或调用对应 6,081 条窗口记录，涉及多设备、重复测量和嵌套时间段。分表与统一表不可叠加计数|
|板卡对照|[分支报告](boards/report.md) · [作图值](boards/plot.csv) · [组对照](boards/contrast_groups.csv) · [全部对照](results/contrasts.csv)|辨别日志迭代、合成循环、真实优化器更新、有效 token。核对同板和跨板条件|
|NLR 分项功率|[作业](nlr/jobs.csv) · [任务间差异](nlr/between.csv) · [窗口对照](nlr/contrasts.csv) · [论文对账](nlr/paper_check.csv)|GPU、CPU 封装代理和整机输入各有测量边界。中间时段缺少事件锚点|
|时序与功率|[尺度统计](results/temporal.csv) · [功率统计](results/power_stats.csv) · [机理说明](reports/mechanism.md)|记录覆盖和时间箱会影响峰值。每一窗内按有效秒数核算电量|
|整机测点|[节点报告](node/report.md) · [KiltHub](node/kilt.csv) · [节点统计](node/power_stats.csv) · [组件](results/components.csv)|KiltHub 同源序列已去重。整机交流与直流不可混并。缺少同步采集时 B、R 未知|
|其他来源|[调查](survey/README.md) · [文献统计](data/literature.csv) · [排除表](data/exclusions.csv)|论文汇总、公开目录和实测时间窗分别处理|
|验收及限制|[验收表](audit/acceptance.csv) · [复核记录](audit/review.md) · [原阶段回执](reproducibility/receipt.json)|26 项通过，E01、E02 因缺同机同步计量而受阻。缺口不能按零处理|

## 读取与核验

所有主表都提供 UTF-8 CSV。大表保留整表和[顺序分片](web/index.md)，每片重复表头。只选其中一种读法。网页版无法展开 GitHub 表格时可点 Raw 或使用下方链接。只读到表头或前几行时请注明，不能据此声称完成整表分析。

[摘要原文](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Training/step1/reports/executive_summary.md) · [报告原文](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Training/step1/reports/final_research_report.md) · [分片表原文](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Training/step1/web/parts.csv)

在保留原文件字节及换行的目录中，用 Python 3.9 或以上执行 `python -B review.py`。此项核对公开文件摘要、分片逐行一致性、主键关联、窗口功率与电量、对照差值、图件和验收状态。完整原始日志积分复算需本地缓存、执行包和项目环境，参见[本地复现说明](reproducibility/README.md)。

## 公开版与原阶段的差别

- [公开文件清单](PUBLIC_MANIFEST.csv)逐一映射本地 171 个登记成品、原始清单和测试记录。新增阅读与验证文件不列本地摘要值。公开清单自身及仓库既有的 `test.txt` 不参与该清单。原阶段的[校验清单](reproducibility/outputs.csv)、执行回执和验收文字记录研究完成时的状态，包括当时未发布的说明。本次发布在该阶段结束后单独进行。
- 公开副本对 S05 的 8 条记录隐藏原作业标识、调度时长、状态和退出码，保留研究编号、时间差及分析统计。对 S15b 的 1,012 条窗口隐藏原计数器、温度和进程数的首末读数。统一表和分支表采用相同规则。空字段不表示数值为零。未改变功率、电量、对照结果、样本数或研究裁决。
- 仅提供研究成果、分析实现、测试和复核材料。未附任务执行包、私有映射、原始下载缓存和上游受限文件。源码中的本地目录和获取流程供追溯。读取公开成果无需执行下载或重建操作。

## 数据归属

[来源与版本清单](sources/sources.csv)记录逐来源许可和用途。NLR 保留[DOE/NLR/ALLIANCE 声明](sources/NLR_NOTICE.md)。Newkirk 等的 [KiltHub 数据](https://doi.org/10.1184/R1/29067572.v1)、[RRZE-HPC 记录](https://zenodo.org/records/20083679)及 [InternLM AcmeTrace](https://github.com/InternLM/AcmeTrace) 见 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，本研究分别作来源回连、目录核对或统计汇总。MLCommons [Training v4.0](https://github.com/mlcommons/training_results_v4.0) 与单卡资料的测量和许可边界详见分支表。Samsi 等的 [MIT Supercloud DCC](https://dcc.mit.edu/data/) 数据按原许可在本地分析，公开内容仅含研究者计算的统计与审查结论。各来源权利归原权利人。
