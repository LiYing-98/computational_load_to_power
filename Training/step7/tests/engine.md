# 原型验收记录与复跑

## 结论及范围

原始执行包的外部比较器首次通过 39/39，空目录便携复跑仍为 39/39。62 份旧接口请求以原字节回放，两轮均保留了全部原响应字段、顺序相关的数组元素、数据类型和数值。首轮未发生比较器或旧字段回归失败。这里检验离线实现与给定期望的一致性。额外业务测试和独立复算另见主报告。

| 核查项 | 文件与读法 |
|---|---|
| 39 条输入与响应 | [blackbox](blackbox/) 中同名 .in 和 .out 为实际发送、接收的 UTF-8 字节。.in 按比较器的序列化方式从 input 还原，核对其 SHA-256。只将 input 送到被测入口。 |
| 外部核验 | [results.json](blackbox/results.json) 由执行包原始 check.py 生成，含逐例摘要、差异和入口摘要。7 例预期拒绝，分别覆盖单位、速率、情景依据、效率、代表、固定硬件冲突和同机重叠。正确拒绝属于通过。 |
| 历史兼容 | [legacy_checks.csv](legacy_checks.csv) 列旧回执摘要、实际摘要及全部新增字段。原请求与本轮回复保留在 [legacy_calls.jsonl](legacy_calls.jsonl)，包括末行换行符。原始期望来自固定副本 step6/exp_2/revision/tests/extra_calls.jsonl。只复用数据，未在历史目录内执行代码。 |
| 便携性 | [engine_index.json](../audit/engine_index.json) 列比较器、输入集、旧回执及全部运行文件的摘要。独立副本只复制两个运行目录，不依赖项目其他目录。两个测试驱动分别从空白工作目录启动新进程。[engine_repeat.csv](../audit/engine_repeat.csv) 的 42 件逐字节相同，包括 39 份响应、1 份外部核验汇总、2 份兼容性记录。 |

旧回执中 53 条逐字节完全相同。其余 9 条的原有字段均保留。5 条候选筛选新增 `candidate_profiles[].history_warnings`，包括全取消限制。2 条 M3 加预算的历史比较增补每个尺度的 `min_Rp_W`、`negative_Rp_windows`、`warning_codes`。另 2 条重复键和非有限数在解码时拒绝，统一附加空 `summary` 与 `warning_codes`。旧响应摘要以原文件中的十六进制字符串核对，字段对照使用十进制解析并递归逐项比较，不以浮点容差忽略变化。新增字段仅限上述三类。程序拒绝不代表实际功率为零。

## 复跑命令

使用 Python 3.12，启用断言。假定 `$Kit` 是独立解压的执行包根目录，`$Training` 是经原始 prepare.py 核验的固定副本内 Training 绝对路径。交付根目录为当前目录。下列命令将产物写到新的临时目录，保留历史材料和本轮结果。

```powershell
$Step7 = (Get-Location).Path
$Root = Join-Path ([IO.Path]::GetTempPath()) ('engine7-' + [guid]::NewGuid())
$Portable = Join-Path $Root 'standalone'
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
New-Item -ItemType Directory -Path $Portable | Out-Null
python -B src/engine_prepare.py --training "$Training" --out "$Root/build"
Copy-Item -LiteralPath "$Step7/prototype" -Destination "$Portable/prototype" -Recurse
Copy-Item -LiteralPath "$Step7/parameters" -Destination "$Portable/parameters" -Recurse
python -B "$Kit/tools/check.py" --entry "$Step7/prototype/run.py" --out "$Root/first"
python -B src/engine_legacy.py --training "$Training" --out "$Root/legacy1"
python -B "$Kit/tools/check.py" --entry "$Portable/prototype/run.py" --out "$Root/repeat"
python -B src/engine_legacy.py --training "$Training" --entry "$Portable/prototype/run.py" --out "$Root/legacy2"
python -B src/engine_evidence.py --kit "$Kit" --training "$Training" --portable "$Portable" --first "$Root/first" --repeat "$Root/repeat" --legacy1 "$Root/legacy1" --legacy2 "$Root/legacy2" --out "$Root/delivery"
```

`engine_prepare.py` 从固定副本重建参数、来源表和兼容代码，兼容层仅将原 core.py 的表路径改为同级 parameters，原入口另名 legacy.py。新增入口、时序构造和日历积分来自本轮 prototype 下的 run.py、flow.py 和 ledger.py。`engine_evidence.py` 检查运行文件、两轮全部回执、输入与输出摘要后才打包。若参数表被编辑器或版本控制自动改写换行，运行时摘要检查会拒绝。应以未经转换的交付副本或重建文件复核。
