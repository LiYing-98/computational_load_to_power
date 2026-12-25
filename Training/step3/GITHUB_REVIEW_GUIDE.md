# Training Step3 网页审查指南

[完整中文报告](reports/final_report.md) · [结论索引](reports/index.csv) · [字段字典](reports/fields.md) · [93 张研究表](reports/tables.csv) · [图件目录](figures/index.csv) · [验收台账](audit/acceptance.csv)

本目录收录训练 GPU 功率时序形态、周期机制与参数化表征研究。执行状态为 **completed_with_blockers**。P00–P03、P05–P08 通过执行验收。P04 的 S01、X04 同次活动直接配对缺少可校时的应用日志。原有 H02、H03 保留。科研结论待负责人审查。

## 可直接交给网页版 ChatGPT 的审查要求

> 请按 P00–P08 独立审查本目录。先列实际读到的材料，并对照预登记、变更、验收和结论索引。优先复算 15 分钟及对应分钟在同一有效时间内的逐作业配对改善，报告分母、单箱、流失样本、四分位区间及变差案例。对比同窗重构、同作业后半段和新作业事前信息。再核查 N10742981 的 9 个起点间隔与严格周期数、X04_083 的导出分辨率和相位、ML61 评估尾段、M3 均线与单次模拟差别。审查 P07 两条路线去重后的输入、隐含标定与独立样本。每条结论标明事实、判断、假设或未解问题，引用文件、筛选键和反例。对未能读取的材料明确标注，最后按重要性列需修订之处与最少补证。不要把前半顺推当作新任务精度。

## 推荐核查顺序

| 主题 | 入口 | 读表要点 |
|---|---|---|
| 可见信息与版本 | [协议](audit/protocol.md) · [口径修正](audit/changes.md) · [输入版本](audit/versions.csv) · [作业清单](results/runs.csv) | S01 共 46 次，X04 主层 122 份，另 129 份受限诊断。不得增加重复样本 |
| 形态与周期 | [全体画像](results/profiles.csv) · [合格链](results/chains.csv) · [N10742981 组别](web/nested_groups.csv) · [状态](web/nested_states.csv) · [历史独立对照](audit/history_notes.md) | 低谷之间遇缺测不当作完整周期。整组、节点均摊四卡和单卡口径分开 |
| 事件及替代解释 | [机制报告](reports/mechanism.md) · [事件报告](reports/events.md) · [活动对应](results/ev/response.csv) · [同法反例](results/peers.csv) | 活动定时、低谷响应、成因三者分开；原报节点、交流、直流不作 GPU 分项 |
| 方案比较 | [各法总体结果](web/main_summary.csv) · [后半段 M0、M1 逐作业刻钟](web/heldout_quarters.csv) · [逐作业固定方波](web/square.csv) · [抽样分布](results/simulation.csv) | common 为主，native、cov99、shift30、tail 分列。改善为同作业 M0 MAE 减候选 MAE |
| 关键反例 | [完整案例的配对表](web/cases.csv) · [相位偏移](results/phase_sensitivity.csv) · [切点核查](audit/support_delta.csv) · [防止使用后段数据的测试](audit/boundary_notes.md) | A 能看完整试验，B 只允许前段估参，C 只允许事前已知和独立证据 |
| 原始输入成本 | [输入报告](reports/inputs.md) · [联合计数](results/cost/joint_cost.csv) · [消融](results/cost/ablation.csv) · [场景决策](results/decisions.csv) | 计数按原始输入去重。独立同配可用数为零时不报告迁移精度 |

## 大表和核验

完整数据仍在原研究路径。15 张大表另有[小表分片索引](web/index.md)与[行号清单](web/parts.csv)。分片以第一条数据行为 1，含首尾，不超过 2,000 行，每片自带列名。按序拼回时只保留一次表头。上表的选读表是原表逐行筛选，条件可查[选读表清单](web/extracts.csv)。不要把选读表、整表与分片合计。GitHub 页面预览若有截断，可使用 Raw 读取选读表或分片。网页版无法读取仓库时，可附上相同公开版本的 ZIP。

`results/windows.csv` 的每个物理箱只存一次。复算时按 `scored` 的竖线拆分所属场景，用作业、协议、起点、尺度和场景与评分表对齐。`support_id` 仅记录窗口优先标签。按箱有效秒加权后再对作业汇总，不累计两种尺度的电量。

在完整公开目录运行 `python -B review.py`（Python 3.10 或更高，仅标准库）。[公开核查程序](review.py)检查文件大小与摘要、来源对应、分片和选读表；[数值复核](science_checks.py)从公开成果重新核算关键数据。原始训练日志和受限输入只在原环境可用，公开核查不替代从传感器原件重建。

## 公开范围

[逐件差异](PUBLIC_SCOPE.csv)列出原清单登记的 173 个文件、清单自身和原执行回执，共 175 件。三份输入审计表的本地缓存定位符使用一致代号，保留公开来源、记录顺序、字节数、核验值及研究统计。README 补充网页入口，跨阶段链接固定到已核验版本。本地原件未覆盖。历史回执的 `published=false` 等字段描述初次研究交付时的状态，原摘要留作追溯，当前公开文件按 [PUBLIC_MANIFEST.csv](PUBLIC_MANIFEST.csv) 核验，清单不递归登记自身。目录原有 test.txt 不参与研究。

不随成果分发执行包、临时目录、授权缓存、第三方程序包、原始测点日志及论文原件。S01 保留 [DOE/NLR/ALLIANCE 声明](sources/NLR_NOTICE.md)。X04 引自 Wang 等的 [LLM-PowerTrace](https://github.com/systems-power-review/AI-power-trace-explorer)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 归属，按导出记录重算和比较。X09 归档标注 [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/)，这里只列本研究统计及证据判断。其他来源、版本和适用范围见机制、事件与输入三份分报告。
