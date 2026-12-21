# cluster_step1 ｜ 固定部署的服务器集群时序功率

**给定部署清单、每个服务的相对需求、设备状态和适用瓦数，即可按窗口计算服务器平均功率与电量。** 无需目标机实测参考功率或绝对请求速率。100 台示例的需求日均值为 **536.53 kW**，最高 15 分钟均值 **565.84 kW**，全天 **12,876.71 kWh**。10:00–14:00 高于同布局的参考日。结果仅用于比较给定的规划情景。机外设备未给齐时完整 IT 留空。**集群功率预测精度尚未独立验证。**

下一次优先同步采集全路交流输入和逐卡功率，固定部署改变实际请求供给，并保留完整日期、机内混部和未执行卡的身份及状态。

[负责人摘要](decision.md) · [研究报告](report.md) · [模型实调](live.md) · [非 GPU 与现场证据](evidence.md) · [29 项验收](audit/acceptance.csv) · [独立审阅](audit/scientific_review.md) · [复现](reproducibility/README.md)

![时段功率与方法差](figures/02_contrasts.png)

## 网页分析入口

建议先读[研究报告](report.md)和[独立审阅](audit/scientific_review.md)，再结合[主要指标](results/summary.csv)、[逐窗功率](results/series.csv)、[服务贡献](results/services.csv)、[方法对照](results/comparison.csv)、[敏感性](results/sensitivity.csv)和[验收清单](audit/acceptance.csv)交叉检查。day、ref、transition、gap 分别代表不同情景，不能把相同时间段合并计量。

本页为公开副本。科研结果、图表、示例和模型调用证据与本地交付一致。独立集群实测精度 D05 仍受阻。公开版可直接复算 28 份文件，详见[公开复核说明](reproducibility/README.md)。原始任务书及执行包仅在本地保留。

## 在本阶段目录运行

以下 PowerShell 示例沿用研究环境的解释器路径。独立下载本目录时可将其替换为系统可用的 python。快照与离线核验只用 Python 标准库。首次可以直接跑 [12 台四卡新情景](examples/new_plan.json)，给定每台一个原部署实例、ρ=0.75、C=285 W、R=225 W。最后两项是演示假设。结果应为 44.959005 kW 和 11.239751 kWh。

```powershell
& ..\..\step4\.venv\Scripts\python.exe -B -X utf8 run.py single --input examples/new_plan.json
& ..\..\step4\.venv\Scripts\python.exe -I -B -S -X utf8 reproducibility/public_review.py
```

## 怎样替换自己的情景

1. 从 [layout.json](examples/layout.json) 复制自己的清单。按同机型、同实装、同参数、同部署、同一时段负荷分组，逐一登记组内每台的卡号。只给全场数量时声明各组互斥。有清单时直接给每组 `host_ids`，不再写 `n`。参考 [物理清单](examples/day_first_ids.json)、[分项池](examples/day_first_pool.json)、[直接 B](examples/day_first_direct.json)、[单封装](examples/V12.json)。
2. 在 [demand.csv](examples/demand.csv) 的副本中按服务名填写相对需求。每个服务对应独立一列，以本服务部署的参考工况为 1。若不同副本负荷不均衡，用不同服务键或模板拆组。运行行的 `rho` 由分表覆盖。空值保留缺口，0 不触发状态切换。开关或驻留要显式给出，见 [状态模板](examples/states.json) 和 [切换时序](examples/switch.csv)。
3. 选择一种 GPU 入口。快照限所附 [L1 原始点表](examples/upstream/profile_grid.csv)。冻结键新负荷用 [frozen](examples/live_frozen.json)。新部署用 [artifact](examples/live_new.json) 及完整 26 列，按[实调说明](live.md)修改。后两种需要仓库内可验的模型及依赖。不得向预测输入填入目标整机功率、测得参考功率或权限开关。
4. 按实际条件给各类未执行卡每卡 W 和每台非 GPU 合计 B，或提供全封装 C 与同边界剩余 R，或提供全场分组。缺参数用 null。未知关机机群、独立关机瓦数和部分缺项见 [uncertain.jsonl](examples/uncertain.jsonl)。机外 IT 必须全部覆盖才填 `shared_W`。
5. 输出路径使用新文件。下列例子从布局和需求生成 96 窗，并从状态表生成六窗。命令中 `python` 可替换为上面的解释器。输出附加审计信息最多的格式是 JSONL，CSV 适用于带唯一时序主键的结果。

```text
python -B -X utf8 -m src.build --layout examples/layout.json --demand examples/demand.csv --out .runtime/my_day.jsonl
python -B -X utf8 run.py batch --input .runtime/my_day.jsonl --grid examples/upstream/profile_grid.csv --output .runtime/my_day.csv --format csv
python -B -X utf8 -m src.build --states --layout examples/states.json --demand examples/switch.csv --series switch --out .runtime/my_switch.jsonl
python -B -X utf8 run.py batch --input .runtime/my_switch.jsonl --output .runtime/my_switch_result.jsonl --format jsonl
```

可在本目录导入 `from src.engine import Grid, solve`，调用 `solve(request, Grid("examples/upstream/profile_grid.csv"))`，或在本地模型环境将第二参数换为 `src.live.Live()`。一个批次共用同一适配器。用 `src.clock1.interval(rows, begin=..., end=...)` 传入同一序列的数值型记录及带时区的起止，检查缺口并积分。省略边界时只检查首窗至末窗，无法推知未申报的首尾空档。

## 查找数据

|用途|文件|
|---|---|
|快速看主结果|[全日与切换汇总](results/summary.csv)、[204 窗](results/series.csv)、[方法差](results/comparison.csv)、[回升窗口](results/rebound.csv)|
|按部署、资产和窗口追溯|[字典](dictionary.md)、[部署](results/deployment.csv)、[来源](results/parameters.csv)、[库存](results/inventory.csv)、[服务](results/services.csv)、[快照调用](results/gpu_calls.csv)|
|实调与支持范围|[能力](audit/capabilities.csv)、[点表](results/live_points.csv)、[实调序列](results/actual_series.csv)、[逐窗对照](results/actual_vs_grid.csv)|
|边界和假设|[缺口](results/gaps.csv)、[设施交接](results/facility_input.csv)、[机外对照](results/external.csv)、[敏感性](results/sensitivity.csv)、[采集计划](results/measurement_plan.csv)|
|检查可复现性|[协议](audit/protocol.md)、[输入](audit/inputs.csv)、[验收回执](audit/verify_03.json)、[干净重建](audit/rebuild.json)、[文件清单](reproducibility/manifest.csv)|
