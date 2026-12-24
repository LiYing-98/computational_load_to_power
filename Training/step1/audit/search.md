# 来源检索与排查记录
2026-12-24 先核本地清单、旧数据审计与目录，再核原始发布和公开附件。只解析数据与文本，不执行下载的脚本。来源、许可和指纹见[登记表](../sources/sources.csv)。未穷尽互联网，未取得不等于数据不存在。

|范围|实际入口和检索式|取得情况与使用决定|
|---|---|---|
|历史起点|[固定版本根清单](https://github.com/LiYing-98/computational_load_to_power/blob/45aa89f4d9b39fa46b67d375d905f86f101cb536/数据集来源总结.txt)、[CPU、Node 证据行](../survey/historical.csv)|恢复五个原始入口。MLPerf 从 S03 论文反查，未算作根清单条目|
|S01|[数据目录](https://data.nlr.gov/submissions/312)，检索 Vercellino generative AI profiles Llama 70B epochs LoRA training jobs Kestrel batch size offload table 1 NLR，查[论文](https://arxiv.org/html/2604.07345v1)和本地原件|[原始成员](../sources/nlr_map.csv)及[派生文件](../sources/nlr_artifacts.csv)已验，许可见[完整声明](../sources/NLR_NOTICE.md)|
|S02–04、S13|[节点检索](../node/search.csv)、[分端口对象](../node/objects.csv)、[重复对应](../node/links.csv)|实际处理同源版本、变体和功率文件，未把重复表和端口当新作业|
|S05–12、S14、X01–05|[逐条检索式与时间](../survey/search.csv)、[访问明细](../survey/download_log.csv)、[目录证据](../survey/trees.csv)|含完整版本与推理子集的区别。MIT 按作业抽核，阿里按行组抽核。仅申明的训练数据不计样本|
|全参数与卸载补查|LLM fine-tuning energy consumption Full Fine Tuning QLoRA Llama energy measurements raw data Zenodo GPU energy dataset power training logs open data；另检索 full fine-tuning LoRA energy GPU power traces 与同任务 CPU offload on/off|搜索命中同源 NLR、[LLM-PowerTrace 目录](https://github.com/systems-power-review/training-power-trace-explorer)及仅讨论吞吐或推理的材料。无新增可复核同硬件开关实测。X04 仅公开说明可核，未取得完整外部数据|
|S15|按 Node/step2 的 A4、A4plus 索引查 MLSys·im serverless、gpu-energy、gpu-energy-boards 与 gpu-energy-seeds 固定提交|[补得 48 份文件](../boards/cache.csv)，[清单](../boards/inventory.csv)和[原发布复算](../boards/summary_check.csv)分开保留|

[分目标纳入](../results/coverage.csv)以原统计单位核对，不将组合数、目录数、作业数或时段数相加。原始缓存只限本地。
