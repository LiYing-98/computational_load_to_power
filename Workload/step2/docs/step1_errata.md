# Step1 复用、勘误和版本依据

审查基准为 [Workload/step1 固定提交](https://github.com/LiYing-98/computational_load_to_power/tree/98e24cbce60b8094d1f0775f1d50872a2d3eb134/Workload/step1)。本轮沿用本地源数据和算法，修订并入 Step2，原发布件保持原貌。

## 版本与输入

- 见 [原审查清单](../audit/step1_review_files.csv)、[逐文件对照](../audit/step1_diff.csv)。以审查清单中的 129 条为母集，119 条同摘要，5 条仅发布版存在，另 5 条内容有差异。仅发布版含 .gitattributes、configs/experiment.json、review 下的发布说明、差异清单和核验程序。差异涉及 README、交付清单、环境记录、报告生成源和报告，归因于路径脱敏、发布链接和摘要重建。此比较不涵盖本地独有的原始包。复用的采样、推理、接口代码同源。
- 本地 Step1 的 source/Workload_step1_执行包/experiment.json 版本 Workload_step1-v1.0，SHA256 为 efc23ca0d1ca4050b141d73d5fe00c5d17ddc4b00dda9f50732a82522312da67。运行时只从该执行包读取配置指定的两份样本。逐场景 run.json 保留实际输入路径、字节数和摘要，独立验收再与本期参照核对。Step2 执行压缩包 SHA256 为 47139419cb52ccf1ff0fe18c844e9b94704bf4cdb5d9fec31339742a4abb98e9，解包留在 source/。
- Step1 验收记录 607 项通过，0 项失败，另有原始请求日志、网站逐批队列证据两类缺口。未将旧报告的数值或旧提交表用作生成输入。课题的历史覆盖限制继续保留。

## 修订对照

|原依据|Step2 落点|本次处理与原因|
|---|---|---|
|Step1 设备预算公式 05、06，训练与推理各自分池|engine/inventory.py|只算一次。公共 IT 统一取峰值 public_it_peak_kva，弃用训练运行值。完整单元数和训练设备数先后向下取整，余量留给推理。使用精确十进制及分数整除，临界点不经过浮点舍入。|
|Step1 网站汇总来源说明|报告生成源、报告与本页|网站训练汇总取 `summary.training`，推理汇总取 `summary.business`。网站原始运行的 37,988 项与 PCG64 重抽结果分列，禁止把网站条数写成模拟目标。|
|src/sampling.py|engine/training.py|保留 168 格、小时→源整行→分钟的抽取顺序和最近目标停止规则。抽样时长和总卡数保真，按目标设备折整机，加入绝对台时目标、连续前史、拒绝与实际排程。|
|src/inference.py|engine/inference.py|提取完整周校验、抽周、逐周归一化、在线优先和批量方式一。去除固定日历和网站请求率依赖，加入同质组、预留、专用池、初态及到达批次追踪。|
|src/interface.py 和续6原协议、检查器|engine/delivery.py、checks/physical.py|从接口探查扩展为标准文件导出、按物理卡位及时间求交的独立复验。使用原协议验证短样，年度按块读取，留存区间与摘要。|

49.11 MW 下，原训练端使用 104 kVA 得单元 1,363.76 kW，36 单元只需 49,095.36 kW。统一采用 105 kVA 后每单元 1,364.75 kW，36 单元须 49,131 kW，故只取 35 单元，训练 672 台、推理 1,568 台。50 MW 下有 2,304 台，20% 为 460.8 台，旧取整会给训练 461 台，新规则为 460 台、推理 1,844 台。A 的 30% 仍为 691 台，单靠 A 不能识别这两处错误。

本期新增的排程、小时和刻钟统计属于业务推演。跨设备沿用样本秒数是情景假设，不证明加速效果。详见 [业务报告](../reports/final_research_report.md)。
