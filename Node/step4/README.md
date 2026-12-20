# Node_step4　LLM 推理服务器的 CPU 空闲功率与动态增量

**专项修订版，提交审查。** [专项报告](revision/report.md) · [五页 PDF](revision/report.pdf) · [C1–C4 详细复算](revision/supplement.md) · [逐项变更表](revision/changes.csv) · [验收回执](revision/acceptance.json)

本次修订以 [b4a9213](https://github.com/LiYing-98/computational_load_to_power/tree/b4a92133c923e6175c4615d887c54ae51cfe487b/Node/step4) 为基线。原窗口、校准与留出划分、预测值保持不变。先核对以下小表，再按记录键回查原始证据。各项功率以表内单位和计量范围为准。

## 网页验收索引

|项目|要核对的结果|证据与复算|
|---|---|---|
|A1　计量范围|J4 五个预试差为 +15.62339728 至 +16.66591377 W/通道。15 条接口记录只改单位，正式资格不变。|[旧行](revision/baseline/j4.csv) · [源对照](newpairs/contrasts.csv) · [分组表](analysis_pairs.csv) · [字段字典](results/field_dictionary.csv)|
|A2　配对误差|双端点绝对功率按窗评估，调档绝差按对计一次。有限请求 107 对的 M0 减 M3 调档 P90 差为 0.058216340 W。|[15 组指标](kestrel/joint_metrics.csv) · [模型对比](analysis_models.csv) · [端点明细](kestrel/joint_errors.csv) · [回归](revision/a_regression.csv)|
|B1　审核和撤销|原机、事前、正式增量、节点和余项分别审核。仅 IJAVA_0 原机获准。|[审核规则](approval/README.md) · [实际授权](revision/b1_outcomes.csv) · [62 项测试](revision/b1_regression.csv)|
|B2　物理插槽|明确独立双路时合成算例为 110 W。同一插槽的两个别名无法证明双路覆盖。|[用途说明](revision/b2_notes.md) · [原版行为](revision/b2_baseline.csv) · [102 项测试](revision/b2_results.csv)|
|C1　本机短标定|最早五个开发窗标定后，三个会话的后续运行代理 MAE 分别为 2.054、0.953、0.505 W。|[五窗与跨时](revision/c1_summary.csv) · [逐窗筛选](revision/c1_cases.csv)|
|C2　跨机借值|全部留出窗本机与借值 MAE 分别为 0.686、8.865 W。绝差超过 10 W 各 1、277 窗。|[阈值汇总](revision/c2_summary.csv) · [供体](revision/c2_donors.csv) · [逐窗对比](revision/c2_cases.csv)|
|C3　部署和调档|两部署五档均值相差 41.8 W。八个相邻档扣除 GPU 和 CPU 后，倒算余项的平均绝对变化为 10.625 W。|[论文原表转录](audit/blackwell.csv) · [标定](revision/c3_calibrations.csv) · [调档核账](revision/c3_changes.csv)|
|C4　ORFEO 精度|八行舍入范围交集为 473.23521–475.04259 W。474 W 仅用来检验显示精度。|[逐行反算](revision/c4_intervals.csv) · [交集](revision/c4_summary.csv)|

**三个分母分别对应三种筛选。** C2 使用全部 495 个留出窗，A2 取能组成 247 对的 494 个窗，C1 按标定结束时间筛得 493 个后续窗。NLR 数据为双顶层 RAPL 代理。三台主机各对应一次会话和一种模式，主机、模式与日期混杂。

![本机标定与借值的误差](revision/09_calibration.png)

## 证据边界与完整资料

[两页决策摘要](decision.md) · [阶段报告](report.md) · [阶段报告 PDF](report.pdf) · [数据导读](GITHUB_REVIEW_GUIDE.md) · [部署与精度图](revision/10_precision.png) · [来源及许可](NOTICE.md)

- [目标覆盖](parameters/coverage.csv)含 104 组、728 项，659 项适用，事前命中 0。IJAVA_0 的 20.85 W/台限原机裸空闲。跨节点折算的 128.2 W/台只能用于条件情景。
- [证据窗](evidence/windows.csv) 4,379 个，[候选对照](evidence/pairs.csv) 3,755 个，[下一阶段接口](results/step5_interface.csv) 8,197 行，含 67 个历史参考。CPU 变化未知时，整机差减全卡差仍含 CPU。节点和余项资格均为 0，四类正式增量留空。
- 1,213 个后置短窗均与客户端调用交叠。4.60 和 4.37 W 仅为运行减短窗中位数。未据此认定停接、卸载或限时调节收益。

## 独立复核

在公开目录 Node/step4 中使用 Python 3.12 标准库。第一条命令只读核验。第二条从公开表分别在两个空目录重建 19 份成果并比较。完整原件重放另需原执行包、上游资料和本机缓存。

~~~shell
python -B -X utf8 reproducibility/review.py
python -B -X utf8 reproducibility/rebuild_public.py
~~~

[修订前专项诊断](revision/baseline/kit_check.json) · [修订后严格核验](revision/kit_strict.json) · [221 项对照](revision/crosscheck.csv) · [200 个文件重放](reproducibility/replay.json) · [公开清单](reproducibility/public_manifest.csv) · [公开复核结果](reproducibility/public_check.json) · [复现说明](revision/README.md)

原 98 项核算和 85 项查询通过。专项回归另有 250 项，其中 A1/A2 共 86 项、B1 为 62 项、B2 为 102 项。合成测试只验证程序行为，不计入实测样本与实际授权。
