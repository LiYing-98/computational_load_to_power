# 制冷子模型 v2.1.2　三次专项修正

本地科研审查稿，formal=false。设备温域、DX 效率下限、两种切换策略和供冷不足时的选源均可在给定情景验证。冬季 C 组固定策略与原配置相差 −17,826.503 kWh，能力策略同值。低温设备能力和场站精度尚未标定。既有项目程序保持原样，本目录未提交到 Git 或冻结。

## 最终验收

[正式检查](runs/final/summary.json) 以 release 阶段结束，退出码 0，20/20 项通过。候选与交付轮 67+24+36 项结果一致，正式工具核实 72 个证据文件，12 张旧年表及冬季双策略全部通过。[命令与退出码](runs/cmd/final.json) 和 [摘要清单](SHA256SUMS.txt) 随档交付。S06 另附 [2.5 秒精确半步试验](runs/half/trace.json)。

离线包排除排版中间件和含原机路径的日志备份。随包工具产生的 15 条命令日志仅将工作区绝对路径改为相对本目录路径，一份历史报错仅替换了本机解释器路径。[日志摘要对应表](reports/portable_logs.json) 记录处理前后的摘要。检查器源码、数值、退出码、失败原因与矩阵所引证据未变。原机备份位于本地 checks_local/original。

## 建议复审顺序

1. [研究报告 PDF](report.pdf) 和 [带证据链接的正文](report.md)。[原任务书](kit/External_Cooling_step2_v2.1.2_三次专项修正执行包/Codex_External_Cooling_step2_v2.1.2_三次专项修正任务书.md) 与 [执行细则](kit/External_Cooling_step2_v2.1.2_三次专项修正执行包/EXECUTION.md) 可直接逐条对照。
2. [验收矩阵](acceptance.csv) 前三列沿用原件。每行对应实测、命令和多份独立证据。[执行台账](ledger.md)记录失败复现、程序修复、测试修正和并行工作区变动。[预检结果](runs/preflight.json) 在最终 release 前生成。
3. [模型差异](reports/model.diff)、[生产入口](src/cooling21.py)、[配置解析](src/settings21.py)、[设备参数](src/data/profiles.json) 和 [缺省配置](src/data/compatibility.json)。示例包括 [B](configs/B.json)、[C](configs/C.json)、[C 冬季](configs/C_winter.json)。
4. [热量独立复算和故障检出](reports/reckon.md)、[旧测映射](reports/history.md)、[年度原字段](runs/annual_audit/legacy_tables.json)、[新域逐时独立核算](runs/annual_audit/hourly_oracle.json)、[六条年度热平衡](runs/annual_audit/summary.json)。
5. [续6接口文档](handoff/API.md) 和 [跨日调用示例](handoff/example.py)。当前交付只支持给定边界下的情景回放。

## 离线运行

在本目录使用 CPython 3.12（本次 3.12.14），以 UTF-8 读取。模型、示例与核验程序只需标准库。不要把多个版本的同名模块同时放入 PYTHONPATH。ZIP 解压后在 revision_3 内执行。核验器只读既有文件，所有重跑使用新的输出目录。以下示例命令用过的目录名不要重复使用。

~~~sh
python -B -X utf8 verify.py
python -B -X utf8 handoff/example.py runs/demo_external
python -B -X utf8 tests/directed.py runs/direct_external
python -B -X utf8 tests/reckon/run.py runs/reckon_external --candidate runs/candidate2
~~~

## 项目内完整复验

保留同级 [revision，版本 819a7c4](https://github.com/LiYing-98/computational_load_to_power/tree/819a7c4ad9cdfaf61554e560c201541ebbd6c5f8/External/Cooling/step2/revision) 和 [revision_2，版本 feab3a0](https://github.com/LiYing-98/computational_load_to_power/tree/feab3a0c427a3eeb595157bed6a8fb8df22ff8c5/External/Cooling/step2/revision_2)。历史接口与原有联合回放另需本项目 JointPower 的相同输入快照，详见接口说明。审查包只含本轮材料，不重复打包其他目录。为复查首轮历史缺口，保留 runs/development、runs/first、runs/history_01 等完整轨迹和临时批次。不得将旧批次当作正式结果。

下面按顺序运行。年度脚本以参数 replay 区分新批次，生产年度与每条日月重启均走独立进程。矩阵中的相同命令只需执行一次。Windows PowerShell 5.1 使用多行逐条执行并检查前一条退出码，请将矩阵中的 && 分开执行。历史工具要求目录前缀分别为 history、joint、reckon。

~~~sh
python -B -X utf8 kit/External_Cooling_step2_v2.1.2_三次专项修正执行包/checks/run.py ../revision_2 --out runs/replay_old
python -B -X utf8 kit/External_Cooling_step2_v2.1.2_三次专项修正执行包/checks/run.py ../revision_2 --candidate . --out runs/replay_candidate
python -B -X utf8 tests/baseline_wave.py runs/replay_oldwave
python -B -X utf8 tests/history/run.py --source runs/replay_candidate --out runs/history_replay
python -B -X utf8 tests/joint/run.py runs/joint_replay
python -B -X utf8 tests/annual_runs.py replay
python -B -X utf8 tests/year_check.py runs/replay_audit replay
python -B -X utf8 kit/External_Cooling_step2_v2.1.2_三次专项修正执行包/checks/run.py ../revision_2 --candidate . --repeat-of runs/replay_candidate --year runs/yearreplay --winter runs/winterreplay --out runs/replay_release
~~~

最后一条命令复核现存交付矩阵指向的原始证据，并把新候选两次实测及重跑年度另作比较。矩阵路径始终指本轮，不能把矩阵的存在当作新环境已经重跑所有独立测试的证明。原机现场快照只在原工作区有意义。若需要重新排印报告，运行 python -B -X utf8 tests/print_report.py review.pdf，使用 ReportLab 4.4.9 和 pypdf。字体目录由 C2_FONTS 指定（等线、Arial），渲染校样另需 Pillow 与 pypdfium2。

待科研审查
