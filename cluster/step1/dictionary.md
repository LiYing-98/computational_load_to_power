# 输入、输出与证据字典

所有峰值均指窗口平均功率的最大值。业务入口只处理规划 P。历史 X 与输入标签隔离。主表 `formal=false`，人工值没有实测资格。文件按 UTF-8 读取，CSV 缺值为空，JSON 缺值用 null，显式零仅限有依据的情景。下面的字段单位和代码见 [engine.py](src/engine.py)、[逐模板库存](results/inventory.csv) 和 [参数表](results/parameters.csv)。

## 单窗清单

|位置|必填内容、单位和行为|
|---|---|
|顶层|非空唯一 case_id，source=scenario，boundary=AC_input，mode 为 grid_snapshot、frozen 或 artifact，duration_s 为有限正秒数，groups 至少一组。site 可填站点号。随包未指定实际站点，空间交接统一标 planning_site|
|时间|series、slot、start 同时给。slot 为零起整数，start 为含偏移的 ISO 日期时间，支持 Z、±HH:MM 与最多 6 位小数秒。时间按 UTC 交集计算，展示沿用原时标。CSV 要求唯一的 series 与 slot 组合|
|每组|id 窗内唯一，n 正整数台或 host_ids 物理机号数组二选一，同窗不得混用。硬件 hardware 为模板类别，gpu_model 为卡型，slots 为单台实装卡数，sockets 为单台 CPU 封装数。cpu_model、rack_group、rack_id、cooling 可按实增填。示例未提供真实 CPU 型号、单柜号或冷却形式|
|gpu 数组|ids 为局部零起整数卡号，互斥并覆盖全部实装卡。跨主机可复用局部号。各项下标与局部 ids 唯一定位模板内实例或卡组。运行、驻留和未参与可同机。跨机、切分、共享同一卡的映射不在本模型内|
|kind=run|每行一个实例，service 绑定需求列，ref_id 指向部署，rho 为相对自身充分供应参考点的外生需求比例。缺键或比例留缺，负值拒绝，零和过载不预测。仅 artifact 可另带 features。GPU 合计 W 只乘实例数量|
|kind=bare / resident / inactive|per_card_W 按张。裸空闲仅用于整机同状态。驻留要求已加载且无任务。未参与指有其他推理实例的主机上未加载、未参与的卡。两种驻留环境瓦数可不同。缺状态可用 kind=unknown 且只给 ids，未知运行与空闲功率归属保持未定|
|whole|替代该组 gpu 与 ng。state 取 off、standby 或 unknown，W 为每台整机值，未知状态只能给 null。不与全场池叠用。整机计量的卡数单列 whole_cards，保留实装数量但不分摊 G 或 B|
|ng|route=direct 时主值为每台 B_W。route=split 时主值为每台全封装 C_W 及每台剩余 R_W。可给同口径冗余数值验证闭合。B_lo_W、B_hi_W 必须成对、非负且有序，只有区间时不产生主值。多组区间按包络汇总，未假设端点同时可达|
|pool|省略所有组的 ng。unit=host 或 package，cpu 数组按对应单位，residual 数组恒按台。各行使用 label、n、W，标签同分量内唯一，数量分别核对库存。只有直接 B 时用 unit=host 和 direct 数组，不能同时给分项。池内覆盖关系须由提交者核对，模型只检验数量和矛盾，不推算机柜分配|
|shared_W|机外共享 IT 的全场合计，非负 W，只加一次。null 或缺省表示全量未知。部分已知网络负荷另记，不代替完整 shared_W。设施侧不进入请求|

[用户新配置](examples/live_new.json)的 26 列及来源见[特征映射](live.md)。[分表模板](examples/layout.json)不单独作为一次完整请求。负荷表按服务键绑定，改用状态表时按 state 选取一份完整清单再绑定。每台不同功率条件、每种实际部署或需求分别给出，不按任务拆 CPU。CPU 和 Residual 组标签表示用户已证明可合并的同质条件，程序没有预先规定状态数。

## 返回值与联查

- [series.csv](results/series.csv)用 case_id 或 series、slot 联查。day、ref、transition、gap 各自为独立序列。hold 和 linear 见 [contrasts.csv](results/contrasts.csv)，不得与其他序列相加。对照行是代数替换结果。输入摘要见 [input_index.csv](results/input_index.csv)，为 UTF-8、键排序、无空格的 JSON 对象 SHA-256。复建绑定时可能规范化等值整数。
- `status=scenario` 表示服务器主值齐备。partial 保留确知范围与缺项路径，rejected 表示有矛盾，计量值全部留空。it_reason 单独说明 IT 覆盖。known_server_kW 是整台可算机器之和，known_G_W 等表示该项已知部分，未知量不能用已知部分替代。C_covered_hosts 等保留对应分母，只有封装池时按覆盖封装数报告。
- [inventory.csv](results/inventory.csv)由 scenario_id 联到 case_id，id 为模板号。所有功率及数量已乘台数。run_W、bare_W、resident_W、inactive_W 的和为 G_W，idle_W 指后三项。C_W、R_W、B_W 均为 W，server_kW 与 it_kW 对应 kWh 字段按实际秒数积分。服务 B、C 与功率符号分列。分组及站点是同一电量的两种视角。
- [gpu_calls.csv](results/gpu_calls.csv)按 scenario_id、group_id、path 定位，ids 为单台卡号，instances 为模板副本数。reference_W、G_group_W 均为单实例卡组合计。mode 指本轮执行，method 表示原表生成方式。feature_key、level、prediction_key、rho、source_path 和 support_status 追溯调用。实调另见 [actual_gpu_calls.csv](results/actual_gpu_calls.csv)，request_sha256 联到 [原始记录](audit/day_node_calls.jsonl)。支持状态与迁移资格分开。
- [aggregation_check.csv](results/aggregation_check.csv)的 path 表示聚合方式，diff 为该方式减模板。相应输入通过 [convert](src/aggregation.py) 由主清单确定性变换，physical_card_loop 使用 ids 清单。spatial_available 指原始布局是否仍可定位共享项，不表示已有真实柜号。
- [summary.csv](results/summary.csv)按序列给 period_s、valid_s、unreported_s、coverage、known_kWh 和完整 energy_kWh。漏报窗口和已报但物理缺项分别识别。峰值起点保留全部并列。设施表机器分区与整场分列，scope_id 为模板或规划站点，rack_group 单独给定。
- [sensitivity_windows.csv](results/sensitivity_windows.csv)的 design、factor、direction、slot 是联合键。direction 为 +1 或 −1，one、reference、joint 采用 10% 尺度。opposed 中正向指 P0010 增、P0123 降。state、state_joint、offset 按报告指定的离散变化。max_adjacent_delta_change_kW 表示相邻窗口差分相对基准的最大绝对变化。
- [non_gpu_loo.csv](results/non_gpu_loo.csv)以 method、holdout 追踪留出训练键和各项误差。N 是原报机器读数，B、R 是同口径算术差额。仅在该历史范围解释，禁止写回规划参数。

## 文件级规则

JSON 禁重复字段、非有限值和数值精度损失导致的比例误命中。浮点数按转换后最短十进制表示回读，不能等值回读的十进制输入报错。布尔值不得冒充数量。文件级重复主键、无法解析、已存在的目标、序列重叠报非零。逐行物理拒绝可与合法记录同批返回。单条标准输出只写 JSON，错误走标准错误。请求和模型结果均不接受自授正式标志。
