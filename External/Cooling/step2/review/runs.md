# 运行清单与独立复审顺序

按 [README](../README.md) 在新输出目录复现。以下路径均相对本记录。执行包原始压缩文件与解压副本保留，生成器、核查器和原始参数未作编辑。

| 顺序 | 运行内容 | 记录 |
|---|---|---|
| 1 | 隔离解压，核对原件 SHA-256，读取开场和任务书，运行包内合成年生成器 | [环境、命令和标准输出](generate.json)、[输入摘要](../data/year_2026_01/input_summary.json) |
| 2 | 按本地 Git 对象核对版本，旧版在独立解释器回放 | [比对](upstream.json)、[原始回放](legacy_01/summary.json) |
| 3 | 冬季点、判据、禁用 FC 的两策略新 DX 回放 | [9 组](check_probes_run.json)、[最终 DX](dx_01/repeat_02/summary.json) |
| 4 | 两套连续 8760 小时、逐日传态、跨月持久化，独立按 5 s 复算，绘图 | [独立复算与出图](audit_run.json)、[断点](repeat_run.json)、[固定重建](final_fixed.json)、[能力重建](final_capacity.json) |
| 5 | 三类 72 小时、14 个单因素配置，文件批量演示 | [仿真记录](studies_run.json)、[季节复验](final_seasons.json)、[敏感性复验](final_sensitivity.json) |
| 6 | 独立季节验收、补充测试、包内检查器 | [初轮日志](validation_run.json)、[季节逐步复算](seasonal_audit.json) |
| 7 | 补充步内撤限回归，重建所有结果，归档首次差异，更新受影响示例并复验 | [重建日志](final_run.json)、[首次示例差异](final_checks.json)、[最终示例与 23 项测试](final_checks_02.json) |
| 8 | 冬夜分解、失败轨迹、保护日志、策略差额和 R1b 暖天核对 | [边界](boundaries.json)、[R1b](r1b.json)、[差额明细](different_hours.csv)、[保护明细](K60_protections.csv) |
| 9 | 文件内容、上游保留和交付汇总 | [开工前后摘要](preservation.json)、[验收数据](acceptance.json)、[全目录校验表](SHA256SUMS.txt) |

年度独立程序从原始输入重建每一个 5 s 控制步。最大误差见 max_abs，首次非零差见 first_difference_by_group，首次超差见 first_failure，失败样本见 failure_samples。三季独立程序直接复用独立审计的量纲校验与记录结构。

原始验收口径、文件绑定和证据缺口详见[验收说明](../acceptance.md)。所有相同驱动的对照保持上游只读。
