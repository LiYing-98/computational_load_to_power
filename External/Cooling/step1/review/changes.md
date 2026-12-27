# Step 1 变更清单

本目录为新增研究成果。工作前记录了本地 IT、预测接入、历史文件以及仓库原有状态。所有验收均在单独结果目录执行，保留已有成果。没有写入任一上游源码或结果文件。

| 本地新增 | 作用与边界 |
|---|---|
| [cooling/physics.py](../cooling/physics.py)、[model.py](../cooling/model.py) | 物性和单位检查、几何、六项显热、可用容量、动态 COP、热容、请求与实际响应 |
| [inputs.py](../cooling/inputs.py)、[engine.py](../cooling/engine.py) | IT 完整性、外部天气、对齐、切步、限幅、状态传递、断点与聚合 |
| [flex.py](../cooling/flex.py) | 同步基线、预冷与限电、温度与恢复判定、双向边界、按键重放 |
| [batch.py](../cooling/batch.py)、[export.py](../cooling/export.py)、[run.py](../run.py) | 显式模板、参数替换、无覆盖导出及单键入口 |
| [connect.py](../connect.py)、[examples/call.py](../examples/call.py) | 内存表最小接入，输入输出分离，不改整体预测程序 |
| [study.py](../study.py)、[experiments.py](../experiments.py)、[grid_study.py](../grid_study.py) | 标准主日与复跑、稳态、几何、阶跃、热容、迁移、全网格与时间分辨率 |
| [adapter.py](../adapter.py)、[热工测试](../tests/test_thermal.py)、[时序测试](../tests/test_series.py) | 薄适配器与项目测试，未复制原包检查器 |
| [independent.py](../independent.py)、[replay_cases.py](../replay_cases.py)、[failures.py](../failures.py) | 独立复算、七组实际命令回放、故障与断言 |
| [diagnose.py](../diagnose.py)、[limit_15.py](../limit_15.py)、[explain_balance.py](../explain_balance.py) | 首步限电下界、15 分钟逐档细化、同一轨迹电量差恒等分解。均单列，不改标准网格 |
| [evidence.py](../evidence.py)、[参数记录](../data/parameters.md) | 公开数据口径筛查、比热及额定表核查 |
| [figures.py](../figures.py)、[make_pdf.py](../make_pdf.py)、[verify.py](../verify.py) | 读取已存数据作图、可选 PDF 输出、离线清单与回执核查 |

随附输入只包含脱离原包计算所需的冻结规划投影、合成天气、阶跃、参数和公开资料索引。未改原始输入。配置 demo 指向原参数副本，interior 为另行构造的迁移试验。研究结果编号彼此分离，图件最终版只调整注释及负数标注间距。完整模型版本与字段以 [调用说明](../API.md) 和 [有效配置](../results/run_01/effective.json) 为准。
