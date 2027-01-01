# 参数追溯核验接口

仅核对固定 36 个专业样例和 16 条轨迹的追溯记录。检查器只读文件，不导入候选模型。运行方须另外证明台账由真实生产函数生成。

## 36 组专业层级

沿用 1.1 版 `audit/choices/layers.json.gz` 的 checks、receipts。每个 L/B 组合各有唯一记录。同一配置仍使用原始登记档案、dtype=bfloat16、kv-cache-dtype=auto。专业解析结果和实际输入投影以原件为准，不能从台账倒推。

新增 `NEW/audit/kv_projection.json`，UTF-8 无 BOM。根对象含 cases 数组。每条记录有 L、B、rows 三个字段，允许附来源路径、原件摘要、输入身份和运行信息。示意结构如下，仅展示键名，空数组不能通过检查。

~~~json
{"cases":[{"L":"L4","B":"B5","rows":[]}]}
~~~

每组 rows 取该部署组的真实最终台账行，不能按期望手填。允许保留无关行，但不得混入另一组的同名行。若内部字段改名，保留能与原始记录逐行对照的无损导出。核对以下记录。

1. 路径尾部为 `.context.deployment_dtype.dtype` 的行保留 raw、kv_source、kv_bytes、status、model_used 与 consumers。消费者 `selected L/B via KV features` 唯一，提供 status 和 features。固定样例下 L4 六组该消费者为 used 且对应三列，其他 30 组为 not_triggered 且为空。dtype 在解析器中仍为 used。`.context.deployment_dtype.kv-cache-dtype` 的 auto 不得冒认来源。
2. 三列为 `x_p5_kv_mean_request_bytes`、`x_p5_kv_p95_request_bytes`、`x_p5_kv_max_request_bytes`。在 L4 实选时，对应 `.features.字段名` 行均应为 used、model_used=true，effective 与当次真实模型输入、独立算式和固定样例一致。其他层级若留这些未选中行，不得置真。
3. 此处统计限定于给定样例。其他版本和输入按真实依赖判定。其余显式覆盖、外部给值和缺省情形须另有试验。

## 16 轨与 20 条部署组记录

按 NEW/results/场景/轨迹 下的 `effective.json`、`selection.json.gz`、`deployments.json.gz` 既有字段及部署组号关联。gpu_profile_id 行保留 group、run_id、raw、effective、status、model_used 与 selected_dependencies。后者为该来源实际供给所选 L/B 输入的特征名数组，按组去重，不使用查表候选全集代替。

检查器从真实模型列和 Step8.reference_profile 的来源及依赖记录取交集，独立比对固定情景下的 HBM 带宽、容量、互联带宽、精度匹配峰值算力、额定功率。来源行和每条选中列应一致。这里检查档案标识的间接作用，不要求把标识字符串直接传入 GPU 预测器。

## 结果解释

正式检查命令见上层 README。返回码 0 且 mode=fixed_fixture_export_only 才说明固定样例回读通过。`--self-test` 只检验工具自身能否拒绝构造的错误。其他输入的正反例、调用过程及真实性仍须在 NEW 独立验证。
