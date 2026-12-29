# 给续7的联算说明 · JointPower Step1 修订 1.1

**续7沿用现有调度逻辑和业务格式。** 提交排定后的实际执行量和物理占用。续6不改变任务次序、作业时长和卡位。当前只发布单日规划情景，保留跨日两小时的输入与推理分支测试。

## 最小调用

从仓库根目录运行，先用[混合日](cases/mixed/)核对目录结构。若输出目录已存在，查看返回的 `output_dir` 获取新编号。

~~~powershell
$py = ".\step4\.venv\Scripts\python.exe"
$n = "JointPower/step1/revision_1_1"
& $py -B -X utf8 -m JointPower.step1.revision_1_1.run_case "$n/cases/mixed" --out "$n/results/workload_01"
~~~

|交付目录|内容与约束|
|---|---|
|`business/manifest.json`|保留 `schema_version=JP-annual-1.0`、`mode=planning`、`policy_version=JP-rho-1`。场景、站点、设施、布局和业务版本须相符。北京时间 +08:00 整秒，起止对齐自然刻钟，左闭右开，终点至多为当日次日零点。|
|`business/` 资源与任务|`hosts.csv`、`host_states.csv` 覆盖逐机全时段，`card_states.csv` 登记运行机剩余卡。`training_jobs.csv`、`training_slots.csv` 提交完整落在期内的作业及实际卡位。无作业仍交两张表头。|
|`business/` 推理|`inference_groups.csv` 固定同质组及部署编号，`inference_slots.csv` 给实例与物理槽位，`inference_load.csv` 逐组逐段给实际比例。新部署由双方核对事前特征，不能提交实测参考瓦数或预测结果。|
|`site/` 由续6维护|`site.json`、`weather.csv`、`power_catalog.json`。目录契约的 `model_commit` 保持 `9945bdfded764e3910944d83623a4272ef364c8f`。空闲或待机须有正有限数值和非空文字来源，已声明的六项硬件属性逐项匹配。|

## 三个比例和状态

- `rho_online_exec`、`rho_batch_exec`、`rho_exec` 是相对同部署充分供应参考吞吐量的实际执行比例。每项在 [0,1] 内，分项和不得超过 1，与合计差不超过 1e−12。零和满载身份须一致。保留原精度，`1e-05` 与 `0.00001` 等值。避免以队列长度、GPU 利用率、并发比例或瓦数比代填。
- `shared` 限同服务、同分母、同质且实例均衡。`(0.03,0.20,0.23)` 与 `(0.16,0.07,0.23)` 在[相同执行量样例](cases/equal_execution/)中各按 0.23 计算一次。异构组分开。`online_only` 批量为 0，`batch_only` 在线为 0、使用独立部署号且 `batch_transfer[deployment_id]` 填写可读的迁移依据，迁移仍为 `not_yet_validated`。
- 保持部署而执行量为 0 时提交零行值，代理只影响功率，实际执行量仍是 0。卸载后终止组的有效期，不再造执行行，改报真实整机或剩余卡状态。`off` 明确断电才计零。

## 回执与异常

`integration.json` 并列保留输入契约、原始与生效文件摘要、转换记录及实际执行身份。核对 `executed_rule=JP-rho-2/planning_continuous_v1`、`actual_policy=planning_continuous_v1`、`model_version=bb6c430dfa6b5aab7c5a31e14508e5ff4b27212f287250f84e66ed70013323d1`，要求 `receipt_check=PASS`。`model_inventory.json` 中的 `registration` 表示原模型登记。

结构拒绝或版本冲突时命令非零退出，Python 抛出 `ValueError`，查 `rejection.json`，不接收该次结果。成功后先看 `summary.json` 的 `status`、`valid_s` 和 `missing_s`。`partial` 保留可算组和分项，按 `issues.json` 追溯缺口，完整入口指标留空。`scenario` 仍属情景。跨日原样例只加 `--inference-only`，返回 `scope=input_and_inference_only`，无跨日入口指标。热状态丢失后禁止用下一时段天气自行重置。
