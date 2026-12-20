# 查询、应用与下一阶段接口

[审核登记](../approval/README.md)按证据版本和用途独立授权。[专项修订](../revision/report.md)保留原接口所有行键。读取 raw_unit 后还须检查 meter_scope_key、unit 与前后窗 from_unit、to_unit。J4 仅为 W/通道。boundary_gap 非空则差值拒用。缺同步 CPU 增量时，整机变化扣减全卡变化后的差额仍含 CPU，不能写入正式余项。

1. 先看[规划问答](planning_answers.csv)与[查询说明](lookup_guide.md)。输出区分原文值、显式假设和允许使用的值。缺测留空。
2. [核算示例](scenarios.md)包含两种基准、调档、排空、停止服务、混合和部分开机场景。示意工况仅用于核算，不补进实测表。
3. [下一阶段接口](step5_interface.csv)字段见[字典](field_dictionary.csv)。按 row_id 唯一读取，先筛 row_type，再按场景检查 eligible_cpu、eligible_node、eligible_residual。不能把一条参考及其对照再次相加。CPU_after_W 出现数值也要检查本行用途，两个状态各自有效不自动生成有效增量。查计量通道时按 window_ids 回连 [windows](../evidence/windows.csv) 与 [socket_readings](../evidence/socket_readings.csv)。
4. 历史 N_b_W 和 G_b_W 只保留上游明示直接观测的线索。其他历史值移入 upstream、估算或原报专列。不能从两列有值直接反推同步 B 和 R。来自不同来源的同型号配置不能拼接。当前可核原机记录 IJAVA_0，正式节点与余项均为空。

[总导读](../README_研究成果.md)　·　[独立复核](../tests/independent.md)
