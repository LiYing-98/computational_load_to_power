# 调用规划原型

所有命令从 Training/step4 执行。原型在 Python 3.12、NumPy 和 Matplotlib 环境复核。生成与评分不需要原始研究缓存。不要把 `--out` 设为历史成果目录。日常试算请使用新的输出子目录。

## 单组快速调用

```sh
python -B src/plan_generate.py --plan plans/demo.json --registry registry/parameters.csv --out .runtime/demo
python -B src/plan_evaluate.py --intervals .runtime/demo/intervals.csv --observed plans/synthetic_observed.csv --out .runtime/eval
```

[demo.json](demo.json) 为 16 张 H100 的一小时外部计划，组名 g1，不要求任务总量或真实结束。拟用历史参数的输出为 9.288925 kWh。生成仅接计划、库、种子和可选状态，写分组安排 groups.csv、常值事件 intervals.csv、各尺度 pool_*.csv 和 state.json。 [synthetic_observed.csv](synthetic_observed.csv) 为特设的独立合成观测，测试评分接口，绝不用于历史标定。算例的生成参数仍来自历史库。评分时以真实数据替代合成文件，保证功率域与零点一致，另可加 `--group 分组名`。

- 评分输入每行一个非重叠线性片段。group_key 指定同一个组，domain 为 group，即整组 GPU W。start_s 与 end_s 在同一外部计划的相对时钟，left_W 与 right_W 是区间两端功率，valid 为 1 或 0。无效段明确写 0，功率可空。离散缺口也可以直接不提供。不能从只有均值的历史窗倒推变功率观测。
- 评分先核对同组、同计划、同种子。按事件和有效片段交集做线性梯形积分。相对零点或平移 30 秒，刻钟内 15 个完整分钟各达到 95%，另测 99%，小时按连续四刻钟。0 秒尺度表示整段可见交集。残窗、缺口及其原因保留在 windows.csv。按有效秒算 scores.csv，inputs.json 留输入摘要。示例 3 秒缺口，主口径 4 个合格刻钟共 3,597 秒。真实历史检验另按主研究各来源及协议执行，未知相位的输出仅作条件比较，勿用这个对齐入口宣称逐点命中。

## 续算、相位和年度曲线

```sh
python -B src/plan_generate.py --plan plans/resume.json --registry registry/parameters.csv --until 600 --out .runtime/jan
python -B src/plan_generate.py --plan plans/resume.json --registry registry/parameters.csv --resume .runtime/jan/state.json --out .runtime/feb
python -B src/plan_generate.py --plan plans/random.json --registry registry/parameters.csv --seed 2475 --out .runtime/sim2475
python -B src/plan_generate.py --plan plans/B1_365d.json --registry registry/parameters.csv --out .runtime/yearB1
python -B src/plan_generate.py --plan plans/B0_365d.json --registry registry/parameters.csv --out .runtime/yearB0
```

`--until` 是计划起点以来的绝对秒，范围左闭右开。示例从 2027 年 1 月 31 日 23:50 起，600 秒后跨月。所有随机相位仅在初始化时生成一次。state.json 保存入场相位、下一秒位置、活动组的已用秒、剩余日程、启动剩余、阶段剩余与当下相位（适用时）。续算由相同计划、参数、种子、入场相位和当前位置恢复，不再次抽样，不重新启动。不匹配的计划或种子会拒绝。若切点落在自然窗内部，前后文件的残窗应按共同日历窗对电量和时长分别求和，再求均值。不能按两段均值简单平均。

## 字段与修改

