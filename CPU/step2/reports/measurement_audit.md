# A　原始记录可确认两个顶层通道，物理封装覆盖尚未证实

**主研究采用 P 分支。** 完整 CPU 已核实 V = 0，顶层代理 P = 2,424，主窗阻塞 B = 2。B 类仅缺分析主窗，保留调用记录。三种推理任务均有独立的 RAPL 和 NVML 文本、配置、调用日志、汇总元数据与官方功率曲线。没有将单一合计曲线反解成分项。

[计量裁决](../01_data/measurement_gate.json) · [通道字典](../01_data/channel_dictionary.csv) · [证据矩阵](../01_data/domain_evidence_matrix.csv) · [逐字段来源](../01_data/hardware_field_sources.csv) · [硬件与实现复核](external_evidence.md)

## 1　版本和身份

[官方目录](https://data.nlr.gov/submissions/312) 资源 v2，DOI 10.7799/3025227。本地原包 1,070,866,623 B，含 3,191 个成员。先读中央目录再补齐不重叠分段，CRC 全部通过。[来源表](../01_data/source_manifest.csv)记录 2,463 个选用成员的 SHA-256。按可计量正文计 1,081,713,797 B，含参考实现、目录、许可与论文，未计浏览服务封装和 HTTP 头。参见[回执](../01_data/acquisition_receipt.json)、[署名和许可](../00_protocol/upstream_license_and_citation.md)。

| 会话 | 作业 | 主机 | 调用数 | 通过主窗 | 开始时间（记录地） |
|---|---|---|---|---|---|
| S_finite | 11763012 | K5f81b0df8 | 1026 | 1024 | 2025-11-30 15:35:04.021434 |
| S_offline | 10720618 | Kb7756c873 | 1200 | 1200 | 2025-09-18 16:22:44.314867 |
| S_rate | 12146821 | Kace364318 | 200 | 200 | 2026-01-05 05:23:00.078042 |

任务均为 Llama-3.1-70B-Instruct。Kestrel GPU 节点平台参考为两颗 AMD EPYC 9554，每颗 64 核，配 4 张 H100 SXM 80 GB。逐作业可证实 Slurm CPU 资源数 128、GPU 数 4，四个 NVML 序号均出现。CPU 资源数不提供 socket、SMT、NUMA 和进程绑核映射。实际 CPU 型号与颗数、频率策略、cTDP、PPT、内存容量、GPU 限功及后台负荷均未获逐节点确认。在线服务日志记录 vLLM 0.11.0、TP4、BF16，离线对应字段留空或 unknown。

每个模式仅一份作业。主机名与时间原点由两份传感器头和配置交叉核验，主机代码来自原名哈希。配置由 scan_group_id 和 demand 描述，config_id 合并相同需求的种子。在线按 family 加原始 id，离线按原始日志序号，repeat 只在对应配置内解释。按位置、开始时间和配置核对 1 对 1 元数据，不能用文件名末尾数字当在线 run_id。共享传感器日志只保存一遍。按 session_id、窗口的起止、channel_id 与时间映射到每次实测。

![覆盖](../figures/measurement/A01_coverage.png)

## 2　上游定义和本研究定义

历史 WattAMeter 的相关版本将 powercap 顶层 package-N 读作 cpu-N。core 字段可能源于嵌套子域，在 AMD 后端也可能只代表引导逻辑核。缺少实验时实际安装版本、原始 name 与父路径、拓扑和绑定关系，无法证明 core 与顶层互斥，也不能将两个序号直接命名为两颗已验证的整封装。主量只加顶层两路正向能量差分。两个 core 分别保留作诊断，DRAM 未观测。GPU 用同机四设备的 NVML 读数，设备内显存不另加。

官方三个 postprocess.py 和 utilities.py 与固定版本的 Git blob 逐一一致。按其元数据时间截取，取首尾交集，对日志 W 和转换后的 GPU W 作一阶插值，逐列大于 800 W 置空后后向填充。CPU 合计为顶层加两列 core，最终 power[W] 又加四卡。有限请求另复现上游 10 点平滑和起点截断。此过程只作[上游复算](../01_data/upstream_reproduction.csv)，独立于主分析窗口。

| 任务 | 官方点距/s | 曲线数 | 长度重合 | 最大逐点绝差/W | core合计中位/W | core合计最大/W |
|---|---|---|---|---|---|---|
| 有限请求 | 0.1 | 1026 | 1026 | 1.82e-12 | 0.0462 | 7.879 |
| 离线批量 | 0.1 | 1200 | 1200 | 1.82e-12 | 0.0333 | 5.806 |
| 在线定时 | 0.001 | 200 | 200 | 1.82e-12 | 0.1415 | 5.313 |

2,426 份记录的四列口径均含正的 core 增量。这验证了求和公式，仍不能直接量化重复计量的物理误差。主表的 upstream_sum_diagnostic 基于本研究共同有效窗口内的日志值，其有效秒数可能不同于顶层日志值。要隔离同格点加 core 的增量，应查上表 rebuilt_core_W。官方毫秒网格由插值得到，不能用于推断毫秒波动。

![通道](../figures/measurement/A02_domains.png)

## 3　边界对照

训练只按元数据中每种任务最小作业号核对原日志。保留逐节点全记录范围，未定位独立训练步骤，不叠加多机功率。

| 训练任务 | 作业 | 主机数 | 间隔中位/s | 顶层代理均值范围/W |
|---|---|---|---|---|
| llama2_70b_lora | 10742766 | 8 | 0.2002 | 254.80–267.86 |
| stable_diffusion | 10742951 | 2 | 0.2003 | 243.50–249.23 |

[训练边界记录](../02_state_power/training_boundary.csv)只说明约 0.2 s 的另一类采样存在，不能据此补足推理会话或状态。ML.ENERGY 的有界补证见[专门说明](mlenergy_followup_evidence.md)。
