# D　当前只能完成描述性研究

| gate | unit | actual | minimum | status | reason |
| --- | --- | --- | --- | --- | --- |
| D0 | 分层描述 | 1 | 1 | supported | 按证据层级保留逐运行代理和文献汇总 |
| D1 | 主集独立 SKU | 0 | 3 | not_supported | 在线及离线 V-R 均为空 |
| D2 | 主集独立 SKU | 0 | 6 | not_supported | 还需至少两个来源、每折训练至少四个型号 |
| D3_source | 独立主集来源 | 0 | 3 | not_supported | 留一来源后仍须有足够训练支持 |
| D3_host | 同 SKU 可隔离主机 | 0 | 2 | not_supported | 同型号有多台已核实主机且训练保留该型号 |

D1 需要三个符合主比较的独立物理型号。在线和离线均为零，未进入留一 SKU。D2 还需要至少六型号、两个独立来源及每折四个训练型号。D3 留一来源需至少三个研究体系且训练支持充分，同型号留主机另需能隔离真实主机。NLR 虽有三台作业主机，主机对应的完整封装、型号及可比状态仍不满足准入条件。

| candidate | feature_class | reason |
| --- | --- | --- |
| M0 | ex ante hardware | 实际颗数与完整域共同确认的逐运行 SKU 不足 |
| M1 | ex ante hardware | 标称 TDP 的可比 SKU 少于 3 |
| M2 | ex ante hardware | 未达 D2，每折须有 6 个训练型号、4 档功率且矩阵满秩 |
| M3 | ex ante hardware | 物理核数与完整标签未绑定 |
| M4 | ex ante hardware | 厂商与来源缺交叉，每类训练不足 3 个型号 |
| M5a | prior calibration | 没有同机同域独立空闲标定 |
| M5b | prior calibration | 没有同机同域独立空闲与压力双锚点 |

[模型协议](../00_protocol/model_protocol.json)在下载前固定。M0–M4 仅可读取事前硬件和状态，M5a 需要独立空闲标定，M5b 还需要独立压力。若未来有充分支持，单系数以节点 W 绝对误差为目标，按 x 加权的 y/x 中位数求解。当前未调用求解器。没有训练集、留出折或参数，未报告 R²、外推精度、覆盖或置信区间。空划分只有表头，[锁定回执](../04_model_evaluation/candidate_lock.json)保留输入哈希。禁止转用论文点或历史同机会话误差表示跨硬件效果。

![准入](../figures/evaluation/D01.png)
