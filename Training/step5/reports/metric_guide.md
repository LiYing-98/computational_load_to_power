# 统计口径与复算导航

[主报告](main.md) · [表索引](../audit/tables.csv) · [字段可见性](../audit/fields.csv) · [原始预案](../audit/protocol.md)

## 从一个数字追到原始计数

以 N10742981 的业务常值为例，按以下顺序查找。所有文件相对于 Training/step5。表内指向历史的 Training/...、CPU/...、Node/... 等路径以工程仓库根为基准。原件只能在有访问许可的工作区读取。

1. 在 `audit/groups.csv` 查作业及主机代号，在 `audit/splits.csv` 取 `scheme=prior, target_run=N10742981`，查每条历史的起止、相交和排除原因。`audit/folds.csv` 汇总为允许历史。折号是键，不表示时间。`audit/requests.csv` 给出不含目标结束的事前请求。
2. `registry/history.csv` 每行对应一项历史观测，既保留全程值又独立计算各段。`registry/folds.csv` 按 `params_id + parameter` 追到成员、分母和摘要。`registry/candidates.csv` 是锁定之后才计算的全样本候选。总索引 `parameters.csv` 不可再与两个子表相加。
3. 在 `results/locked.csv` 用 `scheme + run_id + method` 找到预测及实际分支。`run_W` 表示常值或主体，`head_W` 只指独立的前段值。`boundary_s` 为空表示无切换，`run_W` 为空表示无支持。请求均为 [0,86400) 秒。逐次预测的摘要可在 `audit/forecast_lock.json` 回查。
4. 在 `results/predictions.csv` 按相同三键及 `scale_s=900` 提取所有主窗，`start_s` 表示相对共同观测起点。小时用 3600，分钟另存 `predictions_min.csv.gz`。仅在此时接入实际有效区间、CPU 和诊断用 GPU。`support_sha256` 用于核对共同支持，同一时段多种方法不是新观测。
5. `results/job_scores.csv` 记录每次作业的单法各时域结果，`results/scores.csv` 列单法与两两对照的作业等权汇总。`results/pairs.csv` 列每次共同作业的输入收益，`gains.csv` 汇总分层、胜负、刨去任意一作业后的极限和多容限。`summary.csv` 供快速查单法。以 `comparison=C0-vs-C1, support_set=native` 对照两法时，不能用各自单法的不同人数替代。
6. `results/meter/host_windows.csv`、`results/hosts.csv` 是真实单机窗口与归档分段，`host_errors.csv.gz` 是对同一预测按物理代号逐台评分，`host_balance.csv` 是同一作业内同步合计。`audit/raw_match.csv` 对应原始压缩包内文件字节及缓存数组，`results/meter/channels.csv` 提供流级时间与计量质量。`audit/independent/example_*.csv` 是独立重建的本折历史和算式。

## 单位、窗口与能量守恒

- 文字单位按字段解释。`_W` 为 W，`_kW` 为 kW，`_kWh` 为 kWh，`_s` 为 s，`_us` 为 µs，`_uJ` 为 µJ，`_ns` 为 ns，`_node_h` 为节点小时，`_pct` 为百分数。`fraction/share` 和表示比例的 `coverage` 用 0–1，决策表 coverage 用直接人数/机会数。`common` 在窗口表是对齐标识，在补充对照中是共同作业数。`r` 为相关系数。hosts 在作业表为台数，在参数和对照中为独立代号数。`active_gpu_total` 沿用任务配置的总卡标签，四路可见性不保证每一秒都活跃。
- 掩码是微秒精度的左闭右开区间。对 CPU 流，若时间不正、累计量下跳或间隔超过本流中位数三倍，不在该区间上插值。其余区间功率等于两列能量差之和除以实测微秒间隔，单位 W。切段按重合长度分配增量。GPU 用四路毫瓦点值作线性积分。禁止累加 core，禁止把代理再乘路数。各机所有必要流求交后才在同时间内积分。`joint` 是主掩码，`cpu_clipped` 固定主跨度仅取 CPU，`cpu_own` 另允许 CPU 自身完整跨度。
- `representation=whole, rule_id=observed, origin_s=0, kept=True, is_tail=False`。仅完整窗且覆盖至少 95% 进入相应尺度。每个原生分钟可单独进入分钟评分。`common` 只用于跨尺度等区间闭合。小时从相对零点起，每四个连续合格刻钟合成，按各自有效秒计。首窗 [0,900)，后续从 900 秒起，`first/later` 与 `start300/body300` 不同。
- 区间 I 的分母为 `s = |I ∩ M|`，M 是有效掩码。给定 z 台服务器则观测 `y = Σ_i ∫(I ∩ M) P_i(t)dt / (z s)`。分段预测以 `a = |I ∩ M ∩ [0,b)|` 得 `p = [a p首 + (s−a) p主] / s`。不能用固定 300/900 替代实际比例。
- 偏差 `e = p − y`。作业内 `MAE = Σs|e| / Σs`，`bias = Σse / Σs`，`MAPE = 100Σs|e/y| / Σs`。主汇总对有支持作业等权。`duration_MAE_W` 另按作业有效时长加权，未再乘节点数。`p90_job_W` 取升序第 ceil(0.90 n) 个。`worst_MAE_W` 是最大作业 MAE，`worst_abs_W` 是单个窗口的最大绝差。
- 每台净电量差为 `Σse / 3,600,000`，整组再乘 z 一次。逐窗绝差电量和先取绝对值再加。`energy_net_pct` 与 `energy_abs_pct` 使用相同支持的全部整组观测电量合计为分母。`mean_rel_net_pct` 与 `mean_rel_abs_energy_pct` 则先逐作业计算再等权。没有分母时不报比率。跨作业电量合计只描述样本累计，未拼接成一条物理电网曲线。
- `full` 的窗口数指互斥的有效分钟小段数，含尾段。全程 MAE 是每次作业预测全程均值与观测全程均值之差的绝对值。`subwindow_MAE_W` 和 `group_abs_kWh` 保留内部各分钟的绝差。`synchronous_abs_group_kWh` 在 full 表示各机全程净误差先同步求和再取绝对值。不同粒度的绝差不能等同。
- `host_MAE_W` 先算各机偏差绝对值，再按机平均、作业内有效秒加权、跨作业等权。同期抵消率为 `1 − Σ_t s_t |Σ_i e_it| / Σ_t s_t Σ_i |e_it|`。零分母留空。`group_MAE_kW` 是整组每窗偏差绝对值的加权平均。`known_terms_effect_pct` 的分母是同窗四卡 GPU 加 CPU 代理，不能命名为整机相对误差。

