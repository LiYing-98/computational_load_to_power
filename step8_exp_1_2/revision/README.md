# Step8_exp_1_2 在线推理 GPU 变负荷预测接口修订

**规划入口为 `planning_continuous_v1`。** 对具有原 B3 部署支持的参考工况，最低有效需求比例至最高有效需求比例直接调用冻结 ExtraTrees。超过最高有效比例后连接到参考工况，100% 时严格取 `k=1`。树的阶梯变化、局部下降和 `k>1` 均保留。

[修订报告与三张曲线](report.md) · [联合接口移交](handoff.md) · [验收回执](evidence/acceptance.json) · [旧严格接口](../scripts/predict_power_ratio.py)

## GPU 接口

从仓库根目录运行。使用原数值环境 `step4/.venv`，Python 3.12.14、scikit-learn 1.7.2，完整版本见[原环境](../reproducibility/environment.json)和[实测环境](evidence/acceptance.json)。不下载或训练模型。

```powershell
$py = ".\step4\.venv\Scripts\python.exe"
$r = "step8_exp_1_2/revision"
& $py -B -X utf8 "$r/planning.py" "$r/examples/bounds.json"
& $py -B -X utf8 "$r/planning.py" "$r/examples/predict.json"
```

CLI 接受 UTF-8 JSON 对象文件，参数 `-` 可从标准输入读取。`op` 为 `bounds` 或 `predict`，默认预测。字段与 Python 同名，比例用数值 0.473 表示 47.3%。完整示例见[边界](examples/bounds.json)和[直接预测](examples/predict.json)。

```python
import json
from pathlib import Path
from step8_exp_1_2.revision.planning import get_bounds, predict_power_ratio, predict_many

req = json.loads(Path("step8_exp_1_2/revision/examples/predict.json").read_bytes())
features = req["reference_pre_features"]
bounds = get_bounds(features)
point = predict_power_ratio(0.473, features)
assert point["prediction_method"] == "direct"
assert point["original_support_status"] == "sparse_rho_neighbourhood"
assert point["predicted_power_W"] is None
curve = predict_many([bounds["rho_min"], 0.473, bounds["rho_max"], 0.99, 0.9999, 1], features)
```

### 输入约定

- `relative_request_load` 为 ρ = Q / Q_ref。Q 为估计请求吞吐量（req/s），参考为该部署及该 `max_num_seqs` 下充分供应的工况。原实验用稳态输出 token/s 除以全程每请求平均输出 token 数估计 Q。不要以并发上限比例、GPU 利用率或 token 吞吐量比替代。批量接口的 `rhos` 为同一部署的多个 ρ。
- `reference_pre_features` 恰好含七项。`x_deployment_max_num_seqs`、`x_hardware_num_gpus` 为正整数，`x_hardware_gpu_model` 为 GPU 型号，`x_model_benchmark_total_params_billions` 和 `x_model_benchmark_activated_params_billions` 为以十亿计的总参数和激活参数，`x_model_benchmark_weight_precision` 为权重精度，`diag_architecture_class` 为架构类别。禁传身份、目标功率、实测吞吐等额外字段。
- `regime` 默认 `variable_load`，恰好等于 1 时派发参考点。显式 `backlogged_reference` 可省略比例或传 1。相对参考点只表达恒等式，独立使用时可以不传特征，规划中的绝对功率和部署身份仍须由 Step8 核验。
- `measured_reference_power_W` 仅供独立评价。正有限实测 W 只参与最后的乘法。规划不传此参数。

### 返回约定

| 字段 | 解释 |
|---|---|
| `prediction_available`、`prediction_method` | 判断是否有值及其来源。`direct`、`high_endpoint_interpolation`、`reference_anchor`、`not_available` |
| `predicted_power_ratio`、`predicted_power_W` | 无量纲 k 与可选单实例全卡组 W。未传参考 W 时后者为空，无值时二者均为空 |
| `support_status`、`original_support_status` | 保留原研究状态。内部空档仍为 `sparse_rho_neighbourhood`，高段仍为 `outside_observed_rho_range`，充分供应为 `defined_reference_anchor`。未执行支持判断时可为空 |
| `rho_min`、`rho_max`、`nearest_training_distance`、`k_end` | 联合键的训练端点、与最近训练比例的绝对距离、末段采用的原树端点预测。非适用字段可为空。需要边界请调用 `get_bounds` 并检查 `bounds_available` |
| `candidate_id`、`model_sha256`、`policy_version` | 冻结候选、登记权重摘要及接口版本 |
| `unavailable_reason`、`warnings`、`transfer_validation_status` | 明确缺失原因与诊断。迁移验证固定为 `not_yet_validated` |

零需求返回 `zero_demand`，低于下限返回 `below_minimum_load`。原部署不受支持时返回 `outside_reference_feature_support` 或 `unobserved_reference_configuration`。负值、过载、非法类型、非有限数、精度跨越 0 或 1 的 JSON 数值、缺文件、摘要不符及无效末段端点均不输出预测。应用必须检查可用性，不能将空结果当作 0 W。

## 复核与复现

```powershell
& $py -B -X utf8 "$r/verify.py"
```

完整验收需要同一工作区的原 GPU、Node、Cluster、JointPower 及其本地依赖。程序分进程执行 GPU 单测、适配单测、部署扫描、历史逐对复核、重绘曲线及两版联合小例，前后比对 [5,651 项原始清单](evidence/before.json)。只更新本目录的验收输出，原指纹基线不会被重建。可分别运行以下命令。

```powershell
& $py -B -X utf8 "$r/test_planning.py" -v
& $py -B -X utf8 "$r/test_adapters.py"
& $py -B -X utf8 "$r/check_scan.py"
& $py -B -X utf8 "$r/evaluate_history.py"
& $py -B -X utf8 "$r/plot_curves.py"
& $py -B -X utf8 "$r/check_joint.py"
& $py -B -X utf8 "$r/audit.py"
```

历史严格接口仍在原路径，复核时 `0.473` 会被原接口拒绝。以下命令沿用本次示例，移除新版 CLI 的 `op` 字段。

```powershell
& $py -B -X utf8 -c "import json,sys; sys.path.insert(0,'step8_exp_1_2/scripts'); import predict_power_ratio as api; q=json.load(open('step8_exp_1_2/revision/examples/predict.json',encoding='utf8')); q.pop('op'); print(api.predict_power_ratio(**q))"
```

原 Node 的 `method='replay'` 仍只处理 X 类历史配对。`evaluate_history.py` 使用原入口逐条复核，`check_joint.py` 会在独立进程复算旧规划标准点和两套原始归档。原科研全流程另见[冻结复现说明](../reproducibility/README.md)，本修订不运行拟合步骤。
