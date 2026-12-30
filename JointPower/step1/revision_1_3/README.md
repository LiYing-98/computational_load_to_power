# JointPower Step1 专项修订 1.3

**研究状态　短时联合后端，待独立科研复审。** 本次以冻结的专业模型重新预测。1.3 负责资料解析、调用、物理核对及计量。独立验收与复审 ZIP 均在本目录。未开展年度业务联算、前端开发或发布。

[中文报告](report.md) · [R01～R14 验收表](acceptance_matrix.csv) · [机读验收](acceptance.json) · [原 A 项回归](evidence/regression_A.json) · [任务书](taskbook.md) · [后续交接](handoff_to_step2.md)

## 离线复核

完整解压 `JointPower_step1_revision_1_3_review.zip` 至短路径，进入含 README.md 的目录，采用 Python 3.12 标准库。内部清单覆盖除清单自身之外的全部包内文件。压缩包的字节数、摘要及解压复验回执另存于外层 package_receipt.json。

~~~powershell
python -I -S -B -X utf8 check_files.py
python -I -S -B -X utf8 independent.py
~~~

第二条命令独立核验专业归档、输入重建、卡位、供配电与热量、分项及窗口积分、跨进程恢复、候选向量和异常证据。读取本包的封存文件，不需模型权重。不要开启 -O。和 1.2 原始结果逐行复核另需本机原目录，执行日志见 [98 例对照](evidence/logs/external_98.txt)。

## 带真实权重全量重跑

在 computational_load_to_power 仓库根目录运行。使用现有 step4 环境、step5 的本地依赖以及继承的专业源码、权重、历史输入、1.1 与 1.2 基线。环境包版本和原始工件摘要见 [开工清单](evidence/before.json)。独立复审 ZIP 不含外部权重、环境或重复运行副本。

~~~powershell
$py = '.\step4\.venv\Scripts\python.exe'
$n = 'JointPower/step1/revision_1_3'
& $py -B -X utf8 "$n/verify.py"
~~~

默认写入 local 下新建的时间戳目录，亦可加 `--out "$n/local/new_01"` 指定新目录。该命令先核验交付物与依赖，再实调、运行独立检查及错误注入，对比复跑证据与基线并生成 verification.json。运行间请保持源码、原件和环境固定。结果文件的字节可复现性限定同一平台与依赖。过程日志核验命令和退出状态。

## 接入与示例

以下命令从仓库根执行。查缺时查看 missing_inputs 与 alternative，选定 L、B 后检查 available 和 readiness。单资料 resolve 仅处理部署查询。整站输入例有完整的时间、主机、卡位、气象和热初态。

~~~powershell
$py = '.\step4\.venv\Scripts\python.exe'
$n = 'JointPower/step1/revision_1_3'
$m = 'JointPower.step1.revision_1_3.cli'
& $py -B -X utf8 -m $m resolve "$n/configs/sources/no_KV.json"
& $py -B -X utf8 -m $m validate "$n/configs/from_slots.json"
& $py -B -X utf8 -m $m resolve "$n/configs/L4_B5.json"
& $py -B -X utf8 -m $m snapshot "$n/configs/L4_B5.json" --initial
& $py -B -X utf8 -m $m simulate "$n/configs/L0_B1.json"
& $py -B -X utf8 -m $m simulate "$n/configs/L0_B3.json"
& $py -B -X utf8 -m $m simulate "$n/configs/L1_B3.json"
& $py -B -X utf8 -m $m simulate "$n/configs/L0_B5.json"
& $py -B -X utf8 -m $m simulate "$n/configs/L3_B1.json"
& $py -B -X utf8 -m $m simulate "$n/configs/L4_B5.json"
& $py -B -X utf8 -m $m resume "$n/evidence/paths/tail.json" --checkpoint "$n/evidence/paths/checkpoint.json"
~~~

~~~python
from JointPower.step1.revision_1_3.cli import load_case
from JointPower.step1.revision_1_3.src.backend import resolve_models, simulate_period
x = load_case("JointPower/step1/revision_1_3/configs/L4_B5.json")
q = resolve_models(x["config"], x["schedule"])["G"]
print(q["available_pairs"], q["missing_inputs"], q["readiness"])
print(simulate_period(**x)["summary"])
~~~

## 复审索引

| 审查目的 | 入口 |
|---|---|
| 从设备与业务资料追到最终列 | [接口](contracts/api.md) · [原始资料和规则](contracts/rules.csv) · [辅助资料](contracts/auxiliary.csv) · [档案状态](contracts/architecture_index.csv) · [组合投影](contracts/pairs36.csv) |
| 核查查库和最少补录 | [解析器](src/features.py) · [版本档案](src/catalog.py) · [23 套资料](configs/sources) · [逐项来源与反例](evidence/sources) · [审计](evidence/audit.json) |
| 追踪冻结权重与真实调用 | [专业接口](src/gpu.py) · [历史专题](contracts/history.md) · [工件](evidence/gpu/bindings.json) · [回执](evidence/gpu/calls.json) · [重建差异](evidence/gpu/reconstruction_check.json) · [180 次对照](evidence/paths/routes.json) |
| 设备登记、CPU、训练与断点 | [边界](contracts/boundary.md) · [训练](contracts/training.md) · [校验](src/schema.py) · [计量](src/backend.py) · [生成的 30 个输入](boundary/inputs) · [独立判定](evidence/boundary/check.json) |
| 全中心和设施 | [设施](contracts/facility.md) · [98 例](cases) · [分段与窗口](results) · [逐例平衡](evidence/joint/balance.csv) · [热量对照](evidence/facility/check.json) |
| 复现与隔离 | [命令](run_study.py) · [封存](evidence/seal.json) · [独立计算](independent.py) · [错误注入](evidence/injections.json) · [复跑](evidence/repeat.json) · [原件保护](evidence/preservation.json) |
| 原始任务和固定对照 | [执行包](task/README.md) · [1.2 固定验收件副本](task12/acceptance) · [本地提交映射](evidence/baseline_mapping.json) |

本轮最小输入依赖所选组合、明确的替代资料和可复用配置。没有真实站点同步实测，不得用算术或归档回归替代现场误差评价。
