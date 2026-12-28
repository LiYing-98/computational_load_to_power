# 制冷 Step 1 v1.0.2 二次专项复审索引

**技术复验通过，待独立科研复审。** [7 页专项报告](External_Cooling_step1_v1.0.2_二次专项修正报告.pdf) · [报告正文](report.md) · [验收汇总](acceptance.json) · [复现命令](reproduce.md) · [本版文件清单](SHA256SUMS.txt)

建议先看[修前修后 28 条原值](assertions.csv)，再核对[同一步启停和共同前缀](edge_01/prefix.csv)及[首个越带与最终停算](failure.csv)。输入均属合成规划情景，`formal=false`。本轮未冻结、未推送，不作现场精度和可靠容量承诺。

## 01　反例与机制

| 问题 | 判定 | 证据 |
|---|---|---|
| 修前基线 | 符合原诊断，17/28 通过 | [本地来源](provenance.json) · [修前汇总](../v102_before/summary.json) · [原始观测](../v102_before/edges.json) |
| 指令起点、终点及启停 | 通过，提前出力差异消失 | [工况](edge_01/inputs.json) · [21 个场景](edge_01/cases.json) · [128,845 段明细](edge_01/segments.csv.gz) |
| 无作用指令与有效正例 | 通过，0% 无合格量，5% 交付 8.3379375 kW | [原始键对照](assertions.csv) · [混合候选](edge_01/batch.json) |
| 首个失效与停止 | 通过，615 秒为首个越带步起点，620 秒严格撤令，855 秒主策略停算 | [温度图](failure.svg) · [原始步](failure.csv) · [缺项和失效屏蔽](edge_01/protection.json) |
| 独立核对 | 通过，73 组共同区间对照最大差为 0 | [逐段复算程序](edge_audit.py) · [收支摘要](edge_01/summary.json) · [前缀](edge_01/prefix.csv) |
| 新增单元测试 | 通过，19 项 | [测试源码](../../tests/test_real_edges.py) · [旧底本失败留痕](test_v101.log) · [修正后](unit_dev03.log) |

主策略与严格轨迹均保留真实施令段。第 61.2 至 63.7 秒没有可用爬坡余量，交付下界为 0。第 121.2 至 123.7 秒的同请求可削减 8.973737 kW。两条轨迹的能量和失效均按各自实际动作区间计算。详见[接口说明](../../API.md)。

## 02　逐批验收

| 项目 | 第 3 批 | 第 4 批 |
|---|---|---|
| 从输入生成的 100 个文件 | [结果](../../results/run_03/) · [清单](../../results/run_03/completed.json) · [运行时间](timing_03.json) | [结果](../../results/run_04/) · [清单](../../results/run_04/completed.json) · [运行时间](timing_04.json) |
| 自动验收 | [通过](../v102_after_03/summary.json) · [原验收器](../v102_after_03/original_kit/summary.json) | [通过](../v102_after_04/summary.json) · [原验收器](../v102_after_04/original_kit/summary.json) |
| 28 条专项反例 | [28/28](../v102_after_03/retest.json) · [原值](../v102_after_03/edges.json) | [28/28](../v102_after_04/retest.json) · [原值](../v102_after_04/edges.json) |
| 原 51 项及新增 19 项单测、29 组异常 | [单测](../v102_after_03/original_kit/unit.log) · [异常](../v102_after_03/original_kit/faults/faults.csv) | [单测](../v102_after_04/original_kit/unit.log) · [异常](../v102_after_04/original_kit/faults/faults.csv) |
| 26 项时序、53 项接口 | [时序](../v102_after_03/original_kit/clocks.json) · [接口](../v102_after_03/original_kit/contracts.json) | [时序](../v102_after_04/original_kit/clocks.json) · [接口](../v102_after_04/original_kit/contracts.json) |
| 50 组件、标准日 | [组件](../v102_after_03/original_kit/legacy/probe.json) · [标准日](../v102_after_03/original_kit/legacy/day.json) | [组件](../v102_after_04/original_kit/legacy/probe.json) · [标准日](../v102_after_04/original_kit/legacy/day.json) |
| 546 键、8 组响应、13 组情景 | [网格](../v102_after_03/original_kit/grids.json) · [响应](../v102_after_03/original_kit/response.json) · [情景](../v102_after_03/original_kit/scenarios.json) | [网格](../v102_after_04/original_kit/grids.json) · [响应](../v102_after_04/original_kit/response.json) · [情景](../v102_after_04/original_kit/scenarios.json) |
| 独立方程重建 | [通过](../v102_after_03/independent.json) | [通过](../v102_after_04/independent.json) |
| 冻结 IT 联调，96、96、40 窗 | [通过](../v102_after_03/link/connection.json) · [保留 96 行](../v102_after_03/link/v02_gap_it_cooling.csv) | [通过](../v102_after_04/link/connection.json) · [保留 96 行](../v102_after_04/link/v02_gap_it_cooling.csv) |

[重复性核查](../v102_repeat_03_04.json)为 100/100 文件相同。跨版本单列[文件比较](cross/files.csv)、[字段比较](cross/changes.csv)、[共同键](cross/grid.csv)、[摘要](cross/summary.json)和[差异解释复算](explained.json)。全部 12 份计算输入摘要及清单次序一致。

## 03　源码、追溯与复现

- [计算源码](../../cooling/) · [版本差异](v101_to_v102.diff) · [主动变更清单](source_changes.json) · [当前 42 项程序和输入摘要](source.json)。
- [旧件](../v102_preserved/files.json) · [保护记录](protection.json) · [恢复工具](restore_v101.py) · [旧清单复验](restored_verify.log) · [旧单测](restored_tests.log)。受审底本为 [55a85fa](https://github.com/LiYing-98/computational_load_to_power/tree/55a85faa0bc43603301614341753ac96e7c61047/External/Cooling/step1/revision)，冻结 IT 为 [27ac6e1](https://github.com/LiYing-98/computational_load_to_power/tree/27ac6e1fc764a8d1dde3ec143d8b60118b666ef5/External/IT/step1)。
- [当前验证器](../../verify_v102.py) · [清单生成前绑定核验](receipts.log) · [8 个反向校验](binding_controls.json)。程序验证、外部检查和独立科研复审三者分别记录。
- 增量包按 `revision/` 相对路径组织，含修正后的可运行模型、两批完整计算结果、专项证据及原件副本。可直接阅读或在新目录重算。完整旧版保护校验、跨版本比较与恢复另需受审底本。请在空白临时目录复制本地修前 383 项交付，或取出上述 Git 提交并取得 Git LFS 原包，再把增量包中的 `revision/` 合入该**临时副本**。不要覆盖原始研究目录。外部执行包、上游数据和私人环境文件不随包分发。
