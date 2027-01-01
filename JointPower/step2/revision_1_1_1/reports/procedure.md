# 实算与独立复核顺序

## 对照及来源

以此目录为工作目录。三套联合功率专项任务包依次带有 revision、revision_1_1、revision_1_1_1 标记。本轮的 BASE 为同级 revision_1_1。旧对照文件中 BASE 可能指同级 revision，旧 Step2 指父目录。查阅跨版项目时以记录中的相对路径和 SHA-256 为准。

[原件核验](../audit/baseline111/fixed.json)和[旧包原始离线输出](../audit/baseline111/oldfull.out)单独留存。旧版作为只读比较对象，只有副本允许故障注入。startup.py、probe_lf.py 和 prepare111.py 记录最初的核验、隔离重现与一次性准备。prepare111 是首次建目录时的历史记录，之后编辑的代码以本目录版本为准，勿在交付目录运行初始化或重新预登记。

## 如何重算功率

在具备原始项目、权重、完整业务与之前阶段归档的环境下，将本目录放在原有 JointPower/step2 之下。执行 [README](../README.md) 的 review/replicate.py。该脚本逐轨生成新的 run_id，将输出和日志写到本目录 local/rebuild_时间戳，先运行 C、D，再运行 B、A。默认并发 2，JP_WORKERS 可以调节同一场景同时运行的进程数。它对照五件物理表与训练记录，另调三套独立程序。本版交付的实测使用下述分批调度，二者的计算层、业务源、日历和切点一致。

以下为本轮真实生产命令的可移植示例。将每个输出路径指向新的空位置。相同作业续算应沿用原输出目录且仅在尚未完成时恢复。B 的两个停点分别为闰日前后两个午夜。通常无需手工逐条运行。命令中 ROOT、NEW 是回执中替换的路径前缀，用户直接使用项目路径即可。

~~~powershell
$py = '../../../step4/.venv/Scripts/python.exe'
& $py -B -X utf8 run.py simulate --config B --out local/Bcheck --run compat750_resume --hours 8784 --cuts 5097600 5184000 --cache local/recheck_index --stop 5097600
& $py -B -X utf8 run.py resume --checkpoint local/Bcheck/checkpoints/5097600.json --config B --out local/Bcheck --run compat750_resume --hours 8784 --cuts 5097600 5184000 --cache local/recheck_index --stop 5184000
& $py -B -X utf8 run.py resume --checkpoint local/Bcheck/checkpoints/5184000.json --config B --out local/Bcheck --run compat750_resume --hours 8784 --cuts 5097600 5184000 --cache local/recheck_index
~~~

## 本轮证据如何形成

各项独立入口见下表。表中标记写入的任务用于新的研究副本，已交付的工作目录宜直接只读复验。未使用旧预测构造任何一条新轨迹。

|顺序|处理与程序|证据位置|
|---|---|---|
|1|验证原包、两份模型管线和任务原件。tests/lockbase.py 记录保护范围，tests/runner.py 复核继承项，tests/suite111.py inputs 核对旧材料|audit/protect、audit/baseline111、logs/inputs_*|
|2|小样本通过再展开。tests/batch111.py bootstrap、short、parallel 依次运行。每个命令独立启动。tests/series.py 明确 source、run、out、hours、cuts、cache 和压力倍率|audit/initial111.json、audit/processes/results_*、logs/results_*|
|3|小样本就绪后，batch111 中的 crossstate、primary、sites、hosts、business、deps、watch 各自推进。business 先核业务再展开和交叉核对。watch 在业务验明后消费已完成轨迹。C 跨界核对先于破坏试验|audit/core、site、host、biz、state、par、cross、choices 及对应命令|
|4|tests/dep111_live.py study 和 query 实调，tests/dep111_check.py 核对。tests/rec_confirm.py、rec_check.py 与 log111_run.py、log111_check.py 进行新老恢复试验|audit/dep111、audit/rec、audit/log111|
|5|阶段检查在 A 兼容轨迹、C 边界、业务及主机证据之后。tests/suite111.py stage 调局部判据和 74 例变异。业务展开后用 inventory_sources 和 inventory_guard 更新源码清点和故障测试|audit/gate11.json、audit/evd11、audit/inventory|
|6|batch111 的 merged 对照原版和 1.1。tests/physical111.py --measure 逐轨调用执行包 numeric.track，将本次事件表与 1.1 对照，保存积分。--record 在独立验证结果就绪后比对固定清单、原汇总和独立读数|logs/physical11.json、compare16_111.json、roles111.json、numeric111.json、audit/physical111|
|7|preflight 生成一次独立预检包并恢复真实断点。配套 faults 反例通过后，在全部实算及专项上游无误时运行 finish，重算指标、REG、EVD 和原判定|audit/delivery、audit/faults.json、audit/reg11、audit/tests.json、acceptance.json|
|8|tests/cmd111_run.py --legal 先行取得真实合法读数。旧判定生成且只读通过后运行 cmd111_run.py、cmd111_check.py，tests/ser111.py --record 独立重演两种写入环境。tests/final111.py --record 后不带写入选项重审|logs/cmd111、audit/cmd111、audit/ser111、audit/chk111、acceptance111.json|
|9|再次运行原件保护核查。review/archive.py --final 生成交付、空目录复验、单件改动反例和外层回执，review/check_package.py 核对真实命令、退出码、身份和摘要|manifest.json、review/ 下包外结果|

预登记 JSON 和锁文件具有判据优先权。audit/case_plan111.csv 只是汇编索引，原锁与补充说明均保留。旧断言的原始预期见 audit/original_ids.json.gz，实施差异在 audit/expected_changes111.json 按 ID 对照。命令日志中 Python 参数按先后次序保存，Windows 虚拟环境可能有启动器与工作进程两个 PID。一次暂停和恢复的计算量分段记账。主机实算、离线复算、求解器代理值及人工破坏试验须分别解释。
