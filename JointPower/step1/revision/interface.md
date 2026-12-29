# R1b 单日规划接口与数据字典

与 [JP-annual-1.0 原文](sources/kit/续6致续7_JointPower年度联算接口说明_v1.0.md) 配套。完整输入样本见 [cases/mixed](cases/mixed/)，新特征见 [cases/artifact](cases/artifact/)，推理剩余项借用见 [cases/borrowed](cases/borrowed/)，同机多推理、独立批量及待机见 [cases/unloaded](cases/unloaded/)。任务与布局均由输入方给定。Python 接口 `planning.run(folder, out, branch=False, root=ROOT)` 返回汇总字典，输出到新目录。branch=True 只做输入与推理验证。

## 输入

UTF-8，CSV 可有 BOM。ID 按字符串，保留前导零。北京时间 +08:00，整秒、左闭右开，报告期对齐自然刻钟且不得越过起始日的下一个零点。日内不整小时起止可汇总残段，完整小时峰值只在两端对齐时报告。每个目录一个场景，跨日业务只在 `--inference-only` 用于原小样输入和推理验证。业务目录附加文件可保留，全部纳入输入摘要。队列、到达率、超期量及历史周留在调度侧，通过 business_version 关联，功率端不修改。

|文件|主键、单位及用途|
|---|---|
|business/manifest.json|schema_version=JP-annual-1.0，mode=planning，policy_version=JP-rho-1。scenario_id、site_id、facility_id、layout_version、business_version 标识版本和实体。start、end、timezone、window_s=900、source、resolution_note 记录时界、来源和原始粒度。|
|hosts.csv|host_id 唯一。hardware_id、gpu_model、installed_gpus、cpu_model、sockets、cooling、power_profile_id 按物理主机登记。规划要求 air，CPU 未知可显式 unspecified 且须提供情景功率。|
|inference_groups.csv|group_id，deployment_id，service_id，pool_mode，model_path，ref_id，features_key，instances，cards_per_instance，start，end。固定同质、同分母、均衡实例组。部署变更另起组号。|
|inference_slots.csv|group_id、instance_id、host_id、slot。实例独占同机卡位，槽号从 0 开始，按组有效期占用。|
|inference_load.csv|每组每段 start、duration_s 与 rho_online_exec、rho_batch_exec、rho_exec。三个有限十进制数在 [0,1]，合计差至多 1e-12，零和满载严格一致。保持原始字符串，调用按双精度，不按发布点取档。|
|training_jobs.csv|job_id、template_id、template_source、submit、start、end、allocated_gpus、source_nodes、source_gpus_per_node、sampled_duration_s。仅接收已排定且完整落在报告期的作业，来源三项可空。外部起止决定计时。|
|training_slots.csv|job_id、host_id、slot、start、end。按每段实际唯一占用校验总卡数和每机参与数。无作业时两表均只留原表头。|
|host_states.csv|host_id、start、end、state、source。逐机无空档，状态取 inference、training、idle、standby 或 off。机内已用卡与未用卡须覆盖全部槽位。首版不支持同机同时训推、同时多训练作业和动态变配。|
|card_states.csv|host_id、slot、start、end、state、power_key。运行机剩余卡按 bare、resident、inactive 逐卡计。无剩余可省略。完全卸载后整机无任务应转整机状态并给据，不生成零需求行。|
|site/site.json|与清单的站点、设施、布局同键。见示例初态 T_C 和 Q_prev_kW、DX_DAY_V1 配置路径、控制模式、热区、共享模板、其他辅助功率及两支路效率。|
|site/weather.csv|start、duration_s、T_out_C、solar_W_m2、source。气温 ℃、辐照 W/m²。缺段或域外不截断，热状态失效后不得自行恢复。|
|site/power_catalog.json|原基准 model_commit 须为 9945bdfded764e3910944d83623a4272ef364c8f。实调仍按具体文件和版本摘要判定。profiles、templates、features、card_profiles 及可选 batch_transfer 的字段见下文。|

原检查器 `sources/kit/checks/check_business.py` 执行整机互斥、物理槽位、作业时轴与三比例结构核验。`jp_io.py` 追加站点版本、状态来源、同一部署一致性、边界精度和参数检查。附加的场景、站点或版本字段与清单矛盾时拒绝。结构通过不能保证部署有模型支持。

### 配置与调用

