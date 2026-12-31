# JointPower Step2 专项修订 1.1

本目录是一份待独立审查的后端研究成果。所有用电结果来自规划合成情景，formal=false。年度任务和气象、设备、模型工件、用户限值均参与运行身份核对。旧版 Step2、第一轮 revision 和 Step1 冻结版本均保留。

**入口**　[研究报告](reports/report.md) · [逐项处理与遗留事项](reports/issues.md) · [验收矩阵](acceptance_matrix.csv) · [逐例观测](audit/observations.csv) · [原任务书](JointPower_step2_revision_1_1_执行包/Codex_JointPower_step2_revision_1_1_专项修订任务书.md) · [归档与版本](PUBLICATION.md)

## 从空目录离线复审

将复审 ZIP 解压至新的短路径目录，进入含 manifest.json 的目录。使用 Python 3.12 标准库，不要启用 -O。安装项目私有权重并非离线验算的前提。先在包外核对 SHA256SUMS.txt。完整命令如下。

```powershell
python -I -S -B -X utf8 review/offline.py
```

保留最后一行 JSON 和退出码。完整通过要求 mode=full、status=PASS、所有子命令退出 0。该命令重新验证归档清单、两代执行包、业务展开、逐轨原始事件、时间窗口、断点、CPU、缺项、试验、台账、程序故障检测、汇总和展示数据。完整离线重算不调用模型、不重写原件。可用环境变量 JP_VERIFY_WORKERS 设置并行度，内存紧张时用 1。--quick 为抽查，--raw 为制作阶段诊断，均不能替代完整离线验收。

[完整版本的模型与业务依赖](contracts/environment.md)只供实际重新预测使用。回归数值对照的正式命令需要同级目录 ../revision。工作目录统一为本目录，python 指向项目环境。首次执行会在 local 下新建输出，保留原件。

```powershell
python -B -X utf8 review/replicate.py
python -I -S -B -X utf8 JointPower_step2_revision_1_1_执行包/controls/compare_physical.py --base ../revision --candidate .
```

前一命令顺序先跑 C、D，再跑 B、A。每个场景先算兼容情景，然后并行跑其他情景。重放全部 16 条轨迹，跨进程恢复，核对段和多尺度表，并分别调用上轮及本轮物理检查器。新输出在 local/rebuild_时间戳 下。后一命令对本次交付结果与旧基线独立比较。完整项目缺失模型时应停止该实算并如实报缺项。

## 调用和迁移

从项目根目录使用 `from JointPower.step2 import revision_1_1 as jp`。保留 inspect_inputs、resolve_bindings、simulate_annual、resume_annual、query_window 五个入口，参见[接口](contracts/api.md)、[参数](contracts/parameters.md)、[精度与账目](contracts/par_changes.md)、[主机](contracts/hosts.md)、[业务](contracts/biz.md)、[设施](contracts/site.md)、[迁移](contracts/migration.md)。旧版简称 REV 在本目录契约中指本版，历史执行包按其自身定义。不要把新场景或输出放到执行包内。

下面示例演示一次新启动和恢复，重复运行请改用空闲目录。命令行输出取最后一行 JSON。

```powershell
python -B run.py inspect --source ../../../Workload/step2/results/C_crossday
python -B run.py resolve --config C
python -B run.py simulate --config C --hours 1 --cuts 450 --stop 450 --out local/demo
python -B run.py resume --config C --hours 1 --cuts 450 --checkpoint local/demo/checkpoints/450.json --out local/demo
python -B run.py query --config C --out local/demo --host H01 --start 2027-01-01T00:00:00+08:00 --seconds 900
```

若这一小时已提交末断点却在写最终导出件前中断，保持相同运行身份和目录，使用下列命令。已完成、数据损坏、旧版本断点或非当前指针均不允许重新封存。原运行已完成的情况下不要再执行此命令。

```powershell
python -B run.py resume --config C --hours 1 --cuts 450 --checkpoint local/demo/checkpoints/3600.json --out local/demo
```

状态契约由 JP2R-state-3 接管。旧项目原断点应在旧版继续或以相同输入在新目录从头计算。不得手改断点、尾段、封存清单或完成回执。详见[恢复协议](contracts/recovery.md)和[故障复现](contracts/rec_tests.md)。

## 证据导航

- 原 64 项及专项 30 项共用总判定。[计划锁](audit/plan11/lock.json)固定执行前口径，[新旧用例关系](audit/case_mapping.csv)保留新增和继承关系。[原始回执索引](audit/tests.json)使用完整 ID 作键，计数包含交叉复核，不能当作独立统计样本量。
- [参数实测](reports/parameter.md)、[中断复测](reports/recovery.md)、[验收程序反例](reports/evidence.md)分列。audit/rec、audit/par、audit/path11、audit/evd11、audit/reg11 提供逐例依据。logs/history 保留调试及失败命令，正式回执按相对路径和摘要指向最终运行。
- [全轨迹指标](reports/tracks.csv)与[进程记录](reports/processes.csv)可从结果和计时原件复算。逐场景只取一条代表轨，不跨情景或恢复轨相加。
