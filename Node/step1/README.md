# Node_step1　LLM 推理时，整机功率中有多少来自 GPU 以外？

**现有公开实测支持分析整机功率随时间的变化。能同时分解 GPU、CPU 的材料仅覆盖一台服务器的 10 个论文工况，尚不能给未知服务器指定统一的剩余功率。**

[交给 ChatGPT 的分析导读](GITHUB_REVIEW_GUIDE.md) · [一页结论](reports/executive_summary.md) · [研究报告](reports/final_research_report.md) · [图表与底表](figures/README.md) · [复核方法](reproducibility/README.md)

## 同一台 Blackwell 服务器的两种部署

每行按 5 档请求率等权计算，单位 W。N 为整机，G 为全卡，C 为 CPU，R_G 为非 GPU 功率，R_GC 为扣除全卡与 CPU 后的剩余功率，已含 DRAM。

|部署|N|G|C|N − G|N − G − C|
|---|---:|---:|---:|---:|---:|
|Qwen3.8-27B|1,317.8|714.2|355.4|603.6|248.2|
|gpt-oss-20b|921.2|371.2|313.6|550.0|236.4|

两种部署的整机均值相差 396.6 W，分解为 GPU 343.0 W、CPU 41.8 W、剩余 11.8 W。模型和部署一起改变，无法从这组差值单独识别模型效应。原始重复窗口未公开。

## 可直接分析的四张表

|表|每行代表什么|适合回答的问题|
|---|---|---|
|[论文工况](analysis_literature.csv)|S02 的一个工况，共 10 行|分项如何随请求率改变？|
|[整机窗口](analysis_windows.csv)|N02 的一个去重测试段，共 7 行|八卡 B200 整机交流输入有多大？|
|[整机曲线](analysis_node_1s.csv)|N02 的一个完整秒，共 16,581 行|同一段内的功率怎样变化？|
|[DRAM 扫描](analysis_dram.csv)|S03 的一次 H100 稳定运行，共 274 行|同配置下 DRAM 代理的变化有多大？|

详见[字段与样本范围](CSV_GUIDE.md)。N02 的 7 段均无同步的全卡及 CPU 读数。请勿借用其他平台的部件值来补齐。现阶段未训练跨硬件模型，未实测验证集群精度。

## 证据与范围

- [研究协议](00_protocol/protocol.md) · [来源登记](01_sources/source_registry.csv) · [计量边界](reports/measurement_audit.md) · [证据分级](02_measurement/grade_matrix.csv)
- [整机及错位对照](reports/supplement.md) · [混合负载对照](reports/N01_acme.md) · [六项判断](05_reference/scientific_verdict.json) · [最小补测设计](05_reference/minimum_measurement_plan.md)
- [来源与许可](00_protocol/source_licenses.md) · [本地研究验收摘要](reproducibility/study_receipt.json) · [公开文件校验清单](reproducibility/public_manifest.json)

这里是本阶段的公开分析版。保留原有 test.txt，未将其作为研究输入。原始缓存、逐设备底表、受限轨迹和本地工作文件未随结果发布。
