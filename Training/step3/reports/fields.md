# 字段字典与复核路径

本文件说明核心表的统计定义。每张表的完整列名、记录数、实际缺项及对应模板见 [tables.csv](tables.csv)。[研究判断索引](index.csv)提供定位键。入口程序均接受仓库根 `--repo` 和输出根 `--out`，总调度见 [README](../README.md)。

## 通用口径

- `source + run_id + domain` 区分来源、原作业或导出、测点。S01 的 `node4_mean` 为所有节点 GPU 之和除节点数 n，整组功率与电量乘 n。X04 的 `export4` 为同导出时钟四卡功率之和，未证实节点拓扑。二者的 mean_W 均在有效时间内计算，非日历负荷。主分母仅 full 和 PASS_MAIN，PASS_LIMITED 不参与模型比较。辅助域见 [逐件入口](../results/auxiliary.csv)，row 为外表含表头从 1 开始的记录行，引用表给出资格、端口和排除原因。
- 所有时间以秒为基本单位，相对作业观测起点左闭右开，UTC+08 仅用于本次执行时间。采样间隔不等于传感器刷新。W 为瓦，电量 kWh = Σ W×有效秒 / 3600000。零只表示计数确为零或按定义算出零。空值表示不适用、未报告、无对应周期、无可用同域证据或不支持该尺度。空的原因结合 quality、limits、reason、feasible、分支定义、[不可算性](../results/applicability.csv)与[覆盖](../results/coverage.csv)判断。任何未计量部分均不作零功率。
- 先读 [protocol](../audit/protocol.md) 与 [changes](../audit/changes.md)。A 同窗，B 前半锁定、后半计分，C 事前依赖。S01 仅主域四卡参与曲线评分。若已知 n 不随时间变，同一作业整组 W 与 kWh 型偏差可乘 n，时间参数不乘。X04 历史导出原点只在本次导出内对齐，外推至绝对电网时刻需实际启动锚点。

## P00–P03 测量与形态

| 表 | 键与字段解释 |
|---|---|
| runs、channels | 作业加通道序号。cards 为参与 GPU 数，basis 说明采样层级，interval 类字段见 median_s、p95_s、max_s，duplicate_read 为连续同值比例，bad_intervals 是不合格间隔。card_cv 为各卡变异系数均值，group_cv 为同时组合后变异系数，sd_ratio 为组标准差除各卡标准差之和。peak_W 为有效段插值端点最大值，不能确定区间内电气尖峰 |
| support、heldout_mask、cutoffs | 源、运行、有效区间。前者为完整 A，后者为后半评分有效区间。cut_s 为审查分割，fit_end_s 为前半最后共同可见时刻，score_start_s 为各流第一后半样本中的最晚者。跨界不插值 |
| export_check | 目录与导出按 run_id 比对。delta_W 与 delta_Wh 为导出线性积分减目录，hold_minus_linear_W 为左保持减线性。nominal_dt_s 取自目录，dt_med_s 由导出差分，数据处理不反推原始时标 |
| shape、stages | 按协议、运行和阶段号。shape 是互斥描述类，完整周期链另查 chains、max_chain、chain_stable、strict5。half_drift 为最长链后半间隔中位除前半中位减一，需前后各三。half_W_change 与 share_change 为半程功率和主体低段占时差。stages 按低谷组记内外关系，无谷时给整段；组外时间由跨度减各组并集确定。M4 的常值切换见 parameters |
| detection、dips、local_dips、bridges | 按运行、筛选规则、起点。main 为历史长谷，relative 为半中位，local70、local60 为局部 P90 比例，hysteresis 在 70% 进入、80% 退出。count 含截断，body_dips 另裁主体。above1400 仅为统一数值诊断，跨域不比较。depth 为局部 P90 正差的时间均值，loss_kWh 为正差积分；max_loss 为每个名义箱的等效瓦数。桥接只合并被不超过0.5秒空隙分开的低段，不桥接高段，merged_all_s 对应原始低态累计秒，merged_valid_s 只计过持续门槛的低段 |
| groups、outer | 作业、limit_s、group_id。n 为组内谷数，gapped 按有缺口的邻对计，censored 为截断谷数。median_gap_s 是起点差，strict_median_s 仅严格合格间隔；outer 中 starts_s 与 intervals_s 用竖线顺序列出，不把孤立谷当外层事件 |
| cycles、chains、cycle_halves | 主体事件以观测谷起点为锚。周期表按作业、cycle_id 计，组尾未配对只保留本身。raw_delta_s 包含候选但未通过的邻对，period_s 仅完整。tL_s 为首低段，tH_s 为其余有效段，transition_s 已包含在两态时长之中，不另加。严格周期的 T=tH+tL，duty=tH/T，phi_s 为首个低谷结束。裁边影响看 groups，cycles 保留原始谷起止。chains 以连续性切开，selected 为最长链，分段汇总另按链合并。cycle_halves 只作 A 事后切片 |
| states、resolution、spectrum、zoom | 按运行、scope。状态 low、trans、high 用小段中点分类，分位按持续时间加权，min/max 为观测小段代表值。not_low 为过渡归高，not_high 为归低。D_up、D_down 分别对应两种压缩，naive_W 为未重算的反面诊断。resolution 取完整有效箱；谱取最长连续等宽序列、线性去趋势、Hann 频谱与归一自相关，chain 窗的 first_s、last_s 另加 offset_s。峰只能作为交叉线索。zoom 为主例派生半秒积分，空白表示不完整 |
| profiles、domain_summary、peers | 匹配键为来源、质量、方法、规模或卡型。PH_med、PL_med 为全窗三态高低段各作业均值的中位，不是固定方波参数。peers 排除目标本身，no_long_peers 连首尾也无长谷，no_body_peers 仅指主体，example 仅列部分无主体谷的键，不代表完整同配置 |

