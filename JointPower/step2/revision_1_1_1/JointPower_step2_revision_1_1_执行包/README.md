# JointPower_step2_revision_1_1 执行包

**建议交给本地 Codex 的一句话**

请在算电协同项目中解压并阅读本包，按专项修订任务书完成 JointPower_step2_revision_1_1，先复现旧问题，再修复并完成全部实算与独立验收。原件只读，成果放入 JointPower/step2/revision_1_1。说明剩余问题和是否建议提交冻结复审，不自行冻结或推送。

## 使用顺序

1. 解压至不影响原仓库的独立目录。先校验包，再读 [任务书](Codex_JointPower_step2_revision_1_1_专项修订任务书.md) 和 [上轮独立审查意见](prior/JointPower_step2_revision_独立审查与冻结意见.html)。
2. 对照 `reference/original_requirements.csv` 中的原 64 项及 `templates/acceptance_delta.csv` 中的 30 条修订与回归要求，建立本地计划。30 条是上层要求，每条通常包含多项子用例。按 `templates/case_plan.csv` 补齐预期并锁定，再以 `templates/observations.csv` 的字段为参考存实测。空模板不可作为证据。
3. `prior/` 内三份 Python 脚本专供确认旧问题。所附 JSON 是既往观测。HTML 中如涉及其他审查材料，均按历史记录理解。新版核验独立编写，禁止照搬旧脚本中的成功条件。
4. `reference/tracks.csv` 为原 16 轨输入组合，B 的两个切点用竖线分隔。`reference/baseline_metrics.json` 是上次独立复算摘要。精确回归以锁定的 BASE 原件为准。执行包不包含整个仓库、全年原件或模型权重。

## 命令

以下命令为跨平台示意。先把 KIT、ROOT、BASE、NEW 逐项换成实际绝对路径，保留路径引号。ROOT 是项目根目录，BASE 是 ROOT/JointPower/step2/revision，NEW 是同级 revision_1_1，KIT 是本 README 所在目录。使用 CPython 3.12，禁用优化。命令输出、错误、退出码和程序摘要另存到工作记录，不在原件目录下重定向。

### 校验执行包

~~~sh
python -I -S -B -X utf8 "KIT/verify_kit.py"
~~~

### 基线观测

~~~sh
python -B -X utf8 "KIT/prior/review_params.py" "ROOT"
python -B -X utf8 "KIT/prior/state_probe.py" "ROOT"
python -B -X utf8 "KIT/prior/evidence_counterexample.py" "BASE"
~~~

前两项在原项目的可信完整环境中运行。状态脚本输出末尾为 JSON，旧版出现 ACCEPTED 可能意味着应该拒绝却放行。若只缺 L1 原件，在其余依赖满足时可给旧版状态脚本加 `--archived-L1` 做隔离定位，上轮附带的状态记录使用此选项。该结果不证明模型预测。第三项在临时副本中演示旧判定漏洞，依据旧版误通过设计，不能用于判定新版通过。

### 独立检查

~~~sh
python -I -S -B -X utf8 "KIT/controls/check_cpu.py" "BASE" --self-test
python -I -S -B -X utf8 "KIT/controls/check_partial.py" --self-test
python -I -S -B -X utf8 "KIT/controls/check_cpu.py" "NEW"
python -I -S -B -X utf8 "KIT/controls/check_partial.py" "NEW/audit/partial_windows.json"
python -I -S -B -X utf8 "KIT/controls/compare_physical.py" --base "BASE" --candidate "NEW" --one C/compat750
python -I -S -B -X utf8 "KIT/controls/compare_physical.py" --base "BASE" --candidate "NEW"
~~~

| 工具 | 能核查 | 仍须独立提供 |
|---|---|---|
| check_cpu.py | C 首段 CPU 两份记录、分项、差值和存在的退出字段 | 生产路径、真实子进程、原始段、完整证据链和 F1～F5 生成与复验 |
| check_partial.py | 原 R4 七例的导出结构、数值关系及覆盖秒数 | [原数据口径](controls/partial_contract.md) 所要求的真实缺项执行与来源。此工具及口径原样沿用 BASE 执行包 |
| compare_physical.py | 在两个不同阶段目录中，核实 BASE 的清单及目标文件摘要，比较同轨汇总、刻钟、小时和四对恢复物理值 | 输入、实际调用、段级复算、日月、台账、身份和断点状态。若 BASE 是自动转换过换行的工作副本，请用固定提交中未经转换的可信文件做只读对照 |

要求三个正式核验命令退出码均为 0，报告对应实际文件及目标范围。自测仅用于核对工具，`--one` 仅作排障。勿把两个不同路径下的原件副本当新计算。工具与本包留原件，另建输出目录。仅在离线核验时使用 `-I -S`，需要项目依赖的生产运行按原环境执行。

