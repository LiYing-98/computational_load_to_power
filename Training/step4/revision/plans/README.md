# R01 修订原型与旧接口兼容说明

在 Training/step4/revision 运行。使用原研究 Python 3.12 环境，生成和评分需 NumPy，图件另需 Matplotlib。示例只读引用上级目录的 Step4 参数及计划。结果写入本目录下新的输出子目录。合成题和合成观测只能检查计量与接口。

## 生成、评分与续算

~~~sh
python -B src/plan_generate.py --plan plans/offgrid.json --registry ../registry/parameters.csv --out .runtime/offgrid
python -B src/plan_evaluate.py --intervals .runtime/offgrid/intervals.csv --observed plans/offgrid_observed.csv --group g1 --clock calendar --out .runtime/calendar
python -B src/plan_evaluate.py --intervals .runtime/offgrid/intervals.csv --observed plans/offgrid_observed.csv --group g1 --clock relative --out .runtime/relative
python -B src/plan_generate.py --plan plans/midnight.json --registry ../registry/parameters.csv --until 60 --out .runtime/month_end
python -B src/plan_generate.py --plan plans/midnight.json --registry ../registry/parameters.csv --resume .runtime/month_end/state.json --out .runtime/month_start
python -B src/plan_generate.py --plan plans/aged.json --registry ../registry/parameters.csv --out .runtime/independent
~~~

首个自然刻钟截到 00:15，只有 600 秒。相对首窗则为 900 秒。次月独立计划给定已入场 60 秒，与同一计划的午夜状态续算得到相同的 2.037226229 kWh。案例见[专项报告](../reports/r01.md)、[窗口表](../results/r01_windows.csv)和[三种路径](../results/r01_replay.csv)。

## 与 Step4 原版的关系

- 沿用原计划 id、scenario、gpu、origin、installed、duration_s、groups、scales_s、seed 与原参数库。保留实际组卡号，组间独占。时间单位均为秒，所有区间左闭右开。origin 为带固定 UTC 偏移的 ISO 时间，不支持跨夏令时规则推断。duration_s 表示外部计划长度。没有真实训练总量、工期或终点也可生成。占用状态及参数定义见[原计划说明](../../plans/README.md)。
- 组模式 enter 表示新入场，ongoing 表示已经在运行。若有 d、E 且指定 age_s，按时间原点处已过去的入场年龄计剩余启动。age_s 为零从首段开始，达到 d 即转主体。未给年龄时显式选择 ongoing 相当于假定已过启动。只含全窗均值 F 的表达应选 proxy 或 ongoing，不能再用 enter 扣减。cold 与 warm 只有另设不同参数才有意义。reserved 对应已分配未执行，未分配卡由互斥余集得到。无可用库项则保留未估卡时。调用者必须按硬件、计量域和单组卡数选定候选库。
- 生成命令保留 --seed、--until 和 --resume。--until 为原点后的绝对秒。续算传递同一计划、实际种子、参数库与状态文件。保留原先抽出的相位表和位置，不在月界或输出窗口重启。若分块切在一个自然窗内部，要按原时钟合并分片的能量和时长，再求均值与资格。不要分别按完整窗计分。
- intervals.csv 新增 clock_origin、timezone、card_ids，旧列不变。评分新增必选 --clock calendar 或 --clock relative。自然时钟必须有同一计划和可换算到同一时刻的时间原点。显式冲突拒绝，不能通过选择相对模式消除。旧数据缺时间锚点时只可显式选择 relative。原有无锚点合成观测示例可用原计划重新生成后，执行下列命令。

~~~sh
python -B src/plan_generate.py --plan ../plans/demo.json --registry ../registry/parameters.csv --out .runtime/demo
python -B src/plan_evaluate.py --intervals .runtime/demo/intervals.csv --observed ../plans/synthetic_observed.csv --clock relative --out .runtime/demo_score
~~~

## 结果约定

- 计划输出分为分组状态 groups.csv、分段 intervals.csv、状态 state.json、自然日历 pool_窗宽.csv、metrics.csv 和有合格值时的 duration_窗宽.csv。分段功率为整组 GPU W，若库是均摊每卡则只乘本组卡数一次。known_support_s 为至少有一组可估的时间并集。known_supported_W 的分母是这些秒数，known_W 的分母是计划窗宽。known_kWh 为可计分项之和。有任何卡时未估时，整池 mean_W 和 total_kWh 均留空。
- 分项状态列 active、allocated_idle、other 依次对应执行、已分配未执行、未分配。后缀 _known_kWh 为该分项内能核算的电量，_unknown_h 为缺少功率的卡时。窗口表的 set_code 是同一调用内已知卡号集合的索引，不能跨情景直接对比。within_change 表示窗内集合有变化。delta_W 只比较相邻且集合不变的合格窗，coverage_delta_W 记录其余相邻合格窗的范围变化。统计表中 q05_W、q50_W、q95_W 及 known_* 只对有完整时段支持的已知分项计算。total_* 只在整个范围有完整功率时给出。负荷持续曲线用等宽完整合格窗按功率降序，显示标签归并至 0.0001 W，统计使用原始精度。
- 评分仅接受同一组的整组 GPU W。观测行至少给 group_key、domain=group、start_s、end_s、left_W、right_W、valid。自然时钟另需 plan_id、clock_origin。若标明 timezone、scenario_id、seed，也要与所属身份一致。以有效线性片段和预测分段交集积分。评分 windows.csv 中 known_support_s 和 measured_support_s 分开，valid_s 才是交集。未知资源和未测时间分别标因。scores.csv 采用各窗有效秒加权，scale_s=0 为全部可见交集。不同对齐和门槛切片分别统计。
- 聚合热路径 aggregate 的原数组前 11 列保留，末尾增加本轮已知物理卡号集合码。跨版本请用生成后的事件表重算。旧窗口已失去部分身份，不能由一个均值反推当时的缺项。

## 复建与独立复核

~~~sh
python -B src/r01.py --repo ../../.. --out .runtime/check_r01
python -B tests/r01_check.py --repo ../../.. --out .runtime/check_r01
~~~

第一条自动导出新七题纯输入并实调修订实现，再对照题包检查器。随后新跑旧算术及拒绝测试，重放受影响计划，对照旧原型，生成结果与图。第二条独立核算，失败非零退出。原程序始终只读，旧程序的新输出也只在指定子目录。分题适配可另用 tests/r01_fixtures.py 和 tests/r01_old.py，参数相同，无需重复执行。
