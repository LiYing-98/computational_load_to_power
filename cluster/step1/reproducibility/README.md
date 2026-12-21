# 复算与交付核验

## 公开版复核

在下载的 `cluster/step1` 目录执行下列命令。仅使用 Python 标准库，本次验证环境为 Python 3.12.14。

```text
python -I -B -S -X utf8 reproducibility/public_review.py
```

[公开复算程序](public_review.py)先校验[公开文件清单](manifest.csv)，再将研究数据、代码、样例、测试和图表与[本地原始清单](local_manifest.csv)对照。随后在临时目录中重新生成 28 份结果，与本次交付的摘要逐件比对。包含 63 个单项输入、204 个时序窗口、同机历史留出、敏感性分析和随机交叉核算。本项仅验证公开结果可重现。原包独立检查的历史回执见[验收器输出](../audit/verify_03.json)，实调和现场资格的证据见[研究报告](../report.md)。

公开版另提供[单项输入](cases.jsonl)，未上传用户原始任务书和执行包、模型权重或临时工作区。16 份日志已将本机仓库路径替换为 `<repo>`。公开说明和文件清单据此调整。[原始本地回执](../audit/offline_review.json)对应本地原始清单。公开清单不含自身及此前已有的 test.txt。原始验收器和预期值未改动。

## 有原始执行包时的完整复验

以下为研究工作区使用的命令。原验收器依赖用户提供的原始 ZIP，执行前需在本阶段 `reproducibility/cluster_step1_kit.zip` 位置具备摘要匹配的原包。本机解释器路径仅适用于原工作区。仓库外可用同版 Python 代替。

工作目录为 cluster/step1。本机 PowerShell 可先指定解释器。

```powershell
$py = (Resolve-Path '..\..\step4\.venv\Scripts\python.exe').Path
& $py -I -B -S -X utf8 reproducibility/review.py
& $py -I -B -S -X utf8 reproducibility/rebuild.py
```

**第一条核验命令**只需要 Python 标准库和交付目录。除下方注明的回执与清单自身外，按本目录清单逐文件检查。对原包再做 SHA-256 检查，在本阶段临时目录解压并运行原 verify.py，仅读取交付的 [suite_03](../audit/suite_03/logs/verification.json)。复核程序不导入研究引擎，独立核对时长、计量、分项、空间、回升、实调轨迹、历史留出、敏感性与证据路径。程序 PASS 时仍保留 field_accuracy=BLOCKED。

**第二条从源重建**在新的 .runtime/clean_时间戳 下创建精简源目录，只复制源代码、测试和示例，不复制研究输出。先从清单和分表复算 C1、C2、C3、C5，再仅从 S02 快照重算 C4、固定种子随机试验、运行包内四批次和额外单例，最后比对交付字节。查看该目录 rebuild.json。当前 Python 3.12.14 实跑 28/28 文件一致，见 [回执](../audit/rebuild.json)。不同 Python 版本可能改变浮点末位或 JSON 序列化，字节比较比原单位 10⁻⁶ 规则更严格。原包、业务程序和检查逻辑相互独立。不得使用 -O。

## 可选重建

下列示例中的 `python` 指上述环境。需重新运行时使用新的输出目录。前两项仅用本地已交付数据，完整历史审计和实调另需原仓库。

```text
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 -m tests.random_check --out .runtime/random_repeat.json
python -I -B -X utf8 src/history.py --out .runtime/repeat_history
python -B -X utf8 -m src.live_audit --out .runtime/repeat_live
python -B -X utf8 -m src.curves --out .runtime/repeat_curves
python -B -X utf8 -m src.plots --source results --out .runtime/repeat_figures
```

- 独立随机计算使用随机种子 62101，256 组，逐机、逐卡、逐封装用 Decimal 计算。源表和业务入口分别读同一组发布预测。
- 历史审计需要 [52 份资料](../audit/history_sources.csv)。完整命令、文件比较及单独的仅快照路径见 [历史复建记录](../audit/history_replay.json)。
- E1 另需同版 Node/step6。E2 需冻结特征、绝对预测及 B3。E3 需完整 L1、CatBoost 模型和 B3。具体来源、模型调用和故障处理见 [live.md](../live.md)。离线核验只检查已归档实调记录，不能产生新的部署预测。未复制模型权重、私有环境或原始大数据。
- 画图使用 NumPy、Matplotlib Agg 和中文字体。本次使用 Microsoft YaHei。源表见 [plots.py](../src/plots.py)。字体和渲染版本不同可能造成图像摘要变化。环境见 [environment.json](../audit/environment.json)。
- 执行包按原件留存，含预期值与独立验收器，只供审计复验。交付监督范围为本研究目录内除 .runtime、常规缓存、manifest.csv 自身及生成清单后的最终核验回执 audit/offline_review.json 外的正式文件。后续自建结果可放在 .runtime 中，原始回执禁止覆盖。
