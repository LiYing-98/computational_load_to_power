# JointPower Step1 · 专项修订 1.1

[研究报告](report.md)　[验收回执](evidence/acceptance.json)　[给续7的接口说明](handoff_to_workload.md)　[原任务书](taskbook.md)　[校验清单](SHA256SUMS.txt)

保留 `JP-annual-1.0`、`planning` 和 `JP-rho-1` 输入，默认通过续1入口执行 `JP-rho-2/planning_continuous_v1`。示例均属合成情景。成果供科研复审，未办理冻结、提交或发布。

## GitHub 独立复审

[发布说明与离线复核步骤](PUBLICATION.md) · [下载完整复审包](https://github.com/LiYing-98/computational_load_to_power/raw/refs/heads/main/JointPower/step1/revision_1_1/JointPower_step1_revision_1_1_review.zip) · [公开副本变更清单](public_changes.csv)

本次发布仅供独立科研审查。完整模型实调记录来自受信的本机研究环境。公开版将本机路径替换为占位符，原始科学结果保持不变。仅使用本目录即可运行独立数学复核，历史实调需完整原始依赖。

## 运行环境

从 `computational_load_to_power` 仓库根目录打开 PowerShell。实调沿用本机 `step4/.venv` 的 Python 3.12.14、scikit-learn 1.7.2、NumPy 2.3.4、pandas 3.0.1、SciPy 1.18.1、joblib 1.6.0 和 pyarrow 25.0.1。制图另用 Matplotlib 3.11.1 和微软雅黑或等线。保留断言，避免 `-O`。不要并行修改本机模型、受信清单或输入。Windows 上建议使用较短的仓库路径。

~~~powershell
$py = ".\step4\.venv\Scripts\python.exe"
$n = "JointPower/step1/revision_1_1"
$j = "JointPower/step1/revision"
& $py -B -X utf8 "$n/check_files.py"
~~~

最后一条仅核验清单内正式交付文件，额外复跑目录不参与。若只具备本目录，可用独立 Python 3.12 替换 `$py`，运行文件校验及下方第一条离线对账。原始模型和训练数据不随本目录重复分发。

本地复审包 `JointPower_step1_revision_1_1_review.zip` 保留相对层级，解压到新的短路径后从解压根目录运行。包内的 `SHA256SUMS.txt` 仅列解压后的正式件，包外清单另列压缩包。公开副本的本机路径已经替换。

## 运行单例

~~~powershell
& $py -B -X utf8 -m JointPower.step1.revision_1_1.run_case "$j/cases/mixed" --out "$n/results/demo_01"
& $py -B -X utf8 -m JointPower.step1.revision_1_1.run_case "$j/sources/kit/fixtures/mini_2h" --inference-only --out "$n/results/mini_01"
& $py -B -X utf8 -m JointPower.step1.revision_1_1.run_case "$j/cases/within_day" --legacy --out "$n/results/previous_01"
~~~

~~~python
from JointPower.step1.revision_1_1.run_case import run_case
n = "JointPower/step1/revision_1_1"
result = run_case(n + "/cases/mixed", n + "/results/python_01")
print(result["output_dir"], result["status"], result["valid_s"], result["center_kWh"])
~~~

`run_case(folder, out, branch=False, *, legacy=False)` 总是新建隔离子进程。`legacy=True` 调用旧规划，保留本轮公共预检。严格历史模式单独走 `legacy_checks.py`。`branch=True` 只验输入和推理。单例和总验收入口均限制写入本目录，目标已存在时追加编号。`ValueError` 对应拒绝或执行受阻，详查实际目录内的 `rejection.json` 和 `command.json`。部分缺口保留 `partial` 输出，不能把退出码 0 当作全站量完整。

## 一键重跑与分项复核

~~~powershell
& $py -B -X utf8 -m JointPower.step1.revision_1_1.verify --out "$n/results/verification_01"
~~~

该命令新建运行目录，重新登记上游，生成 15 例，重跑单组、116 键、三个批次、公共入口及新旧单例，独立验算，再只读复核既有严格与设施实调证据，复查上游并汇总五项判定。命令行返回实际路径。分项命令、退出码、耗时及报错在新目录的 `evidence/commands/`，总判定在 `evidence/acceptance.json`。一项异常后继续可独立执行的检查，任一必需项失败返回非零。完整实调需要数分钟至数十分钟，耗时受本机负载影响。

如需连同严格历史两批和 33 项训练设施检验一起从头实调，给上条命令加 `--strict`。该路径与本轮正式[严格实调](evidence/legacy/summary.json)使用相同的 `legacy_checks.py --out`。本机旧版发布回读件若存在也会比对。公开副本的历史检查会涉及绝对路径，请在原环境运行或传入 `--strict` 重建。异机缺原回读件时应通过 `--strict` 对本机可得的原档重新验收。无权重、缺必要文件或摘要不符时，补回登记的原版本后换新目录复跑，禁止用归档预测表代替失败调用。

~~~powershell
& $py -B -X utf8 "$n/independent.py" --runs "$n/results" --cases "$n/cases" --out "$n/review/offline_01"
& $py -B -X utf8 "$n/probe_suite.py" --audit "$n/evidence/probes" --out "$n/review/probes_01"
& $py -B -X utf8 "$n/legacy_checks.py" --check "$n/evidence/legacy"
& $py -B -X utf8 "$n/tests/compare_states.py" --entry "$n/evidence/entry" --out "$n/review/states_01"
~~~

第一条只用标准库和本目录的原始请求、输入、批次和 `baseline/`，不导入生产功率程序，重算业务、电量、覆盖、5 秒热子步、峰值等。第二条不加载权重，需要登记的 L1 parquet、pyarrow 及 J、G 点表。第三条依赖原本机历史档。第四条在旧检查器中重读同一套状态输入，旧侧只判预检。离线分项命令请指定全新路径。

~~~powershell
& $py -B -X utf8 "$n/make_cases.py" "$n/review/cases_01"
& $py -B -X utf8 "$n/run_case.py" "$n/review/cases_01" --batch --legacy --out "$n/review/old_01"
& $py -B -X utf8 "$n/run_case.py" "$n/review/cases_01" --batch --out "$n/review/new_01"
& $py -B -X utf8 "$n/tests/check_entry.py" --cases "$n/cases" --out "$n/review/entry_01"
& $py -B -X utf8 "$n/legacy_checks.py" --out "$n/review/strict_01"
& $py -B -X utf8 "$n/probe_suite.py" --out "$n/review/probe_live_01"
& $py -B -X utf8 "$n/figures.py" --out "$n/review/figures_01"
~~~

## 复审路径

|审查点|建议打开的文件|
|---|---|
|源文件和工件|[执行前](evidence/upstream/before.json)、[执行后](evidence/upstream/after.json)、[登记文件逐项](evidence/upstream/registered.csv)、[历史 Git 树差异](evidence/upstream/git_comparison.csv)、[两批旧档](evidence/upstream/prior_batches.csv)|
|旧基准及设施|[严格及热状态检查](evidence/legacy/summary.json)、[库存核销](evidence/legacy/inventory.json)、[逐层已知量](evidence/legacy/thermal.json)|
|续1模型接入|[38 点](evidence/probes/probes.csv)、[边界与精度](evidence/probes/boundaries.csv)、[116 键](evidence/probes/compare_116.csv)、[22 键](evidence/probes/restored_22.csv)、[分版请求](evidence/probes/)、[实际版本](evidence/versions.csv)|
|续7与状态|[场景生成记录](cases/origins.json)、[公共入口实测](evidence/entry/entry_checks.csv)、[旧预检对照](evidence/state_comparison/comparison.csv)、[反例构造](tests/check_entry.py)|
|同输入实调|[旧版](results/legacy/runs.csv)、[新版 A](results/new_A/runs.csv)、[新版 B](results/new_B/runs.csv)、[一键重跑](results/verification_01/evidence/acceptance.json)|
|逐项核算|[独立对账](evidence/reconciliation/summary.json)、[各层覆盖](evidence/reconciliation/layer_coverage.csv)、[方法份额](evidence/reconciliation/method_coverage.csv)、[跨版明细](evidence/reconciliation/inference_changes.csv)、[对照组](evidence/reconciliation/controls.csv)、[重复性](evidence/reconciliation/repeat.csv)、[旧档比对](evidence/reconciliation/archive.csv)|
|整套复跑结果是否与首轮一致|[跨运行核对回执](evidence/delivery/summary.json)、[逐件比较](evidence/delivery/repeat.csv)、[复核代码](tests/review_delivery.py)|
|图表数据|[模型点列](evidence/probes/curves.csv)、[全天差值](figures/mixed_15min.csv)、[图表脚本](figures.py)|

`cases/` 保留双目录输入。`baseline/` 仅存对照材料，计算入口不读其中的预测值。每例 `summary.json`、`run_manifest.json`、`model_inventory.json`、`inference_trace.csv`、`method_coverage.csv` 和 `raw_inference/` 均保留原程序输出。完整链另有训练、设施、事件段、刻钟和小时记录。`integration.json` 与 `states.csv` 为本轮新增审计，科学计数法另留 `effective_load.csv`。`_work/` 只存预试和调试，排除在正式清单之外。`evidence/entry/` 是首次公共入口实调目录 `_work/tests03/` 的逐件原样归档，命令记录保留执行时路径，可按 `calls/` 和 `inputs/` 相对定位。一键复跑的同套反例直接生成在该次运行的 `evidence/entry/`。
