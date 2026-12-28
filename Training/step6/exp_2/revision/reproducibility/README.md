# 复现和文件边界

## 基线与版本

- 科研对照为 [c4d79897f345847faf188aaa60c076229fe0d9c6](https://github.com/LiYing-98/computational_load_to_power/tree/c4d79897f345847faf188aaa60c076229fe0d9c6/Training/step6/exp_2)。不是从当前分支覆盖提取。执行包名为 Training_step6_exp_2_revision_专项修订执行包.zip，SHA-256 为 `7ba2d5423490fcc8b8184e4d2736061d553c9158a3340ea5642ca1970f5b3f4c`。包内 40 项摘要通过，另有清单自身。原版 468 件和上游 10 件请求列入固定范围。包内提供其中 338 件原版材料和 10 件历史请求。
- [起始](start.json)与[结束](end.json)的 478 条路径状态逐项相同。两次均为 476 EXACT、2 ABSENT，基线工具在本机返回 2。两项为 examples/requests 与 examples/responses 下的 aux_case.json。上次发布避开 Windows 保留名，本地历史已有原名 aux.json。两件既有原名文件在开始和结束时均按摘要核对一致，详见[路径映射](path_aliases.csv)。未创建别名、覆盖原件、改变检查器或将 ABSENT 改写成 EXACT。执行基线统一使用已核验的固定副本。
- 外部仓库状态以开始及结项前两次 git status --short --untracked-files=all 记录做集合差。详见[隔离记录](scope.json)。新增的独立制冷研究路径单列 REVIEW，不计入本轮研究成果，未读其内容或操作该目录。固定输入的逐件摘要和仓库路径状态是不同检查，不能用 Git 状态取代输入哈希。父目录内已增加 revision，不能直接运行要求原始 468 个文件精确集合的旧版核验器。
- 运行环境为 Windows 11、两套 Python 3.12.14。离线程序、结构检查和表格重算使用标准库。制图复跑使用既有项目环境、Matplotlib 3.11.1 和微软雅黑。未在第二种操作系统实跑。科研文件以本轮目录为根，复跑请使用新的外部目录，启用断言、关闭字节码写入，避免改写本轮及上游文件。

## 一　仅使用本次成果

在修订目录打开 PowerShell。脚本运行时不要加 -O。如不具备图形环境，可在后文省去图片重建。

```powershell
$OUT = (Resolve-Path '.').Path
$LOG = Join-Path ([IO.Path]::GetTempPath()) ('exp2-recheck-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $LOG | Out-Null
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONUTF8='1'
$env:MPLCONFIGDIR=Join-Path $LOG 'mpl'
$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
python -B src/verify_revision.py
python -B src/check_program.py --out "$LOG/offline"
```

[独立调用](../tests/extra.md)把原型及必需表另置临时目录。输出的 extra.csv、extra_calls.jsonl、budget.csv、nine.csv 可与 tests 下同名文件核对。JSONL 的 request_utf8 和 response_utf8 是原始字节的 UTF-8 文本，包含重复键、非有限值等故意拒绝的输入，勿先解析再转发。

## 二　使用本次专项修订执行包

先把执行包解到仓库外。以下命令沿用上节的 OUT 和 LOG。KIT 指含 START_HERE.md 的目录。REPO 指含 Training 的仓库根，在原目录结构可使用下方相对定位。完成一次复跑后再次执行应新建 LOG。

```powershell
$KIT = (Resolve-Path (Read-Host '专项修订执行包解压目录')).Path
$REPO = (Resolve-Path "$OUT/../../../..").Path
$BASE = Join-Path $LOG 'fixed/exp_2'
git -C "$REPO" status --short
python -B "$KIT/tools/baseline.py" --extract "$LOG/fixed" --repo "$REPO" --save "$LOG/start.json"
python -B "$KIT/tools/test.py" --base "$BASE" --logs "$LOG/before"
python -B "$KIT/tools/test.py" --base "$BASE" --out "$OUT" --logs "$LOG/after"
python -B src/recheck.py --base "$BASE" --out "$LOG/control"
python -B src/hosts.py --base "$BASE" --review "$KIT/review" --out "$LOG/hosts" --tables-only
python -B src/hosts_independent.py --base "$BASE" --results "$LOG/hosts/results" --save "$LOG/independent.json"
python -B src/literature.py --base "$BASE" --reference "$KIT/review/default_sensitivity.csv" --out "$LOG/lit"
python -B src/eol.py --fixed "$LOG/fixed" --out "$LOG/eol"
python -B "$KIT/tools/baseline.py" --repo "$REPO" --before "$LOG/start.json" --save "$LOG/end.json"
git -C "$REPO" status --short
python -B "$KIT/tools/finish.py" "$OUT"
```

工具 baseline 返回 2 时应逐项记录初始缺件或差异并只用通过 KIT_OK 的固定副本，若前后改变则排查，不以现工作树替换固定件。前测新增题报告 FAIL 属本轮复现目标，最终应见 BASELINE_REPRODUCED。后测须见 32/32、18/18、145 条同字节和空的 review_required。两阶段启动器 run.py 没有变化，应同时检查 [summary.json](../tests/after/summary.json) 的全部模块摘要。程序不导入验收工具。

如需图像复跑，可在原项目完成上面的基线提取后另用下列命令。字体及渲染环境改变可能影响图像字节，不能因此忽略数表差异。

```powershell
$PLOT = Join-Path $REPO 'step4/.venv/Scripts/python.exe'
& $PLOT -B src/hosts.py --base "$BASE" --review "$KIT/review" --out "$LOG/host_figures"
```

表格与图件的[26 件复跑结果](../tests/rebuild.csv)包含主机、文献、指定 JSON 与两套控制复算文件。四张上游表和历史请求另行严格比对。独立核算共享已归档的输入，无法由此证明原始传感器已有同步交流标签。两份 JSON 的单独隔离重建见[换行说明](../reports/eol.md)，离线文献重算基于定向查阅后固定的表内事实。

## 三　交付验收

本轮先完成全部科研文件，再在外部副本预检，最后依次运行执行包的 tools/manifest.py、tools/finish.py 以及本轮的 src/verify_revision.py。[files.csv](files.csv)列本轮清单自身之外的全部文件。重新核对正式目录时只运行检查，不重复生成清单。首次重建清单仅适用于尚无清单的新副本，工具拒绝覆盖已有清单。机械检查、回归和独立复算均不构成科研审批。
