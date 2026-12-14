# S04　LLMCO₂ 公开了图结构与两列任务标签

**处理后数据可获取，但没有找到可复核的 CPU package 单独能量和同期时长。** 本阶段不给 CPU 平均 W，缺失值不按 0 计。

## 论文与规格冲突

[HotCarbon 2025 日程](https://hotcarbon.org/2025/)于 7 月 10 日列出 [论文](https://hotcarbon.org/assets/2025/paper-1.pdf#page=4)。由 Crossref 题名检索并核对 [正式 DOI](https://doi.org/10.1145/3757892.3757901)，ACM SIGEnergy Energy Informatics Review 5(2)，第 63–68 页，2025 年 7 月。[2024 年同题预印本](https://arxiv.org/abs/2410.02950v1)只登记同源关系。

|来源|A100 DGX|H100 DGX|
|---|---|---|
|论文 PDF 第 4 页 §5 表 2 及正文|双路 Xeon Platinum 8480C，2 TB DDR5|双路 EPYC 7742，2 TB DDR4|
|NVIDIA 标准系统说明|[双路 7742](https://docs.nvidia.com/dgx/dgxa100-user-guide/introduction-to-dgxa100.html)|[双路 8480C](https://docs.nvidia.com/dgx/dgxh100-user-guide/introduction-to-dgxh100.html)|

论文两组均为 8 卡，不能由卡型反推实验实际 CPU。非标准硬件配置和文档对应关系有误均待核实。两种原始描述并存，[规格与定位](../01_sources/references/S04/notes.json)不回填逐运行标签。[Intel ARK 231730](https://www.intel.cn/content/www/cn/zh/products/sku/231730/intel-xeon-platinum-8480c-processor-105m-cache-2-00-ghz/specifications.html)列 8480C 为第四代 Sapphire Rapids、2023 Q1、56 核 112 线程、350 W、支持双路。[AMD 7742](https://www.amd.com/en/support/downloads/drivers.html/processors/epyc/epyc-7002-series/amd-epyc-7742.html)为 7002 系列、64 核 128 线程、225 W、支持单或双路，[二代发布](https://ir.amd.com/news-events/press-releases/detail/904/2nd-gen-amd-epyc-processors-set-new-standard-for-the-modern-datacenter-with-record-breaking-performance-and-significant-tco-savings)在 2019 年 8 月。运行功率限制未核实。

论文第 3–4 页 §5 使用 Sarathi、Azure 对话和代码流量、Llama-2 7B/70B 及 InternLM 20B。GPU 用 NVML，CPU 侧 RAPL 描述含 DRAM。每项推理执行 5 次后记录均值，公开划分 8k/1k/1k。它们是任务能耗研究的处理单位，没有逐次 CPU 独立记录、原始域清单或同步时间窗。

## 处理代码与安全静态审计

2026-12-14 以论文题名、作者及 prefill/decode、Zenodo、GitHub、CPU 能耗检索。匿名 REST 限速后，核对 [GitHub 固定提交](https://github.com/fuzhenxiao/LLMCO2/tree/6c9538cc961de0725050c0e22a98731372a6d50c)页面与 data 目录公开清单。只读保存直接涉及标签的源码文本。未找到可直接使用的分域 CSV。

- [process_data.py L23–53、125–126](https://github.com/fuzhenxiao/LLMCO2/blob/6c9538cc961de0725050c0e22a98731372a6d50c/process_data.py#L23-L53)将 CSV 中零基第 6、7 列分别除以 1.92、40.3，写入名为 fake_data_all 的文件。[图生成代码 L106–114、188–201](https://github.com/fuzhenxiao/LLMCO2/blob/6c9538cc961de0725050c0e22a98731372a6d50c/process_graph_data_llmco2.py#L106-L114)读取的是另一份 real_data_all，输出前缩放标签。仓库没有这两者之间的原始链条，不能据此倒推单位。
- [llmco2.py L50–57、158–168、220–226](https://github.com/fuzhenxiao/LLMCO2/blob/6c9538cc961de0725050c0e22a98731372a6d50c/llmco2.py#L158-L168)把两列用于 Prefill、Decode 并求和。未见 CPU、DRAM、GPU 三者独立标签映射。
- [归档审计](../01_sources/references/S04/archive.csv)从 612,770 字节 data.7z 开始。校验 SHA-256 后仅列出三个普通文件，限定文件名与每项 7 MB 上限，bsdtar 只向内存输出。按四字节元素的固定形状和对齐边界检查所有帧到文件尾，不执行反序列化、仓库代码或图对象。两份训练表示分别含 9,000 组特征及尾部 8,000×2、1,000×2 数值块，各自对应的两块标签 SHA-256 均相同，不重复计数。测试尾块为 340×2、320×2、340×2。形状及标签列用途不能证明物理口径或还原逐请求测量。

[证据表](../01_sources/references/S04/evidence.csv)与英文草稿（草稿仅本地保存）记录后续核验。未联系作者。原始工件未发现明确再分发许可，保留在本地。
