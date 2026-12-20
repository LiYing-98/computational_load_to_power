# 输入说明、归属和使用限制

本包用于《AI 算力功率建模研究》Node_step2。任务书与此材料共用一份版本。数据是为复算整理的公开事实摘录，不含本项目的预测模型。不要将本包当成外部新增的独立实验，公开成果应引用原作者。文件均为 UTF-8 CSV，空字段为未记录或不适用。各表保留原始数值含义，不默认共享设备、时基或外部总表。

## A1　受控实验

Sai Sathvik Vadari (2026), [The Model Parking Tax](https://arxiv.org/abs/2605.23918)，[配套仓库](https://github.com/Neutrino-Engine/gpu-parking-tax/tree/d807bee319bea802df3decb43a1375e624fa6ca6)，README 标示 MIT。未复制软件代码。下列统计输入摘自该作者公开的受控实验，非生产集群原始日志。上游版权归原作者。若再分发原件应复查发布版本的许可。

- origin.csv 列出 12 个 JSONL 文件的 Git blob 标识、非空顶层记录数与选入点数。SHA-256 清单是本包摘录的校验值，不能当作原始文件的 Git 标识。
- control.csv 从原始文件按行（1 起始）取 phase 以正则 ^(bare_idle|phase[0-9]+_|vram_|idle_power|real_model|vllm_idle|cuda_ctx) 命中的顶层记录。完整等值的 uuid 按首次出现顺序映射为 g01 等代号，保留原 gpu_id，未复制设备 UUID。源文件及行号唯一。文件名、阶段和原始条件尚未替执行者判定最终状态或可用性。JSON 数组在 CSV 中用字符串编码，布尔值为 true/false。缺失字段写空，不代表 false。数值为未缩放的原值，部分小数的末尾零依数值序列化规则省去。实际显存字段保留源名及原单位，勿混用标称 GB。
- 12 文件共 8,891 条顶层记录，其中 11 文件共提供 2,834 个单卡读数。另 6,057 条没有混入空闲段，包括 decay_curve 6,024 条、multi_gpu 的延迟与冷启动 24 条、两份 perf_boost 的延迟及冷启动 8 条、另一个嵌套的冷启动对象 1 条。最后一个对象内还有 37 个点，不能把它当成第 8,892 笔顶层读数。检查衰减或时序只能另取原件。
- 采样由 nvidia-smi 等提供。timestamp 为带时区时间，power_w 为 W，温度单位 °C，时钟单位 MHz，利用率为百分数。控制实验中卡号 0 不一定是同一块物理卡。不要恢复匿名身份。

MIT License (upstream attribution: Sai Sathvik Vadari, 2026, The Model Parking Tax)

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## A2　独立短窗

Mekhala Hithyshini Sreenivasa (2026), [What It Costs to Remember: The Energy of Cached Context in LLM Agents](https://arxiv.org/abs/2612.20495)，[仓库及分项许可](https://github.com/MEKHALA/cached-context-energy/tree/0aa02ca81cd8d4b4d841cb80fed518b6a69785eb)。测量按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 提供。ready_meta.csv 为本次改编，抽取 3 个 .jsonl.meta.json 的测量与设备字段，扁平化命名，主机替换成等值代号。started_local 原文没有时区，不能拿它跨源对时。两个相同主机标记也不独立证明物理设备身份。无时间序列，不能从一行均值恢复 30 个逐秒采样。

## A3　复用频次

[StepSplit 数据](https://github.com/hkustgz-secarch/LLM-Energy-Attribution/blob/70cf9043bd57daef76b59c47148a5e8fd584e09b/stepsplit/data/calibration/h100_qwen2.5-7b.jsonl)，Git blob 5f03583c3776848ca75da6f789c7b62f56ff9bbe。reused_idle_frequency.csv 是对 180 行中 idle_w 等值计数的衍生频数表。未复制请求或跟踪明细。不得把不同取值数等同于独立测量会话数。

## B1　整机与选装加速卡

来源为美国 EPA [ENERGY STAR 企业服务器](https://data.energystar.gov/d/qifb-fcj2)，[JSON 接口](https://data.energystar.gov/resource/qifb-fcj2.json)。历史快照输入的本地 JSON 字节指纹为 1dfd8f1c519badf339cf52db8588316578bd7aabbd81c0a92c24f8ab9b796bda，认证日期范围 2023-05-25 至 2026-12-04，非实时清单。下载与保存方式可改变字节指纹。若重新取数按主键、字段值和版本逐项比较。EPA 不为本任务或推断背书。

- server_config.csv 中的 low、typical_or_single、high 对应上游分别以 low_end_performance_configuration、typical_or_single_configuration、high_end_performance_configuration 结尾的 SERT idle measurement 字段。仅展开有该字段的配置，保留四个零值供查错。处理器型号、已装颗数、内存条数、容量、固态和机械盘数量、电源数量与额定值取该配置对应字段。
- apa_accessory.csv 仅提取有 apa_j_reported_idle_power_watts_ 的选装项及其名称编号，j 为 1、2、3。选项次序不代表安装数量。表间按认证编号建立关联，不能用笛卡尔积增加观测数量。数据按文本读取，勿将厂商字段作为公式执行。
- 上述仅为研究字段子集，在线内容、修订日期及配置异常以原始记录为准。其他文献只给出处，未复制论文、受限制样本或原始审稿包。

## A4　MLSys·im 独立容器与短窗试验

[项目数据](https://github.com/harvard-edge/cs249r_book/tree/a2b3b6c6decdce00b7a5abd4261355ff63ef096b/mlsysim/paper/data)，MLSys·im 研究团队。随包仅列本次复算所需的数值、对应索引和衍生量。两表限本项目研究核验，不含上游程序、原始采样或文档。引用时应保留数据作者、版本、原件与变换说明，后续公开原件须另核发布许可。

- loaded_intervals.csv 取 serverless-gpu-energy/idle_runs.csv 与 runs_manifest.csv 中的对应行，以 run_id、repeat、gpu_name 一对一连接并核对 meta_sha256 与 meta_json_sha256。unit_token 为在本来源内等值脱敏的 GPU 标识，meta_match 只反映两张表的散列字段一致，不等于下载并校验了原始文件。first60_mean_w 等于 keepwarm_60s_energy_j 除以 60。early300_mean_w 由全窗能量减末 300 秒能量后除以剩余实长，剩余段约 300 秒。transition_W 等于 job_power_w 减全窗 idle_power_w，不是从裸空闲起算的任务增量。每行一个保留容器的完整窗口，子窗重叠，不可相加。
- engine_short.csv 取 gpu-energy/summary.csv，只保留 prefill 与 decode。按 device 和 config_id 将共用的静置功率归并到 12 个配置。n_sources 是汇总输入行数，n_values 为其中不同的静置功率数，均不是独立试验个数。short_idle_W 沿用上游 5 秒阶段的汇总量。两套试验的配置和应用栈不同。

## B2　实装节点文献摘录

perlmutter_table_II.csv 按 [Perlmutter 论文表 II](https://escholarship.org/content/qt67z0d2wn/qt67z0d2wn_noSplash_41a9ea10e63866d2f57ae393135fcbc1.pdf#page=9) 最后两行转录，单位为 W。只支持论文所列节点的分项功率算术，不能还原独立时序，未证明 S0 或 vLLM S1。执行者离线复算只能标为 secondary_transcription，亲自查验原表后可升为已核论文汇总，仍不等于原始采样。

## v1.1 新增的两张检索表

scope_candidates.csv 中的 45 项是为扩大研究范围设置的检索方向，不是销量、装机量、已完成估值数或设备有效性声明。类型是检索提示，具体规格需要核实。possible_APA_search_label 只表示可能的同名线索，不证明板型匹配。

apa_search_index.csv 是对原 248 个选装项的名称归并线索，保留 31 个初筛标签与 pd_id#option 原始键，仅作检索。品牌数按填报名计，不视为不同物理主机数。包含不清楚和复合条目，需人工核型后重建正式目录。连同原版九张表本包共十一张 CSV。
