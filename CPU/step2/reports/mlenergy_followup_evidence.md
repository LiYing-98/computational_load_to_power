# ML.ENERGY 旧计量身份的有限补证

2026 年 12 月 14 日复查已有证据索引，未发现新增的原采集主机日志、域名快照或可将其配到运行 ID 的线索，按 A5 停止扩搜。本项耗时不足 30 分钟，新增 ML.ENERGY 下载量 0 B，未重搜全部元数据、下载 timeline 或 Prometheus，未重跑或修改旧模型。

[Step 3 排查](../../../step3/reports/rapl_zone_identity_check.md)和[证据清单](../../../step3/analysis/rapl_zone_identity_evidence.json)已覆盖 694 份轻量头、Zeus 0.13.1 与对应采集代码，没有直接的整数索引到物理域名称的对照。[CPU 第一步证据矩阵](../../step1/01_data/zone_evidence_matrix.csv)和[计量审计](../../step1/reports/measurement_audit.md)表明，已有记录按可见对象列表编号，CPU/DRAM 用窗口累计值。没有新的 CPU 连续读数，也无法利用 GPU 时序恢复 CPU 瞬时功率。

维持[既有判定](../../step1/05_evaluation/scientific_verdict.json)的 proxy_evidence_only。274 次稳定运行的顶层 0+2 只作历史代理，区 1 和 DRAM 另列。NLR 的采集工具、平台和字符串命名均不同，不能据此更新原主机的整数索引，也不能用两批功率的绝对量差异识别硬件效应。可对照的是各自支持域内、同组跨运行的相对变化。时序稳定性需要另一类证据。

下一项能够改变判断的证据是运行 ID、主机与采集时间的关联记录，连同当时各 powercap 路径、name、父子结构、socket 和 NUMA 清单、实际后端及枚举顺序。还需核对主机是否独占、GPU 设备集合及两侧计量边界，才有条件讨论任务归属。