## P04–P05 活动与机理

[假设](../results/hypotheses.csv)列活动层级、触发、可观测变量和否证；[事件](../results/events.csv)将日志锚点、原生计数、端口、对应关系、原始对象与行号关联。S01、X04 没有可核时标的功率谷另在 [unmatched.csv](../results/unmatched.csv)，不计活动命中率。claims 的 event_grade、period_grade、power_grade 各自评级，1 同作业可对时，2 同版多规律一致，3 波形或论文提示，4 未知或冲突。relations 的 basis 区分计数、代数、量级和实测对照。identities 只证闭合。辅助表的完整权重及单位分别见[事件说明](events.md)、[理论与版本说明](mechanism.md)。S04 的同一次尝试内端口记录不能当独立运行。

## P06 参数、分箱、误差

1. `parameters` 按 `param_id = run_id-协议-方法` 关联。data_cutoff_s 为能用到的最晚观测点。PH_W、PL_W 为时间加权代表值；T_s、D 取合格链逐周期中位。相位为第一完整低谷结束时刻。各层统计的 D 不等于全窗高态比例。T_iqr_s、D_iqr 为四分位距。参数表 drift 为累计周期间距相对 T×周期数的差。M3 的四参列描述抽样母链，数字种子加 0 至 19，另以该值加 100 生成相位后的联合抽样。
2. 复杂度按需提供的标量个数核算。M0 一个功率，M1 在主体上每端若存在低段加等效时长、代表功率，M1_noTail 不加末段，无两端对应 M0。M2 为四参加相位，另需外部时长及时间锚。M3 为两功率、相位、逐对 T/D 样本。M4 的组界、每组参数、是否共享见 phase_rules；单纯半窗切换用两个水平和一个时点。H3、Hdip 见历史参照，其位置为已知，不和 B 排名。
3. `observed` 为每个协议、起点、尺度、时间箱的观测，cross 和 tail 分开，used 为空不计分。`windows` 按同键另加 method，每个物理箱只写一次。scored 以竖线列出所属全部方案，support_id 为优先标签。查 scores 必须按 **run_id、protocol、scale_s、origin_s 及 scored 中完整的 scenario 标记** 连接。例如 native 包含标记 common|native 的箱。把同一箱所属的方案拆开后，重建 `run_id-protocol-scenario-scale_s` 与 scores 对齐，不能只连接窗口的优先标签。shift30 取 origin_s=30，其他取0。数值复算实现见 [numeric3.py](../tests/numeric3.py)。
4. common 为全套合格分钟与刻钟，native 取各自完整且覆盖合格箱，cov99 提高门槛，tail 单独计末段不完整箱。各方案之间不相加。score 的 error_mae_W 按有效秒加权，peak_bias_W 为重构峰减实测峰，swing_error_W 为极差偏差，bin_extrema 另给等箱 P95−P05 及其偏差，单箱不能解释幅差。energy_bias_kWh 有符号，abs_bin_kWh 为逐箱绝对电量差之和。period_error_s、duty_error 为固定参数减评分链中位；phase_drift_s 为观察高锚首末差减固定周期间距，phase_med_abs_s 为折回一个周期内绝对相位差中位。未见合格对照、M3 均线、M4 组合及 B 的自适应局部标签不报唯一周期误差。
5. `sim_windows` 用 run_id、support_id、start_s 对应 windows 的 M3 均线、bin_start_s，另加 seed。sim_scores 保留 common / native 的逐种子统计。simulation 的 expected_W 是单次误差均值，mean_curve_W 为均线误差。phase1–3 对应相位依次加 T 的 1/4、1/2、3/4，均不反选。`edges` 用实际相交时间和能量核首尾删除。`pairwise` 的 vs_* 为同一支持上参照 MAE 减本法；paired_summary 的 layer 分 all、task、stratum、duration、task_size、multi_box，后者只看至少两箱。时长 short、middle、long 的分界为 1800、3600 秒。better/tie/worse 用 ±0.00001 W 数值容差，不是规划合格阈值。`applicability` 给方法可用性；缺分箱时另查 coverage / attrition，不给伪误差。

## P07–P08 依赖与验收

inputs 以原生字段到父参数依赖边登记；相同键多次出现时按同场景目标合并去重。decisions 的 n_total、n_usable、n_paired 为总数、可用、共同可用，含严格与额外诊断，查阅时按 evidence_level 分开，消融表另按 tier 区分。cost 目录的标定项、联合计数、消融、原输入回溯、样本解释见[事前输入报告](inputs.md)。audit/rechecks 按来源和方法列核对量、参照、独立值、差异及数值容差；sheet 与 record 确定原分支记录，统计检查行数不代表独立实验数。scientific review 未完成，acceptance 只陈述执行和补证状态。
