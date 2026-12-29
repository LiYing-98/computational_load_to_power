# 推理业务生成与批量状态传递

程序入口为 [engine/inference.py](../engine/inference.py) 的 `generate(cfg, source, out, origin, hours)`。输入为完整场景字典、BurstGPT 周表路径、场景输出根目录、带东八区时差的整点起点和正整数小时数。正式测算从目标年元旦开始，时长由公历年确定。短窗口可从其他整点开始。结果返回按组索引的逐时记录与摘要，写到空的 `out/inference/` 子目录。禁止使用已存在的同名结果文件或组目录。物理主机、卡位分配和标准接口交给总入口处理。每小时组能力按实际实例数计算，无需推理吞吐、Token 数或功率。

## 配置字段

下列字段由用户提供。年份、时区、部署和参考键的具体约定见统一参数说明。传入整数和有限小数，建议读 JSON 时用 Decimal 保留小数。小于零的输入、无穷、空值及用布尔量代替数字均拒绝。

|层级与字段|约束和生效方式|
|---|---|
|sources.burst|与原示例列名一致的 UTF-8 CSV。source_week_start_day 为相对日偏移，按升序编号。每个起始日须有恰好 168 个不重复的 week_hour_index，范围 0 至 167。conversation_arrivals 为非负整数。source_hour_index 应同时等于 24 × 周起始日 + 周内小时和 24 × source_day + source_hour。|
|inference.inference_seed|非负整数。一个 PCG64 流按 groups 给定次序，为每组依次抽取所需完整周。组内实例共享同一周序列。改变组次序会改变其随机流位置。队列、能力和执行量按组分别计算。|
|inference.normalization|本版固定为 `each_complete_source_week_before_crop`，每个完整周计算峰值，再裁剪。|
|inference.month_factors|按目标年 1 至 12 月给出 12 个非负数。乘在归一化后的在线需求上，对批量新增无影响。|
|inference.groups|同质组数组，允许没有推理部署。不同参考能力须分组。以下各行均为单组字段。|
|group_id、instances、cards_per_instance|组编号非空且不可重复，用作结果目录名。后两者为正整数。组内假设均衡执行。|
|pool_mode|`shared` 为共享组。`online_only` 要求 batch_enabled 为 false、beta 为 0、期初无积压。`batch_only` 要求 alpha 为 0。|
|alpha|非负在线峰值比例。月系数和需求峰值共同决定实际比例。原始在线需求可以超出能力，执行比例最多为 1，超出部分在本小时单列未服务，不回填队列。|
|batch_enabled、beta|前者为布尔量，后者为非负批量到达强度。关闭时必须令 beta 为 0。关闭只停止新增，已有积压继续接受期限与能力约束，直至完成、超期或结转。|
|batch_deadline_hours|正整数 D。到达时年龄为 0，年龄为 D 时在任何服务前移除剩余工作量。|
|reserve_fraction|0 到 1，含端点。仅限制批量可用量，不能挤占在线业务。|
|initial_batch_cohorts|数组，空队列显式写 []。非空时每批必填 arrival 和 remaining_instance_h。到达时刻须为起点之前的北京时间整点，剩余量须为正，单位为等效满负荷实例小时。可附唯一 cohort_id。按原始到达时间稳定排序，已满期限的期初余额在第一个小时移除。|

假设 2025 年起算，前一晚 22 点到达的批次尚余 0.5 实例小时，需保留其到达时刻。

```json
"initial_batch_cohorts": [
  {"arrival": "2024-12-31T22:00:00+08:00", "remaining_instance_h": 0.5}
]
```

## 计算与时间顺序

从 [Step1 原程序](../../step1/src/inference.py) 提取 weeks、annual、ratio 和 queue 的计算规则。周数改由数据识别，起点距周一零时 c 小时，连续 T 小时抽取 ceil((c + T) / 168) 个整周。取拼接后的 [c, c + T) 切片。每个目标小时的在线需求比例为 α × 当月系数 × 源计数 / 所抽完整周峰值。全零周该比例直接取零并保留标记。源周是有限历史的相对曲线，不能据此认定跨年需求或季节性。

