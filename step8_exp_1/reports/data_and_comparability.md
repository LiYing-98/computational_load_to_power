# 数据来源、计量窗口与组内可比性

原始表含 1,138 行、37 列。按三个任务名选取 694 条文本推理记录。原始行号、十字段身份、上游 run_key、冻结 paper_row_id 和原始文件路径可在 [运行账本](../01_data/run_master.parquet) 对照。SHA-256 为 `132195151f9f7f4de1821f96055a7e640c39df70521f727a8e56e6e92a3009a9`，与 Step 1 来源回执一致。数据集版本为 `fea6cb99d037d11f86f9c45a6991b9e5764f4529`。所有 694 份运行元数据均已用 Step 2 清单的 SHA-256 核对。565 条稳定记录的逐行功率和冻结标签精确一致。排除原因包括低填充率 122 条、短窗口 5 条、级联排除 2 条。[运行与扫描组映射](../01_data/run_group_membership.csv)

## 功率、吞吐量与并发的统计时段

原 benchmark 以请求进度确定测量起止。收到首个输出 token 的请求数达到配置 C 时进入窗口，完成请求数达到总请求数减 C 再减 1 时结束。功率 P 是该窗口全部 GPU 能耗之和除以持续时间。数据处理代码首先用稳态 GPU 能量除以每 token 能耗和窗口时长得到 Q_tok，再除以全程实际输出 token 数与完成请求数的比值，得到表内的 Q。核查 694 条数据，按这一公式重算 Q 的最大绝对残差为 0。用全程完成数除以稳态时长，在 694 行中没有一行匹配；元数据内全程 request_throughput 也没有一行与 Q 匹配。稳态估计速率在模型训练时提供横坐标，部署时须由使用者给定相对情景。[逐式核验](../01_data/identity_audit.csv) · [官方数据处理实现](https://github.com/ml-energy/data/blob/aaf4d45b8289d96c56c0fb1ebf86dd4d57fac66c/mlenergy/data/records/runs.py#L458-L490) · [请求进度窗口](https://github.com/ml-energy/benchmark/blob/c1d6557fbf7c7c495749b0fcf649f71774eabde9/mlenergy/benchmark/llm/benchmark.py#L209-L264)

Prometheus 设置约 1 秒采一次。在窗口内，同一快照对 `vllm:num_requests_running` 的各标签（包括可见 DP engine）先求和，再对有效快照取算术平均。数据处理器直接读取已汇总的 steady_state_stats，以路径中的 max_num_seqs 作筛选分母。19 条原始 DP>1 记录中 16 条纳入主研究。此处复用官方 B/C，没有额外乘除 DP 数。该统计量衡量已观测运行序列的平均填充情况；芯片计算单元占用率、瓶颈或等待队列需要不同的测量。[采样与跨标签汇总](https://github.com/ml-energy/benchmark/blob/c1d6557fbf7c7c495749b0fcf649f71774eabde9/mlenergy/benchmark/llm/benchmark.py#L1437-L1452) · [按窗口聚合](https://github.com/ml-energy/benchmark/blob/c1d6557fbf7c7c495749b0fcf649f71774eabde9/mlenergy/benchmark/llm/prometheus.py)

官方先筛选稳态时长至少 20 秒、每 token 能耗有效且为正，存在 B 时还要求 B/C ≥ 85%。随后以模型、任务、GPU 类型和卡数为组，对达到或超过首个不稳定 C 的其他记录做级联标记。本次以冻结样本身份为准。覆盖研究的 95% 近峰值带与此处 85% 填充率有不同的分子、分母与用途。[稳定性与级联实现](https://github.com/ml-energy/data/blob/aaf4d45b8289d96c56c0fb1ebf86dd4d57fac66c/mlenergy/data/records/runs.py#L308-L402)

## 在哪些条件下可以比较并发点

九个基础字段产生 72 个组，所有记录种子均为 48105。逐组核验了实际路径中的任务变体、数据划分和基础请求数，及结果元数据中的端点、输出上限、请求速率、突发性、客户端并发限制。模型配置版本、请求列表、模板及 tokenizer 摘要在有证据处一并对照。全部 72 组有相应静态部署 YAML；记录到的独立条件在组内一致，所以采用这 72 组。60 组可核对计划输入 token 长度向量的哈希，其余 12 组的长度证据有缺口。静态 YAML 摘要与运行实测元数据分开保存。[组内逐字段差异](../01_data/within_group_config_audit.csv) · [分组总表](../01_data/scan_group_manifest.csv)

49 组在扫描中改变过 num_request_repeats。原工作负载代码按同一顺序重复基础请求序列，全部 694 份元数据的 num_prompts 等于基础请求数乘以重复次数。重复次数会改变窗口时长和实际输出长度，也可能改变缓存复用。一个实例是同一 Qwen3-30B-A3B-Instruct-2507 组在 C=256 时，一次与两次重复的稳态总功率分别为 954.88 和 1093.40 W，窗口长 97.30 和 218.90 秒。此处无法把差值单独归因于重复请求。三个稳定重复 C 水平共六行保留独立身份，覆盖统计与曲线建模各自说明其处理和敏感性。[原始重复策略](https://github.com/ml-energy/benchmark/blob/c1d6557fbf7c7c495749b0fcf649f71774eabde9/mlenergy/benchmark/llm/workloads.py#L378-L387)

元数据中客户端 max_num_batched_tokens 均为空；静态部署 YAML 可另行给出服务端的 token 预算、CUDA Graph 和调度设置。运行归档可核验的实际版本和所有生效参数有限。尤其是 C 自动派生的 CUDA Graph 捕获尺寸、KV Cache 占用、chunked prefill、prefix caching 和调度器的运行时状态，缺少逐运行的完整清单。结果支持“在已记录配置相同的组内随 C 改变而观测到的变化”这一结论。正式推断仅涵盖这些记录的工作负载与配置。