## 支持与复用

| 代码 | 解释 |
|---|---|
| leave | 留出完整原作业组，可用更晚历史 |
| prior | 本地同源记录时钟，历史结束严格早于目标起点 |
| disjoint | 历史作业与目标代号集合无交集，任一方身份缺失不通过 |
| prior_disjoint | 同时满足前两种限制中的先结束和无交集 |
| size / prior_size | 留整档节点数或再叠加先结束，所有业务的同档记录一并移出 |
| readable / platform | 历史当时已可读，或留整个平台。本批均无服务支持 |
| direct / fallback / unknown | 原生估计、调用较简单分支、无法估计 |
| native / service / fallback_only | 只计直接、有结果即计、只看回退子集 |
| opportunity / scored | 该日程有相应合格窗口，及有预测能评分。无完整小时与无历史分别登记 |
| shared_fraction / used_overlap | 前者按全部允许历史与目标代号交集，后者只算实际进入参数的历史。均除以目标代号数 |

`support.csv` 的 `unknown_node_h` 是未获预测的有效时段加计量缺口，按真实观察跨度计，不含人为给定 24 小时时域中的观测外部分。`missing_observation_node_h` 不是预测器报错，`unknown_parameter_node_h` 只计有效但无历史。规划侧无真值，`plans/balance.csv` 中未知节点时来自外部占用计划的未覆盖时段或状态。各期、各候选重复引用同一观测，不可纵向累加。

## 事后诊断

`post_full`、`post_body`、`post_300`、`post_step3/5` 分别以本次全程均值、主体均值替代全部、首五分钟和后续分段、主体再按最显著三或五分钟台阶分段。尾分钟按真实支撑进入电量。`erase_dips/peaks/brief` 只替代无缺口且持续不超过 5 秒的低谷、高峰或二者，门槛为主体均值上下 10 W。`erase_min_low/high` 是完整主体分钟低于或高于同一门槛时改为主体均值。所有替代均只解释分辨率损失。秒候选滞后和分钟长节律见 [预案](../audit/protocol.md)、[补充](../audit/exploratory.md)、[秒块补查](../audit/shortcycle.md)。持续台阶为相邻两块各自所有分钟值严格分离，未规定实际事件原因。

表中空白表示未知、不适用或无对应支持，参照同表的 `status/reason/branch` 和分母。测试零值不进入研究参数库。所有 CSV 为 UTF-8，正式数值表带 BOM，压缩 CSV 为标准 gzip。

## 差值方向和查表要点

- `results/factors/pairs.csv`、`quarter_pairs.csv` 中的传感量差为 right 减 left。同卡业务对照将 LoRA 放右侧，扩容将更多节点的一侧放右侧。相邻窗差为下一窗减上一窗。`results/gains.csv` 和 `results/pairs.csv` 则是简模误差减扩展模型误差，正值为改善。
- `audit/tables.csv` 逐表列主键、行数、单位提示、分母与复算入口。原始数据的时间列采用来源当地时钟，无时区证明。输出图中绝对时间以运行相对秒或分钟表示。计划示例另用统一的本地民用时钟，不能与源观测直接拼接。
- `eligible` 只表示该尺度按计量规则有资格。没有完整窗和没有合格历史是两种不同的原因。没有共同目标的对照不填精度。`gain_W`、`max_abs_diff` 的小数可直接从 CSV 复算，文字展示独立舍入。
