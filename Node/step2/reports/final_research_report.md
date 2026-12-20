# 智算中心空闲与待机功率研究

## 01　规划能用到哪一步

**在预先确定的 172 个板级目标中，47 个能给出条件估值，15 个有同条件直接实测。** 主要缺口集中在清醒服务待机、离线引擎静置、国产加速器的板级口径，以及实装整机的同态基准。已有数字适合选择参考工况与确定补测顺序。直接将它们汇总为某个项目的供电容量，依据仍不足。

| 规划问题 | 研究结果 | 应用方法 |
|---|---|---|
| 只知道开机台数和设备清单 | 10 个整机案例中 6 个有原状态空闲量，严格全卡裸空闲基准 0 个 | 先找实装且配置、端口、状态相符的输入功率，按节点分组乘台数。缺组保留未知 |
| 已知模型、部署和任务安排 | 43 个设备方向中，8 个同时有两端估值，4 个有同组观测差，其中 2 个有受控直接配对 | 按整机基准已含的状态逐组作差。先看同组表，再查不同策略 |
| 何时必须补测 | B200 的裸空闲参考已差约 47 W/卡，在线无请求尚缺值 | 先算差异对容量或调度的影响。若足以改变方案排序，优先核实 |

### 结果对规划的含义

- **同一服务策略的差额更有用。** H100 SXM 四卡、Qwen2.5-7B、vLLM、TP4 默认策略，从裸空闲到清醒待机增加 215.51 W/组。假设 250 组同时复现，卡侧增加 53.88 kW。单卡 A100 SXM4 80GB 在另一部署中只增加 9.85 W。[H100 原始日志](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/multi_gpu.jsonl)、[A100 原始日志](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/perf_boost_a100_sxm4.jsonl)。
- **相同型号也需要区分状态。** B200 的 185 W 是一个裸空闲均值，234 W 是上下文在位的合成占用，246 W 来自任务后持模。三者都不能填入清醒无请求服务。[受控实验](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/b200_dose_response.jsonl)、[容器实验](https://raw.githubusercontent.com/harvard-edge/cs249r_book/a2b3b6c6decdce00b7a5abd4261355ff63ef096b/mlsysim/paper/data/serverless-gpu-energy/idle_runs.csv)。
- **项目误差取决于受影响的卡数。** 假设 10,000 张卡中 20% 处于待机，该状态同向偏差 20 W/卡对应 40 kW。若全年保持才对应 350.4 MWh。已在整机基准内的共同项要先抵消。

> 本次未提供目标项目清单。覆盖率均按固定目标等权计算，不表示行业装机、项目卡时或能耗份额。所有功率为 IT 范围内对应端口，未引入 PUE 或机房公用设施。

**阅读路径**　范围与覆盖见第 2–4 节，同卡实测与状态差异见第 5–11 节，类比误差见第 12–13 节，整机案例与容量、调度核算见第 14–18 节。

[下载离线查询](../planning_lookup.html)　[单页决策摘要](decision_brief.pdf)　[复核导读](review_guide.md)　[43 项速查](../planning_lookup.csv)

## 02　范围、测量对象与来源

### 继承既有研究的边界

[GPU Step8](../../../step8/09_final_evaluation/final_research_report.md) 研究充分供给时稳态窗口的 GPU 组总平均功率。565 行、27 模型中，H100 有 274 行，B200 有 291 行，均出现 1、2、4、8 卡部署。它们是运行试验，稳态不表示硬件饱和，也不提供卸载后的基准。按数量相同只能初筛部署，不能把同一量级的高负荷预测当作空闲值。历史确认集已经查看，本阶段没有重训或再作盲测。[历史分组](../audit/history_footprint.csv)

[CPU_step3](../../../CPU/step3/reports/final_research_report.md) 中引用的[NLR 论文](https://arxiv.org/pdf/2604.07345)每颗 CPU 64.1 W 空闲、338.6 W 压力参考均受处理器与平台约束。不能作为另一机型或整机的已知基准。ML.ENERGY 的匿名 RAPL 区域仍按原边界处理。[Node_step1](../../step1/reports/final_research_report.md) 的七个 Lenovo B200 交流端窗口均在运行。双 RTX PRO 6000 任务中低利用率的设备也未提供独立裸空闲事件。新查到的整机持模记录见第 15 节。

### 检索、核型和取值

按广覆盖版 v1.1 和[事前范围](../protocol/plan.md)执行。保留 45 个入口，分成 36 个 GPU、7 个其他加速器、2 个整柜。H100 的 SXM、PCIe、NVL 分开。A100 按容量和接口拆分。H800、A800 等系列只对对应子型给值。未明项保留，未做事后排除。新增 15 个方向另列。

第一轮做 106 次中英文查询。第二轮按高影响空白、争议读数和系统边界做 279 次补查。合计 385 次，379 次有可解析条目，6 次未解析出条目。5,172 个索引项含重复、转载和非相关结果，不作为独立来源数。45 项都有实际中英文命中，含同族批查。第三轮回读原始日志、试验代码、厂商文档和论文图表，结果见第 5–15 节。[查询记录](../audit/search_log.csv)与[来源登记](../source_register.csv)分开保存。

| 档位 | 进入依据与使用限制 |
|---|---|
| A | 对象和状态可核的原条件实测。只对已给部署有效，单卡重复不能证明跨卡精度 |
| B | 短窗、部分条件未明、近似读图、运行记录或厂家规格。保留来源类型和差异 |
| C | 相同状态、相近硬件和相同功率对象的未验证类比。低高值只描述供体或备选换算 |
| D | 缺少可辩护条件的值。正式估值为空，保留缺证原因和观测线索 |

原始读数、窗口、物理设备和参数四层分开。多卡先在各卡内计算再等卡权合并，已报告组总的只按物理张数折算。同一主体重复发布不增加样本。单个报告点无区间时不填上下界。

## 03　设备与状态的覆盖矩阵

![43个板卡方向的四态覆盖矩阵](../figures/01_coverage.png)

| 范围 | 目标 | A | B | C | D | 有值 | 占比 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 重点 GPU | 64 | 12 | 10 | 9 | 33 | 31 | 48.44% |
| 长尾 GPU | 80 | 3 | 11 | 1 | 65 | 15 | 18.75% |
| 其他加速器 | 28 | 0 | 1 | 0 | 27 | 1 | 3.57% |
| 板级合计 | 172 | 15 | 22 | 10 | 125 | 47 | 27.33% |

重点为 P01–P15、P17。每个方向固定四态，计量端口为单张物理卡或完整加速模块。同一格只取最高合适档位。并列时优先选择定义较清楚、便于核对部署的一项。P01 示例保留四卡同组，P08 保留单卡默认。图中取整值是该部署示例，不能跨列计算同机差。

23/43 个方向至少覆盖一态。四态皆有值的只有 P01、P04、P08、P09、P13。后面三项至少一态依赖类比。按实际用途仍需核对模型、卡数和策略。[完整矩阵](../coverage_matrix.csv)保留主目标、诊断、机柜和整机各层，合计 366 行，禁止合并为一个覆盖率。

## 04　新证据增加在哪里

以随包输入可支持的部署为起点，保留初始证据档位。每个设备、状态、计量边界只计一次，即使新增多个软件或多个重复点。[逐格变化](../coverage_changes.csv)和[轮次汇总](../coverage_rounds.csv)可查各轮代表参数。

| 主目标 | A | B | C | D | 有值 | 相比上轮新增 |
|---|---:|---:|---:|---:|---:|---|
| 原输入 | 13 | 3 | 0 | 156 | 16，9.30% | 初始 16 格 |
| 第一轮 | 13 | 14 | 0 | 145 | 27，15.70% | 11 格 B |
| 补查与复核后 | 15 | 22 | 10 | 125 | 47，27.33% | 1 格 A、9 格 B、10 格 C |

**净新增 31 个有值组合，另有 1 个已有值升级。** 新 A 为 RTX PRO 6000 Blackwell Server Edition 的 S1。H200 持模通过[云平台板型说明](https://modal.com/docs/guide/gpu)从 B 升为 A，沿用原读数。20 个新 B 包括 H200 三态、A100 两种板型合计三格、L4 两态、A10 和 V100 各两态、A40 和 T4 裸空闲、AMD 四型、Intel Max 1100 与海光 Z100 裸空闲。10 个新 C 的供体列在第 13 节。

| 状态 | A | B | C | D | A+B | 含 C 可估率 |
|---|---:|---:|---:|---:|---:|---:|
| S0 裸空闲或未分配 | 5 | 14 | 3 | 21 | 19 | 22/43，51.16% |
| S1 在线清醒无请求 | 3 | 4 | 2 | 34 | 7 | 9/43，20.93% |
| M-post 任务后持模 | 7 | 0 | 2 | 34 | 7 | 9/43，20.93% |
| M-engine 离线引擎静置 | 0 | 4 | 3 | 36 | 4 | 7/43，16.28% |

按平台分层，NVIDIA 为 41/96，AMD 为 4/24，Intel 为 1/8，国产 GPU 为 0/16。所有 GPU 合计 46/144，即 31.94%。国产其他加速器单列为 1/28。所有主目标均完成对应设备的双语检索，完成度 172/172。此处计入按族检索，同一平台的各引擎组合没有穷举。

### 收紧条件后的变化

A 占 8.72%，A+B 占 21.51%，C 单列占 5.81%。放弃全部 C 后，37 格仍可初估。若再撤去 H200 的 S0、A100 40GB SXM 的 S0/S1、MI300X、MI325X 和 Max 1100 的 S0 共六格条件引用，保留 31/172，即 18.02%。此筛选仍含短窗参考，不能称作直接实测率。[敏感性表](../audit/coverage_sensitivity.csv)

另外 172 个诊断格中，C-ctx 有值 7 格、M-load 4 格、GAP 4 格、Sleep 0 格。合计 A 7、B 6、C 2。GB200、GB300 两个整柜方向均无匹配整柜空闲输入。液冷整柜额定值不进入单板或整机分母。

## 05　同卡待机增量能否直接计算

![清醒待机配对与持模窗口](../figures/02_state_power.png)

### 四卡 H100 的同组基准

回读[四卡原始文件](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/multi_gpu.jsonl)和[实验程序](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/experiments/multi_gpu.py)。裸空闲为第 1–160 行，TP4 默认待机为第 2386–2545 行。每卡各 40 点，时间戳跨度约 1,179 秒，按卡求均值再求和。服务为 Qwen2.5-7B、vLLM、驱动 580.126.09。裸空闲、清醒待机组总分别为 286.82650 W、502.34025 W，相减得 215.51375 W，即每卡约 53.88 W。

TP2、DP2 只扣两张参与卡，不能扣整个节点四张的基准。默认策略的 TP2、DP2、TP2×DP2 增量分别为 53.40、51.49、54.12 W/卡。这些部署共用设备。DP2 的第 4261 行有单点利用率 4%，保留时为 246.021 W/组，删除这个点并逐卡再平均为 246.030 W/组，差异不足 0.01 W。

### 两端都有数值时还要核卡

全清单两端均有估值为 8/43，限 A 或 B 为 6/43。H200、A100 SXM4 40GB 的两端来源不同。H100 SXM、A100 SXM4 80GB 可做受控直接配对，2/43 即 4.65%。加入[A10 停服与驻留](https://raw.githubusercontent.com/dkhokhlov/Qwen_3_6_on_A10_vLLM/main/README.md)和[同机两张 V100 冷暖报告](https://raw.githubusercontent.com/Derick2k/ai-server-v100s/main/README.md)后为 4/43，即 9.30%。后两者分别约增加 41 和 12 W/卡，时窗与后台可见性有限。

[配对表](../analysis_pairs.csv)保留 12 组受控策略、2 组运维近似和 2 组同供体假设。A800、H800 的假设差单列。把它们也纳入方案比较为 6/43，但同组观测的分子仍为 4。

## 06　性能策略与待机时间

![同策略功率轨迹与独立延迟复测](../figures/06_policy.png)

在受控实验中，进程启动前设置 CUDA_DISABLE_PERF_BOOST=1，H100 TP4 无请求时降到 287.23 W/组，比裸空闲高 0.402 W/组。折算 1,000 卡，同条件下默认与干预两种待机增量分别为 53.88 与 0.10 kW。两者相差约 53.78 kW，只反映卡侧，不含切换与其他部件。参数含义见[CUDA 环境变量说明](https://docs.nvidia.com/cuda/cuda-programming-guide/05-appendices/environment-variables.html)，具体实验见[试验程序](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/experiments/perf_boost.py)。

| 独立单卡试验 | S0 | 默认 S1 | 干预 S1 | 默认增量 | 干预增量 |
|---|---:|---:|---:|---:|---:|
| [H100 SXM 80GB](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/perf_boost_h100_sxm.jsonl) | 73.29 | 128.58 | 73.06 | +55.29 | −0.23 |
| [A100 SXM4 80GB](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/perf_boost_a100_sxm4.jsonl) | 64.04 | 73.90 | 64.33 | +9.85 | +0.28 |

上表单位 W/卡。接近零的小负差保留原符号，未扣除升温、测量分辨率和次序效应，不能解释为确定节能。6,024 个过渡点另算，以同组首个监测点为时标，逐卡插值积分。TP4 前 10 秒默认与干预约 135.90 与 95.08 W/卡，第 180–290 秒约 123.04 与 72.08 W/卡。过渡段不能当作额外独立待机窗。[分窗表](../audit/transition_windows.csv)

静置 60 秒后，另一实体[H100](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/latency_retest_h100_sxm.json)和[A100](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/latency_retest_a100_sxm4.json)的首个完整请求耗时分别增加约 137、210 ms。每设置仅一次冷后突发，随后 50 次热请求的中位差均小于 0.3 ms。另一次[H100 吞吐测试](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/throughput_h100_sxm.json)在并发 64、512 个请求下分别为 9,287 和 9,355 token/s。试次、实体与指标不同，无法据此保证服务尾延迟或线上收益。

## 07　B200 需要先辨认测试状态

![B200不同端口和状态下的功率参考](../figures/04_b200.png)

### 两个裸空闲参考为何不能直接合并

[默认试验](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/b200_dose_response.jsonl)同一张 B200 的 18 个裸空闲点跨度约 171 s，均值 184.87 W，中位数 181.71 W，其中包含一个 233.2 W 读数。[干预试验](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/b200_dose_response_flag.jsonl)的前置裸窗口均值 184.44 W。实体相同。按窗口等权再按卡汇总为 184.65 W，不能当两张卡。

另一项[集群实测，图 4 与附表 4](https://arxiv.org/pdf/2604.04745)明确区分无驻留程序和在途作业的执行空洞。按 PDF 矢量图标尺复读约 138 W 与 219 W，读图只保留整数。集群启用持久化模式，驱动 575.51.03，表列 B200 限额为 1,000 W。A1 的设备、驱动环境与前史未全部对齐。不同来源约 46.87 W/卡的差距，在 100 卡或 1,000 卡同时受影响时分别相当于 4.69 或 46.87 kW。该差距反映来源冲突，不能解释为测量误差上界。

### 不能填成 S1 的几个近似数

- 保有 CUDA 上下文、目标分配 0 GB 时约 233.53 W。禁用提升时同一档约 181.88 W。上下文并没有被清空。
- 任务后的 Qwen2.5-1.5B 持模约 245.75 W。若误与 A1 默认裸值作差，1,000 卡会得到约 60.88 kW。该数仅演示跨条件代填的后果。
- [其他研究](https://www.pdl.cmu.edu/ftp/BigLearning/PowerWeave.pdf)和[服务器评测](https://www.servethehome.com/asrock-rack-8u8x-gnr2-syn-b200-review-nvidia-hgx-b200-8-gpu-server-intel-xeon/5/)的约 140 W 线索，未在相同条件下核实。禁止把服务器总量与单卡读数跨机拼接。

**建议把 B200 全卡卸载、服务就绪零请求、任务后保留三个事件在同机连续复测。** 同步记录裸基准、组总和时钟后，再判断是否需要分别设置短间隔与长间隔待机参数。

## 08　任务后持模的长窗证据

[MLSys·im 的 W1 实验](https://raw.githubusercontent.com/harvard-edge/cs249r_book/a2b3b6c6decdce00b7a5abd4261355ff63ef096b/mlsysim/paper/data/serverless-gpu-energy/idle_runs.csv)在单卡运行 Qwen2.5-1.5B-Instruct，FP16、批量 1，预热约 120 s，正式任务约 180 s。任务结束后保留容器约 600 s。取 window_end 至 idle_end，按累计能量差除实际时间，原计数为 mJ，先除 1,000 转成 J。每型仅一张实体卡，三次完整窗口等权。

| GPU | 限额 W | 全窗均值 W | 三次全窗极值 W | 首 60 s 均值 W | 末 300 s 均值 W |
|---|---:|---:|---:|---:|---:|
| B200 | 1,000 | 245.75 | 245.45–245.96 | 245.58 | 245.87 |
| H200 SXM | 700 | 126.67 | 124.26–129.39 | 127.39 | 125.53 |
| H100 SXM | 700 | 122.84 | 122.74–122.98 | 123.09 | 122.79 |
| A10 | 150 | 60.19 | 60.17–60.23 | 62.05 | 59.81 |
| A100 SXM4 40GB | 400 | 56.56 | 56.19–57.03 | 56.59 | 56.45 |
| L4 | 72 | 34.07 | 33.27–34.72 | 35.42 | 33.46 |
| T4 | 70 | 25.29 | 25.28–25.29 | 25.41 | 25.26 |

A10 首尾相差约 2.24 W，L4 相差约 1.96 W。B200 首段反而略低，不能假定所有型号在这一窗口内都单调降功率。首段、末段都属于全窗，不能累加成额外时长。三窗极值仅代表原卡重复性，不覆盖板间、散热和软件差异。[分时汇总](../analysis_post_time.csv)

### 如何验证时间和端口

依据[发布清单](https://raw.githubusercontent.com/harvard-edge/cs249r_book/a2b3b6c6decdce00b7a5abd4261355ff63ef096b/mlsysim/paper/data/serverless-gpu-energy/runs_manifest.csv)，从[原始遥测归档](https://github.com/prawalpokharel/mlsysim-serverless-gpu-energy-raw/releases/download/v1/serverless-gpu-energy-raw-v1.tar.gz)核对 21 个窗口的元数据、摘要和 NVML 轨迹，共 63 个对象、125,973 个采样点。以事件端点计数器为主，独立插值所得首 60 秒、末 300 秒与随包数值的最大差均小于 0.000001 W。另用瞬时功率梯形积分，与全窗计数均值最大相差 0.4881 W。这个一致性检验没有外部功率计的校准含义。[逐窗复算](../audit/telemetry_verified.csv)

B200 用 Transformers 4.55.2，其余为 4.46.3。T4 驱动 620.70.06，其余为 610.57.04。限额是实测时的生效值。跨型号差异含软硬件和平台因素，无法仅归因于显存或制程。

### 其他持留任务的适用边界

归档另有 30 个训练保存后的约 60 秒暂停窗，覆盖 5 个型号、两类训练负载。按 save_end 到 idle_end 另算。例如 B200 两类均值为 247.43 和 253.16 W，H100 为 121.06 和 127.97 W。与 W1 没有同一实体卡，不作为推理持模的新样本。[附加诊断](../audit/training_pause_summary.csv)

## 09　离线引擎与短静置窗口

![多板组与初始组的离线引擎功率](../figures/08_engine.png)

[初始组](https://raw.githubusercontent.com/harvard-edge/cs249r_book/a2b3b6c6decdce00b7a5abd4261355ff63ef096b/mlsysim/paper/data/gpu-energy/summary.csv)、[多板组](https://raw.githubusercontent.com/harvard-edge/cs249r_book/a2b3b6c6decdce00b7a5abd4261355ff63ef096b/mlsysim/paper/data/gpu-energy-boards/summary.csv)及[多模型组](https://raw.githubusercontent.com/harvard-edge/cs249r_book/a2b3b6c6decdce00b7a5abd4261355ff63ef096b/mlsysim/paper/data/gpu-energy-workloads/summary.csv)共 36 张实体卡，均为单卡 vLLM 0.6.4.post1、FP16。4 份试验文件直接取得，另 32 份从可追溯归档恢复，并与发布清单逐项比对。去除框架热身和非推理项后有 2,160 次，实长 5.003–5.095 s。prefill 和 decode 使用同一个静置量，因此 180 行只提供 90 个配置。按文件内能量计差分复算，与发布均值最大差小于 0.0005 W。[归档回读](../audit/engine_recovery.csv)与[配置核算](../audit/engine_vs_paper.csv)

**多板组**每型 4 张，Llama 3.1 8B 的 A100 SXM4 80GB、H100、H200 分别约 87.75、136.22、134.37 W/卡。它们是各物理卡均值的等权平均。初始组 A100 400 与 500 W 限额分别来自不同卡，原合并值约 83.96 W，拆后为 91.03 和 76.89 W。不能据此推导提高限额会降低空闲功率。

**模型与重复**方面，多模型组 H200 的 Llama 2 7B、13B、Llama 3.1 8B、Mixtral 8×7B 约 135.15、138.06、137.17、138.29 W。每种仅两张，模型与卡身份混杂。另两组种子试验复用同一批 12 张卡，只作[配对复算](../audit/paired_seeds.csv)。[StepSplit](https://raw.githubusercontent.com/hkustgz-secarch/LLM-Energy-Attribution/70cf9043bd57daef76b59c47148a5e8fd584e09b/stepsplit/data/calibration/h100_qwen2.5-7b.jsonl)的 180 行校准记录复用四种 idle_w，频次为 139、24、11、6。四个不同数值也不等于四次独立会话。

[L4 的 Falcon3 试验](https://huggingface.co/datasets/HarithSami/falcon-7b-hybrid-crossover-telemetry/resolve/7f3f9777f5e9ad094b780c83330facfd087b73dd/src/vllm_energy_mfu_profiler.py)有 148 条关联行，去重后 31 组校准。加载前约 2.5 s，示例中位数 17.505 W。预热生成后约 1.5 s，vLLM 0.32.0 的一个示例 38.07 W。只认作 M-engine 短窗。HF 则归到短 M-post，不能覆盖第 8 节长窗。[去重校准及关联行数](../audit/falcon_windows.csv)

## 10　上下文、权重与服务就绪的区别

![显存目标分配与上下文功率](../figures/09_context.png)

[分档实验](https://raw.githubusercontent.com/Neutrino-Engine/gpu-parking-tax/d807bee319bea802df3decb43a1375e624fa6ca6/experiments/dose_response.py)中，默认策略从裸空闲到目标 0 GB 的差值为 H100 49.90、A100 PCIe 80GB 26.32、L40S 66.43、B200 48.66 W/卡。各型号随后在原测试分配范围内，档位均值极差只有 0.11–0.66 W。每个方向均为单一设备的顺序变化。**是否存在上下文和相关时钟策略，比继续增加静态分配量更值得优先记录。** 该设计没有分离上下文、时钟与进程启动的因果效应。[分档原表](../audit/context_response.csv)

### 由模型驻留转入服务待机需要额外证据

[DynamoLLM 图 3](https://iacoma.cs.uiuc.edu/iacoma-papers/hpca25_2.pdf#page=5)中，一组 8 张 H100 的 GPU 侧读数从约 550 W 升到加载后约 880 W，差约 330 W/组。由于只确认权重加载，放在 M-load。不能当作 TP8 清醒等待的同组差。[另一项 H100 TP2 研究](https://arxiv.org/pdf/2612.20495)在预热并就绪后，Qwen3-30B-A3B 的 3 个 30 秒均值为 124.17、120.33、120.82 W/卡，来自两个宿主标记。没有可以与之配套的裸基准。

[多机研究第 20–21 页](https://arxiv.org/pdf/2610.38315)首请求前的 H100 常规主机与锁频主机中位数分别为 126.3、77.8 W，A100 和 H200 分别约 72.9、120.9 W。主机、模型和策略混杂。不能从 77.8 W 推断某个单独的时钟设置必然节电。

[LeanLM 的单卡方法](https://leanlm.ai/blog/prompt-caching-vllm-ollama)和[原始明细](https://leanlm.ai/blog/data/prompt-caching-vllm-ollama-measured.csv)对 RTX PRO 6000 Blackwell Server Edition 给出 vLLM 0.30.0 持模无请求、60 s、5 Hz 的参考。16 个配置臂涵盖 Qwen2.5 的 7B 和 32B，范围 83.8–92.1 W。主表举例为 7B、8k 前缀、并发 1 的测前条件，89.5 W。另两条 Ollama 记录无法核实持模一致性，不合并。

## 11　非 NVIDIA 路径与国产加速器

其他平台使用各自工具和物理编号。下列值均为 B，只有匹配原工况时才供初筛。不得借用原 NVIDIA 推理模型估算这些产品的工作功率。

| 设备与端口 | S0 参考 | 证据和限制 |
|---|---:|---|
| [MI210，ROCm SMI](https://github.com/ROCm/TheRock/issues/9242) | 36 W | 基准测试前，显存和利用率显示 0%，高性能策略，后续负载有异常。单次报告 |
| [MI250X，Frontier](https://www.olcf.ornl.gov/wp-content/uploads/energy_consumption_2025.pdf#page=28) | 约 90 W | 第 9、28 页分别核空闲值和模块。4 个模块，每个 2 个 GCD，同模块不重复记账 |
| [MI300X，Socket 遥测](https://github.com/pytorch/pytorch/issues/138532) | 124.75 W | 复现脚本前八卡 122–128 W，合计 998 W。NPS1、SPX、750 W，显存与利用率显示 0% |
| [MI325X，混部](https://docs.vultr.com/inference-cookbook/rocm/benchmarks/gpu-monitoring) | 约 120 W | 同一八卡节点中 4 卡未分配，另 4 卡 TP4。邻卡升温可能影响读数 |
| [Intel Max 1100](https://cdrdv2-public.intel.com/817799/817799_Intel%20Data%20Center%20GPU%20Max%201100%20Datasheet_Rev_1_0.pdf#page=22) | 约 50 W | 厂家表 5-1 的 Idle 项，TDP 300 W。未给实测序列，独立列作厂家近似 |
| [海光 DCU Z100](https://blog.muwinds.com/archives/373/) | 约 24 W | 16GB 四卡，hy-smi，测试开始前等待。未完整核实背景进程与校准 |

MI250X 按 4×90≈360 W 计。误以 8 个逻辑设备重复相加会多计约 360 W/节点，即百节点多 36 kW。[HPE 的能量计说明](https://raw.githubusercontent.com/HewlettPackard/EnergyCounter/main/README.md)也提示要核对多芯片计量。MI300X 的[SPX 模式](https://rocm.docs.amd.com/projects/amdsmi/en/docs-10.1.0/conceptual/partition.html)每个物理 GPU 对应一个设备，[功率接口](https://rocm.docs.amd.com/projects/amdsmi/en/latest/reference/amdsmi-py-api.html)区分 Socket 与 UBB。按物理 GPU 设备级量作条件近似，未证附属板电路全含。MI325X 运维文的 750 W 与[厂家最大 1,000 W](https://www.amd.com/content/dam/amd/en/documents/instinct-tech-docs/product-briefs/instinct-mi325x-datasheet.pdf)有别，现场限额未知。

### 哪些数字应当保留但不能成为整板参数

[昇腾 910B3 未部署 AI 的八项读数](https://m.3wcode.com/article/93251.html)均值 90.56 W，显示范围 87.2–95.7 W。事件能确认，整板口径仍缺证。[命令资料](https://www.hiascend.com/doc_center/source/zh/Atlas%20200I%20A2/24.1.RC3/re/npu/Atlas%20A2%20%E6%99%BA%E8%83%BD%E8%BE%B9%E7%BC%98%E7%A1%AC%E4%BB%B6%2024.1.RC3%20npu-smi%20%E5%91%BD%E4%BB%A4%E5%8F%82%E8%80%83%2001.pdf#page=46)区分板卡字段，[另一 Atlas 资料](https://www.hiascend.com/doc_center/source/zh/Atlas%20200I%20A2/24.1.RC3/re/npu/Atlas%20A2%20%E6%99%BA%E8%83%BD%E8%BE%B9%E7%BC%98%E7%A1%AC%E4%BB%B6%2024.1.RC3%20npu-smi%20%E5%91%BD%E4%BB%A4%E5%8F%82%E8%80%83%2001.pdf#page=18)的芯片功率描述不能自动对应这台设备。[910B1 遥测示例](https://arthurchiao.art/blog/gpu-advanced-notes-2-zh/)也没有对应空闲事件。不把八项合计 724.5 W 当成八块整板实测。

寒武纪 MLU370、天数智芯 BI-V100 和 MR-V100 等读数未确认事件。海光未标 SKU 的 HCU 表不借给 K100。摩尔线程、壁仞等规格或上限不能确定空闲。H20 的八卡截图、A800 与 H800 的命令示例也没有足够事件证据。重要原始链接与拒绝理由逐行列于[观察表](../analysis_observations.csv)。


## 12　遮蔽回推检验

![七型卡任务后持模功率的遮蔽误差](../figures/05_holdout.png)

检验在同实验族、同状态内独立进行。隐藏目标产品的所有读数，A100 不同板型一并隐藏，供体中同产品的不同形态先合并为一票。同一个来源的转载和校准复用不加入供体。每个被隐藏型号等权，误差为预测减实测。三种方案分别取供体功率中位数、功率除以生效限额的中位数乘目标限额，以及所有不同限额配对的功率差斜率中位数加稳健截距。没有不同限额对时第三种不出数。

| 检验批次 | 目标数 | 中位数 | 限额比例 | 差值斜率 |
|---|---:|---:|---:|---:|
| 裸空闲 A1 | 5 | 39.94 / 45.5% | 38.43 / 48.7% | 41.68 / 51.4% |
| 清醒待机 TP1 | 2 | 54.68 / 58.3% | 0.58 / 0.6% | 无法计算 |
| 任务后持模 | 7 | 72.61 / 103.4% | 46.12 / 58.3% | 41.80 / 54.9% |
| 离线引擎多板组 | 3 | 31.70 / 29.8% | 9.56 / 8.5% | 1.85 / 1.4%，仅 2 项 |

表内依次为 MAE（W/卡）与 MAPE。限额比例在任务后持模时高估 H100 约 89.60 W/卡，100 卡同向为 8.96 kW，1,000 卡为 89.60 kW。中位数法在两项任务后持模回推中超过目标限额，失败值保留。清醒待机比例误差虽小，却只来自两种卡各以对方为供体。

进一步隐藏整个架构，持模的三项 MAE 变为 82.34、53.67、39.99 W/卡，离线差值法没有可辨的限额对。少数样本、架构和限额重合、软件差异均会改变结果。**现有证据不支持给全体产品指定统一 TDP 比例。** [全部反推](../analysis_holdouts.csv)　[误差汇总](../analysis_holdout_summary.csv)

## 13　类比值与未验证场景

C 档采用相近硬件的同状态原值作中心。优先匹配架构、显存容量、板型、功率策略及应用栈。检查目标是否具备这些条件，并查供体原始记录。条件不匹配时按 D 处理。既未使用目标的含混截图校准，也未利用遮蔽误差最小的方案事后改写中央值。

| 条件限定的目标 | 供体 | 可作方案比较的近似值，W/卡 |
|---|---|---|
| A800 SXM4 80GB，400 W | A100 SXM4 80GB | S0 64.04，TP1 S1 73.90，离线 87.75 |
| A800 PCIe 80GB，300 W | A100 PCIe 80GB | S0 53.68，与上一行共用一个 S0 分母 |
| H800 SXM5 80GB，700 W | H100 SXM 80GB | S0 73.29，TP1 S1 128.58，任务后 122.84，离线 136.22 |
| L40 PCIe 48GB，300 W | L40S PCIe 48GB | S0 35.63，按 300/350 备选换算为 30.54 |
| A100 SXM4 80GB，400 W | 同代 40GB 版 | 任务后 56.56 |
| A100 SXM4 40GB，400 W | 同代 80GB 版 | 离线 87.75 |

TP1 为上述 Qwen2.5-7B 默认策略，任务后为第 8 节，离线为第 9 节多板组。10 个目标含 11 个主参数，另有两个 L40 诊断参数。互联时钟、显存节能、实际限额、显示输出、虚拟化、板型或任务栈变化都可能使类比失效。遮蔽试验没有验证这些具体转移路径。

### 低高情景如何读

L40 的供体裸窗为 35 W 量级。中心为 35.63 W，低高值 30.54–35.81 W 来自供体极值与限额备选的外包区间。对于 H800 TP1，124.47–129.09 W 只是 H100 供体的原点极差。两者均不含目标迁移误差，不能直接用于容量裕度。另附 ±20 W/卡的人为压力情景，与区间分栏。[全部供体、出处、假设与失效条件](../audit/transfers.csv)

### 新发现与引擎缺口

扩展清单单列[L20 的 vLLM 76–78 W](https://aik8s.run/ai-k8s/practices/qwen38-27b-day0/)、[RTX PRO 6000 Max-Q 的 SGLang 单卡 62–67 W](https://huggingface.co/datasets/rlaope/rtx-pro-6000-maxq-sglang-serving/raw/main/README.md)、[RTX 5060 Ti 的 llama.cpp 15–16 W](https://www.mauriziofonte.it/blog/post/dedicated-gpu-local-llm-idle-power-load-time-electricity-cost-rtx-5060-ti.html)等具体状态。[海光 Z200SM_71 风冷四卡平台](https://news.migage.com/articles/%E6%B5%B7%E5%85%89%2BDCU%2B%E6%B7%B1%E5%BA%A6%E6%8A%80%E6%9C%AF%E6%8A%A5%E5%91%8A%EF%BC%9A%E6%9E%B6%E6%9E%84%E3%80%81%E7%94%9F%E6%80%81%E4%B8%8E%E5%9F%BA%E7%A1%80%E4%BD%BF%E7%94%A8%E6%8C%87%E5%8D%97_14464847_csdn.html)的约 19–21 W/卡仅作该标识的未分配近似。Max-Q 与 Server Edition、Z200SM 与 Z100 均不互换。

[SGLang 功能建议](https://github.com/sgl-project/sglang/issues/27567)复用了 A1 的 vLLM 和合成占用数据，没有增加同卡服务试验。TensorRT-LLM 本次缺同态可核值。[vLLM 睡眠机制](https://docs.vllm.ai/en/stable/features/sleep_mode/)可证明状态存在，不能确定瓦数。[Tenstorrent 低功耗报告](https://huggingface.co/moconnor/qwen3.8-27b-qb2-regen/raw/main/README.md)仅见芯片合计，保留在[非板级记录](../audit/nonboard_references.csv)。[扩展清单](../coverage_extensions.csv)

## 14　整机空闲只作原口径核验

![四台实装节点与两个认证选装的对照](../figures/07_server.png)

**Nb 表示来源在其端口、设备和原状态 b 下的空闲值。N0 还需要实际装卡、同一输入端口、全部卡 S0，且后台和主机策略相符。** 10 个代表配置的 Nb 有 2 个 A 和 4 个 B，严格 N0 暂缺。该结果仅描述选取的案例。以下差额是账面量，端口混合时可能包含转换损耗与读表差异。

| 实装案例 | Nb，W | GPU 组，W | N−G，W | 再减原报 CPU，W |
|---|---:|---:|---:|---:|
| [Perlmutter 节点 1](https://escholarship.org/content/qt67z0d2wn/qt67z0d2wn_noSplash_41a9ea10e63866d2f57ae393135fcbc1.pdf#page=9) | 385.60 | 214.30 | 171.30 | 119.00 |
| Perlmutter 节点 2 | 359.73 | 220.00 | 139.73 | 86.93 |
| [vinnana，表 3](https://doiserbia.nb.rs/img/doi/1820-0214/2025/1820-02142500023K.pdf#page=12) | 314.693 | 50.255 | 264.438 | 217.471 |
| [KIT TOpAS，表 4.1](https://publikationen.bibliothek.kit.edu/1000191383/177131571) | 648 | 287 | 361 | 未知 |

Perlmutter 的 Cray PM 节点量含 NIC，按 1 s 采集，不代表交流墙端。表 II 只取末两行空闲状态，前面已减基准的动态行不能再扣一次。若认可 DRAM 为单列，再扣 74.4 和 75.06 W，分别余 44.60 与 11.87 W。差异不解释为单一部件。两个节点四卡等权均值约 54.29 W/卡，限 A100 SXM4 40GB 的 B 档近似。

vinnana 使用 Yokogawa 整机表与四张 Quadro RTX 5000 汇总，CPU 按原报 46.967 W，不再假定可扣独立 DRAM。KIT 的 IPMI 648±20 W，DCGM 报 287±16 W，SMI 报 279±14 W。采用后者时差额 369 W，相比前者高 8 W。同一 GPU 组只能选择一个计量来源。[原始条件及禁用范围](../analysis_server_bases.csv)

## 15　认证选件与实装案例的核对

### 配置记录能否替代装卡基准

[ENERGY STAR 服务器数据](https://data.energystar.gov/d/qifb-fcj2)随包快照包括 446 个认证号、1,270 个 SERT 配置记录。4 个零值保留查错，不作正常空闲。410 组三个档位均为正值，其中 138 组不满足低配、典型、高配功率依次非降。配置变化涉及多个部件，不从档位名称推定功率顺序。

[3.0 规范第 16 页](https://www.energystar.gov/sites/default/files/ENERGY%20STAR%20Version%203.0%20Computer%20Servers%20Program%20Requirements.pdf)及[4.0 规范第 16–17 页](https://www.energystar.gov/sites/default/files/2025-04/ENERGY%20STAR%20Version%204.0%20Computer%20Servers%20Final%20Specification.pdf)的 3.9.1 节规定，扩展加速卡的主配置测试要移除可选加速卡，相关独立 PCIe 交换卡或转接件也可能需要移除。选件空闲差额来自装卡后的系统空闲测试与主配置之差。集成式或必装产品须查适用条款。SERT 软件版本不能代替认证规范版本。

按认证号与选项序号反查全部 248 项，涉及 122 个认证号。初筛 31 个标签，细分成 35 个规范名称组。155 项同名，65 项板型或组合不清，12 项有明确板型标记，15 项为扩展，1 项冲突。3798728 的选项 2 名称同时含 RTX 6000 Ada 和 RTX 4500 Ada。没有一项直接填入板级 S0。[选项明细](../audit/apa_248.csv)　[名称归并](../audit/apa_clean_names.csv)

[ASUS ESC4000A-E12，认证 3722090](https://data.energystar.gov/resource/qifb-fcj2.json?pd_id=3722090)典型配置为 116.6 W。若同一主机、同一基准只加一个已报选项，H100 差额 63.0 W 得 179.6 W，改选 L40S 差额 24.5 W 得 141.1 W。二者互斥，不能相加，也不按卡数倍乘。卡数和差额对应的主配置未证实，不计入 Nb 或 N0。[条件计算](../audit/apa_counterfactual.csv)

### 其余六个代表案例

| 案例 | 核验结果与边界 |
|---|---|
| N05 [Brookhaven 八卡 H100](https://arxiv.org/pdf/2412.08602) | PDU/DCIM 的表列空闲中位数为 1.86 kW/节点。后门制冷另路，未查实逐路合表和所有卡的进程状态 |
| N06 [ASRock 八卡 B200](https://www.servethehome.com/asrock-rack-8u8x-gnr2-syn-b200-review-nvidia-hgx-b200-8-gpu-server-intel-xeon/5/) | 只说整机略高于 2.9 kW，未作为中心值或同型通用基准 |
| N07、N08 Lenovo 风冷和水冷 | 各有 3 个和 4 个运行窗口，WT500 交流测量有效，但没有卸载后的空闲标记。[窗口表](../audit/previous_server_windows.csv) |
| N09 [双 RTX PRO 6000，论文第 3 页](https://arxiv.org/pdf/2609.29707) | 持模且不工作，运行前后各 300 s。Qwen3.8-27B、TP2、SWE-bench，约 1,245×61%=759.45 W/整机 |
| N10 ASUS | 仅上面的两个互斥假设。未证实装节点基准 |

N09 另三个配置用论文四舍五入后的任务能量、时长和比例反推，约为 675、670、647 W。比例和均值的舍入、分母与切换都会影响估算，不能相减求单卡功率。该文与 CPU_step3 归档字节一致，新增的是对既有材料的再核验。[计算细节](../audit/agent_server_idle.csv)

## 16　从节点基准到账目闭合

**先选实装整机基准，再逐个物理组补计状态差。** 设节点 i 在已核准状态 b 的总输入为 Nᵢ(b)。Gᵢⱼ 是该节点第 j 个互斥卡组的绝对功率。Cᵢ 与 Rᵢ 分别是同一基准下 CPU 和其余部分，单位均为 W。

> 节点当前功率 = Nᵢ(b) + Σⱼ [Gᵢⱼ(当前) − Gᵢⱼ(b)] + ΔCᵢ + ΔRᵢ  
> 若 CPU 不可分，最后两项合并为 Δ(Nᵢ−Gᵢ)，不得重复相加。

在全部开机服务器的 b 为 S0 时，工作组加绝对运行功率减该组 S0，在线待机组加 S1 减 S0，仍裸空闲的组增量为零。如已测的是待机整机，当前组总改扣同组待机值，同时更换非 GPU 基准。工作组是跨节点总量时，必须先确认每个节点承担的物理卡和各自基准。共享卡只传一个已覆盖并发任务的联合功率。不同端口之间的电源损失和风扇响应留给非 GPU 差额，不能默认恒定。

### 100 台同型节点的假设情景

每台 8 卡，实装基准 1,000 W。单卡 S0、S1、运行分别为 72、126、500 W。工作 500 张、待机 200 张、裸空闲 100 张。CPU 和其余增量为全集群假设量。下列数据不代表实测机房。

| 计入项 | 计算 | 功率 |
|---|---|---:|
| 全部开机、全裸空闲 | 100×1,000 W | 100.0 kW |
| 运行增量 | 500×(500−72) W | 214.0 kW |
| 待机增量 | 200×(126−72) W | 10.8 kW |
| 非 GPU 增量 | 15+10 kW | 25.0 kW |
| 服务器合计 | 100+214+10.8+25 | **349.8 kW** |

绝对法独立核算，GPU 为 282.4 kW，非 GPU 基准为 42.4 kW，另加 25 kW 得相同结果。若独立外部网络 12 kW 未包含在总表中，且其余外部设备功率明确按零处理，示例 IT 合计 361.8 kW。外部网络或存储总功率未知时只能报服务器小计。机柜总表若已含网络，不能再加。

### 四卡切换与单位复算

假设 H100 四卡运行组总为 2,400 W。从 S0 算增量为 2,113.17350 W，先到 S1 再到运行分别为 215.51375 与 1,897.65975 W。若基准已含 S1 却扣 S0，会高算 215.51375 W。若裸基准整机又另加 800 张裸卡，将多计 57.6 kW。反过来，每台若漏掉第 15 节所假设的 63 W 选项差，100 台少计 6.3 kW。[逐项算例](../analysis_scenarios.csv)

## 17　哪些偏差会改变容量与调度

![偏差与受影响卡数的关系](../figures/03_impact.png)

令 e₀、e₁ 为 S0、S1 的单卡估计值减真实值，运行功率和其他项固定。在独立 N0 条件下，误差为 −(工作卡数+待机卡数)×e₀ + 待机卡数×e₁，单位 W。若 N0 来自同一个 S0 加独立非 GPU 基准，共同的 S0 先约掉，误差变为裸卡数×e₀ + 待机卡数×e₁。两个公式对应不同的测量依赖关系。

混合示例中，e₀ 与 e₁ 都为 +20 W 时，前者 −10 kW，后者 +6 kW。若 e₁ 改成 −20 W，分别为 −18 和 −2 kW。若以 350 kW 作为假设容量线，只剩 0.2 kW 裕度，200 张待机卡每张低估 1 W 就会用尽裕度。独立基准下 S0 每张高估约 0.286 W 也达到该差值。没有给定工程限值时，这只是临界量演示。

### 方案之间先看净变化

- 两地同策略对调相同数量的工作卡与待机卡，集群卡侧净差为零。若两个方案相差 500 张待机卡，10 kW 优势对应 20 W/卡不利偏差。两策略各 500 卡且偏差方向相反时，临界值为 10 W/卡。[临界值表](../analysis_decisions.csv)
- 1,000 张卡从 500 W 下调至 126 W 或 72 W，卸下的卡侧功率分别为 374 与 428 kW。持续 1 小时相差 54 kWh。是否可卸载还需考虑恢复时间、重载能量、并发与 SLA。
- 同一张卡工作 300 s、待机 600 s，时均 250.67 W，电量 0.06267 kWh，相对 72 W 的增量为 0.04467 kWh。整窗均值如已含待机，则无需再加。切换能量在此假设为零。

## 18　规划使用顺序与补测建议

### 先根据决策问题选择数据

| 优先级 | 建议使用 | 需要确认的内容 |
|---|---|---|
| 同条件直接参考 | H100、A100 的受控配对，七种卡的任务后持模，RTX PRO 6000 服务器版的对应配置 | 核对板型、部署、限额、时钟、框架、计量位置。先选同组差，再使用该组总值 |
| 方案筛选 | 国内外运维记录、短窗、报告读图、厂家条件值 | B 保留适用假设。冲突来源分列，检查误差是否影响排名 |
| 敏感性分析 | A800、H800、L40 及跨容量近邻 | C 只可比较方案。供体范围与人为偏差另列，未知条件下不用 |
| 优先补测 | B200 的 S0/S1、H20、昇腾与国产板型、目标平台整机 N0 | D 不设默认值。按实际净卡数、卡时和排序临界值重排优先级 |

### 补测优先级来自哪些缺证

1. **先核影响最大的成对参数。** B200 同机交替记录进程清空、模型加载、服务健康就绪且队列及在途皆零、工作、任务结束保留、显式睡眠及唤醒。H100 TP8、H200 服务、H20 和国产项目实际采用的软件优先同样处理。不要将截图 0% 负载当作事件。
2. **先确认是板、芯片还是模块。** 同步记录物理设备映射、独占或共享、固件及驱动、功率限额、显存占用、核心时钟、温度和采集周期。对多芯片卡检查重复值，国产设备要取得板级读数对应关系。跨卡、同卡重复和多台节点试验分别汇总。
3. **整机只保留待核验接口。** 同步核实实际装卡和主机配置、输入总表、组件端口、风冷或液冷、冗余电源及外置网络。不同步或只见工作窗时不反推基准。本阶段没有建设整机参数库或配置回归模型。

### 有项目清单之后怎样加权

按已确认部署逐行计算适用卡时，分母保留全部目标卡时。只有卡数时分状态算，零分母填不适用。额定容量只有单独说明时才可作为另一种权重。示范文件假设 1,000 卡分属五个互斥组，合计 12,800 卡时，其中缺少 B200 S1 的 2,400 卡时仍在分母。示例 A、A+B、含 C 分别为 50%、68.75%、81.25%，均非项目统计。[输入示例](../examples/illustrative_groups.csv)　[加权函数](../weights.py)

**复核入口**　[参数台账](../analysis_parameters.csv)　[来源与访问状态](../source_register.csv)　[待核清单](../audit/priority_gaps.csv)　[独立复算](../audit/independent_review.json)　[验收回执](../reproducibility/acceptance.json)

本报告将原始记录、条件参考、类比假设与拒绝项分开。独立复算在同一工作环境中由另一套代码完成，未增加第三方复评、现场试验或真实集群验证。
