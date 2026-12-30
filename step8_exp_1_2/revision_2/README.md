# B0–B5 原始相对功率推理

外部指定层级、需求比例 ρ 和参考工况事前特征 X。接口在 **[0,1]** 上直接返回原冻结模型的无量纲功率比 **k**。示例 P0010 的 B3 在 0 处为 0.855879，在 1 处为 1.023950。旧局部下界约为 0.100749，该点的 0.897882 不会替代零端点。

原研究用目标与参考工况的请求吞吐量之比代理需求，用两者 GPU 卡组稳态总功率之比作为目标。ρ 由外部给定，0.473 表示 47.3%。并发上限 C 是参考部署特征，不能拿并发比或 GPU 利用率替代 ρ。**0 处输出不能解释为实测空闲功率，1 处输出不重定义参考工况。** 训练外精度和固定部署改变外部请求到达率的迁移效果均未获实测验证。接口不选层、不算 W、不承担最终计量，返回 `transfer_validation_status=not_yet_validated`。

## 从仓库根目录调用

使用本地 Python 3.12.14、scikit-learn 1.7.2，完整版本见 [环境回执](evidence/environment.json)。以下 PowerShell 命令逐层运行 [六个 JSON 样例](examples)，均已核对输出。只运行一层时可把循环换成单独指定 `B3.json` 的命令。

```powershell
$py = '.\step4\.venv\Scripts\python.exe'
$dir = '.\step8_exp_1_2\revision_2'
& $py -B -X utf8 "$dir\raw_ratio_v2.py" "$dir\examples\B3.json"
foreach ($level in 'B0','B1','B2','B3','B4','B5') {
    & $py -B -X utf8 "$dir\raw_ratio_v2.py" "$dir\examples\$level.json"
}
```

Python 可直接调用。样例按参考行 P0010 提取标准特征，调用参数中不带行号。`predict_many` 保留同一部署各比例的顺序和重复值。

```python
from step8_exp_1_2.revision_2.raw_ratio_v2 import predict, predict_many

print(predict("B1", 0.473)["k"])  # 0.9208199185618988
x = {"x_deployment_max_num_seqs": 128}
print(predict("B2", 0.473, x)["k"])  # 0.8874176841713913
print([r["k"] for r in predict_many("B2", [0, 0.473, 1], x)])
```

例如 [B3 输入](examples/B3.json) 的输出节选如下。完整结果另有权重、协议、代码和候选锁摘要与锁定时间，见 [B3 实算记录](evidence/B3/actual.json) 的 `cases.example_473`。

```json
{
  "level": "B3", "support": "full", "candidate_id": "B3_extra_trees",
  "policy_version": "raw_ratio_v2", "rho_request": 0.473,
  "k": 0.9246359022377066, "prediction_available": true,
  "physical_warning": null, "unavailable_reason": null,
  "transfer_validation_status": "not_yet_validated"
}
```

## 六层绑定与标准输入

工件位于 [原工件目录](../03_modeling/artifacts)。按 [原锁](../03_modeling/candidate_lock.json) 中的 `level_winners` 与 `artifact_hashes` 联合核验。原主候选 B3 保留，B5 的 `L3_reference` 仅标识训练范围。运行时只需显式给出所选层的标准输入。**[有序字段字典](evidence/ordered_features.json)** 按 B0 至 B5 逐列列出位置、类型、单位、公式及缺失规则。最终列序以 [原协议](../00_protocol/model_protocol.json) 的 `levels.Bn.columns` 和原工件 `spec` 为准。

| 层级及示例 | 原工件 | 原始列数 | 按序输入 |
|---|---|---:|---|
| [B0](examples/B0.json) | full__B0_constant.joblib | 0 | 接口校验 ρ，原常数分支接收等行数零列矩阵 |
| [B1](examples/B1.json) | full__B1_ridge.joblib | 1 | ρ |
| [B2](examples/B2.json) | full__B2_extra_trees.joblib | 2 | ρ、C |
| [B3](examples/B3.json) | full__B3_extra_trees.joblib | 8 | ρ、C、GPU 型号、卡数、总参数量、激活参数量、权重精度类别、架构类别 |
| [B4](examples/B4.json) | full__B4_extra_trees.joblib | 27 | ρ 和 [Step8 契约](../../step8/02_feature_engineering/feature_contract.json) `levels.L1.columns` 的 26 列 |
| [B5](examples/B5.json) | L3_reference__B5_extra_trees.joblib | 57 | ρ 和同一契约 `levels.L3.columns` 的 56 列 |

