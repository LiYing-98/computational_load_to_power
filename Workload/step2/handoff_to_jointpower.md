# 交续6　年度算力业务输入与待配项

**当前结论**　可交业务层复审和接口适配。年度账的结构、整机和卡位时间已独立核算。站点、模板和功率规则仍需续6核定，本阶段没有开展功率联算。

## 1　协议依据与实测范围

本地 JointPower/step1/revision/ 与 Step1 原包 context 交叉核查。原包 jp_annual.md 与本地交接资料同摘要 d73ec32f672e19e43df17c07deb463cb972307f18fd3ea3c5a335c9d899035ab，check_business.py 同摘要 e0f0b410df323f3b9765a4d05e734d0417ccbff1d065e89599a540839999b83a。实际读取程序 jp_io.py 为 3c22fed08fdde72fe838aa627d8e3abb6e9143247954e27f9df72dd369509977。当前本地未找到单独的 handoff_to_workload.md。协议按已落地版本处理，未用后续任务书覆盖现行读取约定。

- 清单采用 JP-annual-1.0、planning、JP-rho-1、synthetic、window_s=900。续6选择实际功率规则并回执，含是否使用 JP-rho-2 及其适用范围。业务侧全程保留连续比例。
- [新 72 小时样例](results/C_crossday/business/manifest.json) 可先跑原结构检查器。5 台主机、3 项作业、3 组、216 条逐组比例、288 个刻钟。原检查器通过。用原样 mixed 演示站点试读新样例，在 site_id 一致性检查处返回 `ValueError: site mismatch site_id`，后续站点、气象和目录检查尚无通过证据。见 [原始回执](audit/C_crossday/jp_reader.json)。保留待配站点标记，不替换成无关演示站点 ID。
- 原包 context 下 mini_2h、day_24h、continuous_72h 的 business 原样通过 check_business.py 及本地 jp_io.read(branch=True)，见 [读取与四组反例](audit/fixtures/fixtures.json)。每套的作业均复得 4,800 台秒、19,200 卡秒。分支读取只证明指定样例可读取。常规单日入口和短样不构成全年联算验证。
- [A](results/A_baseline_2025/business_index.csv)、[B](results/B_leap_2040/business_index.csv)、[四卡配置](results/custom_example/business_index.csv) 分场景给出正式文件行数、字节、摘要与业务版本。全年按块复核等价业务约束，未将全年大表直接装入单日功率入口。检查实现及边界见 [物理验证](docs/physical.md)。

## 2　接入次序

1. 选定一个场景目录。先核对 business_index.csv 的文件名、摘要、business_version，再读 business/manifest.json。按 site_id、facility_id、layout_version、报告首尾与时区核对站点、气象及目录。版本或时间不一致应停下并出具差异。
2. 按 hosts.csv 立装机台账，host_states.csv 覆盖整个报告期。训练与推理池分离。idle、standby、off 是整机状态，不能再叠加闲卡功率。主机实际分池见业务目录上级 inventory.csv。
3. training_jobs.csv 仅交报告期有运行交叠的作业，training_slots.csv 按 job_id 关联到逐机逐卡。保留原提交、启动、结束秒和源布局，物理分配按实际卡位。拒绝、仅排队和年后等待证据查 training/ledger.csv、after_year.csv。
4. inference_groups.csv 载入同质组，inference_slots.csv 按实例定位主机与 0 起卡位。inference_load.csv 按组和时间读取实际执行。每小时的 rho_online_exec、rho_batch_exec 和 rho_exec 保持至下一小时，按组中每个实例均衡使用。传输 0.03 加 0.20 得 0.23，未执行的到达量不进入功率侧。已部署零执行保留 0。需求和未服务量在 inference/组名/hourly.csv。
5. card_states.csv 只记录活动机未参与业务的卡位，与训练、推理卡位合起来覆盖整台机器。B 的 3 个四卡实例占 12 卡，另有 4 张 bare。空闲整机不再列出 8 条闲卡。
6. 按北京时间整秒左闭右开，以真实事件与 900 秒窗口求交。跨日延续原作业、队列、卡位和部署，不重抽周、不改变开始时间、不把作业取整到窗界。日切时读跨界在运项并按交集核算，不在新日重复计整项。复算可对照 audit/场景/physical_quarters.csv、physical_hourly.csv。

## 3　待配与回执

|类别|业务侧现状|续6接入前待核对|
|---|---|---|
|站点和设备|pending_site、pending_facility、清单派生布局版本。A/B 设备属性 unspecified，sockets=1 为占位|真实站点、报告窗、天气、机型、CPU、GPU、路数、冷却、设备状态和功率档案|
|训练|pending_training_实际总卡数，template_source=scenario|按机型、任务类别、并行规模、卡数和时长核对模板。缺项须列明覆盖量和不可用原因，保留原始作业。|
|推理|A/B 均为 G01，artifact、scenario_ref_G01、pending_features_G01，仅在各自场景内唯一|实际服务、部署、参考能力、模型版本、特征、单实例卡数与适用范围。A/B 的卡数不同，不得跨版本共用同名占位键。|
|状态|scenario_unvalidated、pending_bare 或 pending_inactive，详见各场景 binding.json|活动余卡、待机、断电和空闲的可用模型，缺项须显式返回。|

回执请含业务版本、站点与布局版本、实际读取时域及行数、采用的规则版本、目录与模型摘要、已配和待配项、异常位置和影响量。业务输入本身不提供功率或电量，未配项不得视为零。若需修改真实站点参数，另建配置和输出目录，保留本批验收样例。
