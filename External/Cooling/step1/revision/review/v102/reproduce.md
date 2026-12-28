# v1.0.2 复现与版本保护

## 路径、版本与顺序

`REV` 为仓库内 `External/Cooling/step1/revision`，`STEP` 是其父目录，`IT` 为 `External/IT/step1`。`KIT` 为仓库外解压的 `External_Cooling_step1_revision_2` 根目录。`TEMP` 为仓库外独立目录。下文尖括号均需换成实际绝对路径。命令在 KIT 根目录使用 Python 3.12.16 执行，模型、复算器与校验器只依赖标准库。交付目录内所有编号均已使用，重跑须在新副本中用空闲编号。保留原清单与换行，勿把旧源码目录加进当前解释器。

## 只读核验现有交付

```text
python -B -X utf8 "<REV>/verify_v102.py" --version 1.0.2 --batches 03 04
python -B -X utf8 "<REV>/independent.py" --exports "<REV>/results/run_03" --out "<TEMP>/independent_new.json"
python -B -X utf8 "<REV>/connect.py" --it-root "<IT>" --out "<TEMP>/it_new"
python -B -X utf8 "<REV>/review/v102/edge_audit.py" --root "<REV>" --out "<TEMP>/edge_new"
python -B -X utf8 "<REV>/review/v102/cross_version.py" --left "<REV>/results/run_01" --right "<REV>/results/run_03" --out "<TEMP>/compare_new"
python -B -X utf8 "<REV>/review/v102/explain_changes.py" --cross "<TEMP>/compare_new" --out "<TEMP>/explained_new.json"
python -B -X utf8 "<REV>/review/v102/compare_edges.py" --batches 03 04 --out "<TEMP>/assertions_new.csv"
```

进入 REV 运行 `python -B -X utf8 -m unittest discover -s tests -v`。跨版本工具先逐文件比较字节，对压缩流另比解压载荷，对不同表逐字段定位，最终由解释工具核对唯一实数与标志差异。`--preflight` 单查基线保护、输入源码、独立边界证据。`--receipts-only` 在新清单生成前核对双批、回执与复算绑定。正式交付复核使用不带这两个选项的首条命令。

## 如何恢复旧版

保留目录中的 7 份原件含原验证器。以下命令仅在全新目录重建 383 个原始交付文件，先核对发布前快照，再选择保存的原件或未改动的旧文件。不得把输出指向在用目录。恢复后切换至新目录执行原版校验。旧清单适用于 v1.0.1。

```text
python -B -X utf8 "<REV>/review/v102/restore_v101.py" --out "<TEMP>/recovered_v101"
python -B -X utf8 "<TEMP>/recovered_v101/verify.py"
```

原文件和修正内容分别见[原件摘要](../v102_preserved/files.json)、[修前快照](../v102_before/snapshot.json)、[源码差异](v101_to_v102.diff)。如从 GitHub 受审提交恢复，需先取得原始 Git LFS ZIP 内容，不能只留指针。存档中的 `.gitattributes` 与 `test.txt` 无需参与研究计算。

## 实际执行顺序

下列命令是本次原始记录。修前部分只适用于未修正副本。要从头重现，将旧版置于完整初版 STEP 的独立副本下，保留 IT 的真实文件。先跑修前诊断，在同一副本留好原件，再加入新测试并运行，随后应用正式修正和新版校验入口。核对 `source.json` 与边界审计，重新运行两次计算。不要把已出具的验收目录复用作空目录。

```text
python -B -X utf8 check_patch.py
python -B -X utf8 check_patch.py --phase before --step "<STEP>" --it-root "<IT>" --out "<REV>/review/v102_before"
python -B -X utf8 cases/review.py "<REV>" "<TEMP>/edge_03"
python -B -X utf8 "<REV>/review/v102/edge_audit.py" --root "<REV>" --out "<REV>/review/v102/edge_01"
python -B -X utf8 "<REV>/verify_v102.py" --version 1.0.2 --batches 03 04 --preflight
python -B -X utf8 "<REV>/study.py" --out "<REV>/results/run_03"
python -B -X utf8 check_patch.py --phase after --step "<STEP>" --it-root "<IT>" --prior "<REV>/review/v102_before" --exports "<REV>/results/run_03" --out "<REV>/review/v102_after_03"
python -B -X utf8 "<REV>/study.py" --out "<REV>/results/run_04"
python -B -X utf8 check_patch.py --phase after --step "<STEP>" --it-root "<IT>" --prior "<REV>/review/v102_before" --exports "<REV>/results/run_04" --out "<REV>/review/v102_after_04"
python -B -X utf8 "<REV>/review/compare_runs.py" --left "<REV>/results/run_03" --right "<REV>/results/run_04" --out "<REV>/review/v102_repeat_03_04.json"
python -B -X utf8 "<REV>/verify_v102.py" --version 1.0.2 --batches 03 04 --receipts-only
```

每次 after 内部先跑原验收，再执行 28 条反例、`independent.py --exports` 与 `connect.py --it-root`。原检查器的 before 指 v1.0.0，反例的 before 指 v1.0.1。两者的计数口径不同。外部任务包不随研究成果打包。材料核验和 after 全流程须使用[来源记录](provenance.json)所列同一份原包。

## 失败留痕

首次在未改动的正式模型上新增 14 项测试并记录[修前日志](test_before.log)。发现极小比例、基准原生步、申请前已失效、恢复期不足等情况后，另用逐文件恢复的原版程序回放 [18 项](test_before_full.log)和[最终 19 项](test_v101.log)，不把修正后的程序混入旧版。[第一轮开发](unit_dev01.log)通过最初 65 项，[扩展测试](test_dev02.log)暴露五个失败子例。[最终 70 项](unit_dev03.log)、[反例](edges_dev03.log)、[异常](faults_dev03.log)均重跑。每一轮以实际 after 分项回执为准。

[差异解释脚本首次日志](explained.log)记录表头判断失败。情景表在通用摘要后继续附加需量字段，新增 `stop_s` 跟随 `stop_reason`，位于附加字段之前。改为核对插入位置并逐列保持原有顺序，[复验日志](explained_final.log)保留成功结果。该工具只读比较既有输出，未改程序、参数或正式验收器。
