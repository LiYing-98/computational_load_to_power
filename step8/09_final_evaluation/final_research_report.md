# Step8 Canonical：GPU事前稳态功率建模研究报告

## A. 验收状态与研究边界

Core status：PASS（以reports/core_gate_report.json与独立审查回执为准）。

研究对象仅为GPU侧、stable高负载文本LLM inference的稳态窗口平均功率（W）。P_total来自上游GPU能量/窗口时长，不是CPU、节点剩余、整机或设施功率；不是任意负载P(lambda)。本轮不是训练LLM权重，而是用事前特征拟合功率预测器。没有下载全量raw timeline。

固定Confirmatory在历史阶段已暴露，本轮的预先锁定/统一冻结阻断本轮反馈选模，不把历史集合重新称作新盲测。六层各自独立选候选，不预设Primary，也不按Confirmatory最低MAE选全局冠军。

## B. Canonical数据集与信息覆盖

全体565runs/27models，Development449/21、Confirmatory116/6；永久按具体model_id隔离。每个run只出现一次。详细信息缺失会缩小support；未知不等于结构不存在。

|level|feature_count|development_rows|development_models|confirmatory_rows|confirmatory_models|
|---|---|---|---|---|---|
|L0|13|449|21|116|6|
|L0A|16|449|21|116|6|
|L1|26|449|21|116|6|
|L2|45|341|15|107|5|
|L3|56|341|15|107|5|
|L4|63|271|12|34|2|

L4仅34runs/2个Confirmatory模型；其误差及bootstrap区间不能代表全部六个模型或一般LLM总体。诊断族标签仅描述性使用，具体model_id隔离不保证base-weight/lineage隔离。

两个per-layer参数字段统一billion parameters/layer；N/A/unknown与适用性在正式fit前已按源证据冻结。完整字段、来源、单位、公式及missing规则见02_feature_engineering/feature_contract.{json,csv}与feature_decision_log.csv。

## C. 六层锁定候选及固定评价

|level|algorithm|target_strategy|n_rows|n_models|mae_total_w|mae_model_equal_w|rmse_total_w|r2_total|mdape_pct|bias_total_w|mae_total_w_lower|mae_total_w_upper|
|---|---|---|---|---|---|---|---|---|---|---|---|---|
|L0|XGBoost|G-perGPU|116|6|296.4|450|472.3|0.9022|14.98|122.3|175.6|569.8|
|L0A|CatBoost|G-perGPU|116|6|288.6|493|526.6|0.8784|11.49|124.5|136.9|682.1|
|L1|CatBoost|G-perGPU|116|6|221.7|377.4|408.1|0.927|10.34|21.95|111.1|513.8|
|L2|RandomForest|G-perGPU|107|5|147.1|203.6|230.1|0.9772|10.7|-65.12|92.36|232.8|
|L3|RandomForest|T-total|107|5|127.6|169.6|222.4|0.9787|6.551|49.89|62.01|238.2|
|L4|XGBoost|G-perGPU|34|2|160.5|155.6|261.8|0.975|6.343|43.98|72.63|238.6|

MAE/RMSE/bias单位W，bias=prediction−observation；MdAPE单位%。row-weighted与equal-model回答不同权重问题。G-perGPU是aggregate P_total除以GPU数量后的归一化训练目标，并非逐张卡独立测得的功率标签；预测后恢复总功率评分。95%CI是固定预测下按model_id重采样2000次的percentile区间，不包含整个搜索/重新训练的不确定性。没有删难模型、裁剪负预测或按Confirmatory重选。主候选逐行负预测数：0（全部保留）。

## D. 六个研究问题

### RQ1：最低门槛事前信息是否有预测能力？

L0经Development独立选择XGBoost/G-perGPU，在116runs/6个固定历史模型上，总功率MAE=296.412W，equal-model MAE=450.015W，R²=0.9022。这是所列已覆盖GPU/模型/负载生态下的条件性误差，不是对新硬件、低负载或未覆盖架构的保证。

### RQ2：激活参数与部署信息增量

L0→L0A、L0A→L1的证据是下表相同support、algorithm和target的配对差，而不是两个独立winner的误差差。负Δ表示更深信息层改善，区间跨0时不能宣称方向稳健。

|transition|algorithm|target_strategy|development_n_rows|development_n_models|development_delta_mae_row_w|development_row_ci_lower_w|development_row_ci_upper_w|development_delta_mae_model_equal_w|confirmatory_n_rows|confirmatory_n_models|confirmatory_delta_mae_row_w|confirmatory_row_ci_lower_w|confirmatory_row_ci_upper_w|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|L0_to_L0A|CatBoost|G-perGPU|449|21|-44.79|-115|6.934|-49.69|116|6|11.81|-7.435|72.96|
|L0A_to_L1|CatBoost|G-perGPU|449|21|-90.24|-167.3|-34.38|-115.2|116|6|-66.93|-180.1|-5.012|

L0_to_L0A：固定历史Confirmatory配对ΔMAE=11.809W，95%CI[-7.435,72.961]W，区间跨0，不能稳健断言改善或恶化。不把这一条件性区间当作总体或多重比较校正后的显著性结论。

L0A_to_L1：固定历史Confirmatory配对ΔMAE=-66.931W，95%CI[-180.146,-5.012]W，区间低于0，显示这个固定比较中的改善方向。不把这一条件性区间当作总体或多重比较校正后的显著性结论。

