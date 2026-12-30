# 后续年度联算交接说明

本轮只检查字段和人工短例。尚未把续7的 C、A、B 输入接入全中心求解，也没有产生年度结果。以下工作须经复审和新阶段授权后进行。

## 从业务清单到后端

字段依据 Workload/step2/handoff_to_jointpower.md 与 results/C_crossday/business 的实际表头。业务侧只提供已执行区间。原始 JP-annual-1.0、planning、JP-rho-1 随 schedule.meta 保存。运行规则在结果中另记 JP-1.2、S8R2.1、raw_ratio_v2、cooling21/2.1.2。工作流与调用示例见 [后端契约](contracts/api.md) 及 [README](README.md)。

| 交接文件 | 内部位置与操作 | 仍需核定 |
|---|---|---|
| business_index.csv | 场景目录先核文件名、摘要、业务版本，再读 business/ | 场景、块序、报告期切块与原始索引留存 |
| manifest.json | schedule.meta 及 start/end，逐一核 site_id、facility_id、layout_version、timezone、window_s | pending_site、pending_facility 不可用 Demo 冒名替换。配置与业务派生副本须明确版本关系 |
| hosts.csv | host_id → config.hosts，hardware_id、gpu_model、installed_gpus→cards、cpu_model、sockets→cpu_tdps_W 长度、cooling、power_profile_id→profile | unspecified 与占位 1 路均待核，补 GPU 型号和 TDP、各卡限值、CPU 实际路数与每路额定值、整机状态档案 |
| host_states.csv | host_id、start、end、state、source → states | 整机 idle/standby/off 每时刻覆盖，状态值及来源另配 |
| training_jobs.csv | job_id、submit、start、end、allocated_gpus→N，保留 source_nodes、source_gpus_per_node、sampled_duration_s | pending_training_* 要另配 SD、LoRA 或有依据的通用情景、源/目标额定值、迁移和 Rp；严禁修改实际时长 |
| training_slots.csv | 按 job_id 的 start/end 求有效卡位集，每个分配区间附 slots；actual_start/end 保留原作业首尾，映射至独立物理绑定 | 每段校核总卡数，跨日保持作业号和年龄 |
| inference_groups.csv | group_id → deployments，保留 deployment_id、service_id、pool_mode、instances、cards_per_instance、起止和原始特征键 | 按场景和版本解除 pending_features，提供事前参考特征、独立 L 与 B。不同版本 G01 不可共用配置 |
| inference_slots.csv | 按 group_id、instance_id 组织 [host_id,slot]，在 loads 中引用，核对配置的 bindings | 0 起编号。跨机需实物同型同限或带来源的逐卡权重 |
| inference_load.csv | start + duration_s → end，rho_online_exec、rho_batch_exec、rho_exec 原精度与 fraction 单位，按组均衡 | 共享按总量一次，独立实例分别算；到达、排队、超时及未服务量留在业务侧 |
| card_states.csv | host_id、slot、start、end、state、power_key → bare 和各状态 W | pending_bare 或 pending_inactive 缺档不能写零。仅记录活动机非运行卡 |

配套站点应包含实际网络、存储、机架管理设备数量与光模块口径，双供电链效率，辅助功率与照明热量边界，围护结构、惯性、初始温度、此前供冷状态、冷源设备与运行策略、逐段气象和控制。对齐气象时钟与覆盖率。无状态时先定位最早缺秒，从上个可信断点恢复。开机耗电、室温合规和供冷能力分别验收。

## 连续状态与复现

从仓库根目录，使用已配权重环境。以下示例使用本轮跨午夜人工例。后段执行安排保存原业务起止，报告期从断点开始。

~~~python
from JointPower.step1.revision_1_2.cli import load_case
from JointPower.step1.revision_1_2.src.backend import simulate_period, resume_simulation
from pathlib import Path
import json
n = Path("JointPower/step1/revision_1_2")
a = load_case(n/"cases/midnight.json")
b = load_case(n/"evidence/joint/midnight/tail.json")
a["schedule"]["end"] = b["schedule"]["start"]
first = simulate_period(**a)
continued = resume_simulation(json.loads(json.dumps(first["checkpoint"])), **b)
print(continued["summary"]["center_kWh"])
~~~

本版本断点保留 thermal 原生字段与 _origin、time、signature、running、history、partial 和 checksum。签名覆盖配置、业务元数据、代码和模型登记。期间历史按压缩分段存储，续算再次核对相邻时钟和未完窗。后续大规模应用应先验证流式存储、时间索引、跨块调度变化与版本一致性，避免对每段重扫年度表。

## 后续验收次序

1. 先为 C 跨日的 5 台四卡服务器补齐真实站点、状态、部署和模板映射，核对 5、6、3 卡分配及每一秒状态。资料齐备后才进入 72 小时连续联算、断点复跑和异常演练。
2. 再验证 A 平年 8,760 小时与 B 闰年 8,784 小时。对照业务卡时、台时与每个报告窗，分开列出缺项、档位、硬件迁移、限功、热不可续及温控不合规。任务书提示 A 中超 64 卡作业约占训练卡时 90.76%，此比例仅作下一阶段风险提示，不能当作本轮重算结论。
3. 规划采用前补齐真实机内交流与组件同步计量、作业模板、限制策略和设施实测。单独验证 0% 常驻、B 高端、训练大作业与目标机迁移误差。仅有接口参考与合成复算时保留工程情景标签。

