# 1.2 后端输入、回执及参数来源

以 [五字段样例](../configs/minimal.json)、[完整混合日](../configs/detailed.json) 和 [跨午夜](../cases/midnight.json) 为准。JSON 用 UTF-8，标识字符串区分大小写。一个文件包含 config、schedule、weather、actions，气象和动作为区间数组。也可分别传递 Python 对象。整数秒，时间戳形如 2026-02-01T10:00:00+08:00。所有区间左闭右开。

## 一　调用和错误处理

| Python 入口 | CLI 子命令 | 约定 |
|---|---|---|
| validate_config(config,schedule) | validate | 检查物理布局、时间、业务与站点，返回范围、业务分段数、未匹配档案。通过结构校验不担保所选模型或全站有效 |
| resolve_models(config,schedule) | resolve | 按部署给出 levels、combinations、required、ledger 和选中对缺项。未定层可先查可用性 |
| predict_snapshot(inputs,config,state=None) | snapshot | inputs 含 schedule、weather、actions，驱动必须恒定。state 是原生热状态带起点，缺省仅核已知分项。CLI 显式 --initial 使用站点初态 |
| simulate_period(schedule,config,weather,actions,state=None) | simulate | 从站点明示初态开始，state 可传联合断点，返回期间、小时、刻钟、逐段回执及末断点 |
| resume_simulation(checkpoint,schedule,config,weather,actions) | resume --checkpoint 文件 | 传入同站配置和连续后段，沿用前段统计。checkpoint 不可为空 |

所有命令另接算例路径，--out 可写本目录下新文件。公开调用不回写输入。JSON 读取拒绝重复键，执行比例宜用字符串保存原始十进制，JS 或上游若已经把近端点写成 1 则无法恢复。数值小到不能由非零浮点表示或无法保持端点分类时拒绝。结构、单位、状态冲突报错。模型失效的逐实例 error、主机 issue、训练 warnings、设施 reason 随原始位置保留，分项有效性需逐段核查。专业入口依赖缺失导致初始化错误时停止该运行，不能自动降级。

## 二　站点与执行数据

