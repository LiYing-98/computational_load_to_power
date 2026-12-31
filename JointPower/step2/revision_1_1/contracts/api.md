# 年度联合功率后端调用约定

在完整项目根目录导入 `from JointPower.step2 import revision_1_1 as jp`。只读基线继续通过原包名调用。运行样例见上一级 README。场景绑定、硬件、站点与续7原业务相互校验。场景名和运行名均不能改变物理参数。

| Python 入口 | CLI 子命令 | 输入和返回 |
|---|---|---|
| jp.inspect_inputs(source, cache=None) | inspect | source 指向单个续7原件目录。返回输入检查信息，校验布局、占用、作业、时标与版本。 |
| jp.resolve_bindings(source, config, cache=None) | resolve | 从根配置和专业解析器取得各组可用层级、缺口和实际选择。起点切片用于选型，全年完整性由业务层和实算另查。 |
| jp.simulate_annual(source, config, out, **options) | simulate | 新建 out。返回暂停信息或汇总。未核定时按分项覆盖读取。 |
| jp.resume_annual(checkpoint, source, config, out, **options) | resume | 按[断点状态表](recovery.md)接受同一运行在 out/checkpoints 中最后一次可信提交。末断点只做复核与收尾。校验输入、专业版本、历史前缀、在运作业、热态和未闭合计量。 |
| jp.query_window(source, config, out, start, seconds=900, **options) | query | 对已完成轨迹，按半开区间与事件求交。返回原始事件、交叠秒、物理占用及对应专业回执。查询仍核查本地原件和依赖。 |

除 inspect 外，source 传 None 时按 scenario_id 读取项目内 Workload/step2/results。config 是内置根配置短名或 JSON 路径，hardware、site 相对其所在目录。根配置中的 source 则是基准特征表的仓库内路径。cache 可省略，指定时为可写的业务索引缓存目录，不能用已有索引跳过原件校验。Python 以字典返回，CLI 日志之后读取最后一行 JSON。

## 运行参数与限制

- hours 为从业务起点开始的整小时数，正整数且不越界，省略覆盖全业务期。D 的规定试验显式取 72。cuts 为互异的正整数秒偏移，均小于期末。stop 只能在已声明或程序设定的中间检查点暂停。恢复仍传原 hours、cuts、run 及计算选项，移除 stop 或指定更晚的暂停点。
- run 默认 base。同名运行也有独立 run_id。stress 只接受 low 或 high，未传按常规。design 只随显式压力试验提供。换限功档须改硬件配置。emit_host_power 默认 False，开启在段表另存逐机 W，年度大规模明细会增加体量。布尔开关的 CLI 名使用连字符。
- CLI 查询 --start 采用原业务 ISO 时刻，Python 的 start 另接受从期初经过的整数秒，seconds 为正整秒。host、从零计的 slot、job、instance 取原件标识。单槽查询必须指定主机。version 指业务版本，run 可附加校验，压力轨迹须提供相同的 stress 与试验设计。不完整输出只允许 diagnostic=True 诊断，未完成或凭据损坏拒绝作为正式结果读取。
- 典型核查顺序为 summary.json → quarter.csv → segments.csv.gz → inference.csv.gz 或 training.json → effective.json 和 binding.json → 对应原表行。static.json 记录静态输入，seal.json 和 complete.json 约束结果身份。GZIP 支持多成员，读段表请用支持连续成员的解压工具。功率分表按后缀 W 或 kW，电量 kWh，短缺为热量，时长 s。时标左闭右开，刻钟峰值与瞬时最大值分开。

## 错误及处理

CLI 返回 0 表示命令执行完，暂停和缺项仍须检查完成凭据与覆盖。退出 2 表示参数语法、重复或不适用选项，按子命令帮助修正。退出 1 的参数或数据错误读取 stderr 的 command、error、reason、config。业务冲突查原表和版本，缺少推理特征查解析器的 missing_inputs，未知字段查参数手册，输出目录已存在时改用新目录。摘要不符或状态漂移须回到同版本可靠原件，不能修改回执强行续算。其他异常或非零退出一律视为运行失败，缺少权重应恢复可信原包或转离线复核。不得把异常、缺项、未结束或未支持解释为零功率。