队列函数改名 batch_series，保留原始 FIFO 核心，用精确分数替代整年统一刻度，允许任意期限、非零预留和跨期余额。能力 H 为实例数乘 1 小时。每窗先移除年龄已达到 D 的批次余额，再追加 βH。在线执行量为在线到达与 H 的较小值。批量可用上限为 max(0, H × (1 − r) − 在线执行量)，允许队首部分执行。逐批保留原时刻。每小时独立检查以下关系。

- 在线到达 = 在线执行 + 未服务量。
- 期初批量余额 + 当窗新增 = 批量完成 + 超期 + 期末余额。
- 在线执行 + 批量完成 ≤ H。综合执行比例只计本窗实际工作。

跨日或跨年使用相同的周映射，不从午夜重新抽样。以下示意按日重放同一组已生成的需求。day 起点为 0、24、48，origin 为本次运行起点。

```python
from datetime import timedelta
from engine.inference import batch_series

pending = group["initial_batch_cohorts"]
for day in (0, 24, 48):
    part, pending, ledger = batch_series(
        hourly[day:day + 24], group["beta"], group["batch_deadline_hours"],
        group["instances"], group["reserve_fraction"],
        origin + timedelta(hours=day), pending)
```

hourly 传入原始行时读取 rho_online_exact，避免按展示小数重算。分段的 hour_index 从零起，对账按绝对时间。pending 可直接作为下一段初态，也可用 csv.DictReader 读取 pending.csv。保留 cohort_id、arrival、remaining_instance_h 和 remaining_exact。后一列给出精确分数，程序核对其十进制展示后采用。分段的 carry 和 opening 只表示余额转移，不得当作新增工作量。

## 结果读取

|相对 inference 的文件|复核口径|
|---|---|
|source_weeks.csv、每组的 week_draws.csv|样本峰值、总量、零值标志及各目标周保留范围。begin 和 end_exclusive 均为目标小时索引。|
|每组的 hourly.csv|按 hour_index 和 time_beijing 追溯组、源周和小时。在线需求、两种实际执行与总执行的比例为无量纲数。online_*、batch_*、queue_* 的工作量以实例小时记，capacity 是该小时的组能力。wait_work_h 为完成量乘等待小时的加总。后缀 exact 给精确整数或分数。|
|每组的 batch_ledger.csv|按 cohort_id、arrival、event_time 定位每次 opening、arrival、served、expired、carry。age_h 是事件时的等待年龄，work_instance_h 是事件对应的量，remaining_instance_h 是事件后批次余额。最终 carry 在报告右边界登记，不触发下一小时的提前超期。|
|每组的 pending.csv|保留年末未完成批次，空队列只有表头。无批次时 ledger 也只留表头。|
|summary.json|按组给出在线需求与执行年均、零需求与正且低于 10% 时数、满载时数、未服务量、期初与新增、完成、超期与结转、期末积压非零时数、最大积压和首个峰值索引。mean_wait_h 按已完成批量加权，没有完成量时留空。expired_share 在无新增或有外来期初余额时留空，避免分子和分母跨批次混算。|

内部按精确分数判断零值、低负荷、满载和期限。审计表工作量保留 38 位有效数字。传给业务接口的三列实际执行比例采用同一十进制刻度，先取在线和总执行，再以差额给批量。通常为小数点后 24 位，极小正值会增加位数，确保分项相加、零值和满载边界一致。汇总 JSON 中的均值与工作量为便于分析的浮点展示。未使用功率模型的最低负荷点，未做分档或功率换算。

[专项自检](../checks/infer_tests.py) 的 run() 覆盖缺时、负数、全零周、超额在线、到期、部分执行、预留、期初余额、专用组、连续比例及跨两次午夜的状态续算。在 step2 目录可用 `python -B -c "from checks.infer_tests import run; print(run())"` 单独运行。

