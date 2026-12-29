# 联合功率调用移交

## 选择调用入口

**在规划进程中直接使用 `joint_planning.Predictor` 或 `joint_planning.run_case`。** 旧路径保持 `JP-rho-1`，原项目不会自动切换。新路径为 `JP-rho-2/planning_continuous_v1`。两版需要独立 Python 进程，避免原模块同名、运行缓存及权重登记冲突。请先导入联合入口，再开始推理。只需要比例时可在独立进程直接调用 [GPU 接口](README.md)。

从仓库根目录运行两小时算例。输出目录必须是新路径，已存在时按原规则拒绝。加 `--inference-only` 只跑业务输入检查与推理链。

```powershell
$py = ".\step4\.venv\Scripts\python.exe"
$r = "step8_exp_1_2/revision"
$jp = "JointPower/step1/revision"
& $py -B -X utf8 "$r/joint_planning.py" "$jp/cases/within_day" --out "$r/.runtime/demo_frozen"
& $py -B -X utf8 "$r/joint_planning.py" "$jp/cases/artifact" --out "$r/.runtime/demo_artifact"
```

嵌入现有规划程序时，沿用已通过业务校验的组、目录和实际执行比例。下面是单组调用示例。

```python
from step8_exp_1_2.revision.joint_planning import Predictor

predictor = Predictor()
if predictor.error:
    raise RuntimeError(predictor.error)
group = dict(group_id="A", service_id="online", deployment_id="D1", pool_mode="shared",
             model_path="frozen", ref_id="P0010", features_key="", gpu_model="B200",
             cards_per_instance=4, instances=2)
ans = predictor.predict(group, {}, "0.473")
assert ans["planning_method"] == "direct"
assert abs(ans["group_gpu_kW"] - 6.054729477225465) < 1e-10
```

`predict(group, catalog, rho)` 只接收已部署且均衡的服务执行段。完整业务入口先进行原有的时段、占用、卡映射及调度检查。`rho` 对应该组 `rho_online_exec + rho_batch_exec`，按原始精度合算后一次推理。未部署时不要传入零需求占位行。

- `frozen` 读取有合法 Step8 L1 参考预测的历史参考键和已登记特征。`features_key` 为空。只有参考 W 来自冻结预测表，所有变负荷比例都实时调用 B3。
- `artifact` 使用非历史编号的新 `ref_id` 和 `features_key`，由 `catalog["features"][features_key]` 提供完整的 26 列 L1 事前特征。参照[现有算例](../../JointPower/step1/revision/cases/artifact/)。保留特征列、派生量、GPU 属性、并行映射、卡数及 CatBoost 工件核验。相对模型从中取原七项特征，禁止实测 W 或标签。
- 当 `status="scenario"` 时，`reference_W` 为 Step8 单实例全卡组预测，`predicted_power_ratio` 为实际采用的 k，`planning_group_W = reference_W × k`，`group_gpu_kW = planning_group_W × instances / 1000`。不得再次乘卡数。`group_gpu_kWh = group_gpu_kW × duration_s / 3600`。`status="missing"` 保持缺失并检查 `reason`。
- `planning_method` 描述联合层最终取值。`direct`、`high_endpoint_interpolation`、`reference_anchor` 原样采用 GPU 结果。`zero_proxy`、`low_proxy` 只在合法下限的直接预测通过时使用。`applied_rho` 与 `prediction_method` 对应实际采用点，`original_support_status` 对应原始请求，零需求记为 `not_called_zero`。原拒绝点的 `original_k` 及 `original_group_W` 继续为空。代理点的 `prediction_available` 表示最终有值，不能将代理解释为原请求获得训练支持。
- `policy_version`、`model_version`、`power_rule`、`feature_sha256` 和 `cache_key` 区分新旧策略。缓存保留原始需求字符串、双精度值、业务组、特征与目录身份。`raw_request_sha256` 定位原始请求，`applied_request_sha256` 定位实际采用的 Node 请求。`reference_request_sha256` 定位提供参考预测的同一请求。调用 `predictor.export(新目录)` 可保存逐次请求和 Node 记录。单日入口在 `raw_inference/` 自动保存。

## 版本隔离与文件

修订目录外没有源文件改动。`joint_planning.py` 按 [adapter_pins.json](adapter_pins.json) 验证原文件、补丁和生成文件的 SHA-256，使用独立临时目录组装版本化入口。原 Cluster 清单、Node 受信副本、参考指纹和原模型锁逐层验证。核验失败会中止加载或返回缺失。不要把补丁手工应用到原研究目录。

