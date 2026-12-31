# 后端调用和结果字典

适用主体为预测程序和研究复算人员。使用 Python 3.12，仓库根目录在模块搜索路径中。配置允许同结构的新业务目录和设计文件。当前优化路径面向单一同质机型、固定推理实例驻留、每作业固定占位、已知额定与逐卡限值、S01 F 混合 B0 和 C0、借用同档 Rp、split 非 GPU 及恒定支路效率。不同作业模板及真实动作先走 JP-1.3.2 原入口核验。切勿将不满足等价条件的资料聚合进年度档案。

## 实际入口

~~~python
import JointPower.step2 as jp
src = "Workload/step2/results/C_crossday"
cfg = "JointPower/step2/configs/C.json"
out = "JointPower/step2/local/new72"
cache = "JointPower/step2/local/my_index"
raw = jp.inspect_inputs(src, cache)
selection = jp.resolve_bindings(src, cfg, cache)
head = jp.simulate_annual(src, cfg, out, cuts=[104476], stop=104476, cache=cache)
summary = jp.resume_annual(out+"/checkpoints/"+head["checkpoint"], src, cfg, out,
                           cuts=[104476], cache=cache)
sample = jp.query_window(src, cfg, out, "2027-01-02T05:00:00+08:00",
                         900, host="H01", slot=0, cache=cache)
~~~

- inspect_inputs 返回原清单、文件摘要、计时和索引身份。输入为含 business 和 inventory.csv 的目录。缓存只储存可丢弃的业务索引，每次验原字节及索引摘要。原件结构、状态、占用和执行量的完整映射见 [业务接入](business.md)。
- resolve_bindings 使用全期占用核验后的首秒切片查询每个部署、选层、工件、缺项和当前物理就绪度。静态可用性不保证入口覆盖。五个冻结 API 的 72 小时直接调用见 audit/cross，原样和缺件诊断见 audit/choices。
- simulate_annual(source, config, out, *, hours=None, run="base", resume=None, stop=None, cuts=(), cache=None) 返回当次完整汇总或暂停回执。config 是 JSON 文件或快捷码，site、hardware 相对该文件，source 是原始业务路径，原档案表以仓库根为基准。hours 为从场景起点开始的完整小时数，默认到期末。run 支持 base、restart、low、high。压力系数与阈值在 configs/stress.json。stop 与 cuts 是距起点的整数秒。额外切点需显式给定，年度恢复固定交回同一 cuts。out 初次必须不存在。每月、72 小时、7 日和指定切点写出断点。完整输入采用无附加动作。部分热失效保留原因、已知电量与有效秒，禁用完整峰值与 PUE；缺额定或不支持政策的年度快速路径在参数核验处停止。原生未知量回执与故障传播见 audit/hosts 和 audit/plant。
- resume_annual(checkpoint, source, config, out, **options) 使用原运行目录及同一组参数。按新进程重新验原件、模型和预测摘要，核对完整热态、当前业务和工龄、约定的固定分配、端点和前缀文件。JP2-state-1 与 JP132-state-1 不互换。先落压缩成员、未完窗和事件前缀，最后原子替换断点。仅对已核验且未封存的同一输出允许清除断点之后的未提交尾段。已签发完成状态重复恢复会拒绝。原短窗 JP132 允许更新独立未来气象并已验证。年度统一映射气象按全表锁定，变更资料需新情景重算。中断时用已有最近可信断点及原路径重启。
- query_window(source, config, out, start, seconds=900, *, host=None, slot=None, job=None, instance=None, cache=None, version=None) 返回相交事件、重叠秒数、站点分项、驱动与热态。版本指业务版本。过滤支持实际 job_id、实例、主机和从零起的物理槽；槽号须附主机。按作业查询返回原分配行号与实际年龄。按实例查询返回任务组、参考曲线和真实分配。整站分项不会按用户对象分摊。结果中的 sample_meter 为该同质分组首实例的代表向量，目标实例的各卡真实地址另见 slots。适用于完整封存的当前轨迹，支持按压缩成员定点读取。

