> **[网页版科研审查导读](GITHUB_REVIEW_GUIDE.md)**　·　[中文主报告](reports/main.md)　·　[公开文件清单](PUBLIC_MANIFEST.csv)
> 这是供审查的公开副本。可在本目录运行 `python -B review.py` 校验。以下为原研究交付说明，完整复跑需要本地历史环境。

# Training Step6　训练服务器剩余功率与非 GPU 合计

科研审查版 v1.0　·　2026-12-27　·　**completed_with_blockers**

从[中文主报告](reports/main.md)开始。Step5 年度 CPU 规划器已在[单独副本](cpu_patch/src/planner.py)修复，原版未动。新增 R、R_proxy 和 B 参数全部禁用。审查中请区分论文工况均值、假设采样诊断 B*、有资格的时序标签及合成测试。当前正式时序标签为零，完整整机预测未启用。

| 阅读目的 | 入口 |
|---|---|
| 结论及证据边界 | [逐任务验收](audit/acceptance.csv) · [阻塞与补测](audit/unresolved.csv) · [输入版本](audit/inputs.csv) · [研究预案](audit/protocol.md) |
| 查新增数据 | [来源与限制](reports/sources.md) · [补充检索](reports/additional.md) · [流失分母](audit/coverage.csv) |
| 查功率变化 | [图件索引](figures/index.csv) · [首轮观察](audit/visual.md) · [Eagle 时序](reports/eagle.md) · [事件与时钟](reports/events.md) |
| 查原表与独立重算 | [文献差额](results/published.csv) · [原表及 64 条估算复核](reports/paper_verify.md) · [Eagle 复核](reports/eagle_verify.md) · [时钟复算](audit/alt_verify.csv) |
| 查哪些数可以用 | [因素](results/factors.csv) · [模型判定](results/decisions.csv) · [禁用表](registry/parameters.csv) · [输入时点](audit/fields.csv) |
| 接口与修复 | [规划说明](reports/interfaces.md) · [15 个算例](plans/summary.csv) · [年度修补和回退](reports/annual.md) · [差异](cpu_patch/planner.diff) |
| 验证成果 | [交付回执](reproducibility/acceptance.json) · [独立复核](audit/rechecks.csv) · [复跑逐文件对照](reproducibility/replay.csv) · [清单](reproducibility/files.csv) |

![不同时间解释对刻钟判断的影响](figures/F11.png)

## 本机离线复跑

从本目录执行。工程环境为 Windows、Python 3.12.14、Git、Microsoft YaHei 字体。解释器分别负责研究计算和 PDF 原表提取。使用项目现有缓存，不发起联网请求。执行包解压在本阶段本地输入区，另按入口约定以仓库外只读执行包目录作为工具根。将 STEP6_KIT 指向任一字节一致的完整工具根时，绝对路径相关的预检记录需使用相同环境进行字节比较。请保留断言并使用新的复跑目录名。

```powershell
$py = '../../step4/.venv/Scripts/python.exe'
$env:PYTHONUTF8 = '1'
$env:STEP6_OUT = $null
$env:STEP6_KIT = (Resolve-Path '../../../.runtime/Training_step6_8466af16/Training_step6').Path
$env:STEP6_PDF = Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
& $py -B src/replay.py ('recheck_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
```

如只检查合成接口、交付结构或已知分项，在上面变量设置后可分别执行下列命令。完整 CPU 命令行输出很大，精简读数见[年度汇总](tests/annual/summary.json)。

```powershell
& $py -B "$env:STEP6_KIT/fixtures/check.py" tests/answers.json
& $py -B "$env:STEP6_KIT/tools/check.py" --handoff .
& $py -B src/planner.py plans/requests/S01_LoRA.json
```

[复现和数据字典](reproducibility/README.md)说明哪些文件可以再生成、哪些属于人工审阅和原始证据。只拿正式目录可读报告、源表和补丁。全量复跑还依赖本地历史快照、原论文和授权缓存。`.runtime` 下有原始数据、分区和临时副本，不计入交付清单，不宜打包外传。使用前阅读 [NLR 条款](audit/NLR_NOTICE.md)与[扩展来源许可和署名](audit/sources/NOTICE.md)。本次没有发布、冻结或进入 Step7。
