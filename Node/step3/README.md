# Node_step3　服务器整机空闲功率与非 GPU 基础功率

**专项修订审查稿**　请先读[修订与冻结建议](reports/revision.md)、[主机疑点](audit/host_revision_flags.csv)、[分层误差](validation/host_revision_metrics.csv)和[原版与修订版核对](reproducibility/public_changes.csv)。原报空闲、严格裸空闲、说明性差额与同步差额应分别使用。本版供复核，是否冻结由研究负责人决定。

在 60 个冻结方向中，**10 个有整机参考点，4 个只有下界，46 个缺值**。10 项包含 5 个服务器试验方向、2 个集成认证方向、3 个厂商工具估算方向。严格裸空闲及可靠同步差额均为 0/52。整机参考已经含卡，不能再加一次运行 GPU 绝对功率。

[网页版分析导读](GITHUB_REVIEW_GUIDE.md) · [两页决策摘要](decision.md) · [完整研究报告](report.md) · [13 页 PDF](report.pdf) · [独立复核](reproducibility/README.md)

## 优先读取

| 研究问题 | 可直接读取的文件 |
|---|---|
| 各机器的整机、全卡与分项是什么 | [67 行合并速查表](analysis_reference.csv) · [原始条件](evidence/observations.csv) · [来源与页码](evidence/record_sources.csv) |
| 哪些有值，哪些只能给边界 | [184 项覆盖判定](parameters/coverage.csv) · [分母和分层统计](parameters/coverage_summary.csv) · [扩展配置另表](scope/extension_counts.csv) |
| 能否接 GPU 绝对功率 | [整机](parameters/whole.csv) · [非 GPU](parameters/non_gpu.csv) · [估算及假设](parameters/estimates.csv) · [下一阶段接口](results/step4_interface.csv) |
| 怎样用设备清单估计 | [18 个案例](examples/planning_cases.csv) · [26 行查询结果](results/planning_answers.csv) · [条件试算](results/conditional_answers.csv) · [字段字典](results/README.md) |
| 跨硬件能否泛化 | [认证主机验证](validation/host_metrics.csv) · [实装服务器留出](validation/installed_metrics.csv) · [同时变化的配置](validation/comparisons.csv) |
| 国产及共享设备怎样处理 | [昇腾工具估算](evidence/cn3/huawei.csv) · [受控变化](evidence/cn3/contrasts.csv) · [集成与共享域](parameters/integrated_shared.csv) |

![冻结的独立加速器服务器方向及重点待机需求](figures/01_scope.png)

## 三项研究结论

- **A　整机参数**。52 个独立加速器服务器方向中有 8 个参考点方向，4 个仅下界。原报空闲不保证全部卡无上下文。8 卡 H100 的 PDU 中位数和 IPMI 均值按测点分列。8 卡 B200 的 N06 仅能报大于 2,900 W。
- **B　非 GPU 基准**。8 个案例可作 T3 汇总差，含 1 个分摊案例。缺乏可核的同步或同权证明。正式 B_b_W 列为空，B_summary_W 仅用于说明。异源假设另存。
- **C　配置估算**。969 个认证机架配置归入 146 个平台组。完整字段 Huber 模型留平台 MAE 为 76.27 W、MAPE 为 30.94%。留厂商分别为 94.10 W、38.14%。实装服务器的 23 个平台在严格留出条件下均没有可比的独立供体，精度不可评价。

[主机专题](reports/host_analysis.md) · [实装证据](reports/field_evidence.md) · [计量核算](reports/accounting.md) · [时钟敏感性](reports/mixed.md) · [来源与公开范围](NOTICE.md)

发布版含研究结果、查询工具、主要分析代码和复核材料。任务书、第三方原件、厂商截图与本机缓存不随发布。原有 test.txt 保持原样。
