# JointPower Step1 专项修订 1.2

**状态　已完成，待独立科研复审。** 本目录为研究后端、固定证据和人工算例。没有覆盖 1.1 及各专业原件，未启动 Step2、冻结或发布。

[中文研究报告](report.md) · [验收表](acceptance_matrix.csv) · [机器回执](acceptance.json) · [任务书原文](taskbook.md) · [接口](contracts/api.md) · [后续交接](handoff_to_step2.md)

## 1　无权重复核

本目录或复审 ZIP 解压根目录，使用 CPython 3.12 标准库。建议解压到短路径。保留目录结构，不使用 -O。第一条验证清单，第二条独立核对各专业导出及联合算术。离线复核不会生成新的模型预测。

~~~powershell
python -I -S -B -X utf8 check_files.py
python -I -S -B -X utf8 independent.py
~~~

复审包 JointPower_step1_revision_1_2_review.zip 包含源代码、证据、配置、报告和内部清单，排除 local 下的调试与重复副本、环境及模型二进制。目录外层清单另含 ZIP 和 package_receipt.json，后者记录实际解压复算结果。给网页侧复审时使用 ZIP 即可。

## 2　本地装有专业模型时一键运行

从 computational_load_to_power 仓库根目录运行，使用本机原有 step4/.venv。Python 3.12.14、scikit-learn 1.7.2、pandas 3.0.1、NumPy 2.3.4，专业依赖还使用 step5/.packages。完整环境和源码见 [开工基线](evidence/before.json)、[专业绑定](evidence/gpu/bindings.json)、[训练登记](evidence/train/sources.json) 和 [设施入口](contracts/facility_sources.json)。实调需要本地权重、专业源码、表格与历史输入。公开副本不提供全部工件。勿在运行中同步改动依赖或后端源码。

~~~powershell
$py = '.\step4\.venv\Scripts\python.exe'
$n = 'JointPower/step1/revision_1_2'
& $py -B -X utf8 "$n/verify.py"
~~~

一键程序先验归档及研究基线，在 local 下新建时间戳目录，全量调用实模、独立核对、另进程恢复、异常测试和四项外部比对，再将新输出与 [951 件动态文件](evidence/repeat.json) 对比。可加 --out "$n/local/new_run_01" 指定不存在的目录。比较是同机同版的字节级要求，跨系统的原始字节差异应另行审查。预期拒绝计入通过子集。各 gate 计数口径见验收表 notes，跨门有复用，不能相加为独立样本数。

## 3　单例与程序接入

~~~powershell
$module = 'JointPower.step1.revision_1_2.cli'
& $py -B -X utf8 -m $module validate "$n/configs/minimal.json"
& $py -B -X utf8 -m $module resolve "$n/configs/minimal.json"
& $py -B -X utf8 -m $module snapshot "$n/cases/shared.json" --initial
& $py -B -X utf8 -m $module simulate "$n/configs/detailed.json" --out "$n/local/demo.json"
& $py -B -X utf8 -m $module resume "$n/evidence/joint/midnight/tail.json" --checkpoint "$n/evidence/joint/midnight/checkpoint.json" --out "$n/local/resumed.json"
~~~

~~~python
from JointPower.step1.revision_1_2.cli import load_case
from JointPower.step1.revision_1_2.src.backend import (
    validate_config, resolve_models, predict_snapshot, simulate_period, resume_simulation)
x = load_case('JointPower/step1/revision_1_2/configs/minimal.json')
c,s = x['config'],x['schedule']
print(validate_config(c,s))
print(resolve_models(c,s)['G']['available'])
print(predict_snapshot(x,c)['scope'])  # 缺热初态时保留已知分项
print(simulate_period(**x)['summary'])
~~~

## 4　证据导航

| 研究对象 | 对应文件 |
|---|---|
| 执行依据、来源摘要 | [原包](task/README.md)、[只读清单](task/SHA256SUMS.txt)、[新旧差异](evidence/preservation.json) |
| 接口与计算 | [后端](src/backend.py)、[校验](src/schema.py)、[旧例转接](src/examples.py)、[CLI](cli.py)、[验收入口](verify.py)、[分进程编排](run_study.py) |
| GPU 分层与回归 | [说明](contracts/gpu_integration.md)、[接口](src/gpu.py)、[字段](contracts/gpu_fields.csv)、[36 组合](contracts/gpu_combinations.json)、[调用记录](evidence/gpu/calls.json)、[实调对账](evidence/gpu/check.json)、[逐键结果](evidence/gpu/gpu_actual.csv) |
| 训练与主机 | [说明](contracts/training.md)、[接口](src/train.py)、[专项明细](evidence/train/components.csv)、[专项统计](evidence/train/statistics.csv)、[正负向测试](evidence/negative.json) |
| 设施及历史控制 | [说明](contracts/facility.md)、[接口](src/facility.py)、[热量核验](evidence/facility/check.json)、[1.1 对照](evidence/legacy/check.json)、[迁移表](evidence/joint/migration.json) |
| 新版全链 | [98 例输入](cases)、[输出目录](results)、[分项平衡](evidence/joint/balance.csv)、[整站组合](evidence/joint/center36.csv)、[日电量归因](evidence/joint/bridge.csv)、[独立复算结果](evidence/joint/check.json) |
| 连续与异常 | [跨日断点](evidence/joint/midnight)、[缺测修复](evidence/joint/filled)、[回放脚本](tests)、[分进程日志](evidence/logs) |
| 复核与图表 | [离线复算](independent.py)、[图表脚本](figures.py)、[清单](SHA256SUMS.txt)、[打包](package.py) |

results/old_* 为新版入口重读原执行安排的结果。原始 1.1 值在 evidence/legacy/source 内。图表用 figures.py 从归档生成。研究范围不含真实年度业务生成或用户界面。关于真实设备待配、全年规模和实测精度限制，请查阅报告第六节。

