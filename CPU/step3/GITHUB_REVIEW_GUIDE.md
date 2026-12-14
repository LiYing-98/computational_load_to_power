# CPU_step3 研究结果与网页版分析指南

**当前证据只支持分组描述（D0）。** 10 个来源中，没有逐运行观测同时满足 CPU 硬件身份可追溯、封装功率覆盖完整和运行窗口可比三个条件。未知服务器仍需标定。跨硬件拟合、留出评价和通用参数发布均未启动，无法报告预测误差。

## 可以直接读出的结果

下表按运行等权，对应 [平台统计 CSV](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/CPU/step3/03_amplitude_analysis/platform_summary.csv) 前六行。每个值是一次运行在对应窗口内的平均功率，再对同组运行取统计量。单位为 W。

|来源与条件|运行数|均值|中位数|P10 至 P90|主要限制|
|---|---:|---:|---:|---:|---|
|TokenPowerBench · DeepSpeed|2|178.80|178.80|178.77 至 178.82|裁剪监测窗，主机未绑定|
|TokenPowerBench · vLLM|7|190.39|190.70|189.20 至 191.34|同上|
|ML.ENERGY · 请求充分供应|274|534.51|535.12|511.30 至 559.16|RAPL 0+2，物理域映射未核实|
|NLR · finite|1,024|244.13|243.99|242.94 至 245.82|双通道覆盖待证|
|NLR · offline|1,200|248.59|248.56|248.00 至 249.22|同上，离线负载|
|NLR · rate|200|230.25|230.26|227.52 至 233.02|同上，在线负载|

共 2,707 条代理。NLR 的三种模式各对应一台不同主机，无法从组间均值分离主机与负载效应。不同来源的功率差还受计量域、窗口、运行条件影响。分位区间描述组内分散程度，不能据此推断跨服务器不确定性。

**论文汇总另计。** Blackwell 论文 v2 的双路 Intel Xeon Platinum 8558 平台给出 10 个配置汇总点。下表是双封装平均功率，每个条件报告 3 个 300 秒窗口。论文 v1 的 5 个点只供溯源，单独归档。

|模型|1 请求/s|2 请求/s|4 请求/s|8 请求/s|16 请求/s|五档均值|均值 / 标称总 TDP|
|---|---:|---:|---:|---:|---:|---:|---:|
|Qwen3.8-27B|356|357|357|357|350|355.4 W|53.85%|
|gpt-oss-20b|311|315|295|323|324|313.6 W|47.52%|

两组均使用 660 W 作标称总 TDP 分母。两模型使用的 GPU 数不同，不能将 41.8 W 均值差归因于某一因素。表中 alpha_TDP 定义为 CPU 功率除以标称总 TDP。计算 (P_CPU − P_idle) / (P_TDP − P_idle) 另需同一主机、同一计量域下的待机测量，不能借用其他平台的待机或压力测试值。

## 给网页版 ChatGPT 的阅读顺序

1. [完整报告](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/CPU/step3/reports/final_research_report.md) 和 [科学裁决](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/CPU/step3/04_model_evaluation/scientific_verdict.json) 界定研究目标、证据门和停止条件。
2. [运行代理 CSV](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/CPU/step3/analysis_runs.csv) 按 source_id 和 mode 分组，用 run_id 去重。cpu_W 只支持分组描述。S01 不提供 GPU 数值。S03 与 S09 的 CPU、GPU 两项和不等于节点功率。
3. [论文汇总 CSV](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/CPU/step3/analysis_literature.csv) 按 summary_id 区分条件。10 行只有一个 CPU 型号、一个研究平台，不能与运行代理纵向合并训练。CSV 比值用小数保存。
4. [来源与许可](00_protocol/upstream_license_and_citation.md)、[计量边界](02_data_audit/measurement_domains.csv)、[样本准入](02_data_audit/eligibility_and_exclusions.csv) 和 [混杂因素](03_amplitude_analysis/confounding_matrix.csv) 用于追溯。8,883 条审计行含不合格记录，缺失功率不得填零。表间存在重复视图，不能累加行数。
5. [12 张研究图](figures/README.md) · [条件参考表](05_reference/cpu_amplitude_reference.csv) · [补证优先级](reports/data_request_plan.md) · [公开版复核](reproducibility/README.md)

可直接使用的分析问题

> 请复核 CPU_step3 的分组统计，区分可信逐运行标签、可描述代理和论文配置汇总。分别说明硬件身份、计量域、工作负载和部署条件能解释哪些差异，哪些关系仍无法识别。按对跨硬件外推的价值排序，给出下一轮最少需要补采的字段和对照实验。请注明实际读到的文件及无法核查的部分。
