# 来源、权限与证据级别

> **发布说明**　以下保留原研究时点的记录。公开版另见[阅读指南](../GITHUB_REVIEW_GUIDE.md)、[逐文件差异](../PUBLIC_SCOPE.csv)和[可读取的表格分片](../web/index.md)。原始缓存与部分轨迹限本地。X09 归档内许可为 CC BY-NC-ND 4.0。

[本期来源](registry.csv)按版本和对象列出许可、定位、纳排。[检索台账](search.csv)与[历史登记](history.csv)分别保留。S15b 的不同计划共用版本族号，以版本及文件摘要区分。外部线索在实际导出或仪表字段核验之前不进入功率统计。访问日为本机 2026-12-24。没有对外联络或申请受限授权。

## S01　原始记录、配置与平台

- [NLR 312 目录](https://data.nlr.gov/submissions/312)列两次发布。使用已有 v2 归档，原始压缩包 SHA-256 为 `dcad6de800fb565d850b163902e2eddae48aabd1ed1c7336f9a1cdaf3012f137`，保留[DOE、NLR、ALLIANCE 署名和许可全文](NLR_NOTICE.md)。归档 README、表头、训练日志、元数据和论文分开审查。598 个训练原流逐一核对，41 个汇总的来源键能回连，另外 5 个单节点扩散作业保留原流。原包 JSON 不是对应训练作业的逐次优化器事件日志。未执行归档内程序。[辅助文件索引](../nlr/metadata_index.csv)与[元数据](../nlr/metadata.csv)供逐项复核。
- Vercellino 等的[论文 v1 第 2.2 节及表 1、2](https://arxiv.org/html/2604.07345v1)说明 Llama-2 70B LoRA、GovReport、每设备微批和累积各 1、数据并行及 ZeRO-3 卸载。文献配置支持全局批量推导。表中均值不回填到单作业。论文概述中的标称分辨率不替代本地训练原流实际约 0.200 秒的间隔中位值。
- [Kestrel 平台](https://www.nlr.gov/hpc/kestrel-system-configuration)与[NVIDIA H100](https://www.nvidia.com/en-us/data-center/h100/)用于每台四张 SXM 及单卡平台参照。硬件表沿用 Step1 的每卡 80 GB、3,350 GB/s、BF16 稠密参考 989.5 TFLOP/s 和最高 700 W 规格，后两项分别来自稀疏额定口径折算及上限。逐机拓扑、默认上限、实际设置、CPU RAPL 区与插槽对应未证。[其他公开再处理](https://github.com/bram-exe/PSCAD-Hypersim-Data-Center-Modeling)明确利用作业 10742842，不新计。
- 论文时钟缺少可核 UTC 时区与跨主机误差，故采用各流当地微秒共同起点，不解释为自然刻钟需量。GPU 以 mW 除 1000，线性插值裁边，CPU 以顶层第 0、2 通道的微焦增量除以微秒间隔。各域负跳、缺失及长间隔被排除，未擅自作回绕。原阶段将同一读数对的均功率分给子区间，本次按子区间中点精确积分，作业四卡均值与旧算法最大相差 0.00481 W；改左保持相差至多 0.063 W，仅用 GPU 掩码相差至多 1.311 W。观测前后流裁切见[通道表](../nlr/channels.csv)，各间断见[共同掩码](../nlr/mask.csv)。

## 其他来源

[S15 单板](../boards/report.md)给出代码版本、合成输入、板卡证据和规格边界，网页/归档指纹另见[来源明细](../boards/sources.csv)。[节点](../node/report.md)核 S02、S03、S04、S13 与 Training v4.1 至 v6.1 的公开树和计量提交。后续版本用独立版本号，确认 Dell 镜像及交换机。实际读取的对象列在[节点文件清单](../node/files.csv)。[补充调查](../survey/report.md)涵盖旧推理目录、RRZE、MIT、X04、X06、X09 等，逐个请求结果在[访问表](../survey/access.csv)。
   
X04 的[论文](https://arxiv.org/abs/2610.38315)与[作者展示项目](https://github.com/systems-power-review/AI-power-trace-explorer)分开。251 条是公开展示导出的训练条目。限定每卡同时读数，按导出相对时标积分。导出未给更新成功、事件和全部原始时点。X06 依照[数据卡](https://huggingface.co/datasets/simgar/h200-power-workload-traces-10MHz_5s)区分功率快照与波形。X09 见[数据入口](https://doi.org/10.6084/m9.figshare.31654879.v1)。MIT、无明确再分发许可的材料、原始轨迹、标识和缓存均按本地研究使用，本次没有生成公开版。
