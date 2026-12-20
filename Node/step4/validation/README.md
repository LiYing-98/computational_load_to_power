# 模型比较的读表顺序

[逐条结果](predictions.csv)按 prediction_id 唯一。每个 evaluation_id、target、model_id 内单独评价。跨试验或跨模型重用相同观测，所以行数不能当作主机数。available=False 为缺供体或条件不全。误差为预测减对照，W。分位数按排序位置线性插值。汇总的 distinct_known_hosts 仅为非空键去重，IA_STRESS 含历史别名，不能对来源和参数表重复加总。

|评价|标定或训练|边界及细分复核|
|---|---|---|
|IA_STRICT、IA_STRESS|合格原机留一与异质点风险试验分开。供体见 [idle/predictions](../idle/predictions.csv)|同 SKU 和同代无供体。不能用混合口径误差充当裸空闲精度|
|K_host_out、K_task_transfer|见[训练清单](../kestrel/training.csv)、[逐窗成员](../kestrel/membership.csv)及[折表](../kestrel/folds.csv)|读 mode 决定 P 或 K，K_ 前缀表示数据源。7 项试验见[专题](../kestrel/report.md)|
|K_hold_load、K_one_low|同机整档隔离或最低档一次参考|[历史分母](../kestrel/legacy.csv)、[指标](../kestrel/metrics.csv)、[模型共同支持](../kestrel/paired_models.csv)|
|K_held_disjoint、K_held_endpoint|同批留出中逐两窗不重叠，或两端差|[共同指标](../kestrel/joint_metrics.csv)。端点敏感性与不重叠结果不得相加|
|K_hold_quiet|用客户端调用和依赖窗隔离训练与测试|[支持内外](../kestrel/quiet_support.csv)。参照仍是候选，严禁作正式 S1|
|BW_K1、BW_shared_anchors、BW_other_deployment、BW_Kadj|同一台原机分别用每部署低档、两部署共同参考集、另一部署全档、同部署非测试三档|[折明细](extra_folds.csv)、[逐条](extra_predictions.csv)、[指标](extra_metrics.csv)。前两项共享相同评分均值，Kadj 各折有共同端点|
|ML_development、ML_confirmatory|开发按模型留出，既有历史确认只用开发训练|无主机标识，旧划分已查看，X。供体集合见 extra_folds，窗口按原 ID 回连 audit/mlenergy|
|J3_finite_K|同一桌面机，模型与提示内分重复|每条供体见[预测表](../newpairs/predictions.csv)，仅能说明同机有限任务|

[综合统计](summary.csv)按记录和主机等权另算。小样本以逐条为准。dC22 的数值若来自 BW 或 K，仅为文献差或代理，用于误差诊断。正式资格始终从 [接口](../results/step5_interface.csv) 四个字段读取。没有满足条件的 S1、S0 与 S2 组合、独立跨 SKU 运行集合、交换顺序的多机干预或完整并跑对照，因此不能报告这些目标的正式精度。
