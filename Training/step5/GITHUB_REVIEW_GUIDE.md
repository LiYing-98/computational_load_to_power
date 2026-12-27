# Training Step5　训练业务 CPU 功率研究审查指引

建议从[中文主报告](reports/main.md)、[任务验收](audit/acceptance.csv)和[验证及反例](reports/validation.md)开始。审查范围为 Kestrel 参考平台、每机四卡、两类训练、每物理节点双顶层 RAPL 代理功率。全部结论待科研审查，现有支持限已观测数据上的回顾性开发验证。

## 先看什么

| 关注点 | 网页可读表或图 | 核查依据 |
|---|---|---|
| 有哪些作业和主机，测到了什么 | [46 个作业](results/jobs.csv) · [第 2、3 节时序与对照](reports/observations.md) · [图件索引](figures/index.csv) | [计量口径](reports/metric_guide.md) · [主机分布](results/factors/grids.csv) · [硬件证据](reports/external.md) |
| 增加业务、规模和首段是否划算 | [增益小表](web/gains.csv) · [四组配对逐作业](web/pairs.csv) · [收益图](figures/C05.png) | [预案](audit/protocol.md) · [原始评分](results/scores.csv) · [全分层增益](results/gains.csv) |
| 真实前推能用多少历史 | [直接、回退和未知](web/coverage.csv) · [逐作业锁定预测](web/locked.csv) | [分组时钟](audit/groups.csv) · [历史折](audit/folds.csv) · [纳入与排除](audit/splits.csv) · [字段可见性](audit/fields.csv) |
| 按实测独立重算 | [334 个完整刻钟横表](web/quarters.csv) · [230 行作业评分](web/job_scores.csv) · [含回退的六个评价口径](web/service.csv) | [完整逐窗数据](results/predictions.csv) · [各方法概要](results/summary.csv) · [主机与时段抵消](results/sensitivity/cancellation.csv) |
| 结论在哪些作业上失效 | [最有利与最不利](figures/C01.png) · [N10742981 的历史](audit/independent/example_histories.csv) · [逐窗乘积](audit/independent/example_steps.csv) | [重复主机](results/factors/host_history.csv) · [按业务分段](figures/C06.png) · [起点敏感性](results/sensitivity/anchors.csv) |
| 规划人员实际需要哪些输入 | [建议及禁用场景](results/decisions.csv) · [条件参数](registry/candidates.csv) · [试算汇总](plans/summary.csv) | [规划接口](reports/interfaces.md) · [逐节点账本](plans/balance.csv) · [原型](src/planner.py) |
| 独立复核与未解决问题 | [复核表](audit/rechecks.csv) · [外部缺口](audit/unresolved.csv) · [问题修复](audit/issues.csv) | [复算程序](tests/independent.py) · [独立结果](audit/independent/checks.csv) · [空目录复跑](reproducibility/replay.json) |

## 复算要点

1. `web/quarters.csv` 仅取 `scheme=prior`、`scale_s=900`，每次作业和相对起点一行。按 `run_id` 聚合，不把重复窗当独立训练作业。`observed_W` 是平均每台 CPU 代理，`gpu4_W` 只作诊断。各模型有功率、误差、实际分支、支持类型和整组净偏差。网页小表保留源数值字符串，不使用报告展示的舍入值计算。
2. 成对直接比较时要求两个候选的 `_support` 都为 `direct`。含回退比较将 `fallback` 一并纳入。`unknown` 必须留空。作业内按 `valid_s` 加权平均绝对误差或绝对相对误差，再对作业等权。整组净电量偏差为各窗 `(预测 W − 观测 W) × valid_s × node_count / 3600000` 之和。逐窗绝差电量先取绝对值再加。每台物理服务器同一时段计一次。
3. C0 与 C1 的直接共同支持为 43 次、309 窗，MAE 从 11.41 到 6.01 W/节点。C1 含回退为 44 次、323 窗，MAE 为 6.27 W/节点。用 `web/coverage.csv` 核对缺历史的目标。审查扩散和 LoRA 的差别、业务构成偏移、主体与首窗、逐台极值及不同权重下的取舍。不可把先结束当作当时已拿到记录，代号不重叠也不证明实物身份。
4. `registry/candidates.csv` 仅供新计划试算。逐折估计见 [折内参数](registry/folds.csv)。已查看样本不能视为独立盲测。T06 的部分外部验证缺条件，不能推到部分卡、通用 CPU 封装、整机、跨硬件或设施精度。

## 交付和公开范围

[逐件对应表](PUBLIC_SCOPE.csv)记录 229 件原交付物的路径、字节和两版 SHA-256。223 件逐字节一致，含研究报告、全量统计表、计算源程序、图件、原型、参数、实际预测和独立复算结果。另 6 件只在发布副本作以下处理。

- README 加指引并通用化本机示例。`reproducibility/protected.csv` 将上游文件位置换成稳定代号，保留来源、顺序、字节及原摘要。`reproducibility/first_attempt.json` 用相对标识替换本机失败堆栈路径。
- `tests/brief_check.py` 采用通用的盘符检查，`tests/delivery.py` 的公开验证转至 `review.py`。`reproducibility/files.csv` 回填上述文件的新摘要。原清单另存于 [web/local_files.csv](web/local_files.csv)。历史运行回执中的源文件哈希对应当时本地版本。
- [公开清单](PUBLIC_MANIFEST.csv)覆盖本次增加的全部文件，清单自身除外。原目录已有的 test.txt 保持原样。未附原始包、第三方受限文件、运行缓存、环境和临时复跑目录。S01 来自 Vercellino 等发布的 [NLR 312](https://data.nlr.gov/submissions/312)，DOI [10.7799/3025227](https://doi.org/10.7799/3025227)。请保留 [DOE/NLR/ALLIANCE 完整许可及归属](audit/NLR_NOTICE.md)。X09 仅报告资格与统计，原始文件依源条款使用。

下载本目录后执行 `python -B review.py` 可用标准库复核清单、网页小表及主要刻钟指标。该程序不联网，不运行采集或训练。完整原始流复跑需要原授权工作区，详见 [README](README.md)。
