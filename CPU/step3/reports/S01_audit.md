# S01　TokenPowerBench 历史批测复核

**182 份公开 JSON 展开为 185 条不同的批次记录，仅 9 条有非零的双 package 分项。** 这些分项有明确域名和计算链，缺逐运行拓扑、完整覆盖及同步执行边界，保留 P-H。其余 176 条的 CPU 合计、两路 package、DRAM 和总功率字段全为零，按 B 处理，未用 GPU 或整机差额补全。没有记录满足 V-R。

## 下载、版本及计数

2026-12-14 匿名下载。GitHub REST 首次超时，后续遇到 API 限流。读取[公开仓库](https://github.com/chenxuniu/TokenPowerBench)和[结果目录](https://github.com/chenxuniu/TokenPowerBench/tree/main/results)的 HTML，二者指向提交 `9a50272213885bd9bba8427e34ebdf345c2204fe`。以这个 SHA 获取公开 ZIP，核对中央目录、提交标识、成员大小、CRC、SHA-256 和本地重算的 Git blob SHA-1。结果清单与网页目录逐名相同，含 182 个 JSON 和 1 个隐藏元数据文件。无未读 JSON，未执行外部代码。

[结果提交历史](https://github.com/chenxuniu/TokenPowerBench/commits/main/results/)显示首次提交为 2025-08-03 的 `f96bd1e7d34b38704ec055822caacad4ef306a36`。该版全部 182 个结果文件与当前下载件同路径、同字节，不另计。早期归档中的两份 SingleNode 脚本与[旧工程](https://github.com/chenxuniu/LLM-Inference-Engine-Benchmark/tree/5a7c895b0253c61e1a741c6c4433d6b4bffb29d1)的同名脚本逐字节相同。作者[论文目录](https://chenxuniu.github.io/publications/)分别链接两套工程。归为一个研究依赖簇，实际物理主机数和独立会话数未知。

| 文件保存日 | 引擎 | JSON | 展开记录 | 双域可用 | CPU 全零 |
|---|---|---:|---:|---:|---:|
| 2025-04-18 | DeepSpeed | 1 | 1 | 1 | 0 |
| 2025-04-19 | DeepSpeed | 1 | 1 | 1 | 0 |
| 2025-04-18 | vLLM | 3 | 3 | 3 | 0 |
| 2025-04-21 | vLLM | 4 | 4 | 4 | 0 |
| 2025-05-29 | vLLM | 5 | 8 | 0 | 8 |
| 2025-06-03 | vLLM | 17 | 17 | 0 | 17 |
| 2025-06-05 | vLLM | 80 | 80 | 0 | 80 |
| 2025-06-10 | vLLM | 71 | 71 | 0 | 71 |

共 177 份单记录、4 份各含两个 batch 的双记录和 1 份空对象（20250529_035453）。空对象不造运行行。全部 185 条的引擎、内部模型键、模型字段及 batch 与文件名相符。按原记录规范化内容哈希检查，无跨行完全相同项。相同模型、功率或 batch 均不构成去重依据。文件名时间对应旧程序写结果前的本地时钟，文件内部无逐次起止戳或时区。无输入 token 计数。S01_021 记载 1,073 个输出 token，超过 32 个响应各 32 token 的名义上限之和。旧 vLLM 实现按词数乘 1.3 近似计数，不能据此还原真实 token 或作标签修正。

[文件清单](../02_data_audit/tokenpowerbench_file_audit.csv) · [逐记录审计](../02_data_audit/tokenpowerbench_run_audit.csv) · [日期、引擎和模型分层](../01_sources/references/S01/by_date_engine_model.csv) · [完整树](../01_sources/references/S01/tree.csv) · [首版树](../01_sources/references/S01/first_tree.csv)

## 物理窗口与公式

以下行为来自[首次提交版的监测器](https://github.com/chenxuniu/TokenPowerBench/blob/f96bd1e7d34b38704ec055822caacad4ef306a36/SingleNode/power_monitor.py)及[批测程序](https://github.com/chenxuniu/TokenPowerBench/blob/f96bd1e7d34b38704ec055822caacad4ef306a36/SingleNode/llm_benchmark.py)。两份文件均在实验之后公开，代码与记录结构一致，没有逐作业版本锁。

- 批测程序 125–183 行显示加载、验证、预热在监控之前。每个 batch 配置启动一次监控，监控器 268–305 行先等 2 秒，再执行多轮请求，结束后再等 2 秒停止。引擎记录的 duration 仅来自内部 benchmark 计时。vLLM 引擎 106–151 行含提示词组装和批循环，按单次计时包住多次推理。旧 DeepSpeed 引擎 230–276 行的计数与遍历方式不同。按 whole_benchmark 保留该批测的平均量，无法分离同一稳态或逐请求执行窗。
- 监测器 128–198、337–362 行读取 Intel RAPL 的 name、父子域及 energy_uj，按差值除以 10⁶ 再除以实时间隔转换为 W，最小更新间隔 0.5 s。负差在已知范围时加回一次，缺读可能写零。原始计数、回绕、读失败日志均未保留。零值的具体原因未知。
- 377–445 行按各传感器样本数量分别裁掉两端约 10%，样本数允许时每端至少 1 个。CPU 逐域过滤超过 500 W 的点，超过 5 个样本再按 3 倍总体标准差剔除，最后取算术平均。各域实际保留的时间支持可能不同。旧程序把所有非 DRAM 域并入 CPU。实际文件均只有两个 package、各自的 DRAM 子域和 psys，且 psys 全为 0。本研究仅取 package-0 与 package-1 之和，拒绝叠加 core、psys 或 DRAM。
- 全部记录的双域和、cpu_energy/duration、cpu_energy_per_second 与 cpu_avg_power 在主脚本的双精度计算中一致，平铺字段与嵌套字段也一致。[独立复核](../reproducibility/independent_raw.json)直接按 JSON 十进制字面值重算，双域和与源均值的最大绝对差为 2×10⁻¹⁴ W，E/T 与源均值的最大绝对差约 3.56×10⁻¹⁴ W。能量由样本均值乘引擎时长生成，代数吻合无法证明独立传感器准确，也无法证明均值窗口与计时时段一致。9 条有值记录时长 540.42–11,184.96 s，每条 52,002 响应，但有效样本、过滤边界及原始时间戳未知。旧程序 496–499 行的每响应量还采用监测样本数作为分母，未用其构造任何标签。
- 204–218、364–375、447–499 行从 IPMI DCMI 读系统瞬时功率，再按单独的监测线程过滤求均值。9 条的 total_avg_power 为 1,003.57–1,357.66 W，与独立 IPMI 路径相容，缺端口定义和实际读数事件。另 176 条总功率字段为零但 total_energy 等于 GPU 与 CPU 能量之和，符合无系统读数的回退分支。禁止当作整机独立实测。NVML 设备字段数分布为 1 路 8 条、2 路 9 条、4 路 168 条。9 条有值记录均有两路，不能据此证明安装或分配卡数。未计算 CPU+GPU 同窗贡献和节点剩余量。

当前 [SingleNode 适配器](https://github.com/chenxuniu/TokenPowerBench/blob/9a50272213885bd9bba8427e34ebdf345c2204fe/SingleNode/power_monitor.py) 第 26–43 行、[计量说明](https://github.com/chenxuniu/TokenPowerBench/blob/9a50272213885bd9bba8427e34ebdf345c2204fe/docs/measurement.md) 第 53–57、112–128 行及当前批测程序第 139–166 行已采用显式起止时间、缺测保留空值和能量积分逻辑。新版本方法不能追认缺原始时序的旧读数。

## 平台与可辨识性

[HotCarbon 2025 论文](https://hotcarbon.org/assets/2025/paper-11.pdf#page=3)第 3 页 §4.1 记载专用双路 Intel Xeon Gold 6426Y、2 张 94 GB H100、503 GB 主存。其模型及 Alpaca 规模与 9 条有值记录相容。但第 4 页 Fig.1 仅有 128、256 两类 batch，公开有值记录中 6 条为 512。对另外 3 条按 BS 256、输出设置 500 复算总能量除以输出计数并与图中舍入数比较。

| 记录 | 模型及引擎 | 本地 J/token | 论文 J/token |
|---|---|---:|---:|
| S01_001 | 8B DeepSpeed | 0.444107 | 0.444 |
| S01_179 | 8B vLLM | 0.089062 | 0.091 |
| S01_184 | 3B vLLM | 0.058148 | 0.062 |

仅一项在公布精度下相同。论文第 3 页提及重复后取均值，缺文件到重复及图表的映射，不能推断这些文件的重复数，不能据此判定数据错误或确认主机。第 3 页表 1 是引擎初始化和模型加载，未作为正常推理标签。

[AAAI 正式版](https://ojs.aaai.org/index.php/AAAI/article/view/40535)题名为 *TokenPowerBench: Benchmarking the Power Consumption of LLM Inference*，2026 年 3 月 14 日，40(38)，32582–32590，DOI 10.1609/aaai.v40i38.40535。PDF 第 5 页及[复现说明](https://github.com/chenxuniu/TokenPowerBench/blob/9a50272213885bd9bba8427e34ebdf345c2204fe/docs/reproducing.md)第 205–224 行描述每节点两颗相同 CPU、4 张 H100 94 GB、512 GB 主存，另有 GH200 验证。GH200 验证环境不适用于旧 JSON。缺逐文件 CPU SKU、实际颗数、拓扑、采集版本及排他证明，两篇论文平台均只作候选。

[Intel ARK 232377](https://www.intel.com/content/www/us/en/products/sku/232377/intel-xeon-gold-6426y-processor-37-5m-cache-2-50-ghz/specifications.html)给出 Sapphire Rapids、2023 Q1、16 核 32 线程、2S 支持、默认 TDP 185 W。另有 SST-PP 的 12 核 165 W 和 4 核 150 W 配置。实际 profile 未知。网页核验成功，本地 HTTPS 下载证书验证失败，无原始页面副本。两颗默认规格合计 370 W 仅用于明确标注假设的对照。

7 条 vLLM 双域合计均值 190.39 W，中位 190.70 W，范围 189.17–191.66 W。2 条 DeepSpeed 均值 178.80 W，范围 178.76–178.83 W。二者任务、输出、运行时长、实际硬件与服务状态均未充分匹配，未归因于引擎。逐条字段和出处见[核验笔记](../01_sources/references/S01/notes.json)，补证参见英文草稿（草稿仅本地保存）。

早期 README 第 531–533 行提到 MIT，但快照未附所指许可证，无法确认数据再发布条款。源 ZIP、公开 HTML、旧脚本和论文仅保留本地缓存。对外发布衍生表前另核许可。
