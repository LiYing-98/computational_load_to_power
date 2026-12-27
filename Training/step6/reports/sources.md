# 训练功率来源与计量资格复核

**此次新增的关键证据是 Eagle 同一批调度作业的节点快照和双卡数组。** 能恢复采样记录及测点来源。缺少 GPU 对应物理时间的独立依据、传感器内部更新和代表区间、独占及整机供电范围，不能签发正式 B 标签。R 和 R_proxy 也缺同窗封装。保留 B* 假设诊断，不以更少负差或更高拟合度反推时钟。

## 来源与证据层级

2026 年 12 月 27 日处理任务书 13 个入口、11 项扩展，另核[前台账 21 项](../audit/sources/previous.csv)。[台账](../audit/sources.csv)和[检索](../audit/search.csv)均以 source_id 为键。24 是入口数。原始团队和重复关系按 family、linkage 复查，未据此推定独立样本。每项的 artifact_id、artifact_hash 对应[材料台账](../audit/sources/files.csv)中一份主件。表内 140 个文件或访问记录，130 个有实物摘要，失败请求不填哈希。可追溯到具体网址、响应范围和本地位置。GET 路径相对本阶段，offline 路径相对研究仓库，W/ 代表仓库上级。README、目录、接口、工具和实际时序证据不互代。原件与遥测不再发布，见[署名与许可](../audit/sources/NOTICE.md)。检索为定向补件，未证明其他资料不存在。

[资格流失](../audit/coverage.csv)共 136 行，以 source_id、stage、target、boundary 为键。统计对象见 record_unit。runs 指原始运行、计时尝试或标明的调度记录，parent_jobs 分列父作业。distinct_hosts 仅计已确认资产，未知留空。host_codes 是来源内代号数。full_windows、effective_node_h 按 window_basis 区分，单域与旧传感器交集不算训练 NG。进入正式资格每项均为 0，非声称未取得的上游数据量为 0。不同阶段、端口、运行和副本不得累加。

## Eagle 的四个入口

