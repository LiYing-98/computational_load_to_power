# NLR Kestrel 的硬件、仪表与实验时间语义

[来源索引及源码指纹](../01_sources/references/external_sources.json) · [论文 v1 PDF](https://arxiv.org/pdf/2604.07345v1) · [官方目录](https://data.nlr.gov/submissions/312) · [论文原文](https://arxiv.org/abs/2604.07345v1)

下文区分平台规格、上游实现与逐运行事实。核查日期为 2026 年 12 月 14 日。源码对照来自发布历史，源索引中的 15 份文本均已在本地逐字节核对 Git blob 与 SHA-256，公开版仅链接原始来源。论文页码按 43 页 v1 排列。未用论文曲线或参考代码输出充当测量标签。

## 1　平台证据能确认到哪里

[论文第 14–15 页 §3.1](https://arxiv.org/pdf/2604.07345v1#page=14)说明实验在 Kestrel 的 GPU 节点上进行。典型节点有两颗 AMD EPYC 9554（Genoa），每颗 64 核，四张 NVIDIA H100 SXM 80 GB HBM3，节点内使用 NVLink，节点间为 HPE Slingshot-11。硬件描述在正文，第 16、20 页的表 1、表 2 是训练运行时间表，不提供逐运行 CPU 拓扑。第 28 页表 3 为设施模拟指标。

[NLR GPU 节点说明](https://natlabrockies.github.io/HPC/Documentation/Systems/Kestrel/Running/#gpu-nodes)也列明每节点两颗 Genoa、合计 128 核及四卡。156 个节点分三种主存容量，约 384 GB、768 GB、1.5 TB，分别有 108、24、24 个。调度分区支持共享。三类推理各自的原始 config.json 均记载 SLURM_CPUS_ON_NODE=128、SLURM_GPUS_ON_NODE=4，SLURM_NODELIST 三者不同。分配字段支持单会话内的条件对照，不能推出实际线程绑定、SMT 状态、具体主存、独占或运行期功率限制。

[AMD 9554 规格](https://www.amd.com/en/products/processors/server/epyc/4th-generation-9004-and-8004-series/amd-epyc-9554.html)列 64 核、128 线程、默认 360 W 和可配置 320–400 W，均为单颗。论文第 15 页给出 320–380 W，第 34 页附录 A 给出 320–400 W。型号参考采用厂商范围。[AMD 58011 v1.4 §4.2.3](https://www.amd.com/content/dam/amd/en/documents/epyc-technical-docs/tuning-guides/58011-epyc-9004-tg-bios-and-workload.pdf#page=30)区分散热条件 TDP 和可另设的封装功率限制 PPL。两颗默认规格合计 720 W 仅是名义参考。没有实际 BIOS 证据时，运行 cTDP、PPL、PPT 均未知。完整覆盖未确认时，不能据此正式归一化或筛除观测。

## 2　域名、计数器和时间戳

[论文第 7 页 §2.2.1 及第 40 页参考文献 26–28](https://arxiv.org/pdf/2604.07345v1#page=7)指向 [WattAMeter](https://github.com/NatLabRockies/WattAMeter)、NVML、RAPL。文中对 Intel RAPL 的表述没有给出 AMD 实机的内核、驱动与功率域映射。按采集日期选用当时已公开的版本对照，表中版本均未与机器上实际安装包绑定。

|推理类型|原始记录日期|可比较的发布代码|代码定位|
|---|---|---|---|
|离线|2025-09-18|[v0.6.1](https://github.com/NatLabRockies/WattAMeter/releases/tag/v0.6.1)，9 月 12 日|[RAPL 14–52、159–170 行](https://github.com/NatLabRockies/WattAMeter/blob/cb3cee0a88774725cc64a50f85df6b17e1631bb4/src/wattameter/readers/rapl.py) · [写出 222–241、302–345 行](https://github.com/NatLabRockies/WattAMeter/blob/cb3cee0a88774725cc64a50f85df6b17e1631bb4/src/wattameter/tracker.py) · [NVML 24、99 行](https://github.com/NatLabRockies/WattAMeter/blob/cb3cee0a88774725cc64a50f85df6b17e1631bb4/src/wattameter/readers/nvml.py)|
|在线有限请求|2025-11-30|[v0.7.4](https://github.com/NatLabRockies/WattAMeter/tree/v0.7.4)，11 月 21 日对应提交|[RAPL 17–55、162–173 行](https://github.com/NatLabRockies/WattAMeter/blob/5da8bdc076add3fa1e4a02e3d3a379c180caaf4e/src/wattameter/readers/rapl.py) · [写出 229–247、308–351 行](https://github.com/NatLabRockies/WattAMeter/blob/5da8bdc076add3fa1e4a02e3d3a379c180caaf4e/src/wattameter/tracker.py) · [NVML 49、143 行](https://github.com/NatLabRockies/WattAMeter/blob/5da8bdc076add3fa1e4a02e3d3a379c180caaf4e/src/wattameter/readers/nvml.py)|
|在线速率扫描|2026-01-05|[v0.8.0](https://github.com/NatLabRockies/WattAMeter/releases/tag/v0.8.0)，2025 年 12 月 3 日|[RAPL 16–54、141–172 行](https://github.com/NatLabRockies/WattAMeter/blob/84e9038124969d3f0d2f3e16c25d253dd29eed4a/src/wattameter/readers/rapl.py) · [写出 229–251、304–350 行](https://github.com/NatLabRockies/WattAMeter/blob/84e9038124969d3f0d2f3e16c25d253dd29eed4a/src/wattameter/tracker.py) · [NVML 45、139 行](https://github.com/NatLabRockies/WattAMeter/blob/84e9038124969d3f0d2f3e16c25d253dd29eed4a/src/wattameter/readers/nvml.py)|

**CPU 域。** 三版均从 powercap 的 energy_uj 取数，由 name 将 package-N 变为 cpu-N，子区拼接父域和子域名称。路径中的 intel-rapl 也可用于 AMD。核查 [Linux v6.12 MSR 实现第 58–63、104–111、160–173 行](https://github.com/torvalds/linux/blob/v6.12/drivers/powercap/intel_rapl_msr.c)及[通用实现第 564–566、838、1325–1363、2133–2146、2193–2206 行](https://github.com/torvalds/linux/blob/v6.12/drivers/powercap/intel_rapl_common.c)，AMD 的 package 为物理封装级，PP0 对应 CORE 计数器，作为子区注册，通过选定的 lead_cpu 读取。[AMD 寄存器说明](https://docs.kernel.org/5.10/hwmon/amd_energy.html)也区分 socket 共享计数和每核计数。故 cpu-N-core 不能另加到父域，也不能按名称推定是整颗所有核心之和。

**为何不能只凭字符串确认物理映射。** [Linux v6.6 第 1534–1543、1565–1572 行](https://github.com/torvalds/linux/blob/v6.6/drivers/powercap/intel_rapl_common.c)存在按 die 组织和命名的实现。采集器截取 package- 之后的首段，可能丢失 die 后缀。实际驱动版本、主机域路径、枚举是否完整、实例是否重复仍需另证。四列相加只能说明上游算法，不能解决物理重叠。

**CPU 时间。** 三个候选版本均将一次多通道读取前后时刻的中点作为时间戳，按本机时间转换至微秒字符串，无时区标记。reading-time[ns] 表示该次读取耗时。原始时刻以 ns 参与运算。相邻能量差乘 10⁻⁶ 再除以秒差，给出前向区间均功率，记录在起点行，分批写出时末行可无派生 W。若重算使用打印时间，允许微秒舍入差。负差在上述候选实现中先加 max_energy_range_uj 再换功率。[v0.6.0 第 167–174 行](https://github.com/NatLabRockies/WattAMeter/blob/7e5a05be87393706873c4ec2f7159535f4a5b9b8/src/wattameter/readers/rapl.py)曾在计算功率后再加能量范围，存在量纲问题。[9 月 12 日发布记录](https://github.com/NatLabRockies/WattAMeter/releases/tag/v0.6.1)包含修正。读失败也可产生零值，故不能仅按负差判断回绕、自动修复或采信派生 W。

**GPU 时间。** 对照版本均使用 nvmlDeviceGetPowerUsage，mW 乘 10⁻³ 转为 W。[NVIDIA 文档对应函数](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlDeviceQueries.html)说明读数包含 GPU 和附属电路（包括内存），不能另加 HBM。对于 H100 所属的新架构，此接口返回约一秒平均量，轮询更快也不能证明相同速度的独立更新。文档对 Fermi、Kepler 的 ±5% 描述不能用作 H100 的已知误差界。2026 年 3 月 25 日发布的 [v0.9.2 第 82–83、139–150 行](https://github.com/NatLabRockies/WattAMeter/blob/7ea04491e9d16c0dafaa11dda464abab0fd273c1/src/wattameter/readers/nvml.py)才提供优先查询瞬时功率的条件分支。若无当时安装和调用证据，不推论亚秒相位及因果时滞。

## 3　时间口径和外部状态参考

[论文第 9–10 页 §2.2.3、第 20–22 页 §3.4 图 8–9](https://arxiv.org/pdf/2604.07345v1#page=20)说明离线按静态批次输入，改变请求数与输出上限。[第 22–25 页 §3.5 图 10–12](https://arxiv.org/pdf/2604.07345v1#page=22)描述在线有限请求，按 1,000 个请求、数据集、配置速率、输出长度及种子试验。论文图 11 图注出现 offline，但上下文、图 10/12 及变量说明指向在线场景，应以实际配置区分。

[第 25 页末段及第 26 页图 13](https://arxiv.org/pdf/2604.07345v1#page=25)写持续三分钟并展示片段。独立核对在线速率扫描的原始 log.json，200 个配置的请求数除以计划速率均为 300 s，运行起止差为 320.037459–320.200834 s。[对应上游代码第 261–269 行](https://github.com/vellankisathwik/Generative-AI-Workload-Power-Profiles/blob/a2571b6a6a5d9bb89c4e8fd62ed273c28be811e9/dataset/01_aggregated_datasets/inference_online_rate_llama3_70b/postprocess.py#L261-L269)注释称两端各去 10 s，实际将起点后移 60 s，再向后取 180 s 并受外层终点限制。第 334–343 行采用该执行窗。官方包内脚本与此 Git blob 一致。三个长度分别对应分析片段、名义请求时长和外层程序区间。客户端日志有启动和探测请求语句，不能由任一上述长度反推出真实发出和接纳时间，也不能将片段外时段直接标记为排空或空闲。

|项目|文献外部参考|用途边界|
|---|---|---|
|单颗 CPU 压力|[第 34–35 页附录 A、图 A.17](https://arxiv.org/pdf/2604.07345v1#page=35)为 8192 阶稠密矩乘、全核负荷，去前 11 s 后均值 338.6 W，标准差 1.0 W|不能把图例中位数当均值或替代逐运行同域实测压力参考|
|单颗 CPU 空闲|[第 15、34–36 页及图 A.18](https://arxiv.org/pdf/2604.07345v1#page=36)报告跨节点每颗均值 64.1 W、标准差 4.8 W|论文指无任务，未证明模型已加载且无在途请求，不作服务待机基线|
|单卡 GPU 空闲|第 15 页给出均值 72.5 W、标准差 0.1 W|文献摘要，未与推理运行逐台配对|

这些文献数值没有与推理窗口绑定的共同主机、同版本通道及时间证据。不能把它们倍乘后代入逐运行压力占比、空闲差值或动态归一化。