- `rho_request` 是有限双精度数值，含 0、1 和最邻近的区间内浮点数。精度敏感的十进制请求用 JSON 原文调用 `request` 或传入 Python `Decimal`。若原数转换后误落端点则拒绝。上游已自行舍入成浮点端点时，接口无法恢复丢失的小数位。
- B0、B1 可省略 `reference_pre_features`。其余层按名称完整传入该层参考列，接口按协议排列。C 即 `x_deployment_max_num_seqs`，单位为序列数。C 和 `x_hardware_num_gpus` 必须为正整数。参数量用十亿参数，权重用字节，容量用十进制 GB，带宽用 GB/s，额定功率用 W，算力用 TFLOP/s。类别为非空字符串。请勿传历史 ID、资格标记、实测指标、标签或额外列。
- 允许未知值的字段仍须给键，JSON 用 `null`，Python 可用 `None` 或 `NaN`。未知不能补成 0，相关派生量必须一致。例如 P0151 的匹配峰值算力可以缺失。B5 中 MLA、混合注意力的 GQA 比及适用标记为结构性 0。明确不适用纯 Transformer 分层的混合架构保留相应计数、比例和适用标记的 0。校验器只核对可判定关系，不推算替代输入。
- B1 由 [原推理函数](../scripts/ratio_methods.py) 使用 ρ 和五项 `max(0, ρ−s)`，节点为 0.10、0.25、0.50、0.75、0.90。B2～B5 用原预处理器的数值中位数和缺失指示，类别众数及独热编码，未见类别由 `handle_unknown=ignore` 处理。每个森林均为 128 棵树。原始阶梯、局部下降及 k>1 均保留。
- [新入口](raw_ratio_v2.py) 加载前核对锁、协议、代码和权重字节。B4、B5 只读 Step8 列定义。历史范围、邻域和 5 个百分点空档均不参与推理。没有参考功率、历史表、旧策略函数或 Step8 预测依赖。[严格版](../scripts/predict_power_ratio.py) 和 [首次修订版](../revision/planning.py) 保持原语义，继续分别承担旧范围拦截及高端衔接。
- 输入、工件或非有限输出异常时，Python 抛出带原因的异常，批次整体失败。命令行返回非零退出码并向标准错误输出 JSON。有限非正 k 保留原值，`physical_warning` 标记物理异常，应检查输入和原模型响应。本轮实际全域扫描未发现非正输出。

## 复核与证据

从仓库根目录执行一条总验收命令。程序只在本目录更新证据和示例，原件变化或任何一项失败返回非零。保留首次原件清单，复核时请使用同一冻结工作区。

```powershell
& .\step4\.venv\Scripts\python.exe -B -X utf8 .\step8_exp_1_2\revision_2\verify.py
```

| 层级 | 历史回放 | 网格预测 | 补充案例 | 网格 k 范围 | ρ=0 | ρ=0.473 | ρ=1 |
|---|---:|---:|---:|---|---:|---:|---:|
| [B0](evidence/B0/comparison.json) | 415 | 101 | 15 | 1～1 | 1 | 1 | 1 |
| [B1](evidence/B1/comparison.json) | 415 | 101 | 30 | 0.777286～1.036752 | 0.777286 | 0.920820 | 1.036752 |
| [B2](evidence/B2/comparison.json) | 415 | 57,065 | 30 | 0.685407～1.043897 | 0.696367 | 0.887418 | 1.010704 |
| [B3](evidence/B3/comparison.json) | 415 | 57,065 | 35 | 0.539666～1.202346 | 0.855879 | 0.924636 | 1.023950 |
| [B4](evidence/B4/comparison.json) | 415 | 57,065 | 36 | 0.535216～1.199563 | 0.873921 | 0.940513 | 1.011880 |
| [B5](evidence/B5/comparison.json) | 379 | 45,248 | 38 | 0.523747～1.237025 | 0.852004 | 0.925879 | 1.004473 |

后三列取 P0010 示例，B0 和 B1 无部署输入。2,454 条历史预测与归档逐条一致，216,645 个网格点与原函数逐点一致，其中 32,437 个 k>1。184 例补充输入独立复算，B1 的单条、批量及手算最大差为 2.22×10⁻¹⁶，其他五层为 0。预先固定相对、绝对容差各 10⁻¹²。这里比较的是相同工件的推理结果，不能据此判断对实测功率的预测误差。

1. [预期](expectations.json) 与 [基线](baseline.py) 先核环境、评价回执、16 个工件及历史文件字节摘要。首次清单包括本地阶段原有 220 个文件和一份 Step8 契约。[前清单](evidence/original_before.json) 和 [后清单](evidence/original_after.json) 一致。[新增目录清单](evidence/revision_2_manifest.json) 单列，不含自身和 Python 缓存。
2. [实算](actual.py) 逐层启动新进程，只从原始配对表取确认集非自配对键与 ρ，连接参考行，B5 仅在历史复核和扫描中筛选对应参考行。去除标识后调用，写完所有实算文件才读取归档预测值。接口调用期间拦截历史表访问、重新拟合及支持域判断，检查传入原函数的完整矩阵，并做单条、批量、重复和 [交错调用](evidence/alternating.json)。
3. [独立复算](independent.py) 不导入新入口，按原锁重建绑定和输入，按 `support + split + candidate_id + pair_id` 一对一比对。代表点另按常数、Ridge 系数与原变换后逐树均值交叉验证。每层 `evidence/Bn/` 的 `history_inputs.parquet`、`reference_inputs.parquet` 为输入，`history_diff.csv`、`grid_diff.parquet` 提供逐条差异，`boundary_proof.json`、`cases.json`、`actual.json`、`cases_diff.json` 对应越界证据、输入、实际调用与独立对照。
4. [总回执](evidence/status.json) 和 [分层表](evidence/acceptance.csv) 汇总 A～F。分层表中 `0`、`473`、`99`、`1` 是示例 ρ=0、0.473、0.99、1 的 k。各层 `negative.json` 共 454 项异常、告警与回归检查。[审查及修订记录](review.json) 关联四个真实失败反例与复测结果。两份旧版入口的 [修订前回放](evidence/old_before.json) 和 [修订后回放](evidence/old_after.json) 一致。
