# 后续年度联算交接说明

本轮只检查字段和人工短例。尚未把续7的 C、A、B 输入接入全中心求解，也没有产生年度结果。以下工作须经复审和新阶段授权后进行。

## 从业务清单到后端

字段依据 Workload/step2/handoff_to_jointpower.md 与 results/C_crossday/business 的实际表头。业务侧只提供已执行区间。原始 JP-annual-1.0、planning、JP-rho-1 随 schedule.meta 保存。运行规则在结果中另记 JP-1.3.1、S8R2.1、raw_ratio_v2、cooling21/2.1.2。工作流与调用示例见 [后端契约](contracts/api.md) 及 [README](README.md)。

| 交接文件 | 内部位置与操作 | 仍需核定 |
|---|---|---|
| business_index.csv | 场景目录先核文件名、摘要、业务版本，再读 business/ | 场景、块序、报告期切块与原始索引留存 |
| manifest.json | schedule.meta 及 start/end，逐一核 site_id、facility_id、layout_version、timezone、window_s | pending_site、pending_facility 不可用 Demo 冒名替换。配置与业务派生副本须明确版本关系 |
| hosts.csv | host_id → config.hosts，hardware_id、gpu_model、installed_gpus→cards、cpu_model、sockets→cpu_tdps_W 长度、cooling、power_profile_id→profile | unspecified 与占位 1 路均待核，补 GPU 型号和 TDP、各卡限值、CPU 实际路数与每路额定值、整机状态档案 |
| host_states.csv | host_id、start、end、state、source → states | 整机 idle/standby/off 每时刻覆盖，状态值及来源另配 |
| training_jobs.csv | job_id、submit、start、end、allocated_gpus→N，保留 source_nodes、source_gpus_per_node、sampled_duration_s | pending_training_* 要另配 SD、LoRA 或有依据的通用情景、源/目标额定值、迁移和 Rp。严禁修改实际时长 |
| training_slots.csv | 按 job_id 的 start/end 求有效卡位集，每个分配区间附 slots。actual_start/end 保留原作业首尾，映射至独立物理绑定 | 每段校核总卡数，跨日保持作业号和年龄 |
| inference_groups.csv | group_id → deployments，保留 deployment_id、service_id、pool_mode、instances、cards_per_instance、起止和原始特征键 | 按场景和版本解除 pending_features，提供事前参考特征、独立 L 与 B。不同版本 G01 不可共用配置 |
| inference_slots.csv | 按 group_id、instance_id 组织 [host_id,slot]，在 loads 中引用，核对配置的 bindings | 0 起编号。跨机需实物同型同限或带来源的逐卡权重 |
| inference_load.csv | start + duration_s → end，rho_online_exec、rho_batch_exec、rho_exec 原精度与 fraction 单位，按组均衡 | 共享按总量一次，独立实例分别算。到达、排队、超时及未服务量留在业务侧 |
| card_states.csv | host_id、slot、start、end、state、power_key → bare 和各状态 W | pending_bare 或 pending_inactive 缺档不能写零。仅记录活动机非运行卡 |

配套站点应包含实际网络、存储、机架管理设备数量与光模块口径，双供电链效率，辅助功率与照明热量边界，围护结构、惯性、初始温度、此前供冷状态、冷源设备与运行策略、逐段气象和控制。对齐气象时钟与覆盖率。无状态时先定位最早缺秒，从上个可信断点恢复。开机耗电、室温合规和供冷能力分别验收。

## 1.3.1 补录与复用清单

- 续7按原职责提供运行区间、对象身份、设备及实际执行量。卡位登记单独维护，不能在联合程序内从执行表反造登记。以单实例占用确定 GPU 数量和型号。如果型号缺失，先核实实物，不靠额定功率推测。实际卡限和目标 TDP 也要由站点补齐。
- 推理部署按版本单独输入。可选择参考型谱或直接提供同口径硬件。架构大类、精度、总参数、激活参数来自核定部署，档案基准仅在明确采用并注明依据时复用。并发、TP、DP、EP、输出上限、事前长度或摘要需要按所选层提供。精确模型版本可提供结构，L4 另核 KV、模型类型和专家依据。用 resolve_models 返回的 missing_inputs 逐项查缺，不能要求业务生成器提供 63 列专业矩阵。
- 位宽、权重字节、每卡份额、结构比值、长度矩及有证据的高级代理量由 1.3.1 生成。资料足够与权重可调用、限值已知、整站可算分别记录。硬件参考型谱不得写回目标限值。
- 主机多作业须给出每台合并值或已核实的非 GPU 总量。单任务直给冲突需专用授权和依据。计量前先查登记与执行的双向差异，任一方单独删行都不能视为合法释放。

## 连续状态与复现

从仓库根目录，使用已配权重环境。以下示例使用本轮跨午夜人工例。后段执行安排保存原业务起止，报告期从断点开始。

~~~python
from JointPower.step1.revision_1_3_1.cli import load_case
from JointPower.step1.revision_1_3_1.src.backend import simulate_period, resume_simulation
from pathlib import Path
import json
n = Path("JointPower/step1/revision_1_3_1")
a = load_case(n/"cases/midnight.json")
b = load_case(n/"evidence/joint/midnight/tail.json")
a["schedule"]["end"] = b["schedule"]["start"]
first = simulate_period(**a)
continued = resume_simulation(json.loads(json.dumps(first["checkpoint"])), **b)
print(continued["summary"]["center_kWh"])
~~~

只裁报告窗，保留完整分配行、实际作业时间和有效换卡边界。断点版本为 JP131-state-1。出现热状态失效须补齐驱动，从上一个有效状态回放。本版本断点保留 thermal 原生字段与 _origin、time、signature、running、history、partial 和 checksum。签名覆盖配置、业务元数据、代码和模型登记。期间历史按压缩分段存储，续算再次核对相邻时钟和未完窗。后续大规模应用应先验证流式存储、时间索引、跨块调度变化与版本一致性，避免对每段重扫年度表。

## 后续验收次序

1. 先为 C 跨日的 5 台四卡服务器补齐真实站点、状态、部署和模板映射，核对 5、6、3 卡分配及每一秒状态。资料齐备后才进入 72 小时连续联算、断点复跑和异常演练。
2. 再验证 A 平年 8,760 小时与 B 闰年 8,784 小时。对照业务卡时、台时与每个报告窗，分开列出缺项、档位、硬件迁移、限功、热不可续及温控不合规。另作超 64 卡按最近边界借用的敏感性分析，核对增量统计与整段等价性。
3. 规划采用前补齐真实机内交流与组件同步计量、作业模板、限制策略和设施实测。单独验证 0% 常驻、B 高端、训练大作业与目标机迁移误差。仅有接口参考与合成复算时保留工程情景标签。


## 本次修订的迁移要求

旧断点均不兼容。保存从模拟起点到本窗末的完整分配、业务、状态、气象和控制。发生冲突时，按首个受影响区间回到更早的有效断点，无可验证断点则从起点重算。详见 [短时断点规则](contracts/state131.md)。分摊权重及其依据按物理登记位置保存。部署的实际参与情况与静态预选分开审查。

训练目前只采用全程平均单卡功率与 CPU 代理。独立的作业内时序模型建议先在有逐时实测、作业连续年龄、阶段标记、模板和平台匹配的范围验证，与全程平均值对账后再核准接入。无证据时保留现有口径。能量、限功、切换卡位与断点年龄均须独立复核。
