# 算力中心功率预测程序 · 阶段 0

[中文审查报告](review/报告_阶段0.md) · [17 项验收结论](review/acceptance.csv) · [问题与复测清单](review/issues.csv) · [机器可读汇总](review/summary.json)

本次以 `JointPower/step2/revision_1_1_1` 为年度计算后端，核查研究成果能否直接调用、从年度业务排程联算到中心入口功率，并在原工程之外独立运行。**17 项验收中 16 项通过，跨设备实测暂时阻塞。** 目前停在阶段 0，等待负责人审查。

## 复核重点

| 问题 | 本次实测结果 | 逐项证据 |
|---|---|---|
| 模型能否按组选择 | 本地 12 件模型全部匹配并调用。36 对专业组合通过 180 个有效点及 72 个越界拒绝测试 | [模型身份](review/models_12.csv) · [组合矩阵](review/model_pairs.csv) · [252 个测试点](review/model_points.csv) |
| 年度入口是否真的切换模型 | 在特征完整的四卡样例上，每对各运行 1 小时并核对实际选型。原始样例的可选组合数依输入而异 | [36 次试算](review/annual_pairs.csv) · [原始样例预检](review/evidence/matrix/stock_profile_readiness.json) |
| Workload 能否驱动 JointPower | 新生成 C 的 72 小时排程与 D 的 8,760 小时排程，各联算 72 小时。C 五入口、暂停恢复及跨日查询通过 | [业务重生成](review/workload.csv) · [接口检查](review/api_checks.csv) · [专业分项](review/modules.csv) |
| 冻结基准能否复现 | A、B 按全年，C、D 按 72 小时。16 轨实算、96 份输出逐字节比对、独立积分和三版历史复审均通过，4 对断点恢复一致 | [全期回归](review/tracks_16.csv) · [恢复对照](review/resume_pairs.csv) · [历史对照](review/evidence/tracks/historical_checks.json) |
| 能否独立部署 | Windows x64 同机异目录及独立解释器下 48 次对照通过。第二台设备、macOS 和再分发权限仍待核验 | [部署说明](review/portable/部署说明.md) · [逐次对照](review/portable/comparison.csv) · [分发边界](review/environment/distribution.csv) |

建议优先审查无在运训练时额定功率参数的使用标记、空训练明细的表头、断点读取路径的登记。相关证据见[参数与输出字段核对](review/evidence/chain/字段核对说明.md)、[额定功率对照](review/evidence/chain/tdp_probe.json)和[各专业接入边界](review/依赖与接入边界.md)。本次结果证明指定条件下可以复现冻结计算，现场预测精度仍需另行验证。

## 文件与复验

- [在线审阅目录](review/) 与 [阶段 0 独立审查包](P0_独立审查包.zip) 包含同一组 172 份文件。[交付校验回执](P0_交付校验.json) 记录 ZIP 摘要，包内的 [SHA256SUMS.txt](review/SHA256SUMS.txt) 覆盖除自身外的文件。
- 需要核对材料时，可按[复验说明](review/README.md)用 Python 3.12 标准库检查审查包。建议下载原始 ZIP 以保持字节和换行符一致。
- 公开材料仅含报告、清单、脱敏记录和复验工具。重新执行预测还需获得授权的模型权重、业务原件及对应的运行环境。报告中的本地运行编号和证据索引用于追溯，原始输出保留在本机。

