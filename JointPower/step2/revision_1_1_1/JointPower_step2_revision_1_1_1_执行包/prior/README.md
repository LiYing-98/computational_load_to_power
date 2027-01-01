# JointPower_step2_revision_1_1 独立复核包

研究复审　2026 年 12 月 31 日

建议保留本次 16 轨作为数值基准。冻结完整接口前，修正所选派生量的来源追溯、首次汇总时对子命令实参的校验。未修改 GitHub 原件。本包提供审查依据，不含预测权重或年度业务库。

## 固定输入

- NEW 为 [修订 1.1](https://github.com/LiYing-98/computational_load_to_power/tree/9282fc52f11964b6955548bb4627a0cd47eab30e/JointPower/step2/revision_1_1) 原 10 卷合并 ZIP 解压根，需含 manifest.json。
- BASE 为 [上一轮 revision](https://github.com/LiYing-98/computational_load_to_power/tree/ff4f08b95282c2dfe53ac4f0777d85ad9cff0a60/JointPower/step2/revision) 原 5 卷合并 ZIP 解压根。仅 numeric.py 和原包跨版比较需要 BASE。
- GIT_REPO 是包含修订 1.1 固定提交树的本地仓库，仅 git_inventory.py 使用。各卷传输与合并以原始 review/parts.json 为准。evidence/new_archive.json 与 old_archive.json 为本次摘要验证回执。
- 本次使用 Linux、CPython 3.12.16。以下命令从本包根目录逐条执行，替换带引号的路径代号。勿开启优化，保留 assert。请对可信、已核摘要的原始解包件执行。临时副本试验按顺序执行时建议另留 2 GiB 可用空间。

## 核验命令

先从 NEW 目录执行原始只读复验。full.log、full.err 分别存本次运行的标准输出、标准错误输出，后者记录进度。物理对照结果见 compare.json。

~~~sh
python -I -S -B -X utf8 review/offline.py
python -I -S -B -X utf8 JointPower_step2_revision_1_1_执行包/controls/compare_physical.py --base "BASE" --candidate .
~~~

回到本包目录。脚本均输出 JSON，evidence 中保留本次对应结果。numeric 直接从事件功率与时长积分，逐窗比较入口电量并核全期分项、入口双公式和峰值，另查 80 个新旧文件及四对恢复。profile 按训练占卡和推理驻留卡时分别重算。measured 逐例核证据和 CPU 读数。

~~~sh
python -I -S -B -X utf8 checks/git_inventory.py "NEW" "GIT_REPO"
python -I -S -B -X utf8 checks/numeric.py "NEW" "BASE" 3
python -I -S -B -X utf8 checks/profile.py "NEW"
python -I -S -B -X utf8 checks/measured.py "NEW"
python -I -S -B -X utf8 checks/check_references.py "NEW"
python -I -S -B -X utf8 checks/check_reference_roles.py "NEW"
python -I -S -B -X utf8 checks/ledger_chain.py "NEW"
python -I -S -B -X utf8 checks/recover.py "NEW" business audit/core/raw/reference/run
python -I -S -B -X utf8 checks/recover.py "NEW" business audit/core/raw/combined/run
python -I -S -B -X utf8 checks/fault_probe.py "NEW"
python -I -S -B -X utf8 checks/cli_check.py "NEW" --probe
python -I -S -B -X utf8 checks/serialization_probe.py "NEW"
~~~

## 结果的含义与限制

- 诊断脚本返回 0 仅表示复演完成。重点查看 ledger_chain.json 的 inconsistent、check_reference_roles.json 的 flagged_false_with_selected_dependents 和 cli_check.json 的 experiment.false_acceptance。这里的真实原始 CLI 参数全部正确，反例仅修改临时副本。
- ledger_chain 使用归档的专业解析和投影结果，提取原参数台账函数进行隔离回放。先核 C 的 87 行对照。36 组为专业层级测试。未新增 36 条年度算例。
- recover 使用原收尾函数与归档输入，隔离掉预测阶段。business 中两张 C 合成作业表与运行输入摘要绑定。脚本重现本版两处类型及计时校验现象，不能直接作为修正版本的通过判据。
- fault_probe 在副本中运行两种验收入口的两种模式。cli_check 先核实 23 条原有命令，再在副本模拟首次汇总前后差异。serialization_probe 在操作系统默认换行下无损重写，Windows 上可能不会复现 Linux 的差异。
- 跨版回归、业务与证据检查限定在指定原始版本。新版本须按期望修复方向另写断言，不能通过更改原版脚本的固定摘要来宣称新版过关。
- 所有脚本均未调用私有预测权重。对照表 tracks.csv 为事件积分复核摘要，max_balance_kW 顺序为服务器分项、IT 分项、入口加总、入口按效率折算。压缩包中另附同版 HTML 报告及 SHA256SUMS.txt。

