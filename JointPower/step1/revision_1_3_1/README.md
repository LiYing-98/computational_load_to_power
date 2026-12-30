# JointPower Step1 专项修订 1.3.1

本版用于规划阶段的短时联合功率预测。联合规则 JP-1.3.1，恢复协议 JP131-state-1。研究成果待独立复审，未冻结。复审版保留原有 98 例，新增边界试验与回归结果分开归档。

[中文研究报告](report.md) · [本轮任务书](taskbook.md) · [原执行包文件](task/) · [S01～S10](acceptance_matrix.csv) · [机读验收](acceptance.json) · [原 R 项](evidence/regression_R.csv) · [原 A 项](evidence/regression_A.csv) · [62 项对照](evidence/probe_matrix.csv) · [交接](handoff_to_step2.md)

## 一　收到复审 ZIP 后

将 JointPower_step1_revision_1_3_1_review.zip 完整解压，进入直接含有本 README 的文件夹。使用 Python 3.12 标准库，保持断言启用。无需原仓库、专业权重和第三方包。

~~~powershell
python -I -S -B -X utf8 check_files.py
if ($LASTEXITCODE) { throw "清单不符" }
python -I -S -B -X utf8 independent.py
if ($LASTEXITCODE) { throw "离线复核失败" }
~~~

第一项逐文件验算包内 SHA-256。第二项重新检查输入投影、归档与固定专业对照、每段物理卡位、各项功率与有效秒、热平衡、窗口电量、历史凭证、拒绝原因、错误注入和交付索引。末行 JSON 给出主站复核计数，前面输出为专项判定。外层 package_receipt.json 另列 ZIP 大小、SHA-256、文件数和三种路径的实际复验结果。内部清单不自列，包外回执和 ZIP 本身也不在 ZIP 内。

归档核对只能说明包内结果自洽。重新生成专业预测需要可信本地模型、权重、历史输入和项目环境。不能用离线检查替代现场测量或带权重实算。

## 二　在原项目环境复算

从 computational_load_to_power 仓库根目录执行。实测 Windows、Python 3.12.14、NumPy 2.3.4、pandas 3.0.1、scikit-learn 1.7.2、joblib 1.6.0 和 pyarrow 25.0.1。使用本地 step4 环境和已有依赖，保持专业源码、权重及配置不变。执行前请保留 1.1、1.2、1.3 和相关项目目录。[环境及原件](evidence/before.json)包含本机既有中间文件的保护记录。[实际导入](evidence/origins.json)与[权重清单](evidence/gpu/bindings.json)用于核实版本。

~~~powershell
$py = '.\step4\.venv\Scripts\python.exe'
$n = 'JointPower/step1/revision_1_3_1'
$base = 'JointPower/step1/revision_1_3'
& $py -B -X utf8 "$n/verify.py"
if ($LASTEXITCODE) { throw "全量复算失败" }
~~~

verify.py 先查交付文件、导入来源和本机原件，再调用 run_study.py 运行实算与独立核对，逐一比对生成文件和命令，最后复核原件。默认在 local 下新建带时间的目录，结果见其中的 verification.json。也可用下列命令直接启动一套原始实验，适合在专业资料齐备但没有原机器全部临时目录的环境单独检查。输出目录须不存在，模型与对照路径相对于仓库根目录。生成阶段不要改动源码、原始资料或权重。

~~~powershell
$run = "$n/local/replicate_$(Get-Date -Format yyyyMMdd_HHmmss)"
& $py -B -X utf8 "$n/run_study.py" --out $run
if ($LASTEXITCODE) { throw "计算或对照失败" }
& $py -I -S -B -X utf8 "$n/task/checks/compare_98.py" --baseline "$base/results" --actual "$run/results"
~~~

