# Training_step4 专项修订 · 网页版 ChatGPT 科研审查入口

[主报告](reports/main.md) · [结论表](results/decisions.csv) · [修订对照](results/changes.csv) · [数据导航](web/index.md) · [图件索引](figures/index.csv) · [验收](audit/acceptance.csv)

建议先读主报告和修订对照，再按研究问题打开下表。网页预览不全时可点 Raw 或改读[分片](web/index.md)。原版固定在 [0906534f](https://github.com/LiYing-98/computational_load_to_power/tree/0906534ff3bc1aafe6ae2f88240b0fcc9bd4fffe/Training/step4)，便于核查当时的代码、分组和研究决策。

| 要审查的问题 | 先读哪些证据 | 需要核对的边界 |
|---|---|---|
| [R01 规划修正](reports/r01.md) | [未知分钟](web/r01_reserve.csv)、[全部换批窗](results/r01/reserve.csv)、[接续](results/r01_replay.csv)、[图](figures/r01_clock.png) | 明确零、未知和部分已估分开。相对起点与自然钟分别对时 |
| [R02 扩散误差](reports/r02.md) | [三组汇总](web/r02_cohorts.csv)、[先结束 11 次](web/r02_prior.csv)、[误差图](figures/r02_error.png)、[32 卡反例](figures/r02_order.png) | 25 次与两组 11 次重叠。平台和分段固定同一代表。A 为预测，其余替换仅诊断。单窗无法识别形态 |
| [R03 方法分类](reports/r03.md) | [38 对配对](web/r03_pairs.csv)、[88 份分类](web/r03_peft.csv)、[同名排除](web/r03_holdout.csv)、[分类增益图](figures/r03_method.png) | 配对差用 QLoRA 减 LoRA。预测改善用粗类误差减加入方法的误差。122 份含全参，不能替代 88 份 |
| [R04 回退](reports/r04.md) | [B3 误差](web/r04_b3.csv)、[筛选动作](results/r04_field_stats.csv)、[保存筛选](web/r04_save.csv)、[两次反例](web/r04_cases.csv)、[结构性平局](results/r04_ties.csv) | 区分目标已填、历史命中、实际退出和最终有估值。保存填报状态不证明事件发生 |
| [R05 适用性](reports/r05.md) | [模型全表](registry/models.csv)、[可调用项](web/r05_callable.csv)、[实调回执](results/r05_calls.csv)、[年日历](web/r05_annual.csv) | 区分条件情景和内部留一验证。年表两种尺度覆盖同一日历，缺参量不可填零 |

### 推荐的独立复核方式

共同合格刻钟内按有效秒加权，主表跨作业等权，另列卡时和代表等权结果。S01 的 W4 为参与节点平均四卡功率，X04 为导出四卡合计。整组换算在 S01 按实际卡数除以四放大一次。逐窗绝对电量差、作业内净差绝对值与可见全段净差分列。可先寻找反例，再判断是否支持报告的适用范围和回退决策。先结束的历史只能给出可得性上限。历史已暴露，不能据此声称外部验证、运行因果、整机用电或完工能效。

### 公开版范围

[原始交付清单](reproducibility/local_outputs.csv)列 713 项，加上清单本身共 714 件。公开副本的 [逐件对应表](PUBLIC_SCOPE.csv) 标明 711 件逐字节一致。三处差异是 README 增加导航、audit/inputs.csv 用代号替换本地缓存或材料路径、reproducibility/outputs.csv 更新前两项摘要。输入行序、文件大小和 SHA-256 保持原值。[本地重放记录](reproducibility/byte_compare.csv)对应本地版本。主报告中的执行状态记录科研交付当时的情况，本次单独公布供科研审查。原始受限通道、执行包、缓存、临时目录和凭据不在公开交付内。

在公开版 revision 目录可用 Python 3.10 以上运行 `python -B review.py`。仅依赖标准库，核对[公开清单](PUBLIC_MANIFEST.csv)、原交付映射、分片逐行一致性、摘表筛选、验收和关键结果。原 `run.py` 及 `tests/delivery.py` 按原工作区保留，不能在仅有公开副本时替代完整本地复现。公开核对不会重建原始逐卡测量或执行训练。

S01 归属 Vercellino 等及 DOE/NLR/ALLIANCE，DOI [10.7799/3025227](https://doi.org/10.7799/3025227)，保留[完整声明](audit/NLR_NOTICE.md)。X04 归属 Wang 等 [LLM-PowerTrace](https://github.com/systems-power-review/AI-power-trace-explorer)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 标注。公开数据含筛选、配对、汇总、误差分解和分片。
