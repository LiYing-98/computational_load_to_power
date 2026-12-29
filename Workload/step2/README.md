# Workload Step2　年度业务测算与复审入口

[中文研究报告](reports/final_research_report.md) · [参数字典](docs/parameters.md) · [Step1 勘误](docs/step1_errata.md) · [验收总表](audit/validation_summary.csv) · [续6交接](handoff_to_jointpower.md)

**网页复审请先读 [复审指南](review/README.md)。** 四张大表按原行序分卷，见 [分卷索引](review/parts.csv)。从仓库直接核验请执行 `python -B Workload/step2/review/verify.py`。下方完整大表、小时查询及原交付检查命令请先按指南还原。公开副本路径与工作树脱敏记录见 [差异说明](review/public_changes.csv)。

当前为业务复审版，尚未冻结。本目录不计算功率。生产使用前须替换情景参数并核对站点与模型。原始 Step1、功率模型和执行包数据只读。

## 一　直接查看结果

|入口|快速核对|接口文件与行数|
|---|---|---|
|[A 基线](results/A_baseline_2025/summary.json)|[逐小时](results/A_baseline_2025/hourly.csv) · [队列峰值明细](audit/A_baseline_2025/peak_hour.json) · [验收](audit/A_baseline_2025/acceptance.csv)|[清单](results/A_baseline_2025/business/manifest.json) · [摘要](results/A_baseline_2025/business_index.csv)|
|[B 闰年](results/B_leap_2040/summary.json)|[逐小时](results/B_leap_2040/hourly.csv) · [队列峰值明细](audit/B_leap_2040/peak_hour.json) · [验收](audit/B_leap_2040/acceptance.csv)|[清单](results/B_leap_2040/business/manifest.json) · [摘要](results/B_leap_2040/business_index.csv)|
|[C 跨日](results/C_crossday/summary.json)|[连续与分日](audit/C_crossday/daily_checks.csv) · [外部读取](audit/C_crossday/jp_reader.json)|[清单](results/C_crossday/business/manifest.json) · [摘要](results/C_crossday/business_index.csv)|
|[四卡模板](results/custom_example/summary.json)|[提交与拒绝](results/custom_example/training/ledger.csv) · [验收](audit/custom_example/acceptance.csv)|[清单](results/custom_example/business/manifest.json) · [摘要](results/custom_example/business_index.csv)|

这些是合成情景。每个结果目录约定相同。hourly.csv 按 0 起的 hour_index 联结三种业务。实际在运和等待查 training/running_by_hour.csv、ledger.csv。设备查 inventory.csv、placement.csv。推理组的周映射、逐时账、批次账、结转在 inference/组名/。业务交给续6的是 business/，旁边保留业务版本、文件摘要、输入与审计证据。A 的 training_slots.csv 超过 950 万行，建议用程序分块读取，避免用有行数上限的电子表格直接打开。

## 二　从仓库根目录运行

实测环境为 Windows、Python 3.12.14、NumPy 2.3.5、pandas 3.0.1、Pillow 13.0.0。绘图优先用微软雅黑，其他环境设 WORKLOAD_CJK_FONT 指向支持中文的字体文件。请从 computational_load_to_power 根目录使用 PowerShell。下列首三条 Python 命令分别为单算例、重导出和一键验收。解释器可替换为具有上述依赖的本机版本。

~~~powershell
$py = 'python'
& $py -B -X utf8 Workload/step2/run.py run Workload/step2/configs/B.json
& $py -B -X utf8 Workload/step2/run.py export results/B_leap_2040
& $py -B -X utf8 Workload/step2/accept.py
& $py -B -X utf8 Workload/step2/engine/report.py
~~~

- 运行场景会自动导出标准文件。再次运行同一目录时，先在隔离目录重建，逐文件相同才返回。独立 export 从现有账重建，不重抽样，逐文件核摘要并补齐缺失的同版交付件，遇到差异停止。避免并发运行多个验收入口。目录已包含约 1.16 GB 算例结果，重跑还需临时磁盘空间。
- 一键验收使用固定的 A、B、C72、template 四套输入，先实算和复现，再读取验收参照，独立检查、制图。勿用 -O 关闭断言。通过或失败见 [状态](audit/run_status.json)、[日志](logs/accept.log)。失败时检查退出码及最新日志，不能沿用上次的总表。最后一条命令用本次复核表、结果摘要和 [报告正文源](docs/report_source.md) 重建指定算例报告，不应用于另换配置后的研究结论。
- 原始样本默认位于 Workload/step1/source/Workload_step1_执行包/。run 和 accept.py 均可追加 --bundle 原包目录。验收需要本地 Step1 的 src/sampling.py、原交付结果及 context，还有 JointPower/step1/revision 的原读取器与演示站点。使用 --bundle 验收时保持原包在 step1/source/下的同级结构。无需外网。
- [现场保护核对](audit/protection.json) 与 [交付摘要](audit/delivery.csv) 属本轮交付时点的快照。重新运行会改变运行时间和报告时间。审查原件时可先执行 `& $py -B -X utf8 Workload/step2/checks/verify_delivery.py` 核对已归档文件摘要。该清单排除自身和 scratch 临时试验目录。scratch 为临时试验位置，不属于交付结果。

## 三　修改参数与查小时

复制 [通用模板](configs/template.json) 为新的配置文件，修改 scenario_id、output、设备池与业务参数。不要直接改验收配置。A/B 与原示例文件逐字节一致。C72 是零新增、带跨夜作业与积压的短样，只有验证场景允许缩短报告期。输出参数相对 step2，与命令行配置文件路径基准不同。

~~~powershell
& $py -B -X utf8 Workload/step2/run.py run Workload/step2/configs/template.json
& $py -B -X utf8 Workload/step2/run.py run Workload/step2/configs/C72.json --test-hours 72
& $py -B -X utf8 Workload/step2/inspect_hour.py results/B_leap_2040 5769
~~~

小时查询仅从落盘账中求交，返回该窗三类业务、相交作业、具体主机、窗末前可用主机数和等待序列。wait_so_far_s 为截至窗末的等待，wait_s 为完整等待。实际时刻按报告年初加相对秒换算。跨年状态按 [训练说明](docs/training.md) 与 [推理说明](docs/inference.md) 传递。

也可从根目录导入，示例使用已交付配置。

~~~python
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, "Workload/step2")
from engine.driver import plan
from engine.delivery import export
from inspect_hour import query
folder = plan("Workload/step2/configs/B.json")
print(query(folder, 5769)["summary"])
print(export(folder))
~~~

## 四　复算与边界

- engine/ 分为配置、训练、推理、集成、接口和报告绘图。checks/ 内的 reconcile、physical、cohorts 从磁盘独立复核。controls 运行专项与异常测试。详见 [物理验证](docs/physical.md)。[逐文件复现](audit/repeatability.csv) 与各场景 files.csv 可核对确定性输出。
- source/ 保留本期任务包，checks/acceptance_reference.json 仅在生成后读取。audit/initial.json 和脱敏的 initial_status.txt 仅作工作区保护记录。两条 before 日志对应开发中捕获的并发导出和作业号类型差异，最终状态见 run_status.json。
- 接口通过业务层验证。原三组短样经原程序分支读取，新 C 在演示站点上返回 site_id 不匹配。年度真实站点、功率模板与实际规则均待续6核定。未推送、未启动下一阶段。
