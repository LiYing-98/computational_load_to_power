# Training_step5 专项修订审查导读

[中文主报告](reports/main.md) · [验收表](audit/acceptance.csv) · [未决问题](audit/unresolved.csv) · [适用条件](registry/applicability.csv) · [复核报告](reports/recheck.md)

本次提交供科研审查。原研究基准为 [4ff520d 下的 Training/step5](https://github.com/LiYing-98/computational_load_to_power/tree/4ff520dc2678f5a2dce241a8a04adb097919bd44/Training/step5)。本次 R0 至 R6 的可执行部分均通过，既有 T06 外部验证仍为 BLOCKED。科研负责人尚未决定是否冻结。发布代码和结果不代表上线或验证通过新平台。

## 复查三个问题

1. **规划接口是否对等价输入给出相同结果？** 对照[原请求](tests/interface/scope_requests.json)、[旧版响应](tests/interface/scope_baseline.json)、[修订响应](tests/interface/scope_target.json)与[逐项差异](tests/interface/differences.csv)。重点看同一作业同时占 17 台、17 个独立任务、分段跨越规模上限、卸载字段空值与文字冲突。[接口报告](reports/interface.md)解释了为什么只改变 6 题的状态。
2. **留平台分组与参数迁移能否分开判断？** [平台报告](reports/platform.md)及[逐折表](audit/platform/folds.csv)显示，合成题可选入异平台历史，实际 368 折均未改变。真实数据只有一个平台，缺第二平台同任务同域实测。
3. **LoRA 分段改善了什么？** 先查[锁定分支](results/selection.csv)和[覆盖](results/coverage.csv)，再按[逐窗](results/windows.csv)、[逐作业](results/job_scores.csv)、[分层统计](results/metrics.csv)复核。主分析筛选 `scheme=prior, view=native, business=ALL, period=q15`。同一批 43 次作业、309 窗的作业等权 MAE 为 C1 6.015、两业务分段 5.096、仅 LoRA 分段 4.832 W/节点。用 `period=later` 检查后续净高估，查看 [N10742834 与 N10742935](figures/F02.png)的反例。观察起点只是条件锚点，未获得真实开工记录。默认仍用常值。

![按业务和时段分解误差](figures/F01.png)

## 公开版如何核验

本目录覆盖本地专项修订正式清单中的全部 135 份成果（含清单本身），额外附本导读、[公开清单](PUBLIC_MANIFEST.csv)与[只读校验程序](review.py)。下载本目录后在此运行 `python -B review.py`，只需要 Python 标准库。它会核验公开文件摘要、本地原清单与公开版的对应关系、回归状态、逐窗配对和 108 组核心指标。完整研究的原始环境与复跑要求详见 [README](README.md)。

- `PUBLIC_MANIFEST.csv` 记录其余所有文件的公开摘要、来源摘要和处理方式。README 加入网页入口，12 份 JSON 中的工作区绝对路径前缀统一显示为 `$WORKSPACE`。其余正式文件逐字节保留，研究数值、图件、源代码和[许可原文](audit/NLR_NOTICE.md)均未变。
- [原文件清单](reproducibility/files.csv)和[原空目录复跑表](reproducibility/replay.csv)原样保存。后者有 9 行对应已替换路径前缀的日志，核验历史摘要使用公开清单的 `local_sha256` 列，核验下载文件使用 `sha256` 列。现场验收脚本依赖本地原文件和外置执行包。历史回执里的发布与冻结标志描述科研交付当时的状态。
- 源数据归属见 DOE/NLR/Alliance 数据声明。此处只提供研究派生成果，不附原始遥测、授权缓存、虚拟环境或临时复跑副本。
