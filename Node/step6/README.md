# Node_step6　规划阶段推理服务器平均功率与调节端点

**当前程序为 v6.2。** 本次只修正同窗 NG 与 NGC 的有效时长、覆盖率约束，以及规模试算的闲卡和 B 区间校验。见[程序修正报告](revision_6_2/report.md)、[验收清单](revision_6_2/acceptance.csv)、[30 个补充请求对照](revision_6_2/comparison.csv)和[接口约定](audit/engine.md)。研究成果、模型和所有证据等级沿用 v6.1。

**研究版本 v6.1。** 请先读[专项修订报告](revision_6_1/report.md)、[原版勘误](revision_6_1/errata.md)和[本次 17 项验收](revision_6_1/acceptance.csv)。原报告、原决策和 20 项验收按发布时状态保留。新版收紧物理约束并拆分三种复核路径。仅有本目录时运行下列公开回放，不能提交新输入。无绝对权重但有核验后的上游特征、预测和 B3 时可用 [frozen 示例](revision_6_1/frozen_P0010.json)。原 profile 示例需要绝对权重。

```text
python -I -B -S -X utf8 Node/step6/revision_6_1/replay61.py
python -B -X utf8 Node/step6/run.py single --input Node/step6/revision_6_1/frozen_P0010.json
```

**无现场功率标定也可开始。** 需要给定模型与任务、精度、卡型和实装映射、并行与参考并发上限、相对需求 ρ。可先得到支持内的 GPU 组功率。整机还需要未参与卡的运行态依据，以及同一输入边界的 B 或 C 与 R。缺项时工具保留已知量和原因。**整机预测精度尚未独立验证。**

[决策摘要](decision.md) · [完整研究报告](report.md) · [接口与边界](audit/engine.md) · [逐项验收](audit/acceptance.csv) · [复现与核验](reproducibility/README.md)

## 直接运行

以下命令在研究仓库根执行。python 代表现有研究解释器，本机可用 `Node/step4/.venv/Scripts/python.exe`。独立复核只依赖 Python 标准库，无需原始缓存。模型查询和研究重建另需已核验的本地工件与依赖。

```text
python -I -B -S -X utf8 Node/step6/reproducibility/review.py
python -B -X utf8 Node/step6/run.py single --input Node/step6/examples/profile_P0010.json
python -B -X utf8 Node/step6/run.py single --input Node/step6/examples/profile_P0123.json
python -B -X utf8 Node/step6/run.py batch --input Node/step6/examples/queries.jsonl --output Node/step6/.runtime/my_answers.jsonl
python -B -X utf8 -m unittest discover -s Node/step6/tests -v
python -B -X utf8 Node/step6/reproducibility/rebuild.py
```

首条命令核查交付摘要、历史组合、固定 B、留出、计量及情景计算。最后一条在全新临时目录重建并逐文件比较，缺 ORFEO 缓存可用 `--skip-raw` 限定复算。禁止用 -O 关闭断言。批量输出路径放在 .runtime 下，避免覆盖已验收文件。

## 给规划人员的输入样例

[四卡样例](examples/profile_P0010.json)与[单卡样例](examples/profile_P0123.json)使用无运行 ID 的完整 26 列 L1 特征。下面的短写引用冻结部署键获取事前字段，也不输入实测参考功率。

```json
{"op":"node","host_id":"planned-01","deployment_id":"layout-A","state":"S2","scope":"all","boundary":"AC_input","installed_ids":["0","1","2","3"],"active_gpu_ids":["0","1","2","3"],"anchor":{"method":"artifact","ref_id":"P0010","level":"L1","rho":0.5},"B_W":500,"B_source":"planning assumption","count":100,"hours":8760}
```

本例预测 GPU 组 3,054.93 W，假定 B=500 W 得 3,554.93 W/台。去掉 B_W 且不提供分项，只返回 GPU 和缺项。指定 C_W 与 R_W 可用分项式，不能再相加 B。存在额外卡需改 scope 为 active，并按卡号填 idle_W。程序不会默认为 0。拒答、超支持、多人共享一台、条件区间与同机对照见 [21 个请求](examples/queries.jsonl)、[完整响应](examples/responses.jsonl)、[短表](results/examples.csv)。

## 从哪个结果开始

|问题|文件|
|---|---|
|历史 GPU 满载与组合精度|[绝对评分](results/absolute_scores.csv)、[组合指标](results/gpu_metrics.csv)、[每层每对](results/gpu_pairs.csv)、[覆盖变化](results/gpu_matched.csv)|
|事前输入与可达范围|[特征契约摘录](results/feature_availability.csv)、[实际调用](results/profile_grid.csv)、[物理边界](audit/boundaries.csv)|
|是否可用固定 B|[固定值预算](results/fixed_B.csv)、[十种方法](results/bw_summary.csv)、[闲卡影响](results/orfeo_cost.csv)|
|整机情景、容量、调档|[事前情景](results/planning_scenarios.csv)、[阈值](results/capacity_thresholds.csv)、[变化区间](results/planning_changes.csv)、[原报端点](results/endpoints.csv)|
|覆盖、授权、数据和补测|[覆盖](results/coverage.csv)、[字段](results/field_dictionary.csv)、[来源](audit/sources.csv)、[最少测量](results/measurement_plan.csv)|
|图表与验收|[六张图及源表索引](figures/index.csv)、[随包检查](audit/verify6_after.json)、[输入保护](audit/frozen_after.json)、[重建日志](audit/repeat.json)|

历史配对的 ρ 来自真实运行，属于 X。单独给定相对需求与假设 B 属于 P 情景。K 只有合成路径通过。全部示例均无正式权限，不能用于保证削减或配电峰值设计。
