# JointPower_step2_revision 本地执行包

根目录的专项修订任务书是本轮执行依据。向本地 Codex 提供整个 ZIP 即可。解压后把本目录作为 KIT。包内没有模型权重、业务大表或修订后的仿真结果。使用原算电协同项目的完整本地环境。

## 可直接发给本地 Codex

> 请在当前算电协同项目中解压并核验我提供的执行包，完整阅读包根目录的 JointPower_step2_revision 专项修订任务书，直接完成全部修订、实算、复核和打包。新增成果统一放在 JointPower/step2/revision/，保留原 Step2 和专业模型。请逐项追踪情景参数是否真正生效，复现并修复两轮审查的问题，完成 16 条正式轨迹及另外的边界与故障测试，按 J01～J16 及 R1～R7 逐例提交证据。遇到缺失工件时先在本地寻找并核对来源，继续完成其余可执行项。如实列出未完成项和原因，不自行冻结或推送。

## 目录

| 路径 | 用途 |
|---|---|
| 根目录 Codex 开头的 Markdown 文档 | 本轮唯一主任务书。优先于 prior 中的历史目录约定与旧要求 |
| templates/acceptance_template.csv | 原 J01～J16 及新增 48 项 R 要求。所有行初始为 NOT_RUN，复制到成果目录作为执行计划，细分子用例后按实际回执汇总 |
| templates/parameter_index.md | 763 条历史路径与新增字段对照格式。真实生效台账还应记录取值、消费者和证据 |
| reference/review_map.csv | 两轮已知问题和 R 编号对应关系，便于复查 |
| reference/tracks.csv、anchors.json | 16 条运行目录、试验条件、原版刻钟文件摘要、原版汇总与两条独立回放参照。仅供计算外部对照 |
| controls/ | 三个标准库核验程序与 R4 导出契约。只做独立抽查，不替代修订版自有测试 |
| prior/ 两份 HTML | 可离线查看的原始年度审查报告和可检索字段台账 |
| prior/pa_core、pa_business、pa_host、pa_site | 第二轮参数审查。总索引、12 类问题、配置叶路径、补测脚本和回执 |
| prior/energy | 第一轮年度复核。结果与计量、断点、故障注入、限功情景等证据 |
| prior/step2_task | 原任务书、原检查程序和参考指纹。新增成果必须放在 revision 目录。历史文档的旧输出路径及旧命令按新目录替换 |

## 执行方法

从本地研究仓库根运行。下列命令中的 KIT、OLD、REV 是路径占位符，先换成实际路径。OLD 对应 JointPower/step2，REV 对应 JointPower/step2/revision。示例路径含空格时保留引号。使用 Python 3.12，以下隔离参数只用于标准库核验，实际模型计算按冻结工程环境执行。

### 第一步　确认执行包与基线

~~~sh
python -I -S -B -X utf8 "KIT/verify_kit.py"
python -I -S -B -X utf8 "KIT/controls/check_partial.py" --self-test
python -I -S -B -X utf8 "KIT/controls/check_runs.py" --original "OLD" --baseline-test
python -I -S -B -X utf8 "KIT/prior/step2_task/controls/check_inputs.py" --case A --source "Workload/step2/results/A_baseline_2025"
~~~

最后一项依次再核 B_leap_2040、C_crossday、custom_example，场景字母分别换成 B、C、D。全部基线需使用已展开原表。基线自检核 8 条原版连续轨迹，不能作为本轮成果通过证明。保留脚本输出与退出码。建议在工作副本执行历史复现脚本。各旧脚本的相对路径以各自的 README 为准，不能覆盖 KIT 中的旧证据。

### 第二步　按根目录任务书实施

先完成原件保护和版本核对，测试副本放在保护区外。按小场景、年度、故障补测及新目录复验推进。不要在模型运行路径引入本包文件、历史结果或业务验收表。仅在新结果独立生成并封存后对照检查。

### 第三步　独立核对新导出

~~~sh
python -I -S -B -X utf8 "KIT/controls/check_coverage.py" "REV"
python -I -S -B -X utf8 "KIT/controls/check_partial.py" "REV/audit/partial_windows.json"
python -I -S -B -X utf8 "KIT/controls/check_runs.py" --original "OLD" --runs "REV/results" --one C/compat750
python -I -S -B -X utf8 "KIT/controls/check_runs.py" --original "OLD" --runs "REV/results"
python -I -S -B -X utf8 "KIT/prior/step2_task/controls/check_results.py" --case A --export "REV/results/A/compat750" --audit "Workload/step2/audit/A_baseline_2025"
~~~

最后一行遍历 A、B、C 在 tracks.csv 中对应的完整轨迹，替换字母、运行目录和业务目录。D 另做三日复核。带 --one 的命令只适合单项调试。核恢复轨迹时同名连续轨迹须同时存在。完整轨迹需保持原导出数值字段、时间和标识的可比性，追加字段允许。原始刻钟摘要只对 CRLF→LF 做归一。

读取器自测会在临时数据上制造预期错误。正式缺项检查的 JSON 回执应含 mode=check_export 和导入文件摘要。归档重放、检查器自测、旧审查中复现了缺陷和新版本修复通过分别登记。

每个检查进程单独记录命令、版本、输入、标准输出、标准错误和退出状态。检查程序的非零退出须查明原因。通过这些检查后仍需按任务书核验实际调用、运行身份、物理时序、证据及所有新增分支。
