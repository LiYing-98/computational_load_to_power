# 场景参数字典

从 [template.json](../configs/template.json) 复制一份修改。配置文件采用 UTF-8 JSON，不接受注释、重复字段、非有限数或用 true 代替 1。比例填小数。带「必」的字段由使用者明确填写，除协议常量外，模板和 A/B/C 中的数值仅供试算。空池、空队列、空数组和数值零各有含义。缺字段不从验收场景补值。顶层及各主要配置组拒绝未知字段。

**生效顺序**　运行参数指定输入包及输出目录，配置决定业务。逐机场景属性优先于共用规格，显式服务和站点键优先于派生占位键。接入前由研究负责人提供有依据的经验参数。原配置副本见 requested.json，组键等补全后见 effective.json，实际主机及卡位见 inventory.csv、placement.csv。时期、实际输入摘要、随机键、布局版本见 run.json，交付键见 binding.json、business/manifest.json。命令行 --out 优先于 output，以实际输出目录为准。业务版本由规范化配置、输入摘要、时长和程序版本标识派生，代码文件另存交付摘要。

## 场景层

|字段|来源、单位、条件和实际处理|
|---|---|
|scenario_id 必|用户指定唯一标识。ID 采用文字、数字、点、横杠或下划线，禁末尾点和 Windows 设备名。配置变化时建议换 ID 和目录。|
|year、timezone 必|公历整数年 2 至 9998，业务时间统一 Asia/Shanghai，按固定 +08:00 整秒计算。必须能表示前史和延算时间，避免选择日历极值。T 由年初至次年初推导，协议为左闭右开。|
|purpose|建议生产情景填 user_scenario。仅验证用 verification_only 可省略处理器路数并允许 --test-hours 截短，截短从元旦开始，必须在当年内。|
|sources.seren、sources.burst 必|相对 Step1 原执行包的文件路径，或绝对路径。--bundle 只更改路径根。同格式替换，字段、量纲和有效性详见 [训练](training.md) 与 [推理](inference.md)。程序不向源文件写入任何数据。|
|output|可选，默认 results/场景编号。限定 Step2 下 results 或 scratch 的子目录。既有目录须和本次文件逐摘要一致，否则中止并要求新目录。|
|site_id、facility_id、layout_version|由站点与续6共同给定。未提供时为 pending_site、pending_facility 及按清单与卡位表摘要推导的布局版本。仅为结构联调。|

## 设备池 inventory 必

|字段|来源、单位、条件和实际处理|
|---|---|
|mode 必|direct 或 it_budget，三种给法仅选其一。主机总数须大于零。训练池要求硬件同质。设备数和卡位均为整数。|
|training_hosts、inference_hosts|direct 按台数时两者必填非负整数，配合共用规格生成 T、I 前缀和七位数字序号。禁止同时提供 hosts 或预算。|
|hosts|direct 清单方式必填逐机数组，见 C72。每行 host_id、pool 必填，池名为 training 或 inference。ID 忽略大小写不得重复。installed_gpus 为正整数卡数，其他可覆盖字段为 hardware_id、gpu_model、cpu_model、sockets、cooling、power_profile_id。未填使用共用规格。|
|it_capacity_mw、nodes_per_SU、node_capacity_kw|it_budget 三者必填，顺次为 IT 预算 MW 正数、单元台数正整数、单机设计 kW 正数。由规划方案提供。|
|public_it_peak_kva、public_it_power_factor、training_share|it_budget 另三项必填，每单元公共 IT 峰值 kVA 非负，功率因数大于 0 且不大于 1，训练设备比例在 [0,1]。拒绝运行值字段。按 [勘误](step1_errata.md) 的公式取整。推理用余额，不另输入占比。|

## 共用设备和状态 synthetic_layout 必