参数冲突、缺件和不兼容版本会引发 ValueError、KeyError 或文件异常，CLI 以非零退出，禁止沿用旧成功状态。输出只写新路径。用外部配置前显式修改场景版本、引用和专业支持条件。原配置与后续情景切勿共用输出目录。

## 计算对应与复核

| 年度入口 | 冻结入口或规则 | 等价条件与验证 |
|---|---|---|
| src/business.py、bridge.section | schema.frame、resolve_models、validate_config | 物理主机和部署登记逐卡互斥。C 全量，其他场景短窗与年度物理账分别验 |
| src/profiles.estimate | gpu.reference.predict、raw.predict_many、gpu.meter、gpu._physical | 实例数量、精确比例、专业投影、层级和实际有序上限分别保留。一次运行内同质复用，无跨运行预测缓存 |
| src/hosts.table | train.predict、Step7 revision | 输入上界只用于借单卡档案，N 和实配不变。固定全程均值在不同年龄的等价性另测 |
| src/engine.dispatch | meter._compute、schema.profile | 年度活动集增删，对应互斥分项与 CPU 路径，逐卡逐机样本独立展开 |
| src/plant.bind | JP-1.3.2 facility.point、原 IT、Cooling、Auxiliary、PSD | 只读站点和型谱缓存，复用原函数代码及真实热状态。原程序单独逐段回放 |
| src/windows.py | 同口径逐段积分 | 独立 verify.py 从卡级回执与执行区间重建时标、功率、支路、电量和指标 |

## 数据字典

results/代号/运行名按单独签发的输入和配置组织。全部时标为北京时间整秒，左闭右开。s 是秒，W 是瓦，kW 是千瓦，kWh 是千瓦时，热量独立表示。源身份 synthetic，规划模式 planning，正式现场确认 formal=false。

| 文件 | 核心含义 |
|---|---|
| input.json、binding.json、binding_ledger.csv | 原文件及索引摘要、场景身份、原样资料缺口、生效配置、适用性与假设。字段频次随 inventory、instances 与作业档位复核。D 绑定全年，实算由 summary 限定 |
| selection.json.gz、deployments.json.gz | 64 项来源规则、层级可用性和缺项，实际专业投影、工件身份、部署版本、实例和物理限值分组 |
| inference.csv.gz | 每个组时与有序限值层的代表实例原始系数、采用系数、原始及采用功率、触限卡数、实例数、执行量字符串。model_W 是端点处理前的预测，precap_W 已处理精确满载 |
| training.json、training.csv.gz | 每个 N 的专业回执、原生取值或借档方法、迁移、限功前后 W、作业原始起止与期末剩余、卡秒、台秒、电量。按比例政策和档位的交叉统计见 audit/stress |
| weather.csv.gz | 目标时刻、源时刻与行号、气象值、补闰规则和源摘要 |
| segments.csv.gz | 分段功率、物理占用、有效时间、控制事件、热态完整前后值、业务身份摘要。active_node_s 和 active_gpu_s 仅计训练。unused_gpu_s 计活动机上非业务槽，inference_gpu_s 为全部常驻卡秒，whole_gpu_s 为整机状态对应卡秒 |
| quarter、hour、day、month.csv | 时段电量以持续秒数积分。短缺 shortfall_kWh 与热不平衡 heat_deficit_kWh 含义不同，均按原冷却程序热量口径。DX_s 与 FC_s 为实际制冷模式秒，停冷热态仍计有效秒 |
| summary.json | 入口与分项电量、PUE、最大完整刻钟和小时、首次峰时及并列数、负荷率与分位数。分项无对象时可为 0。全期有效的服务器分项均有 duration_s 秒有效时间，已知量等于完整量。冷却、辅助、损耗、入口另列 known 和有效秒 |
| timing_*.json、blocks、checkpoints、seal.json | 每进程用时和调用数、窗口分片、签发状态与逐件文件摘要。复核统计不要把恢复过程中重新载入的模型调用误加成业务实例 |

按场景逐行回查的外部核验表直接使用主结果目录 quarter.csv、hour.csv 与 summary.json。控制文件由独立进程读取，生产路径不访问验收参照。
