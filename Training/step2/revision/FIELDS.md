# 数据字典及复查路径

所有 CSV 按 UTF-8 打开，允许 BOM。键按文本读取，时间窗左闭右开。s、ms 为秒、毫秒，W 为功率，J 与 kWh 为电量，比例为 0 至 1，文字中的 % 按百分数。空单元格需结合该表的分母和状态解释，表示无可估计量、未报告、不适用或无可配对象。不得补零。0 可以表示真实计数为零，包括空配置组合。

## 逐分支查阅

- [Z01、Z02 与分解](results/z12/report.md)末节按表解释 17 张 CSV。先以 run_id、rule、split 查位置；片段映射再加 join，按 mask_id 和 block 查有效区间。event_jobs 的两套 split 引用同一批候选，不能跨切分相加。相邻间隔至少有两件，截断与跨界另列。closure 选 job、left_n=2、right_n=16 为端点等权分解。
- [Z03 和 Z05](results/z35/report.md)末节说明 14 张 CSV。runs 以来源、运行和尺度为单位，分组键含卡数、任务、质量、来源族及共同刻钟数。ALL 与各分层重叠。delta_W 在误差表为长谷减三段，在方法配对表为右侧功率减左侧。exceptions 保留恶化、持平和无支持情况。members 与 equivalence 按每个运行键集合对比。X04 的保存字段为配置标签。
- [Z04](results/z04/report.md)末节说明 15 张 CSV。原日志按 version、path、SHA-256 追溯，事件按 run_id、order 或 pair_no 连接，计数不代表硬件数。scale 与 matched_scale 分别使用逐尺度完整和共同刻钟支持。terminal 每次每尺度一行，区分剔除的尾段与末次评估中被覆盖的秒。
- [retained](results/retained.csv) 一行一统计量。subject 为 board、AC、energy；group_key 对应卡型和工作负载、配置，或卡型及 W3 阶段；n 为调用或尝试数。board、jobs、runs、usable 为块、次或可用窗口计数，W、mean_W、range_W、P05min、P95max 用瓦，t_s 为基准秒，kWh 为每条记录的电量均值，work 为各任务原报完成量，J_per_unit 为每日志迭代焦耳。source 相对原 Step2。复核见 tests/other.py。

## Z06 输入与目标

- [targets](results/targets.csv) 每目标一行。candidate 给出定义情景的候选输入，conditional 给出特定条件才需要的输入。条件式如固定工作量、质量终止或给定占用长度要先选方案。各条参照证据无法证明独立的预测增益。
- [inputs](results/inputs.csv) 每个 target 与 feature_key 一行，input_id 以 T01 至 T11 和字段名稳定定位。scale 是目标量纲，unit 是输入单位。availability 与 source_kind 表明可知时点和来源类型，role 中的候选必需、条件必需和口径必需限于定义任务，不能视为算法特征选择。可选、待证及仅事后核算不用作事前硬约束。derivation 写计算或读取方式，required_condition 写前提，omission_cost 写损失，fallback 写最远可支持的结果，counterexample 列反向或限制证据。
- [input_map](results/input_map.csv) 按原 CSV 表头计第 1 行。source_row、old_target、old_availability 定位原行。每行连接一个 input_id，reason 标出改列理由。对一个目标去重后再统计。T09_b 与 T10_r 的计算依赖实测，重新分类。
- [input_evidence](results/input_evidence.csv) 每目标一条参照，scope、group_ref、denominator、effective、reuse 指平台、筛选、分母、有效数与复用。statistic、median、minimum、maximum、stat_unit 给出可复算的目标参照分布。覆盖指样本支持，并非每个字段已采集或该字段独立有效。B、R 的数值为空，0 是可核记录数。上述三张含 evidence_path 的目标或字段表路径相对原 Step2。

## Z07 历史和审计

- [硬件明细](prior/hardware_windows.csv) 以 S04 的 window_id 为单位，port 保持 AC/DC 分开，old_link 和 new_link 记录键能否命中，eligible 为覆盖门槛结果。old_W 与 new_W 是两代存盘值；original_power_recalc_abs_delta_W 引自原始回算差。原始时序未在本专项重取。[端口统计](prior/hardware_counts.csv) 的 total、linked、eligible、linked_eligible 依次为全体、关联、合格、两者交集。missing_attempts 只按不命中窗口的 run_id 去重。
- [修订表](prior/corrections.csv) 旧键和旧映射名分列。R01、R02 首选 upstream_repo_path 和 mapping_repo_path，两者从仓库根目录解析；verification_path 从 revision 解析。R01 的旧定位和 R03–R05 维持原阶段约定。R02 的 before、after 是缺来源号行数。
- [路径核验](prior/paths.csv) 为版本×表的摘要、表头和数据行范围，local 指原仓库实物，public 是两阶段分别指定提交下的同路径。row_checks 在两版逐键完全一致后只存一份。每个 table、row 唯一，logical_key 为旧业务键，prior_source 可空，proven_source 为由原记录集合核出的来源；ref_count 含重复，distinct_refs 去重。literature_keys 的 raw_key 按文献表、单位和数值核验，不将同名均值和中位数混合。
- [复核表](audit/rechecks.csv) 为五个 check_ 文件的合并。每行一项复核或一组最大偏差。delta 为复算减参考，tolerance 按单位，source_ref 中 reference 相对专项包，未带 Training 的旧业务路径默认相对原 Step2。evidence_path 和[验收](audit/acceptance.csv)的相同字段均相对 revision。changes.csv 的旧路径从仓库根起，修订证据从 revision 起。
- audit/inputs.csv 的 locator 指所在层或旧清单的数据记录序号，#1 为不计表头的第一条；local_bridge 用 Step2 本地交付对照公开映射。start、end 的 status_sha256 对原仓库排除本次 revision 的状态字节求摘要。reproducibility/rebuild.csv 按路径给出分别生成的两套 SHA-256。

## 图件

[图件表](figures/index.csv)以 F01–F05 编号。每组含同名 CSV、PNG、SVG。F01 一行一作业完整分钟，minute_start 为相对分钟，保留序号 row 和有效秒。F02 按卡数列最长有效秒和中段累计秒的作业均值。F03 每分组每尺度一行，三种 W 列为逐作业 MAE 中位。F04 对应 Z04 配对表。F05 对应 X04 保存字段共同支持的 89 份导出。图源路径以 revision 为根。
