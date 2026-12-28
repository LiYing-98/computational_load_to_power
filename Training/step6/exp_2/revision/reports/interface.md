# 训练节点功率规划接口 · 专项修订版

## 运行与返回值

复制本轮 `prototype/` 下四个 Python 文件及 `results/` 中 [frozen](../results/frozen.csv)、[registry](../results/registry.csv)、[rails](../results/rails.csv)、[scale_windows](../results/scale_windows.csv) 四张 CSV，保留两目录的同级关系。Python 3.12 标准库即可。以 PowerShell 在修订根目录运行，命令末尾的单独短横线表示读标准输入。

```powershell
$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
'{"op":"plan","configuration":"SD-01","jobs":10,"budget_W":30000,"duration_s":900,"compare_history":true}' | python -B prototype/run.py -
```

这条请求给出单台已知分项 2711.1915450016315 W、十台 900 秒分项电量 6.77797886250407875 kWh 和等额预算门槛。整机功率和整机电量仍为空。每次输入一个 UTF-8 JSON 对象，输出一份 JSON。正常退出也可能是业务拒绝，请先检查 `status`。

| 状态 | 读取方法 |
|---|---|
| partial | 读取已有分项、候选或预算门槛，跟踪 missing、reason 及警示。空字段和缺字段均不可置零。 |
| scenario | 显式 C 级假设下的条件结果。检查供电曲线支持和时段覆盖。 |
| reject | 输入冲突、非法或超出协议。依据 reason 修正，不作可行性判断。 |
| ok / anomaly | 计量声明完成算术核对或发现负差。未经原始证据核实。 |

真实规划请求必须给 `op=plan`，不得给 synthetic。kind 可为 profile（默认）、schedule、envelope、meter、bias。合成验收另走 `op=trial` 或 `label` 并声明 `synthetic=true`。重复键、非有限数值、将字符串或布尔值当数、将小数当作数量、未知字段均拒绝。功率 W，能量 kWh，时长秒，数量用正整数，比例用小数。保留原始请求字节，按十进制解读。approved 与 verified 恒为 false，实测、精度、正常完工及审批值未填。

## 1　profile 选档

```json
{"op":"plan","gpu_type":"H100","workload":"Stable Diffusion v2","working_cards":8,"jobs":2}
```

这里只列 SD-01。jobs 换成 1 时只列 SD-02。删除 workload 与 jobs 后，保留 SD-01、SD-02、LoRA-02。即便只剩一个候选，也须另行确认配置。候选中的 card_level_if_matched_W 仅在完全匹配时有效，power_is_plan 恒为 false。whole_jobs_if_fully_packed 是给定总卡数下的满配商，不替代 jobs。

| 输入 | 协议与校验 |
|---|---|
| configuration 空缺 | 沿用原最低入口条件，gpu_type、platform、workload_amount 至少提供一项。仅给业务名、卡数、作业数仍缺入口信息。未选档不得传 scenario。 |
| configuration 已给 | 必须匹配九档。选择即声明该任务及完整四卡独占在运条件。显式 workload 矛盾拒绝，即便另有平台越域也先报业务冲突。 |
| workload、platform、gpu_type | 业务全名为 Stable Diffusion v2 或 Llama-2 70B LoRA。平台 Kestrel_EPYC9554x2_H100x4，型号 H100 或 H100 SXM 80GB。型号相同不构成跨平台证据。 |
| installed_per_host、active_per_host、state、exclusive | 适用值依次为 4、4、active、true。已知共享、部分卡、待机或驻留不作满配。工作卡超过实装数拒绝。 |
| jobs 与 working_cards | 给齐时要求总卡数等于 jobs × 每作业台数 × 4。未给 jobs 只核整除可行性。没有总卡数时只应用其余条件。 |
| hardware | 内存分支 K384、K768 或 K1536，须与指定设备组合对应。未给时不自行选取。 |
| workload_amount、workload_unit | 任务量为正，单位随任务量给出。无匹配吞吐，不由任务量反推时长。 |
| duration_s | 外给正占用秒数，只计算该时长，不据此认定完成。 |
| budget_W、reserve_W | 正的同时预算，可另给每台非负交流预留，缺省 0。预留降低限额，不增加耗电。 |
| compare_history | true 时仅 SD-01 有尺度回放，须有预算和明确作业数。缺 jobs 时只报单机，不生成回放。 |

```json
{"op":"plan","configuration":"LoRA-02","working_cards":16}
```

返回 partial。每作业两台，单台 K 为 2627.13537384504027 W。missing 含 jobs，known_source、parameter_ids 与 history_warnings 保留。两台和八台 LoRA 分别 5、6 次全部取消，标记 NO_COMPLETED_RUN。整批 hosts、jobs、known_batch_kW、known_kWh、scenario_batch_kW、scenario_kWh 均为空。另给合法单机情景时仍为 partial，不推定批规模。超出硬件范围时不得使用该档的已知功率。

## 2　条件功率、额度和历史回放

scenario 必填 model 与非空 basis。除 M3 外均声明 cpu_domain 为 `RAPL_top0+2_proxy`。公式以每台为单位。