[执行日志](evidence/logs/)中的 <OUT> 表示本次新建的实验目录。原 1.3 的输入生成器与固定判定器保存在 [task13](task13/)，1.2 验收材料在 [task12](task12/)。它们属于对照材料，使用当前版本的实际命令以本页为准。组装工具 assemble.py 仅用于核对两套实际运行根并汇总交付。package.py 解压测试时在 Windows 使用空闲盘符临时映射本版 local 内的浅层目录，结束后解除映射。

## 三　单独复现修订前后的 62 项

~~~powershell
$py = '.\step4\.venv\Scripts\python.exe'
$n = 'JointPower/step1/revision_1_3_1'
$checks = "$n/task/checks"
$out = "$n/local/probes_$(Get-Date -Format yyyyMMdd_HHmmss)"
& $py -I -S -B -X utf8 "$checks/check_pack.py" --repo .
if ($LASTEXITCODE) { throw "先核对基线" }
foreach ($v in '1.3','1.3.1') {
    & $py -B -X utf8 "$checks/run_probes.py" --repo . --revision $v --out "$out/$v"
    if ($LASTEXITCODE) { throw "未取得完整回执" }
    & $py -I -S -B -X utf8 "$checks/check_probes.py" "$out/$v/observed.json" --revision $v
    if ($LASTEXITCODE) { throw "补测判定未通过" }
}
~~~

1.3 为诊断模式，正常退出且 pass=false。原始记录保存在 [修前](evidence/baseline/before/observed.json) 和 [修后](evidence/after/observed.json)。[独立程序](tests/review131.py)还会核对输入摘要及拒绝位置，对七项带状态请求分别加载对应版本断点。

## 四　调用示例

~~~powershell
$py = '.\step4\.venv\Scripts\python.exe'
$n = 'JointPower/step1/revision_1_3_1'
$m = 'JointPower.step1.revision_1_3_1.cli'
& $py -B -X utf8 -m $m validate "$n/configs/L4_B5.json"
& $py -B -X utf8 -m $m resolve "$n/configs/sources/no_KV.json"
& $py -B -X utf8 -m $m snapshot "$n/configs/L4_B5.json" --initial
& $py -B -X utf8 -m $m simulate "$n/evidence/state131/D02/full.json"
& $py -B -X utf8 -m $m resume "$n/evidence/state131/D02/tail.json" --checkpoint "$n/evidence/state131/D02/head_cp.json"
~~~

~~~python
from JointPower.step1.revision_1_3_1.cli import load_case
from JointPower.step1.revision_1_3_1.src.backend import resolve_models, simulate_period
x = load_case("JointPower/step1/revision_1_3_1/configs/L4_B5.json")
g = resolve_models(x["config"], x["schedule"])["G"]
print(g["missing_inputs"], g["readiness"])
print(simulate_period(**x)["summary"])
~~~

| 复审核对内容 | 程序及凭证 |
|---|---|
| 版本与继承 | [本地映射](evidence/baseline_mapping.json) · [初末核对](evidence/preservation.json) · [复算比对](evidence/repeat.json) |
| 接口与特征 | [入口](contracts/api.md) · [64 项规则](contracts/rules.csv) · [补录与专家参数](contracts/features131.md) · [扩展](evidence/features_extra.json) |
| 计量与恢复 | [物理规则](contracts/meter131.md) · [分摊及主机](evidence/meter_extra.json) · [状态规则](contracts/state131.md) · [恢复记录](evidence/history_extra.json) |
| 模型实调 | [GPU](contracts/history.md) · [缓存](contracts/cache131.md) · [训练](contracts/training.md) · [设施](contracts/facility.md) |
| 全中心 | [原样输入](cases/) · [结果](results/) · [主站核算](evidence/joint/check.json) · [分项](evidence/joint/balance.csv) · [独立回归](evidence/logs/external_98.txt) |
| 离线核对 | [专项判定](evidence/special_check.json) · [错误注入](tests/content_faults.py) · [解压预验](evidence/delivery_trial.json) |

仅在用户另行审查和授权后研究后续接口。本版不执行年度联算、前端开发或训练作业内波形扩展。
