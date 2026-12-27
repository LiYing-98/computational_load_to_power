# 图件与底表

所有图均来自标准规划情景 DX_DAY_V1。图形为离线 SVG，PDF 直接绘制相同矢量元素。时间均以 UTC+08:00 的演示日起点为零，阶跃为独立相对时间试验。功率和电量、热侧和电侧分别标注。

| 图件 | 数据列与筛选 | 时间或工况 |
|---|---|---|
| [01 热源分解](01_heat.svg) | [windows](../results/run_01/windows.csv) 的 A，分项 Q_*_kWhth 除以 0.25 h | 96 窗，15 min |
| [02 效率与温度](02_cop.svg) | [cop_sweep](../results/run_01/cop_sweep.csv) 的 cop 和 P_cool_kW | 550 kW 净显冷，3 × 7 个稳态点 |
| [03 阶跃](03_step.svg) | [step_response](../results/run_01/step_response.csv) 的 Q_load、Q_cool、T1 和 P_cool | 5 s，主轴分钟，跳变放大图秒 |
| [04 事件过程](04_strategies.svg) | [event_series](../results/run_01/event_series.csv) 的 A 至 D，温度端点、实际功率和 B/C 限额 | 12:55 至 14:45，5 s |
| [05 双向边界](05_duration.svg) | [power_duration](../results/run_01/power_duration.csv) 中各类各时长的 max_sustained_kW | 5 s 可行工况，横轴为等距类别 |
| [06 电量与反弹](06_cycle.svg) | [metrics](../results/run_01/metrics.csv) 的预备、事件取负、恢复、全日与反弹，核对 [phase_balance](../results/run_01/phase_balance.csv) | 5 s 积分，至日末 |
| [07 步长](07_resolution.svg) | [event_series](../results/run_01/event_series.csv) 的 5 s 及 [switching](../results/run_01/switching.csv) 的 3 档细步 | 同一时钟，14:00 前 1 秒至后 6 秒 |
| [08 电侧](08_electric.svg) | [windows](../results/run_01/windows.csv) 的 A，小计、IT、制冷与同移热量固定 COP 对照 | 96 窗，15 min |

在成果根目录运行 `python -B figures.py --exports results/run_01 --out work/figures` 可重建所有 SVG。浏览器需要系统中文字体。`python -B make_pdf.py --out work/report.pdf` 仅用于重新排版现有报告，会检查图与正式底表的一致性。此步另用 ReportLab 4.4.10 及本机微软雅黑常规、粗体字体。可用 --font-dir 指定 msyh.ttc 和 msyhbd.ttc 所在目录。计算和核查不需要 PDF 依赖。
