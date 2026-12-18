# 版本、许可与保留范围

[来源登记](../01_sources/source_registry.csv)与[检索清单](../01_sources/supplement/search.csv)分别记录实取、元数据命中与排除。独立复算仅适用于保留的输入指纹。受限访问、权利未明和未提供字段是三种不同情况。禁止把缓存目录作为公开包。

- S02 为 Luo 等 [arXiv v2](https://arxiv.org/abs/2609.29707v2) 表 III 数值和再计算，论文与外部代码保留本地。S01 [TokenPowerBench](https://github.com/chenxuniu/TokenPowerBench) 数据再分发条款未确认，逐记录原始字段限本地。
- S03 [ML.ENERGY V3](https://huggingface.co/datasets/ml-energy/benchmark-v3) 复用已授权历史表。未重新申请门控权限。S09 [NLR Kestrel v2](https://data.nlr.gov/submissions/312) 按 Vercellino 等署名，保留原许可，见 [NLR 原始许可声明](NLR_notice.txt)。原始工作负荷遥测仅保留在本地。
- N01 采用 Qinghao Hu 等的 [AcmeTrace](https://huggingface.co/datasets/Qinghao/AcmeTrace)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本次截取前缀、按本地日筛选、匿名化设备、计算统计与保持敏感性。原始列名及设备键不另发。
- N02 来自 [MLCommons Inference v5.1 / Lenovo](https://github.com/mlcommons/inference_results_v5.1/tree/5ea4f62ef62536e6bf4d78a9b440fb9035ddfb4a/closed/Lenovo/results)，仓库 Apache 2.0，仓库原许可见 [Apache 2.0](MLPerf_Apache_2.0.txt)。这里提供独立审计、按时积分和重分箱分析，不宣称是新增的正式基准成绩。
- S07 仅复读既有视觉任务统计。S08 的 [HotCarbon 2026 实验](https://github.com/hm-green-it-lab/hotc2026) 逐记录许可范围未确认，原件、轨迹、逐箱细节、含其曲线的图及嵌入式查看副本留本地。N03–N07 只登记发现与排除原因。


N02 的公开秒表截取各官方性能测试段，以表计时钟整秒为界，对相邻读数线性插值并积分。保留完整秒，时间改为相对秒。N01 仅提供去标识的汇总与图。S03 仅提供稳定集的派生特征。原始归档、逐设备底表、任务书与本机路径不在本目录。