1. [BUTTER-E](https://doi.org/10.25984/2329316) 实读 64,988 个唯一 run、3,235 个调度号与分钟电表。GPU 子集 15,869 个 run、315 个父作业、46 个主机名。is_gpu、run_data.gpus 的 [0,1]、MirroredStrategy 与设备表交叉核对。46 台均列 CPUS 36、MEMORY 751616 和 2 张 V100，TMP_DISK 分为 36 台 1500000、10 台 2400000。CPUS 字段不作插槽识别，卡可见不证明全时满载。start_time 和 update_time 为作者记录的开始和末次 epoch 时刻，不能证明训练成功结束。
2. [Eagle Jobs](https://doi.org/10.7799/3023273) 的能源增强版本按 ZIP 目录只取 2022 年 9、10、11 月三个分区。校验分区本地文件名、大小及 CRC，再读 Parquet；未以分区校验冒充全包 MD5。[分区](../audit/sources/partitions.csv)共 901,351 条，回连 GPU 父作业 315 个。逐一核单机、主机代号、双卡请求、可见卡号、同主机其他父作业与时间。315 个作业中 314 有两路 GPU，另 1 个无卡样本。未在已取分区发现其他同机父作业重叠，不能排除未公开作业、系统进程或未记录的混用。
3. [时间与身份对照](../audit/sources/jobs.csv)按 job 唯一。*_time_tz 统一 UTC。作者[程序](https://github.com/NatLabRockies/BUTTER-E-Empirical-analysis-of-energy-trends-in-neural-networks-supplementary-code/blob/8ff0b2077501cac6055651e0bed62e5dd6f5fb59/1_join_energy_data.ipynb)明确删除节点快照时间的 Z，并按 Mountain 定位。295 卡数组物理列是无时区 timestamp[us]，与数据卡时区描述有差异。按 Denver 解释，两路候选流首点相对父作业起点分别落在 0–59 和 0–73 秒。按左闭右开裁切保留 885,311 条节点样本、1,770,368 条逐卡样本。ok=1 仅为索引和表内时标可对照，不代表绝对同步。来源可能先按相同的时间假设截取数组，[事件对照](../audit/events_summary.csv)和[时钟反例](../results/diagnostic/clock_test.csv)必须同时看。
4. [六机归档](https://doi.org/10.7799/3015213)涉及五个同名节点的同源回读另见[独立复核](eagle_verify.md)。[全机 iLO](https://doi.org/10.7799/3015211)说明为每分钟瞬时快照。仅按候选父作业时间选覆盖最多尚未触及主机的当地日，同数取较早日。取 10 月 16、24 日及 9 月 26 日，先定日再对瓦数。[三日对照](../audit/sources/ilo.csv)覆盖 45 个有双卡流的代号，112,932 行 BT1 均与 iLO 同名、同刻、同瓦。该结果识别节点数据来源，无新增独立观测。295 的 GPU 报为瞬时瓦数，301 的 Ganglia 字段仅说明卡 0 和卡 1 的 power_usage_report，未给出内部平均窗及同步背书。

合并时只取同父作业、同主机，子段必须完全落在父作业内。15,869 个子运行先剔除缺卡父作业的 1 个，再剔除越界 29 个、已知重叠 7 个，余 15,832 个候选，覆盖 312 个父作业及 45 个代号。父作业终态另列，不能将 TIMEOUT 中的子段当作成功作业。作者标准化表有 14,510 个 GPU run，其中 14,503 个在此子集。只用于敏感性，未采用作者的标准化瓦数或把事后筛查列用于预测。作者 [2_qc](https://github.com/NatLabRockies/BUTTER-E-Empirical-analysis-of-energy-trends-in-neural-networks-supplementary-code/blob/8ff0b2077501cac6055651e0bed62e5dd6f5fb59/2_qc.ipynb) 用运行时长和能量设置筛查，第三项与数据说明措辞存在差异，以实物入表标记为准。假设窗口与秒数单列在[诊断支持](../results/diagnostic/support.csv)。GPU 时间与节点样本的共同代表区间仍待核，不用名义采样间隔冒充刷新周期。

## 其余来源为何未补齐

- S01 的 312.v2 原包和当前目录一致指向组件测量。OEDI 8651 链回 312，作者复用说明同族。302 的 Slurm 卡片有共享计数、CPU TDP 估值和作业电量，不能代替每台 Kestrel 同时输入。46 个训练作业、299 机次只有四卡及 CPU 代理。Vinnana 和 Latif 只做 7+16 个报告条件的逐列差额，对应[原表复核](../results/published.csv)，未将重复和混部扩为样本。
- S04 固定提交的 3,366 个路径按对象回读 1,973 份，节点文件解析出的键仅有起止与 power_reading。两端口分别排除 536 条同尝试重复，保留各 891 条。旧计时段 95% 支持各 768、764 条，不是共同刻钟。[后续提交](../audit/mlperf_tree.csv)与[日志](../audit/mlperf_logs.csv)另核。S03 现为 v2，v1 和 v2 两份 CSV 的 MD5 各自未变，README 已换。SMC 八项仍回到 S04 DC，BNL 三项仍回 S13。power 与含互连分摊的 tot_power 不能混用。S13 中位数与 S02 均值、CPU 配置和端口均不相同。
- [AcmeTrace](../audit/sources/acme.csv) 识别 40,463 条完成且时距为正的预训练或 SFT 记录。另读 IPMI AB/C 和 POWER_USAGE 各自 256 KiB 头段，仅取最后完整换行前的数据。IPMI 约 300 秒，卡表约 15 秒。缺作业分配键。ORFEO 新核 98,744 条 Slurm 记录，93,432 个不同编号，gres_used 全空。3 月 2 日正时距并与七个候选代号相交的有 341 个编号、4 个代号。无参数更新事件，原传感器假设交集即使通过 658 个 NG、55 个 NGC 刻钟也不能转为训练。详见[原件](../audit/sources/orfeo.csv)及[字段](../audit/sources/field_checks.json)。
- X09 复核 95 份表头和成员哈希，去重复后 72 份。八卡两平台各 16 份独特序列，CPU 列无数值。单卡 40 份中 36 份有上一阶段共同刻钟，System Agent 和板卡输入不能替代服务器。见[逐件](../audit/sources/x09.csv)。RRZE 训练目录有 240 个文件，按中央目录复核并回读已有指纹的内容，调控上限不是实测。Huber 的脚本与报告能设计卡数对照，不能补出逐次闲卡和全机输入。EPA 核到[配置列](../audit/sources/specs.csv)但缺训练配对。
- 另读 LISA 343 行硬件表和 1,596,963 条调度记录，未取得训练事件，不下载大体积监控联表。IBM 微调表头段 590 行中平均 GPU 功率 201 行有值。SAFES 为能耗汇总，建筑控制研究的 train_pkg_J 和 train_gpu_J 不能作为服务器 N；GPU-Z、GH200 模组与蒸馏记录器只提供分域。重建用的 vLLM 样本属于服务请求，受限原件未申请。其余新增来源逐项见检索表。
 
## 复核与最小补件

从本阶段运行 `python -B src/sources.py`，只读已保存材料，先核哈希和 ZIP 成员，再生成清单、父子键、校时与覆盖。原流位于本地 .runtime/sources；bt_join.csv 主键 row_id，bt_qc.csv 同键。eg_n.csv、eg_g.csv 的 job、host、utc、channel 可出现重复，保留原顺序交后续审定。本地缓存未提供时按 files.csv 的 URL、范围和摘要核对，不可将缺缓存解释成无样本。每个来源另列最小补证。Eagle 优先核 Ganglia 入库前原始时基和各层转换、每路刷新与测点延迟、同一机箱进线及校准，再取卡位、作业独占和末次更新证据，最后补实装插槽、不重叠域与计数回绕。任何一步未证实都不把 B* 升格为计量标签。
