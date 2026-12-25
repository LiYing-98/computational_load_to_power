# Training_step3 专项修订 · 网页版 ChatGPT 审查指南

[中文主报告](reports/revision_report.md) · [16 项前后变化](reports/changes.csv) · [19 项用途决策](results/decisions.csv) · [无标签图集](figures/atlas/README.md) · [执行验收](audit/acceptance.csv) · [大表分片](web/index.md) · [离线检查](review.py)

本目录为 R00–R08 专项修订。执行结果为 **8 项通过，1 项受阻，0 项失败**。缺少同次活动日志的 R05 保留 P04-3、P04-4 两项阻塞，H02、H03 是此前的计量问题。现有结论待科研审查，未拟合新预测器。上一版为 [Training_step3 原研究](https://github.com/LiYing-98/computational_load_to_power/tree/4ddc29ffe15c85bb4dfd2f47794ef612801cc3f7/Training/step3)。

## 可直接交给网页版 ChatGPT 的审查要求

> 请独立审查本目录的 Training_step3 专项修订。请先列实际读到的文件及未能读取的内容，先看无标签曲线和观察记录，再读报告。以修订对照表为索引逐项核查 R00 至 R08。请复算同档和跨档的训练时长、主体单卡功率、组电量，区分已控制的工作量和缺件。比较孤立短谷、密集短谷和长平台对电量、刻钟、分钟的影响，查找最差窗口，检查可省略细节所需的容差。核对约 13 秒与 20 秒的最长链、密集段、全部作业和可辨零段分母。检查 A 同窗、B 前半顺推和 C 独立参考是否混用信息，尤其是 M1 电量闭合、M4 实际分支、方波幅差、C2 首段修正在两类业务中是否方向一致。逐条给出证据文件、行键、分母和反例，区分已证事实、阶段判断、科学假设及证据不足，按重要性列出需修订项和最小补件。请勿把 R05 受阻部分当作已获实验验证。

## 读图和复算顺序

|问题|起读资料|便于复算的小表|
|---|---|---|
|原始曲线和口径|[预登记](audit/protocol.md) · [全量观察](results/observations.csv) · [LoRA 同轴](figures/atlas/CROSS_LoRA.png) · [扩散同轴](figures/atlas/CROSS_SD.png)|[秒表差异](audit/seconds.csv) · [补看窗口](audit/zoom.csv)|
|省略的代价|[R01–R02](reports/omission.md) · [短谷段反例](figures/omission_case.png)|[原点 0 关键对照](web/omission_core.csv) · [邻域敏感性](results/omit/neighborhood.csv)|
|规模、时长、电量|[R03 与 R07](reports/scale.md) · [完整作业表](results/jobs.csv)|[S01 逐次三个口径](web/s01_levels.csv) · [分档汇总](results/scale/summary.csv)|
|阶段成因|[R04–R05](reports/stage.md) · [25 次逐作业](results/stage/jobs.csv) · [缺证](audit/issues.csv)|[主分组逐段数据](web/episodes_core.csv) · [含零与仅有段](results/stage/scale.csv)|
|实际执行了什么|[R06](reports/ab.md) · [反例图](figures/ab02.png)|[M1 全窗](web/m1_whole.csv) · [M4 后段分支](web/m4_b.csv) · [共同时段](web/ab_common.csv) · [三个个例](web/ab_cases.csv)|
|独立参考的边界|[严格输入](results/scale/strict.csv) · [跨档](results/scale/cross_summary.csv)|[刻钟配对](web/c_quarters.csv) · [逐作业评分](web/c_jobs.csv) · [历史参照参数](results/scale/profile.csv)|
|执行与核验|[实施变更](audit/changes.md) · [复核表](audit/rechecks.csv) · [重建对照](reproducibility/rebuild.csv)|[审查范围](PUBLIC_SCOPE.csv) · [公开文件清单](PUBLIC_MANIFEST.csv)|

所有网页摘表均按 [筛选清单](web/extracts.csv) 原序取行，完整研究表仍保留在原位置。[分片索引](web/index.md)覆盖超过 450,000 字节的 CSV。分片含表头，每片最多 2,000 条记录，首条数据行编号为 1。原表、分片和摘表指向同一批记录，不可相加。若 GitHub 预览截断，请从索引打开对应片段或使用 Raw 文件。

- S01 的 21 次 LoRA、25 次扩散按独立作业计。GPU 功率基准为每节点四卡，除 4 得均摊单卡，乘节点数得整组。X04 主层 122 份四卡压缩导出，另有 129 份受限记录。不得跨来源拼接，缺测不填零。
- 以相对 0 秒为原点，主刻钟需其中 15 个整分钟每个覆盖至少 95%。先按有效秒计算作业误差，再按作业等权汇总。单箱不能评价跨箱幅差。先结束的参考只代表历史时钟支持，实际可读时间待证。
- [正式研究版本](reproducibility/receipt.json)及其原清单记录科研交付时的内容。此次网页发布的链接、路径代号和导航差异见 PUBLIC_SCOPE.csv。数值与样本未按网页展示调整。原始受限通道、缓存、私有路径映射和临时研究环境未公开。数据来源及许可见 [NLR 原声明](https://github.com/LiYing-98/computational_load_to_power/blob/4ddc29ffe15c85bb4dfd2f47794ef612801cc3f7/Training/step3/sources/NLR_NOTICE.md) 与 [X04 及参考来源](reports/stage.md)。

下载完整 revision 目录后，在该目录运行 `python -B review.py`。仅需 Python 3.10 或以上标准库，可核验公开文件、摘表、分片及部分关键统计。原 `run.py` 和分支程序保留供具备本地授权输入的研究环境使用。公开检查不能恢复未发布的原频率遥测，不能替代科研审查。
