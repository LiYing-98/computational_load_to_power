# JointPower Step2 专项修订 1.1.1

本目录是年度联合功率研究后端的复审候选。目标是验证部署参数的实际去向、命令的真实含义、回执的可重复生成以及末端恢复。上游调度、专业模型、功率公式和原有配置保持不变。仅用于给定合成情景。`formal=false`，`frozen=false`。

## 从哪里开始

- [中文研究报告](reports/report.md)和[逐项答复与失败履历](reports/issues.md)说明结论、反例、适用范围和遗留事项。
- [联合判定](acceptance111.json)、[117 项总矩阵](acceptance_matrix111.csv)、[逐例观测](audit/observations111.csv)及[用例计划索引](audit/case_plan111.csv)覆盖本版交付。原 [94 项](acceptance_matrix.csv)及[原口径判定](acceptance.json)继续作为内层检查。单读内层不能得出本次结论。
- [16 轨统计](reports/tracks.csv)、[逐进程调用](reports/processes.csv)、[独立积分](audit/physical111/check.json)、[恢复逐对比对](audit/restart.json)和 [results](results/) 供复核数值。
- [原任务书](JointPower_step2_revision_1_1_1_执行包/Codex_JointPower_step2_revision_1_1_1_专项修订任务书.md)、[计划原锁](audit/plan111.lock)、[固定版本核验](audit/baseline111/fixed.json)、[旧问题复现](audit/baseline111/)与 [版本交付约定](PUBLICATION.md)用于核查研究来源。附原始执行包 ZIP。
- [接口](contracts/api.md)、[环境](contracts/environment.md)、[参数](contracts/par_changes.md)、[回执](contracts/serialization111.md)、[恢复](contracts/recovery.md)及[复现实验顺序](reports/procedure.md)说明如何使用。

## 离线复验

用标准库 Python 3.12，原实验为 Windows Python 3.12.14。整包解压到全新的短路径，进入含 manifest.json 的目录。不使用 -O，不对归档进行换行转换。完整复验核对原字节、各层证据、物理事件及四项修订。无需安装专业模型权重。

~~~powershell
python -I -S -B -X utf8 review/offline.py
~~~

仅检查传输可加 `--integrity`。`--quick` 只查子集，不能用作完整通过的证据。外层 ZIP 和解压实测回执置于归档外。原项目中可另运行以下命令。若从其他位置复核，将存有 ZIP 及三份外层回执的文件夹路径传给 check_package.py。

~~~powershell
python -I -S -B -X utf8 review/check_package.py
~~~

## 完整工程实算

在原项目结构下，以下命令调用本轮生产入口。使用与原研究相同的本地可信依赖、气象和 Workload 业务文件。路径相对于本目录。第一条为 C 一小时独立样例，输出目录需尚不存在。第二条在 local 下新建独立目录，重算 16 轨并对照，耗时明显长于离线复验。交付的原始实算命令见 [过程记录](audit/processes/)和 [logs](logs/)。

~~~powershell
../../../step4/.venv/Scripts/python.exe -B -X utf8 run.py simulate --config C --hours 1 --run sample --out local/sample111
../../../step4/.venv/Scripts/python.exe -B -X utf8 review/replicate.py
~~~

公开导入为 `from JointPower.step2 import revision_1_1_1 as jp`，继续提供 inspect_inputs、resolve_bindings、simulate_annual、resume_annual、query_window。已有 1.1 合法配置可沿用。新输出另建目录。旧断点随旧程序只读核验，不把 JP2R-state-3 改写成 JP2R-state-4。研究测试的进程日志不作为用户查询或恢复的配置输入。

## 四组修订

|研究环节|代码和证据|
|---|---|
|部署输入与实选特征|[台账](src/paramledger.py)、[实例](src/hosts.py)、[专项研究](reports/dep111.md)|
|命令与拒绝原因|[实参检查](tests/cmd111.py)、[关联日志](tests/cmd111_linked.py)、[专项研究](reports/cmd111.md)|
|确定性回执|[写入器](tests/stable111.py)、[双环境重演](tests/ser111.py)、[逐件核对](audit/ser111/rewrite_audit.csv)|
|完成、计时与恢复|[守卫](src/guard.py)、[计时](src/telemetry.py)、[引擎](src/engine.py)、[恢复实现](src/recovery.py)、[专项研究](reports/log111.md)|
