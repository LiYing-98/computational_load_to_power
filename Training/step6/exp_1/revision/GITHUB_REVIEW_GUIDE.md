# Training Step6 扩展研究 1 专项修订 · 网页审查导读

[中文科研报告](reports/main.md) · [20 页 PDF](reports/main.pdf) · [完整科研审查包](review/Training_step6_exp_1_revision_科研审查包.zip) · [六项验收](audit/acceptance.csv) · [复算对照](results/recheck.csv) · [审查包复验回执](review/审查包复验回执.json)

**专项修订完成，整机独立验证仍受阻。** 本轮针对训练业务，研究服务器全部交流进线的有功功率。R01 至 R06 通过。46 次历史作业中合格的同窗全进线整机标签仍为 0。原版 T04、T05 待补证，不能据此确定整机预测精度、典型剩余功率或实装电源效率。

## 建议从这六个问题入手

| 问题 | 优先查阅的证据 |
|---|---|
| 1. 哪些量已含电源损耗，代理换域是否重复计算？ | [边界表](results/boundary.csv) · [同机对账](results/reconciliation.csv) · [量型与用途](results/domain.csv) |
| 2. 30 kW 下能否放下十个单机四卡扩散作业？ | [候选曲线来源](audit/sources.csv) · [逐只电源](results/units.csv) · [容量组合](results/capacity_grid.csv) · [U 的连续上限](results/cuts.csv) · [0.01 W 相邻点](results/U_cent.csv) |
| 3. 相同电量下，为什么刻钟有 51 个窗口越线，按小时汇总后没有？ | [五次曲线](figures/F01_windows.png) · [刻钟与小时](figures/F06_scale.png) · [逐窗值](results/windows.csv) · [均值替换](results/replacement_crossings.csv) · [非线性对照](results/nonlinear_summary.csv) |
| 4. 理论上限与可执行值是否区分？ | [九台原始缺陷](tests/old_precision.json) · [54 行复算](results/critical.csv) · [回填和邻点](results/returns.csv) · [误差预算](results/tolerance.csv) · [台数误判](results/risk_summary.csv) |
| 5. 取消作业是否被误当成正常完工证据？ | [逐次作业](results/runs.csv) · [完成与取消](results/terminal.csv) · [部署档位](results/profiles.csv) · [跨日换机响应](examples/responses/migration.json) |
| 6. 独立复算是否与程序回归分开验收？ | [原始档复核](tests/raw.json) · [主机行重建](tests/independent_windows.csv) · [29 项精度](tests/reference_comparison.csv) · [逐字段差异](tests/changes.csv) · [主入口测试](tests/gate.json) · [移交检查](reproducibility/handoff.json) |

## 读数时注意

- 2,711.19 W 为冻结的 GPU 与 CPU 代理合计，未含服务器电源损耗。以 30 kW、十台、无预留为例，固定分项的含损耗差额可回填 288.80 W，按五次训练前六小时的最高刻钟约束则为 203.67 W。两者回答的容量问题不同。
- 固定含损耗差额 240 W 与固定其他直流负载 U 为 150 W 是两条独立的条件路径，不能叠加。Delta 与 HPE 曲线是候选假设。曲线范围外为未知。
- 相同支持内的 120 个刻钟与 30 个小时都得到约 88.1096 kWh 的条件电量。五次作业中四次同批启动，窗口不独立，也没有十台同时越线的实测证据。
- 双机和八机 LoRA 的历史作业分别为 5 次和 6 次，均全部取消。允许回放分项或按明确日程试算，不能推断正常完工时间及全程电量。

## 下载、引用与复核

本目录展开了科研清单所列的 332 件文件及[清单本身](reproducibility/files.csv)，共 333 件。目录外层另附本导读和 [review 移交资料](review/)，其中保留完整 ZIP、提交科研审查时的复验记录和辅助核对程序。所有正式研究文件均保持原始字节。

复核时请单独下载 ZIP，在空目录中解压，进入 Training_step6_exp_1_revision 后运行 `python -B src/verify_delivery.py`。原核验器严格检查文件集合，请勿在带导读和 review 附件的 GitHub 展开目录直接执行该检查。HTML 交互需解压后本地打开 reports/decision.html。详细依赖及使用范围见 [复跑说明](reproducibility/README.md)、[32 组算例](examples/index.csv)和[来源与许可](audit/NOTICE.md)。

全仓状态比对中的 REVIEW 记录了结项时另一个研究目录新增的未跟踪路径。原 260 件、历史固定输入 72 件及 918 件受保护文件的内容核验均通过。见[结项记录](audit/end.json)和[未解决证据](audit/gaps.csv)。独立复核的算法和输入来源可查看[计算程序](src/independent.py)、[原始区间重建](src/raw.py)与[原版基线](https://github.com/LiYing-98/computational_load_to_power/tree/1e31b26cc431bbc728cb63afc2c4b4684bbdd304/Training/step6/exp_1)。

ZIP 的 SHA-256 为 `e003335d00136d90b2c822437ca9df2299619854ec41da7569bfe3ce9ea04d72`。
