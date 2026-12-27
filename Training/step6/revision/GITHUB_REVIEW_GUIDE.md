# Training Step6 专项修订 · 网页版审查导读

[中文科研主报告](reports/main.md) · [七项验收](audit/acceptance.csv) · [修订与问题处置](audit/attempts.csv) · [94 项复核](audit/rechecks.csv) · [图件索引](figures/index.csv) · [公开清单](PUBLIC_MANIFEST.csv)

本次审查针对 [Step6 原版 5bceefd5](https://github.com/LiYing-98/computational_load_to_power/tree/5bceefd5e64cff1bfcd4c84c2837981d540f4d28/Training/step6) 的专项修订。核心问题是仅凭硬件配置和占用计划，训练服务器除 GPU、CPU 以外的功率可以估到什么程度。审查稿状态为 `completed_with_blockers`。R03 物理定时与计量边界、R04 跨业务验证仍缺外部证据。新增候选均未批准。

## 从结论回到原表

| 审查问题 | 报告与可核对资料 |
|---|---|
| R00 用了哪个版本，原问题是否重现 | [预案](audit/protocol.md) · [实际输入](audit/inputs.csv) · [修前](tests/before/summary.json) · [修后](tests/after/summary.json) |
| R01 修复小时误报后能否检出真实漏计 | [年度程序](reports/hours.md) · [差异](cpu_patch/changes.diff) · [漏段注入](tests/omissions.json) · [漏电量窗](tests/hour_extra.json) |
| R02 是否正确去重，缺报机器如何计入 | [接口](reports/interfaces.md) · [差异](prototype/changes.diff) · [作业部署](plans/deployment.csv) · [逐机台账](plans/balance.csv) |
| R03 证据是否足够选时钟，电量与峰值是否一致 | [时间链](reports/timechain.md) · [曲线](reports/eagle.md) · [原列积分回执](audit/regrid.json) · [刻钟对照](results/eagle/paired900.csv) · [同时间集](results/eagle/same_time.csv) · [平滑损失](results/eagle/loss.csv) |
| R04 训练与推理能共享哪些量 | [迁移报告](reports/transfer.md) · [逐源判定](results/transfer.csv) · [三方案](results/transfer/strategies.csv) |
| R05 常值的必要代价和覆盖范围 | [简化估算](reports/approximation.md) · [表值](results/papers/levels.csv) · [留出明细](results/papers/folds.csv) · [下界](results/papers/bounds.csv) · [候选](results/candidates.csv) · [情景](plans/summary.csv) |
| R06 还需要哪些证据 | [补测设计](reports/measurement.md) · [逐次记录](results/measurement/runs.csv) · [覆盖](results/measurement/coverage.json) · [检查卡](plans/measurement_checks.csv) |

## 阅读口径

- B 为同窗整机输入减全部实装 GPU，仍包含 CPU。再扣完整封装 C 才得到 R。代理只与相同计量域配套。Eagle 的 B* 为时标假设下的诊断差额。
- 按 `row_id,i` 定位子段和序号。39,441 个原达标刻钟与 34,599 个双时钟共同满窗的分母不同。比较小时与刻钟净电量时应固定时间集合。子段自身均值使用了事后信息。
- 论文工况格、同源重复、假设情景分别核对，不能据此填写训练整机预测精度。缺项留空。Kestrel 的 334 个作业刻钟与 1,013 个主机刻钟是同一批运行的两个粒度。
- 较大的 CSV 可能无法在网页中完整预览。可通过原始文件或本目录压缩副本读取。仅下载本目录时，报告中的 15 处跨目录引用需回到原仓库查阅。

## 公开范围与复核

原交付 219 件包括[本地交付清单](reproducibility/files.csv)和其登记的 218 件，全部保持原字节。另附本导读、[轻量核验脚本](review.py)和[公开清单](PUBLIC_MANIFEST.csv)。公开清单排除自身。临时运行目录、原始受限遥测和本机环境均不随附，保留[来源与使用说明](audit/NOTICE.md)。

在本目录运行 `python -B review.py` 可用标准库核验两份清单，并从公开表重算部分关键统计。该检查仅涵盖公开结果和回执。[完整复现](reproducibility/README.md)还需原项目历史缓存、执行包及配套环境。
