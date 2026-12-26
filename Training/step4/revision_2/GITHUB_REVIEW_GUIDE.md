# Training Step4 第二次专项修订　网页版审查指引

请从[中文总报告](reports/main.md)、[四项验收](audit/acceptance.csv)、[时序图](figures/m_common32.png)开始。研究对象为给定卡组及占用日程下的训练 GPU 功率。时间序列研究限定 S01、H100、Stable Diffusion v2。第一次专项修订的[基线版本](https://github.com/LiYing-98/computational_load_to_power/tree/9afea29b65aca4823067b1ca5a07508b08e1d879/Training/step4/revision)已固定。网页表为 UTF-8 CSV，在 GitHub 可用 Raw 读取，原精度数值保留。表内证据路径从 revision_2 目录起算。

| 审查问题 | 可直接读取的小表 | 原始结果与说明 |
|---|---|---|
| 哪些代表因浮点距离改选？ | [7 次变化](web/changed.csv) | [50 项请求](results/selection.csv) · [候选精确值](results/m/history.csv) · [模板](results/m/templates.csv) · [正文](reports/M.md) |
| 分段误差与胜次如何变化？ | [作业等权](web/scores.csv) · [共同目标](web/jobs11.csv) · [完整刻钟](web/windows.csv) | [逐窗原表](results/paired_windows.csv) · [逐作业](results/paired_jobs.csv) · [代表等权](results/cohorts.csv) · [分档目录](results/catalog_delta.csv) |
| 时间可用性比较为何翻转？ | [11 次两版差额](results/m/contrast.csv) · [贡献](results/m/contributions.csv) | [代表复用](results/m/representatives.csv) · [原点零图源](results/m/plot.csv) · [独立复算](audit/independent_m.json) |
| 有无错卡评分或 B0 矛盾被放行？ | [44 次新增检查](web/cases44.csv) | [两版实跑](results/cases.csv) · [40 个补充检查](audit/ib_extra.csv) · [接口说明](reports/IB.md) |
| 日历、未知卡时与能量守恒如何复核？ | [两种尺度的年表](web/annual.csv) · [单窗偏差](results/reg/scale0_roundoff.csv) | [原合法输入回放](results/regression.csv) · [独立回归](audit/reg_independent.csv) · [解释](reports/REG.md) |

## 核心统计如何复算

1. 在历史候选表按 split_id 分折。用单卡原文精确乘四，逐记录取中位数。所有最近者按完整编号升序取首项。保留无历史请求。`frozen` 指第一次修订复现，`corrected` 指本轮修订。
2. 逐窗小表把同协议、同作业、同原点和起止时刻的三方法并排，保留 270 个留一合格窗和 82 个先结束合格窗。两协议的共同目标重复出现，切勿合并为独立样本。全表另含未进入主分的窗口。
3. 在同一作业内按 valid_s 加权平均绝对误差，再在每个样本组内对作业等权。W4 是每节点四卡 GPU 合计 W。整组 kW 先按每作业 W4 乘实际卡数除以 4,000 换算。逐窗绝对电量误差按整组功率差绝对值乘有效秒除以 3,600 后累计。
4. 分段收益取平台减分段。历史限制差取先结束减共同留一的分段 MAE。比较平均改善、逐作业胜次、代表复用和整组口径。检查三次 32 卡作业与另外八次的贡献，保留全部目标。先结束不保证当时可读，结果仅支持同批内部复核。
5. 合成题、日程和独立检查不增加实测样本量。空值、零值和拒绝分开。年表区分已估电量与整池总量，两个尺度不能相加。整年单个超长窗口的诊断超出高精度容差，不能替代刻钟或小时年表。

## 公开版与本地交付的关系

[本地清单原件](web/local_outputs.csv)列出 888 件，连同清单本身共 889 件。见[逐件对照](PUBLIC_SCOPE.csv)。886 件完全一致，另三件分别为增补导航的 README、用代号代替缓存和设备路径的 audit/protected.csv、相应更新的 audit/outputs.csv。保护清单保留顺序、字节数、来源和原 SHA-256。所有研究报告、数值表、图件、源程序和测试保持不变。[原始对账日志](audit/compare.csv)及“未发布”状态属于研究结束时的本地记录。此次上传供审查，未冻结结论。

在下载的本目录执行 `python -B review.py` 即可使用标准库核对公开清单、对应关系、网页小表、精确选取、逐窗评分与关键回归。完整 `run.py` 需本地受保护的上游文件、执行包和历史工作区。缓存、执行包原件及环境文件均未上传。

S01 来自 Vercellino 等《Dataset of Generative AI Workload Power Profiles》，DOE/NLR/ALLIANCE，DOI [10.7799/3025227](https://doi.org/10.7799/3025227)。保留[完整许可和归属](audit/NLR_NOTICE.md)。
