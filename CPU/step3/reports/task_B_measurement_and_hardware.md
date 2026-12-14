# B　从可见读数到主机功率的证据距离

| source_id | record_level | branch | records | known_hosts | known_sessions | linked_skus | eligible_online |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S01 | run | B | 176 |  |  |  | 0 |
| S01 | run | P-H | 9 |  |  |  | 0 |
| S02 | literature_summary | P-H | 5 |  |  | 1 | 0 |
| S02 | literature_summary | V-S | 10 |  |  | 1 | 0 |
| S03 | run | B | 321 |  |  |  | 0 |
| S03 | run | P-U | 373 |  |  |  | 0 |
| S05 | run | B | 5578 |  |  |  | 0 |
| S09 | run | B | 2 | 1 | 1 |  | 0 |
| S09 | run | P-H | 2424 | 3 | 3 |  | 0 |

[逐条判定](../02_data_audit/eligibility_and_exclusions.csv)同时保留物理身份、观测层级、状态及证据路径。8,883 行账本包括 694 条 ML.ENERGY、2,426 条 NLR、185 条 TokenPowerBench 和 5,578 条后续 WattGPU+ 处理记录。B 的 6,077 行由 321 条无 CPU、2 条无主窗、176 条双域全零和 5,578 条全零组成。P-H 2,433 行，P-U 373 行。后者的 99 条非稳定样本只作补充，主描述共 2,707 条。另有[独立论文表](../02_data_audit/literature_summary_master.csv)，10 行 V-S 与 5 行旧版存档均不进入运行表。

## 为什么同为 RAPL，判定仍不同

- **S01**。两路具名 package 的和与 CPU 均值一致。旧监测逻辑在样本裁剪、异常过滤后求均值，以引擎 duration 乘均值形成能量。反除只能检验算术。加载、预热与监测起止不相同，保守记为 whole_benchmark，不称稳态在线。独立 IPMI 路径有实现依据，实际每条读数的物理端口及同步性不足。两篇论文分别描述两卡和四卡，9 条均有两个 GPU 通道，不能用通道数或接近的单位 token 能量确认主机。详见[S01 审计](S01_audit.md)。
- **S02**。[v2 第 2–3 页](https://arxiv.org/pdf/2609.29707v2#page=2)明确双路 8558、两颗封装能量和独立 DRAM 计数。RAPL 10 Hz，BMC 约每 1.5 秒读数。CPU 差异约 0.1%–0.3% 是论文报告的交叉检查，供电轨与封装测量仍可能存在转换损耗。仅在论文层采用双路合计。深度空闲被关闭，且可能有其他用户的后台活动，没有本机独立空闲和压力配对。
- **S03**。稳定窗口由请求进度界定。索引 0+2 未绑定 CPU 型号、物理颗数及域名。1 的身份仍不明，不能定名 psys，DRAM 单独保留。主机缺失按一个保守簇合并，日批次只作索引。
- **S09**。三台匿名主机、三个会话，型号和双路数量只在平台资料中出现。以 CPU、GPU 重合有效时段的能量除以时长。读数时间不等于传感器同步证明。可见顶层 0+1 不再加 core，启动至就绪不当作空闲。未重复处理原始全时序。
- S04–S08 及 S10 的辅助证据由[来源报告](task_A_source_audit.md)分流。域名、状态与量纲见[测量对象](../02_data_audit/measurement_domains.csv)，[规格](../02_data_audit/sku_specifications.csv)只给厂商参考。实际 cTDP、PL1/PL2、PPT、SMT、主板与 NUMA 未查实的字段留空。

文献中的一套机器没有可对应每次采集的主机日志，保留一个保守研究簇。已知作业主机列只统计能找到确定映射的主机。NLR 的三个作业没有升级成三个 SKU。相同簇在多个分支出现时不能相加。

![准入](../figures/measurement/A03.png)