| 对象 | 输入和单位 | 约束与来源 |
|---|---|---|
| config.site | site_id、facility_id、layout_version、热模板 spec、initial、strategy、辅助 kW、plan、双链效率 | [设施说明](facility.md)。单区、显热、全 IT 交流输入，formal=false。n_hosts、n_cards 按安装总数 |
| config.hosts[host_id] | hardware_id、gpu_model、cards、gpu_tdp_W、limit_W、cpu_model、cpu_tdps_W、platform | TDP 与限制为每卡 W，limit 可标量或从 0 排列的卡列表。不同卡限制先按实设再按本机额定。目标实物上限与部署特征代理分开。CPU 数组每路 W，未知项用 null |
| hosts 的 states_W、states_source | bare、resident、inactive 为每卡 W，idle、standby、off 为整机交流 W | 缺失不补零。人工短例分别以裸卡 60、整机 300、170、0 W 试算，旧例按其历史表。不得把部署 0% 解释为裸卡 |
| hosts 的 profile、power、override | 目录键，或带 source 与 boundary 的显式值 | 站点 catalog 按 key、硬件字典、状态和有效期唯一匹配。命中与直给并存须显式 override 且不改变硬件。见 [命中](../cases/old_mixed.json)、[覆盖](../cases/override.json)、[未命中](../cases/no_match.json) |
| catalog、donors | 主机边界 host_AC。split 给 C_W、R_W，训练 Cp_W 可来自作业、Rp_W 或 borrow 二选一。direct 给 B_W | B 已含机内全部非 GPU 项。原始分解可交叉检查，direct 输出分解为空。借用保留供体机、目标机、芯片、路数、卡数、状态与边界。不完全同界须显式 allow_engineering 与 difference。同机不同 Cp 无整机合并依据时留空 |
| deployments[group] | deployment_id、service_id、instances、cards、L、B、features、可选 gpu_profile_id | cards 为单实例卡数。见 [GPU 契约](gpu_integration.md)。数据不足按缺项返回，禁止按分层高低自动选型 |
| bindings | instance/实例号 或 job/任务号 → 带 start、end、slots 的记录 | 设备登记与安排双向核对。卡位为 [host_id, 从 0 开始的整数]。跨机仅有同型同限信息时按占卡比估计，也可用 slot_weights[实例号] 与 weight_source，权重顺序跟随登记卡位 |
| schedule.meta | schema_version、mode、policy_version、business_version、site_id、facility_id、layout_version、timezone | 保留 JP-annual-1.0、planning、JP-rho-1、Asia/Shanghai。标识对齐，功率规则在 rules 回执单列 |
| schedule.start、end、cuts | 报告范围及可选的额外分段秒时刻 | 事件原时刻与报告期求交。cuts 用于对齐断点实验 |
| schedule.states | host_id、state、start、end | 状态为 inference、training、idle、standby、off。每台主机每秒唯一状态 |
| schedule.jobs | job_id、template、N、slots、start、end，按需带 actual_start、actual_end、源拓扑、迁移和限功策略 | [训练契约](training.md)。N 始终为总参与卡数。重新分配用同一实际首尾及作业号的多个分配区间，不调整时长 |
| schedule.loads | group、instances 字典、起止、unit、rho_online_exec、rho_batch_exec、rho_exec | fraction 或 percent，十进制分项之和严格等于总量，组内每实例均衡。未执行量不进入输入。独立实例不同负荷分别建组 |
| schedule.bare | host_id、slot、start、end、可选 state | 活动机未参与运行的卡，默认裸闲；旧例也保留 resident、inactive。不得与任何作业或整机状态重叠 |
| weather、actions | start、end、T_out_C、solar_W_m2、source；control_mode、set_C、available_kW、cap_kW | 温度 ℃、辐射 W/m²、可用热量 kWth、制冷电上限 kW。无天气的区间触发缺测，空动作沿用原控制。不得重叠 |

## 三　输出结构与适用范围

- 每例 results/案例名/ 下的 segments.json 存原请求区间、逐实例推理回执、groups 组内已知与完整 W、训练逐卡和主机、hosts 活动与整机边界、power_kW 分项和 facility 完整热状态及事件。输出保留各段内部子步数与摘要。固定 IT 回放的原始子步另存 evidence/facility。
- power_kW 中 infer_gpu 和 train_gpu 是在运卡，bare 汇总活动机未运行卡，whole 是非活动整机，non_gpu 已含 direct。server 只加在运卡、裸卡、非 GPU 和非活动整机。resolved_hosts、resolved_instances 仅列能确定的主机和实例小计，不输入下游，不再加算。缺项时已知小计为 0 也不表示缺项设备功率为 0。
- quarter、hour、summary 分别为自然刻钟、自然小时、期间统计。各项 *_kWh 需全时域完整，known_* 表示该层能核定的时段或有效前缀之和，*_valid_s 为对应秒数。另查逐设备小计。平均功率用实际秒数，完整 PUE 为同期入口与 IT 电量比。完整窗口才参与 peak_quarter_kW 和 peak_hour_kW，列出并列起点。期间缺项不报完整峰值，含不足刻钟的期间不报基于刻钟的负荷率。
- training_stats 以原作业号计数，卡档互斥，迁移及限功标签可交叠。receipt 记录运行规则和业务标识。resolution 记录选层和字段来源；36 个同配置算例的共同字段见 configs、cases、gpu_combinations 和逐段输入摘要。
- checkpoint.json 留下热状态、业务进度、物理映射、历史逐段统计与未完窗口。resume 返回的 segments 只含新段，summary、quarter、hour、training_stats 含历史。重启需保留原时间区间、报告期外的实际起止和同一配置。完整历史用于短例强校验，尚未压缩为长时域增量状态。摘要用于意外损坏和版本识别，不能证明不受信文件的来源。

