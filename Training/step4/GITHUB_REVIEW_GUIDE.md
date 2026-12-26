# Training_step4 网页版 ChatGPT 审查指南

[中文主报告](reports/main.md) · [研究结论和边界](results/decisions.csv) · [逐档选择](results/fit/choices.csv) · [图件目录](figures/index.csv) · [验收表](audit/acceptance.csv) · [网页数据索引](web/index.md)

这一阶段研究怎样在训练总量和完工时刻未知时，根据 GPU 编组、业务信息和外部日程生成训练功率曲线。材料处于科研审查阶段。分开评价**利用目标实测的重构、整作业留出的内部验证、外部日程给定的规划情景**。10 项任务通过执行验收，现场精度、活动因果和整机负荷仍有证据缺口。

## 可直接交给网页版 ChatGPT 的审查要求

> 请独立审查 Training_step4。先说明实际读到的文件和读取限制，再检查事前协议、历史继承、作业隔离、分母、参考作业复用及回退。用下表的逐作业数据复算主报告关键结果，区分同档留一、整档留出和先结束上限。重点找出哪些简化对规划电量、15 分钟平均负荷和最差分钟会得出不同结论。检查扩散训练的分段收益是否来自更换历史参照，X04 增加信息后的收益是否依赖配置缺失或单一参照，年度汇总是否遗漏或重复计算卡时和电量。列出可保留结论、反例、需要修订之处及最小补数，给出对应路径、作业号、时间窗和单位。不要把模拟情景视为实测验证。

## 按问题选材料

|审查问题|先读|再核对|
|---|---|---|
|沿用了哪些假设，是否事后调规则|[主协议](audit/protocol.md) · [预先划分](audit/plan_validation.md) · [表达预案](audit/plan_shape.md) · [补检记录](audit/supplement.md)|[297 条作业](results/jobs.csv) · [字段与可用率](results/fields.csv) · [目视判读](results/observations.csv)|
|刻钟是否需要保留周期|[同作业重构与删减](reports/shape.md) · [图](figures/shape_scales.png)|[逐作业刻钟](web/post.csv) · [937 原窗](web/valley.csv) · [X04 对照](web/x04.csv)|
|已知业务是否改善预测|[层级检验](reports/fit.md) · [逐档常值](web/same_F.csv) · [启动对照](web/entry.csv)|[历史先结束上限](results/fit/historical_prior.csv) · [逐窗原值](results/fit/prior_windows.csv) · [相同历史池卡数检验](web/sensitivity.csv)|
|同样的卡数为何功率和电量不同|[阶段迁移和谷间时长](reports/transfer.md) · [16 卡曲线](figures/cases_card16.png) · [16 卡数据](results/card16.csv)|[同档代表](web/stages.csv) · [前推代表](web/prior.csv) · [谷间参数](results/mechanism/parameters.csv) · [断段敏感性](results/mechanism/sensitivity.csv)|
|千卡规划可以报哪些量|[规划报告](reports/planning.md) · [参数库](registry/README.md) · [计划原型](plans/README.md)|[年度表](results/plan/annual.csv) · [全部情景](results/pool.csv) · [秒与刻钟](web/sync.csv) · [分组续算](results/plan/closure.csv)|
|结论能否复核|[问题清单](audit/issues.csv) · [405 项复核](audit/rechecks.csv) · [原工作区复现说明](reproducibility/README.md)|[逐文件重建比对](reproducibility/rebuild.csv) · [发布差异](PUBLIC_SCOPE.csv) · [公开核验程序](review.py)|

## 易混淆的分母

- S01 的 46 次记录按参与节点平均四卡 W，乘参与节点数才是整组。X04 主层 122 份只代表导出的四卡，其余 129 份仅登记。X04 原始秒级峰谷与实际入场时标无法从稀疏导出得到。重复谷、分钟数和模拟种子均不增加独立作业数。
- 先在同一作业合格时间窗上按有效秒计算平均绝对误差，再对作业等权。单独查卡时加权。合格刻钟要求 15 个完整分钟各覆盖至少 95%。含回退的实际预测、确有同业务参照的 11 次 LoRA 和 11 次扩散分列。历史已经被看过，不是新盲测。
- 同代表比较用 matched 与 blocks。constant 或 entry 与 blocks 对比时，历史参照也会改变。X04 的导出起点只作相对时钟情景。B0 的计量口径由外部给定，不用日志路径推断业务。
- [刻钟索引](results/windows.csv)按 windows_key 查询，步骤见[四档报告末节](reports/fit.md)。从 [网页索引](web/index.md) 查相应 CSV 分片。分片与原表、摘表的行一一对应，不能重复计数。表中 * 表示合计范围，切片之间可能重叠。文件预览截断时用 Raw 或分片，不能把未读部分当作零。

## 版本、权限和复核

本次公开包完整保留研究交付。219 件本地文件中，216 件字节不变，包括全部研究结果、图、程序和报告。目录 README 增加入口，输入清单 598 个通道缓存和 34 个研究包位置改用代号，保留字节数和摘要。outputs.csv 对应公开版，另附[原清单](reproducibility/local_outputs.csv)。其他文件为网页审查与公开复核所增。既有 test.txt 不属于新增成果。临时目录、原始测量缓存和执行包未发布。

以 [Step3 原研究](https://github.com/LiYing-98/computational_load_to_power/tree/4ddc29ffe15c85bb4dfd2f47794ef612801cc3f7/Training/step3) 和 [Step3 专项修订](https://github.com/LiYing-98/computational_load_to_power/tree/32cd8f492788dd403181bde04b0b8807364b58ab/Training/step3/revision) 的 [曲线图集](https://github.com/LiYing-98/computational_load_to_power/blob/32cd8f492788dd403181bde04b0b8807364b58ab/Training/step3/revision/figures/atlas/README.md) 为历史依据。只下载 Step4 时，指向上游的相对链接需从这些固定版本访问。其余版本见[五个快照](audit/copies.json)。[NLR 归属与声明](audit/NLR_NOTICE.md)及[原研究来源](README.md)继续适用。

使用 Python 3.10 以上版本，在本目录运行 `python -B review.py`。仅需标准库，可核对公开文件、原始摘要对照、分片复原和主要数值。公开表足以审核这些统计。重新提取高频信号和重建全流程仍依赖授权原始数据与本地版本。
