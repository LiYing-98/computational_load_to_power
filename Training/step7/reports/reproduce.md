# 独立运行和科研复算

审查 ZIP 按 Step7 相对路径存放。解压到新目录，不要覆盖任何历史目录。**原型和年度示例只需 Python 3.12 标准库**。历史复算须另备本次原始执行包，图件使用 [本次绘图环境](../audit/environment.json)。下列命令以解压后的 Step7 为当前位置，Python 开启断言与 UTF-8。可将 python 换成相应解释器的完整路径。

## 原型从空目录调用

```powershell
$Root = (Get-Location).Path
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$Fresh = Join-Path ([IO.Path]::GetTempPath()) ('step7-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $Fresh | Out-Null
Push-Location $Fresh
Get-Content "$Root/examples/given8_alt.json" -Raw -Encoding UTF8 | python -B "$Root/prototype/run.py" -
Get-Content "$Root/examples/given8_alt_series.json" -Raw -Encoding UTF8 | python -B "$Root/prototype/run.py" -
Get-Content "$Root/tests/blackbox/F05.in" -Raw -Encoding UTF8 | python -B "$Root/prototype/run.py" -
Get-Content "$Root/examples/calendar/mixed_2028.json" -Raw -Encoding UTF8 | python -B "$Root/prototype/run.py" - --out mixed_2028 --case-id mixed_2028
Pop-Location
```

前两次应分别得到 960.16 s 和已覆盖 K 约 1.4176431 kWh。第三次为 900 节点秒的部分结果。第四次产生 35136 个刻钟、8784 个小时及其他表。条件 N 为 10813.6153927464 kWh，库存电量为空。更多输入与字段见[接口](interface.md)。在项目机器上，如系统没有配置 python，可在仓库的 Training/step7 直接用相对路径 **../../step4/.venv/Scripts/python.exe** 代替命令中的 python。

## 回放和完整核验

保持上面的变量。将原始 Training_step7_科研执行包.zip 解压至新建独立位置，设置 Kit 为含 START_HERE.md 的目录。原始包的 SHA-256 见[索引](../audit/protocol_lock.json)。不执行固定证据目录内旧程序，也不向其写入。使用干净输出目录。

```powershell
$Kit = (Resolve-Path (Read-Host '请输入含 START_HERE.md 的执行包解压目录')).Path
$Fixed = Join-Path $Fresh 'fixed'
$env:MPLCONFIGDIR = Join-Path $Fresh 'mpl'
python -B "$Kit/tools/prepare.py" --fixed "$Fixed"
python -B "$Kit/tools/support.py" "$Fixed" --out "$Fresh/support.json"
python -B "$Kit/tools/check.py" --self-test
python -B "$Kit/tools/check.py" --entry "$Root/prototype/run.py" --out "$Fresh/blackbox"
python -B "$Root/src/engine_legacy.py" --training "$Fixed/Training" --out "$Fresh/legacy"
python -B "$Root/src/replay.py" --training "$Fixed/Training" --out "$Fresh/research" --annual
```

外部测例应为 39/39，旧接口 62 个保留原字段。完整复算以 97 个文件摘要为起点，按顺序执行资料登记、观察、供体封存、两套重建、历史计分、供电、逐机、时长与边界、参数重建和 21 个年度及其他日程。最后生成 research/reproduced.csv。省略 --annual 可跳过整组排程和年度逐行复核。图件和逐字节对照采用同一系统、字体和绘图库。跨平台字节变化须另查 CSV 数值及字体，脚本不会自动放宽门槛。

- [历史流程](history.md)给出单独回放命令。审查 [390 行配对差异](../audit/paired_differences.csv)与[评分差异](../audit/score_differences.csv)。差异列均为绝对差。主表 ALL 只汇总 F+C1，复核表 ALL 对其余分支表示该分支可用业务全体，映射至 SD 或 LoRA，未重复加权。
- [供电和逐机结果](resources.md)分别由 src/capacity.py、rails_check.py、hosts.py 生成。独立核验直接取 Step6 的组刻钟，自行截取前 24、全部 27 格、四格及滚动四格，含尾段另算全段。它不调用主供电函数。
- [年度复算](calendar.md)列出了日历主汇总、图件和压缩表生成步骤。复核算法直接从输入日程与固定参数计算，不从原型输出拟合期望值。交付的[年度文件](../results/cal_annual/)中 .csv.gz 可按 gzip 解压。日月年行见 [calendar.csv](../results/calendar.csv)，case_id 与示例文件名同名。
- [原型回归](../tests/engine.md)说明比较器、62 项回放及便携副本。23 项附加输入在 [extra.json](../tests/extra.json)，包括原始请求字符串和接收字节的 UTF-8 表示。每题独立新进程，重复键与非有限数也按原字节发送。无目标时长拟合。
- 本地 review/files.csv 为 ZIP 内逐件相对路径、字节和 SHA-256。审查 ZIP 与文件清单的摘要列在 review/SHA256SUMS。它们位于压缩包外，避免递归。重新封装可运行 python -B src/package.py --out 指向一个尚不存在且位于交付树外的目录。审查包不含原始执行包、冻结数据全集或用户环境。
