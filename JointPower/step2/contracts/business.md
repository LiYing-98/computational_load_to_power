# 续7业务接入、物理复核与逐槽查账

本阶段读取续7已经排定的执行事实。源业务为合成情景，站点与设备为规划映射。下列对账衡量接口、计量及实现的一致性，不评估现场功率精度。

## 接入顺序

1. 在仓库根目录指定完整的 `Workload/step2/results/<scenario_id>`。原件完整时使用原件。只读核对 `business_index.csv`、`binding.json`、`inventory.csv` 与 `business/` 九个文件。如果有原交付 `files.csv`，同时核对这十二件的字节数及 SHA-256。读入支持带或不带 BOM 的 UTF-8。摘要区分编码、换行和表头差异。清单的场景、业务身份、时区、窗口、版本及总时长参与后续绑定。目录名允许在独立工作副本中改变，审签脚本要求原场景名称。
2. 用 `src.business.load(source, cache=None)` 取得只读使用的业务对象。大表按主机编号字典序、主机内按时间顺序。作业从每台的实际卡位反向归集，保留原始表头之后首条为 1 的行号。登记关系由物理槽位建立。执行行依据作业时段或同质组执行表分别展开。核对装机清单、资源池、提交与运行时刻、原始任务规模、部署与物理实例宽度。主机状态连续覆盖，活动机必须至少有一项业务。逐机核对状态匹配、无并发训练作业和每卡唯一占用。无余卡且卡秒已闭合的整机按物理区间无交叠和全部状态覆盖证明，其他主机另扫卡位端点，先释放后分配。
3. 用 `src.bridge.data(config, source=None, cache=None)` 读取工程映射。返回业务对象、主机与站点及推理部署配置、硬件档案和综合配置。配置若换到另一业务样本，需相应核定场景号、原业务和布局版本、站点规模、占位与显式资料、部署及设备。G01 在不同业务版本中含义独立。原样站点标识留在业务原件与绑定回执。
4. 用 `src.bridge.section(b,C,P,start,end)` 装配短窗。时刻用北京时间带时区 ISO 整秒串，或相对于报告起点的整秒数。作业及分配、主机状态、推理负荷、余卡行保留原始起止。只选与短窗相交的行，时段计量时裁交集。若经 Step1 原入口做断点续算，应先登记完整时域，再只改变报告起止，重交原前缀和已经承诺的分配。年度驱动独立采用 JP2-state-1 并核定整个业务输入指纹。
5. `audit/business/<scenario_id>/sealed.json` 标识业务导出封存点。另起的 `tests/business_recheck.py` 只在此之后读取上游 `training/ledger.csv`、`after_year.csv`、推理排队旁证、`summary.json` 与 `audit/<scenario_id>/physical_*.csv`、`physical_summary.json`。原件、年度功率、独立核算不共用答案表。该脚本从报告期内交叠的原始作业和逐行槽位重新计算台秒、卡秒。秒数严格相等。

## 输入字段及去向

|业务表|关键字段和映射|错误处置或限制|
|---|---|---|
|hosts|host_id 与 inventory 同名行联结。installed_gpus、hardware_id、gpu_model、cpu_model、sockets、cooling、power_profile_id 进入档案核定|明确属性冲突拒绝。A/B 的路数占位需要单独映射|
|host_states|host_id、start、end、state、source 进入 schedule.states。年度时序按状态端点增减台数|全机闲置、待机、关闭只计整机|
|training_jobs|保留 job_id、submit、原始 start/end、template_id、template_source、allocated_gpus、source_nodes、source_gpus_per_node、sampled_duration_s。全局 N 取 allocated_gpus|来源布局仅核对任务总规模。年龄取本段起点减实际开工时刻|
|training_slots|原作业时段核对后按 job_id 关联 host_id 和 slot，同时登记 job/标识与执行槽位|本批分配固定至原作业结束。作业内换卡的派生试验另走 Step1 分段入口|
|inference_groups|部署、服务、池型、模型及参考与特征键、实例数、单实例卡数、部署区间|本批适配范围为部署覆盖完整报告期、实例固定在一台。保留 Step1 跨机入口|
|inference_slots|group_id、instance_id、host_id、零起 slot 映射到部署列表、instance/标识与实际执行实例卡位|实例键在业务版本内唯一。共机按物理主机只取一次非 GPU|
|inference_load|三列 rho 以源十进制字符串和 fraction 传递至 Step1 的 schema.ratio。每小时先核执行量严格守恒，再对同组每个实例复用同一比例|完整小时且连续覆盖。专池不允许另一分项非零，驻留零执行仍需预测|
|card_states|原始 host_id、slot、start、end、state、power_key 保留在余卡表。年度路径按 bare 与 inactive 分类计量|整机态期间另报余卡会破坏互斥，必须拒绝。允许只有表头|

