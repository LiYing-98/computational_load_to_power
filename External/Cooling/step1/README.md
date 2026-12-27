# External Cooling Step 1

本目录交付单一受冷区的传统风冷直膨模型。版本 1.0.0 对应研究执行版 v1.0，状态为本地完成、待独立科研复审。继承 External_IT_step1 v1.0.1 的 `revision/run_01/after_02`。模型离线运行，只输出规划情景，未冻结。

**先看结果**　[研究报告 PDF](output/pdf/External_Cooling_step1_研究报告.pdf) · [带底表链接的报告](report.md) · [验收与复审索引](review/README.md) · [程序接口](API.md) · [参数与证据](data/parameters.md)

## 一条命令复算

在本文件所在目录运行。计算、自测、独立复算和 SVG 制图只用 Python 标准库，实测环境为 Windows 11、CPython 3.12.16。所有命令使用尚不存在的输出目录，重跑请更换编号。无须访问上游仓库、验收包或互联网。

```sh
python -B study.py --out results/my_run
```

该命令计算主日及全部规定网格、阶跃、稳态、热容、步长和迁移试验。主日、柔性、敏感性等 45 个文件组成一次完整运行，含完成清单。另有缺项注入、专项诊断、独立复算与原包验收，命令见 [复审索引](review/README.md)。如只想看接口结果，运行 `python -B examples/call.py`，无文件写入。

## 主要结果

| 百台规划日，5 秒步长 | 结果 |
|---|---|
| 24℃ 正常控制 | IT 13,151.14 kWh，制冷 2,992.58 kWh，小计 16,143.72 kWh |
| 制冷峰值及温度 | 13:15 起 154.27 kW，全天 24℃，无缺冷 |
| 15 分钟直接限电 10% | 最小持续削减 15.04 kW，恢复 700 秒，反弹 46.06 kW |
| 同一限电前预冷至 22.5℃ | 最小仍为 15.04 kW，平均增至 19.64 kW，恢复 605 秒，全天比 A 多用 7.57 kWh |
| 细步长复核 | 2.5 秒时 C 的 10% 限电首步未达。1.25 和 0.625 秒时 C1 的 B、C 五档均未通过首步要求 |

标准 5 秒结果对给定离散控制有效。限电首步对步长敏感，不能承诺实际容量。无匹配现场实测，暂不报告预测准确率。小计不含供配电损耗、照明电耗及其他辅助设施。不得将其写入全站总功率。

## 按用途查找

| 用途 | 入口 |
|---|---|
| 直接导入 | [cooling](cooling/__init__.py) · [内存调用示例](examples/call.py) · [对接 IT 表](connect.py) |
| 运行指定情景 | [run.py](run.py) · [简化版](configs/demo.json) · [详细版](configs/interior.json) |
| 主批处理 | [study.py](study.py) · [热工试验](experiments.py) · [网格与细化](grid_study.py) |
| 核对主要表 | [逐步](results/run_01/trace.csv) · [逐窗](results/run_01/windows.csv) · [四策略](results/run_01/metrics.csv) · [273 个键](results/run_01/flex.csv) |
| 证据和异常 | [资料登记](data/evidence_review.csv) · [额定核查](data/ratings.csv) · [故障明细](results/faults_01/faults.csv) |
| 独立复核 | [独立算法](independent.py) · [结果回执](review/independent_01.json) · [校验程序](verify.py) · [清单](review/SHA256SUMS.txt) |
| 图表与报告 | [图表说明](figures/README.md) · [图表程序](figures.py) · [可选 PDF 排版](make_pdf.py) |

`results/run_01` 是完整主批次，`results/run_02` 为本地独立重跑副本，复审包仅携带一份相同底表并附两套检查回执与逐文件比对。复审包不含原任务包、上游模型、私有绝对路径或缓存。只有在本地重跑 `connect.py` 时需要另备原 IT 成果，在执行原包检查器时需要另备其原件。
