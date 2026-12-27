# External Cooling Step 1 v1.0.1 专项复审索引

**待独立科研复审**　[17 页报告](../output/pdf/External_Cooling_step1_v1.0.1_专项修订研究报告.pdf) · [报告正文](../report.md) · [验收汇总](acceptance.json) · [复算命令](../README.md) · [差异与测试](testing.md)

原版 v1.0.0，公开提交 e31b932。本地分支 codex/mlenergy-phase6-step8，HEAD fff4422。195 个公开研究文件字节一致，本地缺远端占位 test.txt，另有 44 个本地临时文件。原目录 239 项、上游与关联范围 1,155 项均未改变，含冻结 IT 449 项。见[保护核对](protection.json)。Python 3.12.16，科研计算与复算只用标准库。

| 复核内容 | 修前或比较依据 | 本轮结果与证据 |
|---|---|---|
| 额外观测、报表、无关策略、变序 | [时间轴 13/26](before_01/clocks.json) | [26/26](after_01/clocks.json)，[观测与分窗](../results/run_01/diagnostics/discrete_clocks.csv) |
| 长窗、跨时、真实指令 | 900 秒两步末温 23、28℃ | [24.001569、24.000010℃](../results/run_01/diagnostics/time.json)，真实限电 30.5 秒 |
| 容量、策略与基准 | [输入与状态 37/53](before_01/contracts.json) | [53/53](after_01/contracts.json)，[逐项对照](case_comparison.csv) |
| 软件与原回归 | 37 项单测、29 组异常 | [51 项单测](after_01/unit.log)、[29 组异常](after_01/faults/faults.csv)、[50 组件](after_01/legacy/probe.json)、[日回归](after_01/legacy/day.json) |
| 严格双网格 | 5 秒及 2.5 秒各 273 键 | [546/546](after_01/grids.json)，141、118 个可行。见[历史输出对照](legacy_comparison.csv) |
| 同轨迹响应 | 本轮新增 | [8/8](after_01/response.json)，[原始表](../results/run_01/response.csv) |
| 预冷、需量、恢复 | 两个事件起点 | [13/13](after_01/scenarios.json)，[原始表](../results/run_01/scenarios.csv) |
| 冻结 IT 三组联调 | 全部保留 96 行 | [有效窗 96、96、40](link_01/connection.json)，[默认路径复测](link_default/connection.json) |
| 两轮验收与独立复算 | 同一修前快照 | [验收 01](after_01/summary.json) / [02](after_02/summary.json)，[独立 01](independent_01.json) / [02](independent_02.json) |
| 复现性 | 每轮 100 文件 | [两轮零差异](repeat.json)，[无旧版与检查器的隔离复算](portable_01.json) |

**重点判断**　固定 5 秒控制时，B、C 即时均失约，允许 5 秒后仅 C 通过，允许 10 秒后均通过，900 秒平均仅 C 通过。预冷从 15 延至 60 分钟只多削减 0.0585 kW，全天多用 6.1054 kWh。13:15 直接限电使下一窗成为新峰，比原峰高 0.3577 kW。

程序检查通过，合成情景可复算，实测精度与可承诺容量待验证。详见[全文件摘要](SHA256SUMS.txt)。未发布、提交或冻结。
