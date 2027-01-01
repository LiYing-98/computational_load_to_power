# JointPower_step2_revision_1_1_1 执行包

**给本地 Codex 的提示词**

请在算电协同项目中解压并阅读本包，按照专项修订任务书直接实施 JointPower_step2_revision_1_1_1。先复现四类问题，再修复并完成全部实算与独立复验。旧版只读，新增成果统一放在 JointPower/step2/revision_1_1_1。请说明修复证据、数值是否变化和是否建议冻结复审，不自行冻结或推送。

## 先读这些文件

- [专项修订任务书](Codex_JointPower_step2_revision_1_1_1_专项修订任务书.md) 为本轮执行依据。
- [上轮复审意见](prior/JointPower_step2_revision_1_1_独立复审与冻结意见.html) 及 prior 中的脚本和回执为定位材料。prior/README.md 里的 NEW 指 1.1，BASE 指更早的 revision。本次按下列命令使用，避免版本错位。
- [旧 94 项要求](reference/requirements_1_1.csv)、[固定轨迹组合](reference/tracks.csv)、[本次 23 项](templates/acceptance_delta.csv) 用于建计划。`templates/case_plan.csv` 和 `templates/observations.csv` 提供逐例字段。母项需要拆成可复核的子用例。所有空模板均未运行。
- [台账导出约定](controls/roles.md) 说明新增 36 组实选参数台账的输出格式。

## 命令与顺序

将 KIT、BASE、NEW 替换为本包、原 1.1 和新 1.1.1 的根目录，保留引号。BASE、NEW 是含 README 和 results 的阶段目录。按原环境用 Python 3.12，禁用优化。只读脚本使用标准库。需要专业模型的实际运行使用完整项目解释器，不带 `-I -S`。

### 1　校验包和基线

~~~sh
python -I -S -B -X utf8 "KIT/verify_kit.py"
python -I -S -B -X utf8 "KIT/controls/roles.py" --base "BASE" --self-test
python -I -S -B -X utf8 "KIT/controls/cli23.py" "BASE" --baseline --self-test
python -I -S -B -X utf8 "KIT/controls/compare16.py" --base "BASE" --self-test
~~~

进入 BASE 执行 `python -I -S -B -X utf8 review/offline.py`。归档 1.1 的原件应只读。不要在该目录使用 --record。若使用 Windows，留意 Git 换行和解压路径。所有实验结果另存到 NEW。

### 2　复现旧问题

~~~sh
python -I -S -B -X utf8 "KIT/prior/checks/ledger_chain.py" "BASE"
python -I -S -B -X utf8 "KIT/prior/checks/check_reference_roles.py" "BASE"
python -I -S -B -X utf8 "KIT/prior/checks/cli_check.py" "BASE" --probe
python -I -S -B -X utf8 "KIT/prior/checks/serialization_probe.py" "BASE"
python -I -S -B -X utf8 "KIT/prior/checks/recover.py" "BASE" "KIT/prior/business" audit/core/raw/reference/run
python -I -S -B -X utf8 "KIT/prior/checks/recover.py" "BASE" "KIT/prior/business" audit/core/raw/combined/run
~~~

上述脚本只对可信 1.1 原件做定位。部分试验使用临时全量副本，顺序执行至少预留约 2 GiB 额外空间，完整实算空间另计。台账脚本回放原函数，恢复脚本隔离重现收尾，未调用私有权重。观察 inconsistent、flagged_false_with_selected_dependents、false_acceptance、布尔和计时假记录是否被接受。Linux 与 Windows 的换行差异按实际记录，无法跨系统运行时补做任务书规定的等效模拟。

### 3　正式复审

~~~sh
python -I -S -B -X utf8 "KIT/controls/roles.py" --base "BASE" --candidate "NEW"
python -I -S -B -X utf8 "KIT/controls/cli23.py" "NEW"
python -I -S -B -X utf8 "KIT/controls/compare16.py" --base "BASE" --candidate "NEW"
~~~

| 工具 | 需要保存的结果与边界 |
|---|---|
| roles | 36 对专业层级、固定 6 组实际采用 KV、30 组未触发、16 轨共 20 条部署组记录。另验真实来源及覆盖分支 |
| cli23 | 原 18 个损坏件与 5 个选项子命令。保留 run.py、tests/damage.py、logs/damage.json、23 份 logs/下子进程 JSON、audit/core/trace_cases.json 和 results/C/compat750。实际命令沿原样例顺序，按 ROOT/JointPower/step2/revision_1_1_1 归一相对路径，同一轮使用 local/core_时间戳 下的 badN、err。核对原脚本声明的错误类型、文件、原因与命令实参。工具不替代验收程序自身的反例试验 |
| compare16 | mode=full、tracks=16、restart_pairs=4。检查六类结果文件，另核运行身份、真实模型调用、计时和恢复证据。可用 --one C/compat750 提前排障 |

三条正式检查都要实际运行、退出 0 且显示 PASS。需另做 SER、LOG 的新版正反例、各模块生产路径自检及完整解包复验。若内部输出结构变化，可采用保留原值和可回溯关系的兼容导出。不得改变外部检查器来适配错误结果。对照 BASE 的复验放在完整项目中执行，单独交付的 NEW 离线复验应能依靠自带记录重核。
