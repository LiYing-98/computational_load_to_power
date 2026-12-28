# Training Step6 · Exp 2 专项修订

**本轮完成六项可执行任务，等待科研审查。** 原程序的 14 个反例已修复，原 145 条历史应答逐字节保留。46 次目标作业仍缺同窗整机交流标签，未批准新参数。SD-01 的 2711.19 W/台是全卡与 CPU 代理合计，不能作为整机输入。

[中文主报告](reports/main.md) · [接口及示例](reports/interface.md) · [验收表](audit/acceptance.csv) · [限定范围建议](reports/freeze.md) · [复现说明](reproducibility/README.md)

## 建议审查顺序

| 问题 | 核查材料 |
|---|---|
| 候选误配、缺项、负差和同机冲突是否修好 | [新增题前后对照](tests/cases.csv) · [修订入口](prototype/run.py) · [前测](tests/before/summary.json) · [后测](tests/after/summary.json) |
| 为什么跨作业主机差异更大 | [主机对照](reports/hosts.md) · [比较图](figures/host_contrasts.png) · [统计底表](results/host_summary.csv) · [独立复算](tests/hosts_independent.json) |
| 三项勘误是否改变数据资格 | [原文核对](reports/literature.md) · [勘误表](audit/errata.csv) · [资格表](results/labels.csv) · [换行重建](reports/eol.md) |
| 30 kW 可以支持几台 | [逐尺度预算](tests/budget.csv) · [既有 18 个试点分组](tests/grid.csv) · [独立调用](tests/extra.md) |
| 接入哪些量，哪些必须未定 | [逐项建议](results/freeze.csv) · [完整清单](reproducibility/files.csv) · [路径核查](reproducibility/scope.json) |

## 快速核验

在本目录用 Python 3.12 运行。第一行读取交付清单、文件、程序版本和实际回执。第二行是 PowerShell 的单次规划示例。脱离任务包运行只需四个程序文件和四张固定表，详见[接口说明](reports/interface.md)。

```powershell
python -B src/verify_revision.py
'{"op":"plan","configuration":"SD-01","jobs":10,"budget_W":30000,"compare_history":true}' | python -B prototype/run.py -
```

[数据署名与许可](audit/NOTICE.md) · [资料使用说明](audit/rights.md) · [历史来源目录](audit/sources.csv)。本目录不含执行包、第三方论文全文或传感器原流。上游来源表中的路径相对于原版，修订按本目录的[勘误](audit/errata.csv)解释。所有审批项待科研负责人决定。
