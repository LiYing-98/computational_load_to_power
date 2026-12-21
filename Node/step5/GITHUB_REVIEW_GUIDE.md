# Node_step5　5.2 本地程序审查

当前审查从[修订报告](revision/patch52/report.md)、[逐项矩阵](revision/patch52/acceptance_52.csv)、[运行记录](revision/patch52/commands.md)和[冻结比对](revision/patch52/frozen_diff.csv)开始。外部检查的[修正前](revision/patch52/before_52.json)和[修正后](revision/patch52/after_52.json)均为独立临时副本。科研数据与原审批登记不变。以下为 5.1 研究资料导读。

## 5.1 研究回查

优先看[专项报告](revision/report.md)、[逐项验收](revision/acceptance_matrix.csv)、[差异](revision/changes.csv)。[双卡标定](revision/blackwell/calibration.csv)、[路线敏感性](revision/orfeo/routes/summary.csv)和[舍入假设](revision/orfeo/rounding/differences.csv)是本轮新增的分析入口。主指标按机等权。正午先分隔原始支撑后用 split 版。不得把合成审批及端点回降当成实测事件。

## 适合先读的小表

|分析问题|推荐表|对应证据|
|---|---|---|
|哪些问题可以回答|[分状态覆盖](parameters/coverage.csv)、[路线覆盖](validation/route_coverage.csv)|每个模式有 824 个 B 和 824 个 R 适用问题。原报回查与事前预测分列|
|如何核对双卡服务器调档|[十条原报](evidence/bw_windows.csv)、[八个相邻差](evidence/bw_pairs.csv)、[各模型误差](validation/bw_metrics.csv)|按部署留一档，调档同时留出两个端点。单机两部署，不能按档位算独立主机|
|两路比较的收益来自哪里|[ORFEO 精简表](analysis_drift.csv)、[单日诊断](orfeo/drift.md)、[共同集误差](validation/bw_common_errors.csv)|相同窗口和估计方法先对照，再放开训练覆盖。跨时段诊断不能当成换机测试|
|如何检查基础值及误用|[八个历史算术差](audit/idle_recheck.csv)、[配置参考](parameters/base.csv)、[窗口摘表](analysis_evidence.csv)|已见文献表、工具估计、代理和缺测均需分开|
|哪些量可以进入核算|[查询答复](results/planning_answers.csv)、[集群情景](results/scale.csv)、[字段字典](results/field_dictionary.csv)|整机 N=G+B 或 N=G+C+R。G 含未参与卡，B 已含 CPU，情景互斥|
|若补测一次，优先测什么|[联合补测说明](measurement_plan/README.md)、[主排程](measurement_plan/schedule.csv)|保持同一物理机、实装、部署及策略，独立记录停发、排空和卸载|

**重点查核**　对 [ORFEO 精简表](analysis_drift.csv) 选 width_s=60、mask=NGC、budget=all、target=B。对相同 416 个后半日分钟，以 host_equal_MAE_W 比较。half 的 mean_B 和 mean_CR 均为 15.61 W。own_NG 的 mean_B 为 14.26 W，这一行的训练掩码改为 NG，允许使用更多历史。七个主机名来自同一来源同一天，未核实服务状态。

- [analysis_drift.csv](analysis_drift.csv) 是 [完整指标](orfeo/drift_metrics.csv) 按 aggregation=all、test_group=all、regime 为 half 或 own_NG 筛出的整行子集。
- [analysis_evidence.csv](analysis_evidence.csv) 是 [统一窗表](evidence/windows.csv) 去掉 O5N 单日遥测网格的 432 行。含 ORFEO 表 VI 的 8 行条件反折。单日遥测概况单看 [orfeo/summary.csv](orfeo/summary.csv)。两个摘表均不增加样本量。
- [交接表](results/step6_interface.csv) 的 18,329 行包含不同记录类型。先看 [逐问题覆盖](validation/all_targets.csv)，再按 row_type、use_mode、value_type 和 record_keys 回连。不能把不同窗口时长、需求行和配对行合并求均值。大表预览不全时使用文件的 Raw 链接。
- [复算方法](reproducibility/README.md) 和 [发布说明](NOTICE.md) 列明范围。下载完整目录后，在本目录运行 `python -B -X utf8 reproducibility/review.py` 可以用标准库复核关键数字与引用。原始数据重建另需本地缓存及上游资料。

## 可直接交给 ChatGPT 的审查问题

请依据目录内 CSV 逐项复算主要结论，分别评估事前规划 P、已有标定 K 和事后诊断 X。核查测量域与时间重叠、同源重复、同机配对、调档端点隔离、均值恒等、误差抵消和扩大训练量的影响。请给出具体文件及记录键，区分可保留方法、仅可条件试算的数值和需要补测的问题。
