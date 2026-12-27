# Training Step6 专项修订

**状态为 completed_with_blockers，待科研审查。** 当前可以给出冻结范围内的已知分项、未知台时和单位偏差影响。仅凭配置与占用，尚不能可靠给出每台训练服务器扣除全部 GPU、CPU 后的通用瓦数。没有新增获批参数，未进入 Step7。

先读[中文科研主报告](reports/main.md)，按[分项验收](audit/acceptance.csv)、[独立核对](audit/rechecks.csv)及[问题处置](audit/attempts.csv)审查。固定基线为 [5bceefd5](https://github.com/LiYing-98/computational_load_to_power/tree/5bceefd5e64cff1bfcd4c84c2837981d540f4d28/Training/step6)。

| 问题 | 本轮发现 | 复核入口 |
|---|---|---|
| 年度 CPU 与训练接口 | 节点小时 5→10/10，接口 8→18/18。已知、未知漏段和首中末漏电量窗均能检出 | [时间](reports/hours.md) · [接口](reports/interfaces.md) · [版本对照](reproducibility/changes.csv) |
| Eagle 时间 | 34,599 个共同刻钟两解平均绝差 22.68 W。净电量差小不代表峰值一致 | [采集链](reports/timechain.md) · [曲线](reports/eagle.md) · [图索引](figures/index.csv) |
| 训推复用 | 无合格跨业务同域配对。可复用字段与核算规则，共享瓦数待证 | [迁移报告](reports/transfer.md) · [迁移表](results/transfer.csv) |
| 简化代价 | 空闲代替运行会低估。Latif 两机大模型共用 B 的样本内最坏绝差至少 584 W | [常值与分档](reports/approximation.md) · [候选](results/candidates.csv) · [误差](results/errors.csv) |
| 规划情景 | 9/9，另核改值及 12 个计划。单机扩散 15 分钟已知 0.677798 kWh，另加未知的 0.00025r kWh，r 单位为 W | [逐机账](plans/balance.csv) · [汇总](plans/summary.csv) · [部署](plans/deployment.csv) |
| 补证 | 现有 46 次训练可接回完整整机输入为 0/334 作业刻钟、0/1,013 主机刻钟 | [方案](reports/measurement.md) · [核对卡](plans/measurement_checks.csv) · [设计](plans/measurement_design.csv) |

## 本地核验与使用

在本目录用 Python 3.12 启用断言运行。第一条离线核对交付摘要。第二条利用原项目只读缓存及仓库外执行包，在新的本地临时目录完整重算并与交付逐件比较。第三条运行冻结分项的单机示例，整机总量保留空值。

```powershell
$py = '../../../step4/.venv/Scripts/python.exe'
& $py -B -X utf8 src/verify.py
& $py -B -X utf8 src/verify.py full
& $py -B -X utf8 prototype/scenario.py plans/requests/SD.json
```

详细条件、独立复跑差异及回退见[复现说明](reproducibility/README.md)。回退时停止调用本轮 CPU 和节点副本，改用固定版隔离入口，不覆盖原文件。原版本会重新出现已记录的误报与接口问题。保留[来源与许可](audit/NOTICE.md)。本地 .runtime 仅供复核，含原始输入和中间结果，不属于正式交付，不随成果外发。