- `frozen` 需已登记的参考键，features_key 留空。`artifact` 需新参考键，不能冒用 P 加纯数字历史编号。把 26 列完整事前特征放在 features[features_key]。原契约中匹配精度峰值字段允许显式 null。空模板中的其余 25 个必填值清单见 empty_features/model_inventory.json。新键经 Step8 L1 与 B3 实调，失败时保留原因、已知组与其他可算分项。
- shared 组按原始执行量之和调用。online_only 和 batch_only 的另一分量必须为 0。专用批量须独立 deployment_id，batch_transfer[deployment_id] 给在线曲线迁移依据。推理 profiles 包含 C_W、R_W、basis。裸卡配置 card_profiles[power_key] 填 state、gpu_model、W、basis。各机空闲或待机使用 idle_kW、idle_source 或 standby_kW、standby_source。明确 off 计零。
- 训练按 templates 选择原平台 configuration 和 task_gpus，限定 Kestrel 双路 EPYC9554、每机 4 张 H100、原档全卡独占。外部抽样规模、实装、实际分配、时变逐机占用分开校验。无原生支持的迁移拒绝。不同作业可并行在不同机器，同一作业的 M0 在运差额须统一。
- `residual_mode=replace_Rp`。直接给 Rp_W 或选 borrow_profile，二者互斥。rp_source、rp_grade、rp_boundary、rp_state 见 [训练与设施说明](site_evidence/README.md)。缺乏匹配依据只能作为 sensitivity，不叠加空闲、旧差额或另一套 R。
- 历史严格模式继续使用 `r1a/study.py` 及原数据。旧版 infer_gpu_kW 包含非运行卡。规划入口将其拆成 infer_gpu_kW 与 nonrun_gpu_kW。旧 train_kW 包含在运及空闲，新表分别输出 train_gpu、train_cp、train_rp 和整站 idle。旧 E7 不并入站点电量。

## 输出

|文件|解读|
|---|---|
|inference_trace.csv|每个原执行段一行。保留三个比例、模型、版本、部署、原始状态及原因、规划方法、左右锚点与参考、请求摘要、迁移状态。original_group_W 与 planning_group_W 均为每实例卡组合计。group_gpu_kW 为实例数乘卡组合计再除 1,000。|
|同表业务量|capacity_instance_h = n × 秒 / 3,600。executed_instance_h 与 remaining_instance_h 分别乘原综合比例和余量。remaining_fraction 是 1 减原综合比例。各组以各自参考吞吐为分母，不能跨异构组当作相同任务量。|
|method_coverage.csv|每组七种方法。rows 为业务段数，seconds 为组秒，instance_s 为实例秒。组内 time_share 按组有效期，__all__ 按实例秒，跨组 seconds 可超过日长。电量份额以已知运行 GPU 电量为分母。缺失有行时电量空，没有该方法时行数为零。|
|training_trace.csv|逐作业、逐主机、逐事件记录年龄、实装和在运卡、源规模、G_W、Cp_W、Rp_W、N_W、借用依据和分项电量。空任务时仅表头。|
|segments.csv|每个负荷、状态、气象、训练事件或自然刻钟边界切段。保存完整分项功率、已知组小计、冷量、热负荷、初末室温、前次制冷量、热状态、已知秒数。|
|windows_15min.csv、hourly.csv|键为 scenario_id、site_id、start、duration_s。每项给 kW、kWh、valid_s、missing_s 和 known_*_kWh。窗口缺失则完整功率与电量为空。已知量按本项可算时间累计，没有可算秒时留空。active_train_host_s、active_train_gpu_s 为台秒和卡秒。|
|summary.json|日电量、完整与已知时间、已知整窗峰值、所有并列起点、入口与 IT 的完整电量比、负荷率和热末态。峰窗绝差容差 1e-8 kW。任一入口缺口使完整总量、峰值、负荷率及 PUE 留空。|
|issues.json、rejection.json|区别可继续的缺口与结构拒绝。训练原提示保留并注明由哪类整机状态核销。抛出输入异常后须改用新输出目录。|
|run_manifest.json、model_inventory.json|输入、代码、站点模块、配置与权重摘要。注册清单包括非选中分支，实际调用以请求与响应记录为准。进程内共享模型加载，session 的 sources 可能包括同批前面已加载分支。|
|raw_inference/、raw_training.json、raw_site.json|原始模型证据。Node 请求与 SHA 可联接，锚点候选和实际复核值分列。训练请求、响应、逐机记录和参数版本单列。设施逐段保留状态传递及 PSD 输入。|

分项前缀依次为 `infer_gpu、infer_cpu、infer_residual、train_gpu、train_cp、train_rp、nonrun_gpu、idle、server、shared、it、cooling、other_aux、supply_loss、center`。前八项之和等于 server，server 加 shared 得 it，it 加 cooling、other_aux 和 supply_loss 得 center。所有输出 formal=false。若仅运行推理分支，不生成整站表。
