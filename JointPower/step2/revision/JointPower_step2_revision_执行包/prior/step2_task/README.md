# JointPower_step2 本地执行包

本包用于下达年度联合计算任务，不含研究成果、功率预测权重或续7原始大表。仓库版本、场景与验收条件见同目录任务书。完整交给本地 Codex 即可，无需手工填写模板。

## 使用次序

1. 将包解压到独立位置，以下称 PACK。保护原件。由本地 Codex 在仓库根执行任务书，把研究成果放入 `JointPower/step2/`。
2. 先运行 `verify_kit.py`。输入身份检查可在生产计算前以独立进程完成。若来自 GitHub 分卷，先恢复到只读工作副本。检查器不接受更换版本的文件。无法通过时先查明来源与字节差异。
3. 按任务书完成绑定、C 对照和年度运行。生产程序严禁导入 controls、读取参照数值或上游验收表。输出先封存，再独立调用检查器，不得自行改写外部控制值。
4. 将完整规划结果导出为任务书第七节的接口。逐项回填验收矩阵的工作副本，保留实调、离线对照、工程假设和缺证项的区别。只通过本包的有限检查不等于 Step2 通过。

## PowerShell 示例

从研究仓库根执行。路径请按实际位置设置。要在 Windows 下复核带空格或中文的路径，请使用完整引号。检查器只依赖 Python 3.12 标准库，实算另需现有冻结工程环境。

```powershell
$pack = 'D:\research\JointPower_step2_执行包'
$py = '.\step4\.venv\Scripts\python.exe'
& $py -I -S -B -X utf8 "$pack\verify_kit.py"
if ($LASTEXITCODE) { throw '执行包检查失败' }

$cases = [ordered]@{ C = 'C_crossday'; B = 'B_leap_2040'; A = 'A_baseline_2025'; D = 'custom_example' }
foreach ($code in $cases.Keys) {
    $name = $cases[$code]
    & $py -I -S -B -X utf8 "$pack\controls\check_inputs.py" --case $code --source "Workload\step2\results\$name"
    if ($LASTEXITCODE) { throw "核对原始输入失败 $code" }
}

# 生成各正式结果并封存后再运行后续命令。按实际导出目录替换 $export。
foreach ($code in @('C','B','A')) {
    $name = $cases[$code]
    $export = "JointPower\step2\results\$name\base\exchange"
    & $py -I -S -B -X utf8 "$pack\controls\check_results.py" --case $code --export $export --audit "Workload\step2\audit\$name"
    if ($LASTEXITCODE) { throw "完整结果核对失败 $code" }
}
```

## 文件用途

| 文件 | 用途与边界 |
|---|---|
| `Codex_JointPower_step2_研究任务书.md` | 正式研究指令，包含设计、实施、验收及停点 |
| `acceptance_template.csv` | 16 类任务的登记模板，另加子项，禁止将初始状态直接视为结果 |
| `controls/reference.json` | 固定发布版本的身份、文件摘要、物理时间、运行边界和超档暴露参照，仅供外部核查 |
| `controls/check_inputs.py` | 核对九个业务文件的原始字节、行数、版本和参考清单。复算实际训练卡秒、期初期末、超档卡秒及推理十进制执行量 |
| `controls/check_results.py` | 对 A、B、C 完整主情景检查日历、训练台秒与卡秒、驻留卡与余卡、分项能量、小时聚合、总量、峰值和 PUE。只适用于原始业务布局。占用真伪、模型调用、设施状态、敏感性及部分结果另按任务书验收 |
| `controls/selftest.py` | 临时构造算术样本测试检查器，检出 12 类改写。样本没有实际模型意义，运行后删除 |
| `verify_kit.py`、`SHA256SUMS.txt` | 包内文件完整性和检查器自测。请勿在原包目录生成运行结果或改写脚本 |

如遇异常，先核查原文件名、换行、编码、年份和版本。切勿用假预测或归档功率直接满足检查器。结果中的固定字段导出时必须来自本次执行，不可从验收参照反填。
