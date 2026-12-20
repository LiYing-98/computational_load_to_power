# Node_step4　LLM 推理服务器的 CPU 空闲功率与动态增量

**提交审查版 · 2026 年 12 月 20 日**　重点研究同一台物理服务器在裸空闲、服务就绪、推理运行和不同负荷档位间的 CPU 功率变化。所有功率默认以全部实装 CPU 封装合计的 W/台为目标，W/颗及代理读数单列。

[网页版分析导读](GITHUB_REVIEW_GUIDE.md) · [两页摘要](decision.md) · [完整研究报告](report.md) · [14 页 PDF](report.pdf) · [独立复核](tests/independent.md) · [来源与使用说明](NOTICE.md)

## 结论与边界

- 104 组需求共 728 项，其中 659 项适用。严格条件下没有可直接迁移到目标服务器的参数。扩展资料中，双路 Xeon E5-2630 v4 在一台普通服务器上实测合计 **20.85 W**，限原机使用。
- NLR 3 台主机的 2,424 个运行窗使用双顶层 RAPL 代理。在线定时与有限请求共 1,213 个运行和后置无活动短窗对照，中位差为 **4.597 和 4.367 W**。短窗均与客户端调用交叠，不能据此认定服务已排空就绪。
- Blackwell 一台双路 Xeon 8558 上，两个部署在五个需求档位的 CPU 均值为 **355.4 和 313.6 W**。同一组 8 个留出均值上，共用常量与分部署低档标定的 MAE 分别为 20.50 和 6.75 W。精度、模型、参与卡数和并行条件同时变化。
- 四种正式 LLM 差值均未取得合格配对。资料和程序已通过本轮验收，仍缺未知服务器外推、停接和卸载能力的独立实测验证。是否冻结由研究负责人决定。

## 网页版建议先读

|用途|小表|完整证据|
|---|---|---|
|范围和计量|[覆盖分母](parameters/coverage_counts.csv)、[主机与配置](evidence/hosts.csv)|[需求逐条核对](parameters/coverage.csv)、[来源定位](evidence/sources.csv)|
|配对与资格|[分析总表](analysis_pairs.csv)、[同机差值分布](parameters/pair_summary.csv)|[状态窗](evidence/windows.csv)、[逐路记录](evidence/socket_readings.csv)、[候选对照](evidence/pairs.csv)|
|空闲与变化|[空闲原报](idle/anchors.csv)、[22 组扫描](kestrel/scans.csv)、[Blackwell](parameters/blackwell_curve.csv)|[空闲专题](idle/report.md)、[NLR 专题](kestrel/report.md)、[新增实测专题](newpairs/report.md)|
|验证|[模型共同比较](analysis_models.csv)、[分层指标](validation/summary.csv)|[验证说明](validation/README.md)、[逐条预测和拒答](validation/predictions.csv)|
|规划与核算|[18 例查询](results/planning_answers.csv)、[规模情景](results/scenarios_scale.csv)|[核算专题](results/scenarios.md)、[下一阶段接口](results/step5_interface.csv)、[字段字典](results/field_dictionary.csv)|
|验收和复核|[计算验收](reproducibility/acceptance.json)、[公开版核验](reproducibility/public_check.json)|[公开版指纹](reproducibility/public_manifest.csv)、[本地重放](reproducibility/replay.json)、[同机补测计划](measurement_plan/README.md)|

![同一留出样本上的运行功率与调档比较](figures/05_models.png)

## 公开版复核

在 Node/step4 下使用 Python 3.12 标准库运行，无需下载原始实验包。

~~~shell
python -B -X utf8 reproducibility/review.py
python -B -X utf8 kestrel/check.py
python -B -X utf8 lookup.py --input examples/planning_cases.csv
~~~

公开快照包含派生数据、模型验证、八组图表及其底表、计算代码和测试回执。为便于阅读，首页和导读单独编排。原执行任务书、原包检查对象、工作区状态日志、第三方原始缓存不在本次发布范围。原研究记录中的复现命令和本地指纹指向当时的完整环境，详情见[版本与许可](NOTICE.md)。
