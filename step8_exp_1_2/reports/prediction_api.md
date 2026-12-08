# 相对功率接口与实测部署示例

当前开发集锁定模型为 `B3_extra_trees`。常规调用传入相对参考吞吐量情景和以下参考部署字段。

- `x_deployment_max_num_seqs`
- `x_hardware_gpu_model`
- `x_hardware_num_gpus`
- `x_model_benchmark_total_params_billions`
- `x_model_benchmark_activated_params_billions`
- `x_model_benchmark_weight_precision`
- `diag_architecture_class`

在仓库根目录执行以下命令可复算第一个案例。示例文件内的实测参考功率仅参与最后一步乘法。删除该项时，接口仍返回相同的相对功率，绝对功率字段为 null。

```powershell
& .\step4\.venv\Scripts\python.exe -B step8_exp_1_2/scripts/predict_power_ratio.py step8_exp_1_2/03_modeling/examples/mid_load.json
```

两个案例来自历史确认模型，按实测负荷、功率区间及 pair_id 顺序选择。直接调用锁定工件的结果与对应历史确认逐对预测一致。

- P0010_P0014，Qwen/Qwen3-235B-A22B-Thinking-2507，4×B200，gpqa。C_ref=128、目标扫描 C=64，实测 Q_ref=0.3210 req/s、目标 Q=0.1779 req/s。情景 ρ=0.5541 时，预测 k=0.9342，实测 k=0.9618。提供实测参考 3069.48 W 后得到 2867.45 W，目标实测 2952.21 W。
- P0123_P0130，openai/gpt-oss-120b，1×B200，gpqa。C_ref=1024、目标扫描 C=512，实测 Q_ref=9.8645 req/s、目标 Q=8.8195 req/s。情景 ρ=0.8941 时，预测 k=1.1125，实测 k=1.1467。提供实测参考 779.02 W 后得到 866.63 W，目标实测 893.27 W。

仅给出显式参考工况 `regime="backlogged_reference"` 时，返回定义性 k=1。变负荷模式要求 0<ρ<1，按训练数据检查已观测类别与数值范围、共同并发上限/GPU 类型/卡数条件，并要求该条件下训练 ρ 覆盖输入，最近观测距离至多 0.05。超范围或缺乏局部观测时返回空结果及具体状态。坐标邻近程度衡量训练数据支持，固定部署变外部请求供给的迁移状态为 `not_yet_validated`。

主模型只预测 k。给定实测参考 W 时，返回的是以其为条件的功率估计。若在其他应用中用外部预测的参考功率替代实测参考，则需要重新评估组合误差。

运行 `scripts/ratio_examples.py` 可重新生成两个案例及本说明。
