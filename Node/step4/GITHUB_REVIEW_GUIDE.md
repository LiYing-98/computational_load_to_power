# Node_step4 网页分析导读

**专项修订**　[变更与结论](revision/report.md) · [C1–C4 逐项复算](revision/supplement.md) · [变更逐行表](revision/changes.csv) · [验收范围](revision/README.md)。J4 功率与变化均为 W/通道。按时间筛选的五窗标定使用 493 窗，共同调档使用 494 窗，借值对照使用 495 窗。有限请求 107 对的 M0、M3 调档 P90 差为 0.058216 W。

建议先读[决策摘要](decision.md)、[研究报告](report.md)、[独立审查](tests/independent.md)，再使用以下几个表。GitHub 如不预览大表，可打开文件的 Raw 链接读取 UTF-8 CSV。小表与完整表取自同一次研究，不能合并增加样本量。

|资料|各行表示什么|可核实的问题|
|---|---|---|
|[analysis_pairs.csv](analysis_pairs.csv)|按来源、对照种类和测量层级汇总|3,755 个对照如何分布，哪些只具辅助用途|
|[analysis_models.csv](analysis_models.csv)|一种服务模式的共同留出集|K 标定的 M0 与 M3 在同一批 494 个窗、247 对上的绝对误差与调档误差|
|[idle/anchors.csv](idle/anchors.csv)|原机实测、报告值、估读值和情景分层|同型供体是否真正可用，跨机原报与严格裸空闲的差距|
|[kestrel/pair_summary.csv](kestrel/pair_summary.csv)|固定主机、模式和配对方式|后置短窗与运行档位对照的中位差、负差与波动|
|[newpairs/contrasts.csv](newpairs/contrasts.csv)|补充源的实验条件|服务器、桌面机、笔记本及策略变化的证据边界|
|[validation/extra_metrics.csv](validation/extra_metrics.csv)|一种方法在自身或共同支持上的表现|新增部署或负荷信息对误差与覆盖有何影响|
|[results/step5_interface.csv](results/step5_interface.csv)|历史参考、单态观测或候选比较|哪些记录可以作为 CPU 原机参数、节点或余项输入|

## 哪些数不能混算

1. 物理服务器、会话、窗口、插槽、候选对照是不同统计单位。21 个实体档案包含身份不完整的关联簇。NLR 每种模式一台主机、一次会话，跨模式差含机器与日期效应。
2. S0 是裸空闲，S1 是服务就绪且无请求或积压，S2 是任务运行。硬件 C-state 单独记录。功率差采用后减前，削减量为前减后。空白表示缺失或不准入，0 有独立含义。
3. NLR 的 64.1 W/颗来自跨节点统计，128.2 W/台为显式双路折算。不得与 230.26 W 直接拼成同机增量。ORFEO 的论文折算与相同节点名的独立时段遥测也不能直接相减。
4. 比较方法时先固定 evaluation_id、target 和测试窗口。P 表示事前规划、K 表示同机标定、X 为后验诊断。原历史全部留出 495 窗，有限模式有 1 窗未进入两两不重叠的共同对照。
5. 接口中 67 个历史参考已有 4 条链接到状态窗，另有 4,375 条观测及 3,755 条对照。只按 row_type 和对应资格取数。唯一合格 CPU 原机记录为 IJAVA_0，节点和余项正式准入均为 0。不能重复计入 CPU 基载或将 DRAM 加两次。

[八组主图](figures/) · [标定图](revision/09_calibration.png) · [部署与精度](revision/10_precision.png) · [程序与表格导读](README_研究成果.md) · [公开版检查脚本](reproducibility/review.py) · [文献定位及许可](evidence/sources.csv)
