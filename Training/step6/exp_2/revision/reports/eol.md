# T04　两份 JSON 的换行修订与复现

**两个差异均可由 CRLF 与 LF 解释。** 归档复审曾重建 366 件，其中 364 件字节一致。本次只重建有差异的两件。以固定副本的原始字节核对，两件的 SHA-256 都改变。仅将这两件旧文件的 CRLF 替换为 LF 后，逐字节比较均一致。JSON 解析结果也完全相同。未修改旧程序、原件或全局核验规则。

| 文件 | 旧件字节 | 新件字节 | 旧 CRLF | 新 LF | 两次重建字节 |
|---|---:|---:|---:|---:|---|
| [历史请求](../audit/old_requests.json) | 12,388 | 11,770 | 618 | 618 | 一致 |
| [稳定性复核](../tests/stability.json) | 201 | 191 | 10 | 10 | 一致 |

每个 CRLF 少一个字节，两项分别少 618 和 10 字节。新件均为 UTF-8、无 BOM、两空格缩进，保持原字段顺序、字符转义方式和文件末尾无换行的约定。旧版 `src/lib.py` 的 `dump` 与 `src/verify_stability.py` 使用默认文本换行。修订版在[两处输出共用的生成函数](../src/eol.py)内直接将序列化的 LF 文本编码后按字节写入。每件原始哈希、旧件 LF 哈希、两次新哈希及各项判据见[换行对照](../audit/eol.csv)。

## 重建证据

1. 历史请求。按固定输入 `exp_2/audit/old_paths.csv` 的原始次序，从 `history` 读取十份上游请求。逐件核查路径、SHA-256、名称和唯一性，解析合并后再序列化。
2. 稳定性。以 `tests/independent_limits.csv` 的 144 组边界和 `audit/module_points.csv` 的规格点为依据，按每种供电、存储和网卡状态的组合逐项扣除设备小计，用整数分瓦求交，逐行核对 `results/stability.csv`。3,888 组中，1,181 组有共同解，169 组无共同分瓦，2,538 组包含不支持选项。对每个共同解核验上下边界及外侧相邻分瓦，共 4,724 次。另从 `results/pathways.csv` 的 216 条条件路径核对 `results/grid_summary.csv` 的 36 组统计，分别验证区间命中数、峰值加预留后的预算判定、余量及可容纳作业数。以上均限定于原设情景。
3. 新进程独立读取[16 件固定输入](../tests/eol_sources.csv)，分别写到新目录。完成后才由父进程读取旧件做对照。另以第二套 Python 安装复跑，并用仅含 16 件输入的独立副本测试单次生成，后者完全不提供历史目标 JSON。[附加比对](../tests/eol_isolation.csv)中 A 为本机独立 Python，B 为项目既有虚拟环境。二者均为 Windows 11、Python 3.12.14，未实测第二种操作系统。

## 复跑

在修订目录运行。下列 `$LOG` 为执行包基线工具使用的外部目录，内含已校验的 `fixed/exp_2` 与 `fixed/history`。选用 Python 3.12 标准库，每次指定新的输出目录。

```powershell
$dest = Join-Path $LOG ("eol-" + [guid]::NewGuid())
python -B src/eol.py --fixed "$LOG/fixed" --out "$dest"
```

出现 `EOL_OK` 表示两次生成和原件专项核验通过。外部目录中的 `run1` 和 `run2` 便于逐件对照，根下的 `audit` 和 `tests` 存有本次四个主产物。可按下列方式复核缺少旧输出时的生成过程，输入与输出目录均留在外部。

```powershell
$subset = Join-Path $dest 'subset'
Import-Csv "$dest/tests/eol_sources.csv" -Encoding UTF8 | ForEach-Object {
    $p = Join-Path $subset $_.path
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $p) | Out-Null
    Copy-Item -LiteralPath (Join-Path "$LOG/fixed" $_.path) -Destination $p
}
python -I -B src/eol.py --one --fixed "$subset" --out "$dest/isolated"
foreach ($p in 'audit/old_requests.json','tests/stability.json','tests/eol_sources.csv') {
    if ((Get-FileHash "$dest/$p").Hash -ne (Get-FileHash "$dest/isolated/$p").Hash) { throw $p }
}
```

`--one` 仅重建上述三件，不读旧件，也不生成新旧对照表。完整换行核验仍须使用第一条命令。
