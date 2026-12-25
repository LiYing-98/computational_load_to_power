# Training_step3 专项修订　训练 GPU 功率与时长

**网页版 ChatGPT 分析入口**　[审查指南和提问建议](GITHUB_REVIEW_GUIDE.md) · [中文主报告](reports/revision_report.md) · [前后对照](reports/changes.csv) · [按用途查决策](results/decisions.csv) · [大表分片](web/index.md)

公开版完整收录科研清单的 155 件成果及原清单、回执，另附网页摘表和离线核查。参阅[发布差异](PUBLIC_SCOPE.csv)与[公开清单](PUBLIC_MANIFEST.csv)。下载整个目录后运行 `python -B review.py`，只需 Python 3.10 或以上标准库。原报告、执行记录中的发布状态为科研交付时点。原始受限资料与临时环境保留在本地。

**待科研负责人审查。** 8 项通过，R05 因两类同次活动日志缺失受阻，0 项失败。保留规模、时长和阶段驻留。LoRA 有条件保留历史首段修正，扩散须另查启动及同档形态。未进入下一阶段。

[中文主报告](reports/revision_report.md)　·　[修订前后对照](reports/changes.csv)　·　[全量图集](figures/atlas/README.md)　·　[验收表](audit/acceptance.csv)　·　[离线复现](reproducibility/README.md)

以下为原始本地研究副本的核验命令。公开版请用上方的 `review.py`。

```powershell
& '../../../step4/.venv/Scripts/python.exe' -B run.py verify
```

![扩散同档波形对照](figures/atlas/S01_SD_04.png)

## 按问题查阅

|问题|研究报告与证据|
|---|---|
|原始功率的可见范围|[观察记录](results/observations.csv) · [预先选窗](audit/view_plan.md) · [观察锁](audit/observation_lock.json) · [秒表差异](audit/seconds.csv)|
|低谷能否省略|[短谷、长谷与反例](reports/omission.md) · [逐箱改变量](results/omit/affected.csv) · [容差、数量与去留](results/omit/summary.csv)|
|卡数和功率、时间、电量|[规模和参考集](reports/scale.md) · [作业台账](results/jobs.csv) · [分档汇总](results/scale/summary.csv)|
|13 秒和 20 秒现象|[阶段与机制](reports/stage.md) · [分段](results/episodes.csv) · [活动与反证](results/mechanisms.csv)|
|事后重构与前半顺推|[曲线比较](reports/ab.md) · [实际分支](results/branches.csv) · [配对比较](results/ab/pairs.csv)|
|独立历史参考可用性|[输入](results/inputs.csv) · [参考集](results/donors.csv) · [宽松比较](results/scale/comparison.csv) · [严格可算性](results/scale/strict.csv)|
|科研审查|[用途决策](results/decisions.csv) · [协议](audit/protocol.md) · [版本和失败留痕](audit/changes.md) · [缺件](audit/issues.csv) · [独立复核](audit/rechecks.csv) · [重建对比](reproducibility/rebuild.csv)|

## 字段与文件

15 张任务书模板全部沿用并按需扩展。results/windows.csv、scores.csv 保存 A 与 B，C 层同名表位于 results/scale。results/omission.csv 以作业、特征、参照、尺度、窗口、相对原点及覆盖门槛分层，events、frequency、affected 在 results/omit。报告或表中的图号等于 figures 或 figures/atlas 下 PNG 文件名去扩展名。阶段和观测表中的上游曲线、低谷或参数引用按原 Step3 对应相对路径查。全部时间为相对秒，区间左闭右开。无值须结合支撑与缺件字段解读。同一作业的跨窗、跨方法、跨尺度行不能相加。原始域和单位详见各分报告。

原始资料依权限保留在本机，.runtime 包括工作副本、数值网格、定向查证的同版参考代码和隔离重建，均不作为公开文件。数据归属见 [NLR 声明](https://github.com/LiYing-98/computational_load_to_power/blob/4ddc29ffe15c85bb4dfd2f47794ef612801cc3f7/Training/step3/sources/NLR_NOTICE.md)和 [X04 来源说明](reports/stage.md)。原研究交付时未发布，本次单独提供公开审查副本。