| 修订文件 | 对应位置及职责 |
|---|---|
| [planning.py](planning.py) | GPU 的 Python 和 JSON 接口，校验原锁、权重与模型实现，查询训练边界及预测 |
| [bridge.py](bridge.py)、[joint_planning.py](joint_planning.py) | 原状态和新方法的联合校验、单实例 W 校核、低需求代理、加载与运行入口 |
| [anchor6.patch](adapters/anchor6.patch) | `Node/step6/src/anchor6.py` 保留 `ratio_api()` 文件核验，规划 `variable` 调用新版并透传诊断。原 X 类回放路径保留 |
| [engine6.patch](adapters/engine6.patch) | `Node/step6/src/engine6.py` 仅对受信规划锚点检查新策略、方法、部署范围和正有限 k。原支持状态不改写 |
| [live_v1.patch](adapters/live_v1.patch) | `cluster/step1/src/live.py` 原会话完成受信文件核验后，在独立副本加载两项 Node 适配。保留硬件、卡位、身份与组功率一致性检查 |
| [jp_rho_v1.patch](adapters/jp_rho_v1.patch) | `JointPower/step1/revision/jp_rho.py` 通过 `get_bounds` 获取边界，删除联合层间断重建与两类插值。100% 可独立使用合法参考 |
| [metrics_v1.patch](adapters/metrics_v1.patch)、[planner_v1.patch](adapters/planner_v1.patch) | 同目录 `jp_metrics.py` 及 `planning.py` 选择新版入口，按新方法统计。工程估算合计仅含低需求代理、零需求代理和末段衔接 |
| [audit.py](audit.py)、[verify.py](verify.py) | 原始清单前后核验及全套验收编排。`evidence/acceptance.json` 提供执行脚本、版本及各输出摘要 |
| [test_planning.py](test_planning.py)、[test_adapters.py](test_adapters.py)、[check_scan.py](check_scan.py)、[evaluate_history.py](evaluate_history.py)、[check_joint.py](check_joint.py)、[plot_curves.py](plot_curves.py) | 单测、区间扫描、历史复核、联调和绘图。`examples/` 存请求，`figures/` 存图与源数据，`evidence/` 存可审计结果 |

运行依赖当前完整工作区。独立 GPU 接口使用本地 `step8_exp_1_2` 的原候选锁、权重及 `scripts/ratio_methods.py`。联合入口还需 `Node/step6`、`cluster/step1`、Step8 参考预测和受信工件、原 JointPower 模块与业务模板。完整日内算例另用本地 Training 和 External 依赖。这些下游材料未复制进本修订。原版入口与新版入口均已在本地实调，未对年度业务做批量重算。

## 联调验收

[验收明细](evidence/joint/acceptance.json) · [38 点对照](evidence/joint/probes.csv) · [Node 请求](evidence/joint/node_calls.csv) · [拒绝用例](evidence/joint/rejections.csv)

- 重放旧版 24 个标准点，原两套小例各 7 张关键表均与归档逐字节一致。两版各核验 12 个反例，包括错误硬件、卡数、缺列、标签、非法比例及精度跨界。
- 新版 38 个点包含 17 个直接点、6 个末段点、4 个充分供应点、3 个零代理、4 个低需求代理、4 个缺失点。两种参考入口都覆盖内部空档、末段、充分供应及低需求。核对 37 条独立 Node 调用，内部和末段均只需请求原比例，无须联合层再请求插值端点。
- P0128 有 Step8 冻结参考预测，缺少 B3 变负荷联合键。旧联合层连 100% 都因缺少范围而拒绝。新版在 100% 返回 639.947041 W，8 实例为 5.119576 kW。0、3%、47.3% 和 99.99% 全部留缺，不虚构最低点。
- 两个既有 2 小时算例各有 10 个运行段、8 个 15 分钟窗、2 个小时窗。逐项复核输入摘要、执行需求合算、实例倍数、分段积分与重采样。训练轨迹、CPU、机内剩余、闲置、非运行 GPU、共享 IT 和固定辅助分项均未变化。`artifact` 小例中 A 组用新特征调用权重，D 组仍用冻结参考。