## 业务索引与物理证据

- `b.events()` 依相对秒递增，给出该时刻离开、进入的作业 ID 和切换后计数。training、inference、idle、standby、off 为主机数，train_gpu、infer_gpu、bare、inactive、whole_gpu 为卡数。推理卡数按驻留计。第一项为起点，期末边界不会产生额外一段。天气、小时、刻钟及额外切点由外层合并。
- `b.state(t)` 返回活动作业集合和当时计数。`b.host_trace(t,host_id)` 给出对应设备状态、来源行和各槽归属。`b.job_trace(job_id)` 给出作业、实配卡位和逐卡源行。`b.bare(t)` 给出全部活动余卡。`b.instances[group_id][instance_id]` 和 `b.loads[group_id][hour_index]` 可追溯部署与执行比例。报告区间左闭右开。
- 本机缓存只记录经验证的输入。每次打开均重核原始文件及缓存字节，身份含源文件联合摘要、索引格式、字节序和数组宽度。无 pickle 载入和历史预测。缓存目录应为本地受控工作区。复审可给空目录或省略缓存。年度压缩入口针对整小时报告期、静态同质部署和本批固定槽位协议。紧凑编码支持至多 65,535 台和每台至多 65,535 槽。主机状态使用 32 位无符号相对秒，槽位原始行号使用 32 位无符号索引。非本接口格式应另行适配，不能以截断、改写占用或重排业务强行接入。
- 目录 `audit/business/<scenario_id>/` 的 `input.json` 给出交接版本、原件校验及实测耗时。时间以秒计，内存为该预检子进程 Windows 峰值工作集，含索引和导出。C 为热缓存读取，其他三套为冷构建。该时间和年度引擎从已核定索引起算的时间分列，不能重复累加。
- `hosts.csv` 给出设备及各状态时间，host_index 自 0 起。`quarter.csv` 给出全部物理计数积分，状态后缀 _s 的单位为台秒或卡秒。`bare.csv` 保留余卡状态，`instances.csv` 和 `loads.csv` 给出推理绑定及原比例。`job_placement.csv.gz` 保留作业原行并加上实占台数和 slot_runs。每一项按 `host_index:十六进制槽位掩码:首条原始分配行号` 编码，多项以竖线分隔。最低位对应卡槽 0，升序遍历置位即还原本项连续的源行，顺序中断时另起一项。行号从表头之后的第 1 行开始。独立核算逐行对照原表并拒绝重复行号。
- `verification.json` 给出业务全年复核，`excluded.csv` 列出拒绝和期末未开工作业。A 的训练台账还含报告起点前已结束的预热作业，单独统计并核对报告期台卡秒均为零。`metered_scope.json` 以实际功率报告期重新求交，逐项核实运行年龄、期末剩余秒、卡秒及计入电量的作业集合。D 的全年业务审核和前三天功率计量应分别读取。`queue.json` 从原始训练台账逐个核回报告首尾的在运与排队作业。A 年末 22 项在运余 570,445,280 卡秒，147 项尚未开工余 257,971,888 卡秒，合计 828,417,168 卡秒，与续7 期末剩余工作量一致。两部分均不计入当年运行电量。
- 本地原件齐全。另据固定提交中的 [续7复审说明](https://github.com/LiYing-98/computational_load_to_power/blob/365d556ec61b6a7837ee5271065ff60e400c22e9/Workload/step2/review/README.md) 查阅 [分卷表](https://github.com/LiYing-98/computational_load_to_power/blob/365d556ec61b6a7837ee5271065ff60e400c22e9/Workload/step2/review/parts.csv)。同一分卷表保存于 `audit/business/parts.csv`。按卷大小从本地完整原件逐块读出，在内存中加回各卷表头，逐卷校验起止行及 SHA-256。共 130 卷，未下载远端大表。小样依原 C 槽位构造三个片段，实测还原并核查缺块、重卷、错序、混表、截断和摘要错误。只有分卷时优先在独立仓库副本内按续7原程序恢复。也可用 `src.business.restore_parts(base,rows,expected,out)`，其中 base 为副本的 Workload/step2，rows 取一张表的分卷原顺序，expected 是同表 business_index.csv 行，out 限于当前 Step2/local 内不存在的工作副本文件。若原件存在但摘要不符，应先定位差异。
- `audit/business/negative.json` 与 `development.json` 列明反例和开发差异。训练槽表首行重复表头会在首次物理覆盖核查处拒绝并指出主机、目标时刻与缺口，报错未细分为重复表头。推理负荷表相同问题在解析阶段直接按重复表头拒绝。

## 服务器加速路径抽验

抽样标准保存于 `tests/expand_rules.json`。A、B 的首尾、二月底、三月初、四月与七月代表日、非整刻钟事件、刻钟峰谷按固定规则确定，A 增补同口径前五峰。相同时刻合并成一个样窗。C 复查首窗、两个秒级切点和零执行，D 复查首窗和首个非对齐业务事件。全站逐段、逐主机、逐活动槽展开。

每个样窗使用原始工件、绑定和全部实际在运集合。Step1 的 schema.frame 核实登记及执行一致。GPU 每段每同质组实调一次 gpu.predict，再按每一实例的真实卡位调用 gpu.meter_cards，独立校核均值及逐卡最小值。训练逐段将完整在运行作业、N、年龄、原分配交给 train.predict。依据 schema.profile 对每台机器计入一次适用的非 GPU 功率，闲置机按整机档案一次计量。将主机加总和独立分项加总相核，再与封存的年度事件和刻钟结果相核。此试验独立于年度聚合程序。制冷与入口的同热前态重放另见设施证据。

`audit/expand/<代号>/` 存有样窗规则、专业调用、逐实例归属摘要、逐卡功率、逐台分项与对账。文件 slots.csv.gz 仅含活动主机卡位，单位 W，整机态的卡不人为分摊。hosts.csv.gz 含全部主机，非适用计量分支记 0。training.csv.gz 的年龄单位为秒，ref_W 为单卡，used_W 为作业合计。inference.csv.gz 的 ref_W 为单实例，三列 rho 为原始字符串。expanded.json 的功率单位为 kW。verification.json 按量纲列出最大差异及首次位置。入口电量字段仅定位对应业务峰值，分项验证边界在服务器交流侧。

## 复跑示例

从仓库根目录使用既有受信环境。以下示例假定年度原版结果已经封存，写入一个新的本地验证目录。

~~~powershell
$py='step4/.venv/Scripts/python.exe'
$n='JointPower/step2'
$run="$n/local/business/recheck_new"
& $py -B -X utf8 "$n/tests/business_index.py" --out "$run/business" --cache "$run/cache"
& $py -I -S -B -X utf8 "$n/tests/business_recheck.py" --out "$run/business"
& $py -I -S -B -X utf8 "$n/tests/business_queue.py" --out "$run/business"
& $py -B -X utf8 "$n/tests/business_negative.py" --out "$run/business"
& $py -I -S -B -X utf8 "$n/tests/business_scope.py" --business "$run/business"
& $py -B -X utf8 "$n/tests/expand.py" --out "$run/expand" --cache "$run/cache"
& $py -I -S -B -X utf8 "$n/tests/business_offline.py" --audit "$run"
~~~

只读复核已交付包时仅需 `python -I -S -B -X utf8 JointPower/step2/tests/business_offline.py`。该命令不加载专业工件、不访问原始大表。它从掩码、原始时段及专业回执重建卡位覆盖和时间账，核查样窗的逐槽、逐台、分项和刻钟电量。原始 CSV 的逐字节一致性由带原件的实调审签另证。