|字段|来源、单位、条件和实际处理|
|---|---|
|installed_gpus_per_host 必|默认每机装卡数，正整数，逐机可覆盖。训练按目标实际装卡向上取整。|
|hardware_id、gpu_model、cpu_model、cooling、power_profile_id|设备表与状态目录的标识，字符串。缺失用 unspecified 记录未知，禁止作为已验证的功率参数使用。|
|sockets|每台处理器路数，正整数，用户场景在共用或逐机处必填。验证包未给时 1 仅作正整数占位，run.json 标记。|
|idle_host_state、unused_slot_state 必|用户明确闲机为 idle、standby 或 off。运行机器余卡为 bare、resident 或 inactive。整机空闲时无余卡行。|
|unused_power_key|可选，余卡状态绑定键，缺省 pending_加状态名。|
|allocation_order、power_binding 必|本版约束分别为 ascending_host_then_slot、scenario_unvalidated。按 ID 字典序及 0 起卡位分配。待配标志不得替换为已验证。|

## 训练 training 必

|字段|来源、单位、条件和实际处理|
|---|---|
|target_mode 必|submitted_node_hours 对应必填 target_node_hours（台时，非负），submitted_node_time_fraction 对应必填 target_fraction（训练池全年台时的 0 至 1）。两值禁止并存。正目标须有训练主机及正抽取权重。|
|training_seed、period_keys、offsets_in_target_year_lengths 必|用户非负整数种子，至少一个不重复的非负整数键，前史偏移为同长度的连续整数数组，末项 0。前史数为键数减 1，各段沿用目标日历权重。|
|month_factors 必|1 至 12 月依次给 12 个非负系数，调节提交时间的相对权重。零权重月可以执行已提交作业。|
|initial_state_at_first_period 必|empty 或 running、queued 两个数组。job_id、submit、runtime_s、gpu_num、source_nodes、source_gpus_per_node 均需保留，运行中另填 start、hosts。时间相对首段零点，单位秒。原时长、设备及可选派生字段见 [续算约束](training.md)。|
|scheduler、gpu_count_policy、whole_host_exclusive 必|本版固定 strict_fifo、preserve_total_cards、true。保留卡数、独占整机，无回填。排程推导实际启动、等待、执行与结转。|

## 推理 inference 必

|字段|来源、单位、条件和实际处理|
|---|---|
|inference_seed、normalization、month_factors 必|独立非负整数种子，固定 each_complete_source_week_before_crop，12 个非负月系数仅乘在线形状。按组序推进随机流。|
|groups 必|下列为每组参数。无部署传空数组。不同参考能力须分组，主机可承载多个实例，每个实例必须在一台机器上。|
|group_id、instances、cards_per_instance 必|唯一组 ID、正整数实例数和每实例正整数卡数。组小时能力为实例数乘 1 小时。部署无足够同质卡位即拒绝。|
|instance_hosts、gpu_model|可选，按实例给等长的推理机 ID 列表，允许同机重复但卡位不同。按 gpu_model 筛选卡型。省略时依次在同规格主机寻找空位，不做组合优化。|
|deployment_id、service_id|由部署和服务目录提供。缺省为 deploy_、service_ 拼接组名。|
|model_path、ref_id、features_key|默认 artifact 路径，指定 ref_id 时须同时给特征键。未给时派生 scenario_ref_ 和 pending_features_ 加组名。frozen 路径须给真实参考 ID，特征键留空。路径名称不代表已经匹配或冻结。|
|pool_mode、alpha 必|shared 共享，online_only 要求关闭批量且无积压，batch_only 须令 alpha 为 0。alpha 为非负峰值系数，可超过 1，超出能力的在线到达另计未服务。|
|batch_enabled、beta、batch_deadline_hours、reserve_fraction 必|布尔开关，非负每小时批量到达比例，正整数期限小时，预留比例 [0,1] 仅限制批量。关闭时 beta 为 0，已有积压按原期限处理。|
|initial_batch_cohorts 必|空数组或逐批初态，arrival 为早于起点的北京时间整点，remaining_instance_h 为剩余等效满负荷实例小时。保留到达时间和精确余量，详见 [逐窗规则](inference.md)。|

同一设备比例、训练提交比例、实际占用率、推理需求比例和执行比例有各自的分母。模板中的经验参数没有推荐效力。修改设备时需联动检查部署量、卡数、绑定和期初状态。替换输入后按新样本计算，不得套用 A/B 数值参照。
