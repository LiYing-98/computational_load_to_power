# 制冷 Step2 v2.1.0 专项验收

**程序与给定合成年度通过，设备精度及现场适用性待验证。** 按随包模板保留 [24 项验收矩阵](验收矩阵.csv)。21 项通过，R07 部分完成，R23 与 R24 因缺数据未运行。四类结论独立判断，不能用算例或校验脚本自测代替设备验证。机器读数见 [acceptance.json](acceptance.json)。

## 原始条件与复现

1. 先校验[输入包](runs/01/bootstrap.json)及解压文件清单，再按[版本核对](history/01/versions.json)隔离旧程序，复现[8 组历史切换](runs/03/logs/baseline.json)和[原审查脚本](history/02/comparisons.json)。旧机型标定点只在旧进程使用。[保全记录](preservation.json)的原始目录统计排除本 revision，Git 状态只对修订范围外取摘要。
2. 运行 [18 组设备](runs/03/logs/check_physics.json)、[17 组切换](runs/03/logs/check_switching.json)、[16 项接口](runs/03/logs/interface_test.json)、[迁移后 23 项单测](runs/03/logs/migrated.json)。传给包内 check 的是生产入口生成的实际值。[干净进程跟踪](runs/01/edges/clean_process.json)记录配置解析、step、heat、decide、choose、capacity、electric 及模块来源。手填、选表、单位与覆盖见[参数记录](runs/01/edges/parameters.json)。
3. 历史组与两组新参数都跑两种策略。包内 year.py 对 B 加 --fixture，A、C 用通用检查，再对 B、C 用[独立程序](independent.md)逐原生步重算。[年误差](runs/01/year_errors.csv)、[三季误差及步长差](runs/01/refinement.csv)分开列出。设备验收使用绝对 1e-8 或相对 1e-9，其他同口径默认绝对 1e-6 或相对 1e-9，计数和枚举相同。热残差另按量纲归一。四条新年度轨迹的年热平衡残差均为零，三季最大单步热残差约 5.36e-11 kJ。
4. [第二轮](runs/02/rebuild.json)和[第三轮](runs/03/rebuild.json)均按第一轮清单对比 242 项。压缩表按解压数据比较。清单覆盖三组年表及恢复、接口、三季主步和细化步、敏感性、输入、关键校验结果和事件。运行耗时、路径、压缩头、独立程序诊断和联合回放不计入这 242 项，后两类另查通过标志和量化差异。第二轮的历史 A 组恢复命令在[单独日志](runs/01/logs/A_restart02.json)，最终运行器将此步骤并入第三轮，使用随附历史快照。三轮不叠加为独立实测样本数。

## 失败留痕与反例

| 最小条件 | 修复或观察 | 证据 |
|---|---|---|
| 旧天气 available_kW=0、给定旧初态、内部步长 900 s、第二和第三刻钟越带 | 已分别修复零限额、初值、控制步校验及局部时标误用 | [旧版复现](history.md) · [修订版实值](runs/01/interfaces_actual.json) |
| 取 ΔT=9 K、请求=531.846 kW 热（7 K × 75.978 kW/K）、H=2 K | 原减除次序得 1.9999999999999991，临界等号误拒。改用 K × (ΔT−H) 与请求直接比较，未四舍五入 | [首次失败](runs/01/logs/migration.json) · [等号](runs/01/edges/thresholds.json) |
| 联合适配器重复使用 n 字段 | 分开统计段数和字段样本数后重跑 | [原异常](runs/01/joint/initial_failure.txt) · [最终回放](runs/03/joint/closure/summary.json) |
| 7 s 截窗、步中气象和动作改变 | 15 s 合窗分切电量差为零，状态一致。真实扰动与纯报表截窗分开核对 | [切窗](runs/01/edges/restart.json) · [步中变化](runs/01/edges/intra_step.json) |
| 第二小时缺失或越过低温域 | 已知前缀留存。整段功率和电量不补零 | [缺测](runs/01/edges/missing_hour/summary.json) · [越域](runs/01/edges/low_domain/summary.json) |
| −10℃、低 IT 配大空间 | 到达室内 20℃ 可信边界后停止，未调围护、增供暖或裁温续算 | [过程](runs/01/edges/oversized_room.json) · [缺口恢复](runs/01/edges/restart_after_gap.json) |

## 仍需取得的数据

R07 已有带出处、适用条件、单位换算和排除理由的[参数证据台账](data/参数证据台账.csv)。只有两项空气物性可在限定范围内推荐。R23 需要留出同型号不同负荷和干球温度下的净显冷量、实际风量、压升和整机电表。R24 需要独立站点按统一时间同步完整 IT、机房与室外温湿度、日射、设备动作、运行组合及制冷电表。数据取得后锁定选型和配置，先分温差及负荷检验留出点，再按不同日期核对站级时序的偏差、MAE、峰值、累计电量及事件偏差。

此次交给续6的是受控离线接入版本。未更换联合功率模型，未重算生产业务或站级供配电，未冻结。详见[接入边界](API.md)。
