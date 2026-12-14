# S05　Watt Counts 的 CPU 验证和服务器公开子集不能合并

**对作者两份衍生表完成筛查。5,578 条较新记录中 CPU 与 DRAM 能量均为 0.0，4,798 条旧表记录均与新表重合。两份表都没有 RTX 4090 验证机。** 全零的原因没有后端证据，统一视为测量不可用，不能解释成 CPU 不耗电。

## 原论文验证的对象

[原论文 v1](https://arxiv.org/abs/2604.09048v1)发布于 2026-04-10。第 3–5 页描述覆盖十种 GPU、50 个模型和 5,000 多次实验。vLLM 有限批量只计执行，在线使用泊松计划率 0.017 和 0.3，预热后每配置 5 次，在线每次 5 分钟，覆盖等待期。主要能量为 EnergyMeter 采集的板级 NVML，10 Hz 积分。第 11 页 §10 提到补充材料及接收后 GitHub 发布计划，不能据此认定完整验证表已公开。

[第 12–13 页附录 B 表 7](https://arxiv.org/pdf/2604.09048v1#page=13)在 Core i9-9900K、32 GB 内存、单 RTX 4090 的一台消费级裸机上使用 RAPL 和 NVML，报告三个部件合计能量中的平均份额。原文主实验协议不构成该验证子集的运行名单或实测样本数。[Intel 规格](https://www.intel.cn/content/www/cn/zh/products/sku/186605/intel-core-i99900k-processor-16m-cache-up-to-5-00-ghz/specifications.html)核实为 2018 年第四季度、Coffee Lake、8 核 16 线程、95 W、仅支持单路。未取得逐插槽完整域清单。

|场景|GPU|CPU|DRAM|CPU 与三项总能量相关系数|
|---|---:|---:|---:|---:|
|批量|92.5%|7.0%|0.5%|0.989|
|高负载在线|91.2%|7.4%|1.4%|0.995|
|低负载在线|78.7%|16.6%|4.6%|0.575|

[表 7 转录](../01_sources/references/S05/shares.csv)保留 0.1 个百分点的原精度，尾差不修正。没有同一子集逐次三项能量和实际时间，不能以平均份额乘另一组 GPU W 恢复 CPU 功率，也不能作为交流整机占比。验证仅作消费平台边界。

## 公开衍生数据的去重

2026-12-14 以论文题名、作者、RAPL、9900K 和 Watt Counts 在 GitHub、Hugging Face、Zenodo、Figshare 等入口检索。未定位原始 RAPL 验证记录。机构项目网页在匿名下载时超时，不能据此判定不存在数据。沿作者后续论文 [WattGPU](https://arxiv.org/abs/2607.02391)、[WattGPU+](https://arxiv.org/abs/2612.11374) 找到两份公开逐行处理表。

|作者仓库及数据|结果|可用范围|
|---|---|---|
|[WattGPU](https://github.com/maufadel/wattgpu/tree/4e010359c167ac8c65b55aabd1aafbf765ae5d91/data) watt_counts_subset.csv|4,798 行，8 种 GPU，49 个模型字符串|无 CPU 和 DRAM 列，不能作为独立批次|
|[WattGPU+](https://github.com/maufadel/wattgpuplus/tree/dc97de53fe7fe6c56d24277953b8e227870f4698/data) wattcounts_runs.csv|5,578 行，1,858 条 batch、3,720 条 server，8 种 GPU、60 个模型字符串|日期按原时区 2026-02-05 至 2026-06-08，全部 CPU/DRAM 列为 0.0|

[新表说明 L28、36–56](https://github.com/maufadel/wattgpuplus/blob/dc97de53fe7fe6c56d24277953b8e227870f4698/README.md#L28-L56)指明加入十个新量化模型并排除消费级 RTX。power_mean_w 为 GPU 均值。保留原始 measurement_duration 与 gpu_energy 数值，不用于 CPU 同窗计算。旧表中的 model、gpu_type、gpu_energy、measurement_duration、generation_tokens_total 联合键在两表内均唯一，两个文本字段和三个浮点读值恰好一一匹配 4,798 行。该去重只证明发布记录重合，不能推断独立物理运行数。新表 1,859 个不同 uid 不作为主机名或独立性证据。

[逐行筛查表](../01_sources/references/S05/screened.csv)使用 1 基数据序号定位原始记录，subset_record 为空仅表示未匹配旧表。[分组计数](../01_sources/references/S05/screened_counts.csv)与[核验出处](../01_sources/references/S05/evidence.csv)分列。原论文 CC BY-NC-ND 4.0。WattGPU 仓库 Apache 2.0。WattGPU+ 的作者数据按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 使用，归属 Mauricio Fadel Argerich、Jonathan Fürst、Marta Patiño-Martínez。筛查表从其作者数据选列、截取原本地日期，增列定位、指纹和重复判定，未收入原始文本、请求和身份信息。请求草稿（草稿仅本地保存）未发送。