| 算例 | 推理 GPU 电量，旧 → 新（kWh） | 制冷变化（kWh） | 供电损耗变化（kWh） | 设施入口电量，旧 → 新（kWh） |
|---|---:|---:|---:|---:|
| [within_day](evidence/joint/within_day_trace.csv) · [逐段](evidence/joint/within_day_segments.csv) | 21.656876 → 21.631422 | −0.004910 | −0.001440 | 53.943579 → 53.911774 |
| [artifact](evidence/joint/artifact_trace.csv) · [逐段](evidence/joint/artifact_segments.csv) | 21.455742 → 21.431800 | −0.004619 | −0.001354 | 53.691454 → 53.661539 |

每段的服务器变化和 IT 变化均等于推理 GPU 变化。入口变化等于 IT、制冷及供电损耗变化之和。调度、业务输入、能量积分及各下游物理模型保持原口径。

## 关键文件 SHA-256

执行前后原文件指纹一致，完整路径见 [before.json](evidence/before.json) 和 [after.json](evidence/after.json)。下表前 12 项相对于 `step8_exp_1_2/`，另与本地原发布提交中的对象逐字节对照。

| 文件 | SHA-256 |
|---|---|
| README.md | `770d54aa65994774580042be538586ea83ca60e54613049212430ebde6700752` |
| reports/final_research_report.md | `22317767499e043087e8f4740cf3a8d88363e191e73fa4c6f69f27e4ba24d44a` |
| 01_data/pair_master.parquet | `7eabad1e35908ac614ef9d8ce7a3d9bec8b40c1d6d0398ec705fce6c76654a2f` |
| 01_data/reference_features.parquet | `c58ef613f1a82d33b84511c9be1f5a34e849ba955d5f225f687fd85ac8d89281` |
| 01_data/reference_anchors.parquet | `288a779b4ca9aef8a348d6698904d7e4649d685f9a8e903514cb877f02dae75b` |
| 00_protocol/model_protocol.json | `f50a7f51e2387a4dc940cff9bade9ec4e7f516ec3c44a87605a076b3004c24a9` |
| 03_modeling/candidate_lock.json | `3a26bf5730f7dd2f7899b94d38bbe919f4b7c0b94189ce01bb120aa4dc24b609` |
| 03_modeling/artifacts/full__B3_extra_trees.joblib | `fbfd35a01abad386b84e9adb02633919e898ce01a86b4bf3e60d2ae2d8352c75` |
| 04_evaluation/predictions.parquet | `f246a7ae1b9754d1149c810568ac40ea39b9664ab81df71c9fb1470ead99c3f7` |
| scripts/ratio_methods.py | `24163298ca8937e9e2afca18ba40f46c144423c30d8ec85300ecc34352ce7128` |
| scripts/predict_power_ratio.py | `1729ebd80000a31eeedc3d3e4ec33e6ba6ed2a6243ca81df94dc1d2d5635b537` |
| reproducibility/environment.json | `ab1885f90251de973e18e92f07995460e95dca9b02cbc8c17436b0dbd0070098` |
| Node/step6/src/anchor6.py | `d8f39b0e4fce589a7cb27bc3dd153a0ba56765f050d37715c9aa705cbc9f2169` |
| Node/step6/src/engine6.py | `ffedab14503aaddc9e3a5f54d59451486b23849414fa74801d4d7069f10391f8` |
| cluster/step1/src/live.py | `84255b82c1c24dc39a5fa0da0c3db687a9ee6b88a6a4086568e509528f757396` |
| cluster/step1/src/live_pins.json | `8a45fbbbc8d90ae74bd879127dba8e1c8d9a5f1305d74aec93ce973c2afb7d77` |
| JointPower/step1/revision/jp_rho.py | `9bfba6b9fc25dbd97de9d5e8e2844aa81ab1299f95ac99b84dd6a0984dd6397a` |
| JointPower/step1/revision/rho_evidence/README.md | `16c83263b5f08ec917d7c554d2c785f8f2777ddb2f5d7fa0e5da654735f2ca74` |

原模型清单规范化摘要为 `60c6e2eb415e77dfa30369062eb649cb47e84c1e7ce7a299e856901112051948`。新版 `model_version` 为 `bb6c430dfa6b5aab7c5a31e14508e5ff4b27212f287250f84e66ed70013323d1`，绑定原登记版本、GPU 接口、适配实现及对应补丁。原版复算和全套测试命令见 [README](README.md)。