| 输入 | 约定 |
|---|---|
| id、scenario、seed | 计划、情景与随机种子。命令行种子优先，默认 2412。程序保证相同输入可复算 |
| installed、gpu | 同一池实装卡数和型号。卡号从 0 至 installed−1。每条计划一个硬件池 |
| origin、duration_s、scales_s | 带固定时区的自然日历起点、外部计划长度和输出窗宽。按本地午夜为自然窗基准。可以替换时域，显式多段日程应同时覆盖新计划 |
| groups | 每个组用唯一 id 和互斥 cards 数组。start_s 为进入本计划的时点，end_s 省略则持续至计划末。明确退出或释放时才指定计划结束秒 |
| mode | ongoing 表示入窗时已经在运行，不加启动。enter 表示按等效首段进入一次。proxy 表示使用外部指定平均水平，不额外重算启动。reserved 表示已分配未运行，registry_id 应为空。cold、warm 只在对应参数可分的合成题使用 |
| tier、business、registry_id | 计划中给定的标定表达及范围，见[参数库](../registry/README.md)。B0 不使用任务标签。计划卡数和型号必须与库相同。库为空或不存在的编号保留未估卡时 |
| age_s、phase_s、sync_group | 在运组 age_s 为当前模板已进行的秒数，省略时按选定的阶段起点假设。相位为进入周期的秒数，从零到小于周期。阶段跨入窗口时需给窗口起点相位，尚未进入则给进入时的相位。random 按组抽样，相同 sync_group 共用一次抽样比例，缺省按组名独立抽样 |
| allocated_idle_W_card、other_W_card | 分配未运行和未分配的可选每卡功率，省略即未知。未占用的卡自动取互斥余集为 other，低谷中仍属 active。无功率依据时不得填零 |

使用 [schedule.csv](schedule.csv) 查卡号、阶段参数、单组分配和运行状态。card_ids 中闭区间简写只用于卡号，所有时间均左闭右开。installed_cards 是全池总数。不要跨组重复累计。每个组按参数声明的计量域还原，均摊每卡值乘卡数，已是整组值只取一次。活动、预留、其他卡分别核算。未估功率时缺项留空，known_kWh 仅统计有参照分项，若所有卡均未知也留空。known_W 表示这些分项电量除以完整窗长的等效平均功率。total_kWh、mean_W 以及整池峰值在缺项时均留空。运行比例按卡时求，不推算利用率。

## 复建全部情景、负荷持续曲线和核验

```sh
python -B src/plan.py --repo ../.. --out .runtime/plan_replay
python -B tests/plan_check.py --repo ../.. --out .runtime/plan_replay
```

第一条从前期作业与阶段表重算候选参数和所有规划例，读取 [plans.json](plans.json) 的原题字段。合成参数经独立适配进入生成端，在正式库之外。第二条用原题期望、独立逐秒算法、前期边界表与闭式积分交叉复核，失败退出非零。

- 分情景总表 results/pool.csv 和 results/plan/metrics.csv。后者按输出尺度统计，scope 为 known_components 时，峰值也只针对有参数的加总分项，未知卡的峰值未计。
- results/plan/curves.csv 按相对秒及自然时钟导出短期计划。B0_365d 与 B1_365d 按后缀 900、3600 单独导出全年曲线。annual.csv 由小时结果分月与全年相加。duration.csv 为按功率降序的负荷持续曲线。seed=2412 保留逐事件，其他随机试次用 [random.json](random.json) 加 `--seed` 调用，按 runs.csv 核对事件摘要。
- [原题计划](plans.json)只作算术测试。results/plan/toy_events.csv 和 fixtures.csv 对应合成分段与窗口。参数缺失、非法输入、守恒和资源量核对见 [check_plan.csv](../audit/check_plan.csv)。[规划报告](../reports/planning.md)说明具体决策边界。

## 只有启动亏电、没有持续时长

序列生成端需要起点、亏电 e 和持续时长 d。缺 d 时不得自行假设启动形状。若另有可信依据证明**同一无缺测窗口完整包含一次启动**，可仅用 [correct_once](../src/whole_window.py) 算该窗的电量和均值，输入必须是尚未计入启动亏电的主体功率。同一功率域按主体 W × 窗秒数 − 3600 × e Wh 求瓦秒。不得再扣首段，也不能把聚合结果拆回窗内波形。

独立边界示例 `python -B tests/whole_window.py` 将 16 卡 LoRA 主体和亏电都按均摊每卡传入。完整计划首刻钟为 475.4793 W/卡，与分段积分相同。22 个先结束同业务历史可用作业的实测首刻钟均有缺秒，即使满足主评分 95% 门槛，也不能用整笔亏电直接扣除。主评分用历史 e、d 在共同区间内按实际重叠积分。见[边界试算](../reproducibility/whole_window.json)，与合成评分接口一样单列，不计入 405 条主复核。
