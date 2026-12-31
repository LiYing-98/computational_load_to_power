# JointPower Step2 专项修订

年度联合功率后端，研究复审版。使用既有合成规划业务，保留 Step1 revision_1_3_2、原 Step2 和各专业原件。未冻结。计算范围只含同质设备、已安排业务、明确档案、固定气象口径及已核验策略。现场预测精度仍需现场资料验证。

## 复审顺序

1. 阅读 [中文报告](reports/report.md) 或 [PDF](reports/JointPower_step2_revision.pdf)。[分项变化](reports/changes.csv) 以兼容情景为基准，[全部轨迹](reports/data.csv) 给出原精度值。[研究边界与交接](reports/issues.md) 说明仍需实测的部分。
2. 查 [验收矩阵](acceptance_matrix.csv)、[机器总回执](acceptance.json)、[用例计划](audit/test_plan.json) 和 [逐例证据](audit/tests.json)。每个编号按唯一用例计，预期拒绝为通过的子集。旧版本反例通过表示复现了原问题。外部发布目录另有归档回执与离线命令记录。
3. 参数从 [逐项手册 CSV](audit/parameter_index.csv)、[登记方法](contracts/parameters.md)、[迁移](contracts/migration.md)、[业务](contracts/biz.md)、[服务器](contracts/hosts.md)、[设施](contracts/site.md) 和 [公开接口](contracts/api.md) 进入。状态、有效范围和消费者以实际配置所在轨迹的 effective.json 为准。历史审查映射、原任务和只读工具在 JointPower_step2_revision_执行包 内。
4. 选取 results/场景/轨迹。核实 summary.json、quarter.csv 和 hour.csv，继续查日月及事件段。audit/independent_*.json 对应各轨迹独立重算，audit/restart.json 核对跨进程一致性。audit/partial_windows.json 列缺项实测，audit/site/shortage 列供冷不足，audit/processes 对照 logs 的启动记录。audit/logbook.md 记录修复和回归。

## 仅有交付 ZIP

用支持 UTF-8 和长文件名的工具完整解压到空目录，进入含 manifest.json 的目录。使用 CPython 3.12，勿用 -O。无需联网或安装科学计算库。先核外部 review/SHA256SUMS.txt 中的压缩包摘要，解包后运行下列完整复验。

~~~powershell
python -I -S -B -X utf8 review/offline.py
~~~

先检查清单，再重建 16 轨的时间、占用、分项和聚合，核对原包、覆盖、缺项、负例、重启、压力响应及矩阵。无私有权重时只能核查已生成的模型回执及其后续计算。末行结构化输出应含 status=PASS、mode=full、各命令 exit=0。用 JP_VERIFY_WORKERS 控制并发，默认至多四个进程。--quick 仅供排障。离线复核不写原始结果。

## 有完整本地项目

在隔离的项目副本保留原目录层次，将交付内容放在 JointPower/step2/revision。以下均从本目录执行，python 指向项目 step4/.venv 的可信解释器。本次使用 Windows、CPython 3.12.14、Intel64 16 逻辑线程、物理内存约 15.7 GiB。环境锁定记录在 audit/protect/before.json 的 meta 中，包括 NumPy 2.3.4、pandas 3.0.1、SciPy 1.18.1、scikit-learn 1.7.2、PyArrow 25.0.1、joblib 1.6.0、psutil 7.2.2。每个计算进程的 BLAS 线程数为 1。按可用内存降低并发。保留足够空间存放新轨迹、业务索引和回读副本。

全量重建须有原业务 Workload/step2、原版 JointPower、step8 及 step8_exp_1_2 的修订、训练、CPU、节点、集群、设施、气象与原权重。逐件依据为 audit/protect/before.json、audit/inventory/sources_summary.json 和结果内依赖记录。原 Step2 发布基准为 0b2cb4ff163979c298953dc20aeaaf4a1bf87b3c。压缩包未带原始年度大表、私有权重或环境。模型反序列化请仅使用已校验的可信本地资料。

以下一条命令在 local/rebuild_时间戳 下另建 16 条结果及日志，逐条与本次交付的确定性物理输出比对，再调用执行包的完整轨迹检查。可设置 JP_WORKERS=1。检查之前须先保留原交付结果。它是复跑入口，本次正式实算采用分批命令，见 audit/logbook.md。

~~~powershell
python -B -X utf8 review/replicate.py
~~~

## 最小调用

从空白输出路径开始。前两行检查输入与绑定。后面三行演示暂停、恢复和回读，重复试用时请另取新输出名。

~~~powershell
python -B -X utf8 run.py inspect --source ../../../Workload/step2/results/C_crossday
python -B -X utf8 run.py resolve --config C
python -B -X utf8 run.py simulate --config C --hours 1 --cuts 450 --stop 450 --out local/demo
python -B -X utf8 run.py resume --config C --hours 1 --cuts 450 --checkpoint local/demo/checkpoints/450.json --out local/demo
python -B -X utf8 run.py query --config C --out local/demo --host H01 --start 2027-01-01T00:00:00+08:00 --seconds 900
~~~

兼容样例 C 引用显式 750 W。C_rated 实际省略限值，按该场景的有效额定值采用 1,000 W。复制 configs/研究园区.json 时同时复制其引用的设备和站点档案。只改 run 名不会改动模型或选择压力试验。

## 归档说明

review/archive.py --final 用于研究交付者在完整项目运行。依次建立 manifest.json、单个 review/JointPower_step2_revision_review.zip、全新目录解包核验、原工程对解包内容实际查询及恢复、解包目录纯标准库完整复核。最终回执及校验文件在 ZIP 同级，避免自包含。manifest.json 本身由外部回执给出摘要。包内 audit/delivery/preflight.json 是正式归档前的一次独立预检。local 为可重建临时目录，不是交付物。报告源为 reports/make.py，生成时另需 ReportLab、Pillow、pypdfium2 和 Windows 微软雅黑字体。