### RQ3：详细结构、计划工作量与紧凑物理表征

L1→L2→L3→L4分别条件于对应交集；两边都在同一D_AB独立调原8候选并最终拟合，在同一C_AB评价。物理proxy是确定性事前表征，不是实测utilization/FLOP/s。

|transition|algorithm|target_strategy|development_n_rows|development_n_models|development_delta_mae_row_w|development_row_ci_lower_w|development_row_ci_upper_w|development_delta_mae_model_equal_w|confirmatory_n_rows|confirmatory_n_models|confirmatory_delta_mae_row_w|confirmatory_row_ci_lower_w|confirmatory_row_ci_upper_w|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|L1_to_L2|RandomForest|G-perGPU|341|15|8.973|-1.256|21.66|8.846|107|5|6.024|-3.775|13.29|
|L2_to_L3|RandomForest|T-total|341|15|-51.39|-112.3|-4.694|-79.39|107|5|-13.99|-46.58|21.08|
|L3_to_L4|XGBoost|G-perGPU|271|12|-29.66|-82.83|5.158|-33.61|34|2|-223|-411.4|-10.91|

L1_to_L2：在107runs/5models交集上，配对ΔMAE=6.024W，95%CI[-3.775,13.295]W；该固定比较的区间跨0。尤其不把2模型的L4结果外推到全体架构。

L2_to_L3：在107runs/5models交集上，配对ΔMAE=-13.985W，95%CI[-46.585,21.077]W；该固定比较的区间跨0。尤其不把2模型的L4结果外推到全体架构。

L3_to_L4：在34runs/2models交集上，配对ΔMAE=-222.960W，95%CI[-411.449,-10.911]W；该固定比较的区间低于0。尤其不把2模型的L4结果外推到全体架构。

### RQ4：Total与Per-GPU目标表征

所有选择均按恢复总功率后的pooled MAE，不以native perGPU MAE挑参数。全部非baseline同算法/support配对共56组，G−T的row-weighted区间完全低于0有9组、完全高于0有0组、包含0有47组。这些是多重、相关且条件性比较，不把未校正的区间计数解释为总体显著性检验。GPU-count切片混合硬件、模型、任务和配置，不是GPU数量的因果效应；完整组成见gpu_task_architecture_composition.csv。

### RQ5：固定Confirmatory与模型异质性

上表逐层实际support与equal-model误差共同报告；逐模型结果见08_confirmatory/metrics/per_model_metrics.csv及Figure7。Development是nested选择程序，Confirmatory是锁定后full-Development拟合模型，样本总体不同，gap不等于同总体训练退化。

|level|development_oof_mae_w|confirmatory_mae_w|mae_gap_w|
|---|---|---|---|
|L0|320.4|296.4|-23.95|
|L0A|304.1|288.6|-15.49|
|L1|213.9|221.7|7.811|
|L2|234.1|147.1|-86.98|
|L3|224.9|127.6|-97.32|
|L4|246.8|160.5|-86.38|

### RQ6：信息成本、coverage与工程取舍

先以部署时真实可获得的信息确定可用层级，再同时审视覆盖、条件性同support增量和误差异质性。本研究没有注册单一工程冠军，不以L4小support上的分数覆盖其他层或缺元数据模型。

|level|feature_count|information_requirement|confirmatory_rows|confirmatory_models|development_oof_mae_w|confirmatory_mae_w|
|---|---|---|---|---|---|---|
|L0|13|GPU/model coarse static metadata|116|6|320.4|296.4|
|L0A|16|L0 plus active-parameter metadata|116|6|304.1|288.6|
|L1|26|L0A plus deployment configuration and per-replica/per-GPU derived metadata|116|6|213.9|221.7|
|L2|45|L1 plus detailed architecture|107|5|234.1|147.1|
|L3|56|L2 plus planned per-request workload summaries|107|5|224.9|127.6|
|L4|63|L3 plus documented hardware/precision physics proxies|34|2|246.8|160.5|

## E. 交付与追溯

- 10_paper_outputs/tables：七主表族（Table6含GPU-count切片）。
- 10_paper_outputs/figures：八图族PNG/SVG；source_data为逐图CSV。
- 05_development：96main+32matched的全部OOF/inner/outer记录；总14320次fit独立审计。
- 06_candidate_lock：六candidate、五comparator及锁定回执；07_final_fit：唯一模型、全候选CV、参数与序列化证据。
- 08_confirmatory：16份label-free冻结预测、统一评价、逐模型/切片/全部bootstrap draws。
- notebooks/paper_pipeline_walkthrough.ipynb及HTML：只读学习界面；12_reproducibility：环境、回执和重现入口。

所有关键数字由canonical文件生成；XLSX只是查看副本，禁止作为训练或统计输入。图表/Notebook/14core gates/独立审查是否完成，必须看各自实际验收回执。

## F. 限制、未决与下一步

历史Confirmatory暴露、仅27个具体模型、L4仅2个Confirmatory模型、同族权重相关性、硬件/任务/配置混杂、缺失静态信息造成的support选择、条件性bootstrap与多重比较均限制外推和因果解释。结果仅适用于已覆盖的stable高负载GPU侧稳态文本推理。正式core PASS前不运行补充敏感性或OOD压力测试；这些post-hoc结果不得反馈主候选。真实bug须留correction note并重建受影响链条，不静默改数。本任务不自动上传GitHub。
