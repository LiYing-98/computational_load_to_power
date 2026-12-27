# Training Step6 网页版科研审查导读

本次审查有两个独立问题。一是训练服务器扣除 GPU 或进一步扣除 CPU 后，剩下的功率能否简化为每台常值。二是 Step5 年度 CPU 代理规划器的舍入误判是否已经修复。请先读[中文主报告](reports/main.md)，再对照[验收表](audit/acceptance.csv)与[未决事项](audit/unresolved.csv)。科研状态为 `completed_with_blockers`，尚待负责人审查。工程通过不代表实测精度已验证。

## 优先查三处

1. **时钟解释会不会改变稳定性判断？** 先看[读图记录](audit/visual.md)、[Eagle 时序分析](reports/eagle.md)及[独立事件核验](reports/events.md)。[原假设刻钟](results/diagnostic/q900.csv)内 39,441 个达到覆盖门槛，其中 36 个负差。[双假设表](results/diagnostic/alternative.csv)按 `row_id,i` 配对，只取两边都满 900 秒的 34,599 个刻钟。在该子集中，两种解释的负差分别为 35 和 0。逐窗绝对变化均值 22.68 W，95 分位 61.80 W。可回到[时标对照](results/diagnostic/clock_test.csv)、[波动比较](results/diagnostic/clock_dynamics.csv)与[独立复算](audit/alt_verify.csv)核对。两套条件差额均为 B* 诊断。不能因某套结果更平滑就认定时钟正确。
2. **工况均值可以外推多远？** 按[原表列](audit/paper_columns.csv)和[扣减结果](results/published.csv)核对 Vinnana 未工作卡是否全扣。再按[双机对照](results/means/paired.csv)和[同时留出两机同一任务](results/means/loo.csv)检查 Latif 的 64 条估算。留意 X-CLIP 反例以及 CPU 和冷却同时改变的问题。文献均值不代表逐窗观测。检查[候选决策](results/decisions.csv)及[禁用表](registry/parameters.csv)是否与[各来源资格](audit/coverage.csv)一致。
3. **年度补丁是否只改变数值守恒判断？** 比较[代码差异](cpu_patch/planner.diff)、[年度报告](reports/annual.md)、[十进制参照](tests/annual/decimal.csv)、[负例](tests/annual/negative.json)和[回归表](tests/annual/regression.csv)。检查 8 个全年算例、4 组跨网格和 2 组拆并池对照、173 项历史核查和 320 次调序。另查[规划接口](reports/interfaces.md)与[逐机明细](plans/balance.csv)，确认没有把已知分项当整机，或把含 CPU 的 B 与 CPU 重计。

![时钟敏感性](figures/F11.png)

## 文件范围和核验

- 收录本地[正式清单](reproducibility/files.csv)中的 201 份文件及清单本身，共 202 份。另附本导读、[公开清单](PUBLIC_MANIFEST.csv)和[只读核验程序](review.py)。原目录预先存在的 test.txt 与科研成果无关，不计入清单。
- [公开清单](PUBLIC_MANIFEST.csv)列出除自身外的 204 个文件。`sha256` 对应下载字节，`local_sha256` 对应本地原稿。198 份正式件原样保留。README 增加顶部导航，三份 reproducibility 下的 acceptance、preflight、run JSON 仅将工作区和用户目录前缀替换为 `$WORKSPACE` 与 `$USERPROFILE`。本地原清单和[原复跑记录](reproducibility/replay.csv)未改。原报告中的发布状态反映研究交付当时的情况。
- 获取完整目录后，在本目录执行 `python -B review.py`，使用 Python 3.10 或更高版本的标准库。它核验文件、表值差额、留一估算、刻钟和时钟统计及工程回执。完整研究复跑还依赖[本地历史环境和源数据](reproducibility/README.md)。原始遥测、论文原件、私有运行缓存及执行包未再发布。保留 [NLR 归属](audit/NLR_NOTICE.md)及[其他来源声明](audit/sources/NOTICE.md)。
- 若网页无法展开大表，请使用同版压缩包。可先读[图件索引](figures/index.csv)、[汇总分布](results/diagnostic/distribution.csv)和[各尺度支持](results/diagnostic/scales.csv)，再用 `row_id` 回连[子运行](audit/exposure_keys.csv)、原始作业及相关组。正式窗口、预测、评分和分折表有意只保留字段，详见[阻塞说明](audit/unresolved.csv)。
