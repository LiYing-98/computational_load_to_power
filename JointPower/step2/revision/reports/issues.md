# 两轮审查逐项处理与专业交接

下表的 E、P 编号沿用执行包 reference/review_map.csv。旧版观察来自只读源码、锁定既有记录及本轮隔离复演，修订版判据见 acceptance_matrix.csv。关于某字段的完整旧位置、现位置、单位、默认、限制、来源、分支、消费者和回执编号，按表中名称检索 [参数手册](../audit/parameter_index.csv)。组内每条路径的实际值另查单次运行的 effective.json。以下各路径均相对 revision。

| 编号 | 旧版观察或限制 | 修订后的实际行为 | 复核入口 |
|---|---|---|---|
| E1 | 某分项缺失会掩盖其余可核定量 | 事件段分别积分，求完整交集及热有效前缀。整期缺口禁止完整指标 | audit/site/old_probe_missing.json、audit/partial_windows.json |
| E2 | 改训练或推理细表后仍能混用旧功率段 | 起算登记静态清单，完成核封，查询和恢复验依赖、内容与运行身份 | logs/prior_trace.json、audit/core/trace_cases.json、resume_cases.json |
| E3 | 旧验收对损坏文件或失效状态可能报通过 | 以逐例计划、结构、退出码和独立重算为准。25 项隔离损坏均被拦截 | logs/prior_matrix.json、audit/faults.json |
| E4 | 750 W 为样例明示值，旧入口缺键失败 | 正有限实值优先，省略和 null 回退目标额定值。C 分别核定省略、空、明示三种出处 | audit/host_before、audit/effects/contrasts.csv |
| P00 | 模板、代码默认和 API 选项分散 | 全量源文件、静态参数和动态使用记录互相定位。未知参数、常量、废弃名、无消费者、缺证据五类注入拒绝 | audit/inventory、audit/parameter_index.json |
| P01 | 常规运行也读取全局倍率，起算与恢复会受无关文件影响 | 只在显式选试验时读取有效设计，超 64 卡且借上档时迁移后截顶前乘倍率 | audit/host_before/stress_replay.json、audit/core/isolation_cases.json |
| P02 | 放错层级的设置可能被忽略 | 按场景、组、档案与专业字段检查白名单、冲突及引用。运行参数按子命令解析 | audit/biz/old_binding.json、audit/biz/binding.json、audit/core/api_cases.json |
| P03 | 两套初态只读一处 | 以 initial 为唯一权威。旧双写相等时迁移，不等拒绝。恢复只认断点 | audit/site/migration.json、audit/core/user.json |
| P04 | 实际读取 2026 合成气象 | 锁定实际来源、时区、日历、逐时与闰日策略。改标签、改未来气象都拒绝 | contracts/site.md、各轨 weather.csv.gz |
| P05 | 原年度动作固定为空 | 保留年度 A。fixed 和 capacity 选择冷源，B/C 或动作流请求提前拒绝。专业层另试 B | audit/site/partial、audit/site/api |
| P06 | hold_s、recovery_tol_K、recovery_tol_kWe 没有运行消费者 | 移出运行模板。refine_dt_s 仅校验，dt_s 控制实际步长。机械温限、COP 温限与回切裕度各自核对 | audit/site/register.json、audit/site/fields.json |
| P07 | 专业解析前直接索取显式精度 | 先查有据档案与授权，再检查缺失和冲突。BF16 别名可等价，禁止仅凭位宽猜测 | audit/host_before/profile_entry.json、audit/choices |
| P08 | 覆盖后的并发参数可能显示为源值 | P0399 保留原值 128，用户改成 64 后派生每卡 32。单组变体明确另建引用 | contracts/hosts.md、audit/host/check.json |
| P09 | 年度主机策略有边界 | 分开校验 GPU、CPU 迁移。只允许当前训练类别与同型供体。超范围拒绝 | audit/host_before/host_controls.json、audit/host/check.json |
| P10 | 推理参考额定与目标物理额定容易混用 | 目标额定参与训练迁移与实际限功回退。reference_proxy 保留参考输入，same_rated 校验相同 | contracts/hosts.md、audit/host/check.json |
| P11 | 部分 ID 仅作为文字，双处错写仍可一致 | 对 model_path、power_key、template_id、服务和部署做事实核对及受支持值检查。标签另作留痕 | contracts/biz.md、audit/biz/negative.json |
| P12 | 0 时长可能被当成省略，运行名可误指 | 省略按契约取值，零、布尔、越界时长拒绝，查询校验运行名与压力设计 | audit/core/api_cases.json、trace_cases.json |

## 旧版已正确的机制

既有执行安排决定实际占用，推理功率按实例平均后逐卡限功，CPU 与 Residual 按主机计。初始的 B200、750 W、设备台数和两支路效率属于试验输入。主机显式限值、共享设备数量、辅助功率和两支路效率本来即有有效计算路径。保留专业方程，分别用降至 650 W、增加一台共享设备、明确零和新效率复算检验。稳定温态下仅改变不活跃分支，输出可以相同，消费状态须结合触发条件识别。

## 证据分层

| 证据范围 | 读取位置 | 可以支持的判断 |
|---|---|---|
| Step1 保护与单元 | logs/jp132_*.json、audit/baseline/external | 核对旧版 98 例、精度、断点和集群比较。旧结果本身未按修订版重标 |
| 专业函数隔离 | audit/choices、audit/host、audit/site | 36 对充分信息调用、迁移和制冷专业探针。不能扩张年度接口能力 |
| 原模板静态可选 | audit/biz、contracts/hosts.md | A/B 各 30 对，C/D 各 15 对。可选组合不能算作该轨迹已经逐对实调 |
| 修订版实调 | results、audit/processes、logs/results_*.json | 16 个运行 ID，由 22 个计算进程完成。每条仅按所选档案调用 |
| 旧档重放 | logs/baseline_arithmetic.json、执行包 prior 目录 | 判别历史缺陷及同口径数值锚点 |
| 跨进程恢复 | audit/state、audit/restart.json | 年度四组配对和额外非整点恢复，核对热态、在途窗口与完整事件 |
| 独立复核 | audit/independent_*.json、audit/effects、audit/biz/expand | 从明细重建；离线无法重新估计私有模型。供冷不足另有原函数复演 |

## 仍需移交的事项

- 续1负责新 GPU 平台及参考特征的授权、权重和适用域。参考功耗与目标额定不同需继续标注。真实部署仍需独立实测。
- 续4可从 audit/site/shortage/compat750/minimal.json 和 episodes.csv 复演首例和全事件。应复核控制周期剩余一秒的物理解释和局部温度。没有机架热测量时保留单区限制。
- 续5应优先取得超 64 卡训练的整机同步交流、GPU、CPU 和任务阶段数据。当前上界借档、同型 R 与训练 CPU 代理是工程假设。
- 续7负责提供可行排程、资源变化和限功后的性能反馈。未到执行时段、排队或拒绝的任务不提前耗能。
- Step3 可另行研究异构逐卡限值、混合类别、外部气象和动态控制。预测程序应显示采用值、冲突原因、有效时段和未核定状态。本轮未启动这些工作。

