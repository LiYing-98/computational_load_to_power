# 原研究环境的离线验证与重建

本页保留研究完成时的操作记录。公开版仅需运行 `python -B review.py`，详情见[公开审查指南](../GITHUB_REVIEW_GUIDE.md)。下面的原始工作目录、未发布状态与 .runtime 依赖均指初次科研交付时点。

在 Training/step3/revision 目录打开 PowerShell。沿用历史 GPU 研究环境中的 Python 解释器，仅借用环境，不调用后续研究。若换用另一台主机，请保持依赖与字体相同。Python 3.12.14，numpy 2.3.4，pandas 3.0.1，scipy 1.18.1，matplotlib 3.11.1，Pillow 12.3.0，Windows 微软雅黑。以 [实际版本](../audit/start.json) 为准。不要关闭断言。仅检查本次文件与日志用第一条，连同授权输入用第二条。

```powershell
& '../../../step4/.venv/Scripts/python.exe' -B run.py verify
& '../../../step4/.venv/Scripts/python.exe' -B run.py verify-local --repo ../../..
```

如需重新从原始通道开始，在本修订目录的 .runtime 下指定一个全新的子目录。避免覆盖正式成果、历史缓存和已有重建。已执行的两次隔离输出分别为 isolated 和 replay_final。下面的 replay_review 留作另一次可选重建。

```powershell
& '../../../step4/.venv/Scripts/python.exe' -B run.py rebuild --repo ../../.. --out .runtime/replay_review
& '../../../step4/.venv/Scripts/python.exe' -B run.py compare --out .runtime/replay_review
```

所有阶段计算脚本显式接受 --repo 和 --out。以 run.py 的 rebuild 为入口，依次重读 raw、atlas、views，按 scale、stage、omit、impact、ab 和 tests 分别重建与核对。重放的顺序按依赖安排，人工研究时则按[实施记录](../audit/changes.md)先锁目视、先做 R02/R03 初筛。views 根据已保存的原始审阅记录和重绘索引重排，不自动生成目视判断。ab_report 为 ab 的出图及报告模块。重建开关限制数值线程为一，禁止生成历史源码字节缓存及 Git 延迟取件。图件按同一字体、尺寸、数据及库重绘。命令不会进行联网训练、拟合或修改历史。

- [输入摘要](inputs.csv)与[补查来源](../results/stage/inputs.csv)限定本地授权范围。原 NVML 与共掩码通道、X04 原目录、历史研究程序和定向增查源码需保留原位置。[固定版本](../audit/copies.json)和[公开输入检查](../audit/preflight_public.json)说明可由公开版本核对的数据边界。仅有公开表可复算分组、分箱评分、卡数转换等，不能恢复全部逐卡波形、运行日志或原始刷新频率。未公开本修订。
- [重建核对](rebuild.csv)含 52 份结果表、49 份图件和索引、6 份复核明细、2 份计算生成的分报告。主报告、机理解释、修订意见、决策表、观察原文和执行台账含独立审阅，不计作自动重建。交付清单包含这些文件，本身与回执除外。独立复核见 [5400 项](../audit/rechecks.csv)，原始逐流积分用各流自身时间节点和共同有效边界，另与原分钟表求和比较。构造信号只用于程序边界。
- 分支的 4 份检查表为 check_root、check_stage、check_ab、check_scale，分别为 3605、1663、77、55 项。程序判定依照表内单位和容差，整数和标识须一致。浮点容差覆盖 CSV 有效位及长时序累积误差。全程原始积分对分钟表的整组能量容差 0.000003 kWh，单卡和组均功率 0.00005 W，覆盖 0.00002 秒。计量精度和工程容差另议。7 个代表作业覆盖不同 B 分支的后半替换。C 层对 46 个目标逐个替换并重核输出与评分掩码。
- 只读入口 verify、verify-local 不重跑研究。交付版 [outputs.csv](outputs.csv) 逐件登记 SHA-256 和长度，[receipt.json](receipt.json) 登记交付清单摘要。授权原版与本次研究文件均未作 Git 提交，输出回执只记录此次执行，非科研冻结。
