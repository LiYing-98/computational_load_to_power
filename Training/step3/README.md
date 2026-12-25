# Training_step3　训练 GPU 功率形态、周期机制和参数化表征

**网页版 ChatGPT 分析入口**　[审查指南和提问建议](GITHUB_REVIEW_GUIDE.md) · [中文主报告](reports/final_report.md) · [主比较简表](web/main_summary.csv) · [15 张大表分片](web/index.md) · [公开版核验](review.py)

本目录公开保留 175 件原交付成果与配套记录。[逐件对照](PUBLIC_SCOPE.csv)标明发布差异。下载完整公开目录后可运行 `python -B review.py`，仅需 Python 3.10 或以上版本的标准库。原研究回执保留研究完成时的状态。原环境重建依赖本地授权资料。

**待负责人复审。** 15 分钟负荷优先审查主体均值加首段修正。主层 168 个对象中，只有 8 个在历史长谷规则下具有连续三间隔以上的可估参数链。前半顺推只评价同一次运行。未确认外层周期普遍成立，也未证明新作业可直接算出方波。

[中文主报告](reports/final_report.md)　·　[结论及证据索引](reports/index.csv)　·　[图件导航](figures/index.csv)　·　[验收](audit/acceptance.csv)　·　[限制](audit/issues.csv)

![全程与局部实测](figures/F02.png)

### 如何审查

1. 读[预登记](audit/protocol.md)、[口径修改](audit/changes.md)、[版本核对](audit/versions.csv)、[作业清单](results/runs.csv)及[辅助记录](results/auxiliary.csv)。
2. 读[活动机制与文献](reports/mechanism.md)、[事件配对](reports/events.md)、[输入成本与示例](reports/inputs.md)。形态与曲线在[主报告](reports/final_report.md) P02、P03、P06。定位数据见[字段字典](reports/fields.md)与[逐表目录](reports/tables.csv)。
3. 对照[逐作业比较](results/pairwise.csv)、[实测与重构箱](results/windows.csv)、[实际覆盖](results/coverage.csv)及[全部核验](audit/rechecks.csv)。查看[历史独立对照](audit/history_notes.md)、[边界测试](audit/boundary_notes.md)、[重建差异](reproducibility/rebuild.csv)、[执行回执](reproducibility/receipt.json)。分支自检脚本与交付检查互相独立。

### 原研究环境的离线核验与重建

以下命令供保有历史原件与执行包的研究环境使用。公开版可用 [review.py](review.py) 独立核验发布文件和关键统计。

在本目录打开 PowerShell，使用现有 Windows Python 3.12.14 环境，不安装到历史阶段。依赖版本见 [start.json](audit/start.json)。先检查交付版，再从原输入把自动成果生成到本目录下全新隔离子目录并比较。

```powershell
& '..\..\step4\.venv\Scripts\python.exe' -B run.py verify
& '..\..\step4\.venv\Scripts\python.exe' -B run.py rebuild
```

默认数据根是本目录的上两级。可传 `--repo` 指定同层级仓库，另传 `--out .runtime/独立目录名` 指定全新输出目录。请保留本地原始环境。verify 包含原工作区历史状态匹配，在不同工作区应将差异作为环境差异查明。重建不改正式结果，不需要访问网络，不使用模型训练。需要 Windows 微软雅黑、numpy、scipy、pandas、Matplotlib、Pillow。核心流程设置单线程数值库，任务并发数默认为 3。只要同版输入与运行环境有效，所有自动结果按字节比较。不同字体、操作系统、库版本可能影响浮点文本和绘图。`run.py` 中的 core、finish、compare 与 --record 用于本次分步登记，常规核查只需上面两步。详见[复现记录](reproducibility/README.md)。

### 原始资料与授权范围

- 公开基线为 [Step1](https://github.com/LiYing-98/computational_load_to_power/tree/09b2bb1a6c5bd3a1495b25a99770a3e05ea7d87f/Training/step1)、[Step2](https://github.com/LiYing-98/computational_load_to_power/tree/978734189a949dd1f5b8818704c35c9ecef48bfe/Training/step2)、[专项修订](https://github.com/LiYing-98/computational_load_to_power/tree/fb6d49e4a4686c7060b1e91d9551b724ef5f79b6/Training/step2/revision)。复核用独立副本的 review.py，不回写源目录。任务执行包保留在 Training_step3_kit，未将原包校验文字作为科学结论。
- S01 使用 NLR 312，保留 [DOE/NLR/ALLIANCE 原声明](sources/NLR_NOTICE.md)和[历史来源说明](https://github.com/LiYing-98/computational_load_to_power/blob/978734189a949dd1f5b8818704c35c9ecef48bfe/Training/step2/sources/context.md)。X04 来自 Wang 等 [LLM-PowerTrace](https://github.com/systems-power-review/AI-power-trace-explorer)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 标注，本次对压缩导出作筛选、积分、分段及重构。MLCommons、S15a、X06、X09 的许可与引用见[机制及程序说明](reports/mechanism.md)、[事件说明](reports/events.md)与[原阶段调查](https://github.com/LiYing-98/computational_load_to_power/blob/978734189a949dd1f5b8818704c35c9ecef48bfe/Training/step2/survey/report.md)。
- NLR 需 CPU/step2/01_data/raw/dataset.zip 与 Training/step1/.runtime/nlr。事件、短捕获及 X09 等需 Training/step1 和 step2 下原 .runtime 及 step2/survey/x04_curves.csv。新增文献及代码取证只在本地 .runtime/mech 保存，来源、版本、用途见 [up_mech.csv](audit/up_mech.csv)。外部论文依原权利，参考代码依其上游许可证。各受限原件、原始日志、私有缓存与隔离重建目录均不列入正式成果。仅凭公开快照不能重建全部原测点。原始资料和缓存仅在本地使用。公开范围见[审查指南](GITHUB_REVIEW_GUIDE.md)。