| 模型 | 其他字段与边界 |
|---|---|
| M3 | B_W 非负，N = G + B。B 已含 CPU 和服务器供电损耗。Rp_cond_W = B − Cp。精确值小于零时在 history_warnings 写入 B_BELOW_CPU_PROXY，保留负号。应回查代理范围、功率边界和时段。 |
| M0 | Rp_W 非负，N = G + Cp + Rp。不能改用完整 CPU 封装的差额。 |
| M1 | a_W、b 均为外给数，N = G + Cp + a + bG。合并差额为负时拒绝，本轮未拟合。 |
| M2 | bridge_W 为给定有符号桥接。负荷选非负 U_W 或 bundle_id 与非负 X_W。后一种从 registry 的 U0 记录取盘和双网卡小计，另给内存分支。负载包含一次桥接。 |

```json
{"op":"plan","configuration":"SD-01","jobs":1,"scenario":{"model":"M3","basis":"仅用于差额核查","B_W":100}}
```

N 为 2569.6296436525395 W，Rp 为 −141.561901349092 W。CPU 不再另加。警示仅说明口径需要复核。

M2 供电二选一。给定固定效率 eta（大于 0 且不超过 1），或给 family（HPE 或 Delta）、count12 与 count54（1 和 2，或 2 和 4）、voltage_V=230、equal_split=true、other_ac_W。逐路把 G 等效至 54 V，把 Cp 与其余直流及桥接量合入 12 V，按各路效率折算后只加一次额外辅助交流。loss_W 仅计转换损耗。曲线外返回 out_of_curve，禁止外推。

```json
{"op":"plan","configuration":"SD-01","jobs":10,"budget_W":30000,"hardware":"K768","duration_s":900,"scenario":{"model":"M2","basis":"假设盘组、桥接及均流","cpu_domain":"RAPL_top0+2_proxy","bridge_W":0,"bundle_id":"K768.S38.idle.typical","X_W":40,"family":"HPE","count12":1,"count54":2,"voltage_V":230,"equal_split":true,"other_ac_W":0}}
```

capacity.max_jobs 按预算除以每项作业占用台数乘单台含预留额度，再向下取整。冻结均分门槛见 frozen_limits，dc_range 限于所给支路与固定投入。非负上限向下取至分瓦，负额度不回填。历史 full 为五次含尾段均值，hour、rolling、q15 为五次各前六小时的 30、105、120 个窗口，all_q 为全部 135 个满刻钟。检查 supported、unknown_windows 和 fit_all。历史电量只计一份支持，滚动窗口不得相加。

## 3　schedule 外给日程

```json
{"op":"plan","kind":"schedule","platform":"Kestrel_EPYC9554x2_H100x4","midnight_date":"2026-12-28","utc_offset_min":480,"start_s":0,"end_s":900,"inventory":["srv1"],"jobs":[{"job":"a","configuration":"SD-01","start_s":0,"end_s":900,"scenario":{"model":"M3","B_W":100,"basis":"条件示例"}}],"deployments":[{"job":"a","host":"srv1","start_s":0,"end_s":900,"state":"active","exclusive":true,"active":[0,1,2,3]}]}
```

- 以上为完整请求。起止值是当地基准日零点起算的累计秒，左闭右开。固定偏移 −720 至 840 分钟，首段起点在基准日内，最长 366 天。grid_s 默认 86400，至少 60 且整除一天。可另给 budget_W、reserve_W、per_host_limit_W，分机限额与预留均要求预算。
- inventory 中的物理机名和 job 标识必须唯一，按完整字符串匹配。先统一同机别名。jobs 内可附 hardware 和 scenario。部署记录逐条指定时间与状态 active、idle、wait、resident 或 unknown。active 槽位取 0 至 3 且不重复。完全重复映射只计一次，同机重叠拒绝。
- 在汇总前逐 host 比较已知内存分支和盘组。K1536 的 S38、S76、S15a、S15b 分开处理。盘活动或网卡压力变化不改变盘组。空档、跨日、配置未知均不清空已有约束。协议不支持同机换装事件。冲突返回 reject 和包含 HARDWARE_CONFLICT、主机、字段、作业及取值的 reason，不给电量、峰值或通过判断。
- 只有映射完整、独占且全卡在运的作业才计入该段。查看 jobs[].warning、moves、slices、days。缺机、部分卡和未分配库存分别保留。known_covered_kWh、scenario_covered_kWh 仅为已覆盖量。scenario_plan_kWh 要求作业全部覆盖，scenario_inventory_kWh 还要求没有库存外空档。within_batch 与 within_per_host 分开判断，覆盖不足不报整体通过，已知完整片段若超限可报 false。

## 4　其他入口

- envelope 只反求分路预算区间。顶层提供 configuration、hardware、jobs、budget_W 和 M2 的逐路参数。可加 reserve_W、bundle_id、bridge_W 与 compare_history。未指定盘组时列互斥候选。无桥接值时求 X+Δ，有桥接值时求非负 X。检查 bounds、no_point_windows、continuous_common 及 options 内分瓦端点。无支持点不能解释成物理不可行。
- meter 的 record 需 N_W、G_W 和 proof。proof 需 node_boundary=ac_inlet、quantity=active_power 及 all_inlets、all_cards、same_host、same_window 四项真值。可另给 C_W 和 C_domain（package 或 proxy），代理需在顶层给 proxy_id。仅做声明核算，负差保留。
- bias 提供 hosts、signed_error_W 和单台 hours 或合计 occupied_node_s 二选一，年度按至多 8784 小时检查。年度偏差 MWh = 单台同向偏差 W × 实占节点秒 / 3,600,000,000。平均绝对误差不能给出偏差方向。

[程序入口](../prototype/run.py) · [独立调用与边界检查](../tests/extra.md) · [历史请求复验](../tests/after/replay145.csv)
