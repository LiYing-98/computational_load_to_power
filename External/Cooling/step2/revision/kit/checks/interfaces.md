# 16 项接口与时标核对

在修订目录中写适配器，调用新版本真实入口，输出一个 UTF-8 JSON 对象，每个键对应下表一项记录。除首越时标要按下表命名外，所有成功记录直接保留原字段。拒绝记录只写 {"rejected":true,"reason":"实际错误原因"}，必须另存异常日志，路径错误、导入失败不算拒绝。留全精度结果。运行 `python -B checks/interfaces.py check <actual.json>`。脚本仅检查输出，无法证明实际调用，须保留原始响应和命令。

共用 examples/annual_case.json 机房和控制参数。使用 fixed，初温及目标 24℃，初始冷量按热平衡，IT 500 kW，室外 35℃，日射 0，5 s 内部步，默认窗口也是 5 s。站点热模型标识与配置一致。各例独立，从配置起点开始。旧版复现可查 reference/audit/review_controls.py 及 edge_bridge.py。新版要读取实际结果，严禁适配器修正数据。

| 键 | 输入变化与真实调用 | 核查字段 |
|---|---|---|
| normal | 单步，未传可用上限 | P_cool_kW、T1_C |
| step_off | 单步输入 available_kW=0 | P_cool_kW、Q_cool_kW、T1_C |
| weather_off | 批量，仅天气行 available_kW=0 | 同上 |
| action_off | 批量，仅动作行 available_kW=0 | 同上 |
| both_off | 批量，天气为 0，动作为 700，取小 | 同上 |
| state_explicit | 批量显式完整初态，T=24.25、前冷量 24、DX、已启动 | T0_C、P_cool_kW、T1_C |
| site_seed | 批量仅传 site.initial 中 T_C=24.25、Q_prev_kW=24 | 明确拒绝或按登记的旧协议补映射 DX/已启动并同上。记录依据 |
| thermal_conflict | 批量填写无映射的热模型标识 UNREGISTERED | 拒绝 |
| control900 | 内部 dt_s=900，初温 25.5 | 拒绝 |
| refine900 | 仅内部 refine_dt_s=900 | 拒绝 |
| window900 | 输出窗 900 s，初温 25.5，内部步保持 5 s | P_cool_kW、T1_C |
| second | DX 可用 600，末小时 IT 620，见下文 | hour_s、direct_s、quarter_s、year_relative_s |
| third | 每段输入 available_kW=490，其余共用条件，连续 1 h | hour_s、direct_s、quarter_s |
| zero | 用 26.1℃ 作起始室温，目标 24℃，已在 22～26℃ 带外 | hour_s |
| none | 共用条件连续 1 h，全程带内 | hour_s |
| missing | 起点的室外温度为 null，不能补为零 | complete、valid_s、P_cool_kW、E_cool_kWh |

second 用共用条件构造 8760 小时热天专用反例，DX 可用热功率上限在配置内全程为 600 kW，前 8759 小时 IT=500，最后一小时 IT=620。不能套用标准合成年负荷总量。读取实际落盘 hourly.csv 中最后一行的 first_out_s 作为 hour_s。年度汇总的首次越带秒数减去 8759×3600 得 year_relative_s。用相同起始热状态直接算最后一个 3600 s 窗得 direct_s，取第一个越带刻钟自己的秒数为 quarter_s。third、zero、none 必须用和年度路径同一个小时汇总函数并读取其导出结果。third 的初态由 490 kW 上限下的首步平衡产生。无越带时输出 JSON null，禁止用 0 代替。三种读数的定义不可相互覆盖。

另对第四刻钟、恰好到边界但未越过、跨日跨月、已有缺口、不同输入源限额、7 s 截窗、错误站点、非法单位与断点损坏做回归，保留不与上述测试重复的记录。端点判定、温度带内外和秒数必须与旧模型连续插值语义一致。
