# Step 8 / Phase 6.0 论文最终建模全流程任务书

**项目主线：纯事前任务 / 模型 / 硬件 / 部署信息 → 文本 LLM 推理高负载稳态 GPU 功率预测**  
**代码仓库：** `LiYing-98/computational_load_to_power`  
**工作目录：** `step8/`  
**执行对象：** Codex  
**阶段性质：** 论文最终 canonical modeling pipeline。以 Step 7 已形成的方法学经验为参考，从冻结上游数据重新正向构建数据、特征、训练、测试、评估和论文输出。**本阶段不是对 Step 7 的机械复现，也不是继续开放式探索。**

---

## 0. 本阶段的最终目标

本阶段要建立一套以后能够直接支撑论文 Methods、Results、Supplementary Materials 和复现实验的正式流水线：

`Frozen upstream sources → source snapshot → canonical master table → ex-ante feature contract → feature levels → Development / Confirmatory split → Development nested GroupCV → per-level candidate lock → full-Development final fit → Confirmatory evaluation → matched-support analysis → final paper tables / figures / source data`

完成后，研究者应能够回答以下问题：

1. 论文实际使用了哪些原始数据？每一条数据来自哪里？
2. 每一个事前特征如何由原始字段构造？公式、单位、适用条件、缺失语义是什么？
3. L0、L0A、L1、L2、L3、L4 每一层到底输入了哪些字段、覆盖多少 rows / models？
4. Development 和 Confirmatory 是如何按 `model_id` 划分的？是否存在模型交叉？
5. 每个算法用了什么预处理、损失函数、超参数候选？
6. 每一个 outer fold 内部，inner GroupKFold 如何选择超参数？
7. 每一个信息层的 Development OOF 结果、最终锁定算法、target representation 和超参数是什么？
8. 每一个锁定模型在 Confirmatory 上表现如何？
9. 不同信息层 support 不同时，如何做公平的 matched-support 比较？
10. 论文中的每张表和每张图能否追溯到明确的 source data，并由脚本重新生成？

本阶段的核心成果不是“得到一个最低 MAE”，而是得到一套**定义清楚、证据清楚、过程清楚、结果清楚、可重复执行**的论文最终建模体系。

---

## 1. 最高优先级原则

### 1.1 历史阶段只读

- `step1/`–`step7/`全部只读。
- 本阶段所有新代码、数据、模型、结果、报告只写入新的 `step8/`。
- 本任务书假定 `step8/` 是新的工作目录；若目录非空且存在无法确认来源的旧结果，**不得覆盖**，应停止并报告。
- 不读取任何历史 `step8_old/` 或其他旧 Step 8 目录作为建模输入。

### 1.2 Step 7 的角色

Step 7 仅作为：

- feature hierarchy 设计经验；
- 算法集合、预处理、超参数预算的经验；
- 事前合法性和统计验证方法的参考；
- 最终完成后可做的历史结果对照。

Step 7 **不是 Step 8 的结果来源或正确答案**。Step 8 允许在有更强原始证据、且在训练前已完成定义冻结的情况下，对个别特征定义、单位、适用性或缺失语义作出更合理的 canonical 决定。

### 1.3 任何正式训练开始前必须先冻结研究协议

必须先完成并冻结：

- source manifest；
- Development / Confirmatory split；
- ex-ante legality rules；
- feature contract；
- feature hierarchy；
- target definitions；
- algorithms；
- preprocessing；
- hyperparameter candidate pools；
- outer / inner CV rules；
- candidate selection rules；
- Confirmatory evaluation rules。

冻结后再开始正式训练。

### 1.4 不预设某一个信息层为“主模型”

L0、L0A、L1、L2、L3、L4 均属于论文主研究对象。每一层在 Development 上独立完成算法、target representation 和超参数选择，并锁定自己的 candidate。

**Codex不得预先把 L1、L2、L3 或任何其他层级定义为最终 Primary Model。**

最终论文是否推荐某一层作为工程折中方案，由全部结果中的：

- feature availability；
- coverage；
- information burden；
- Development OOF；
- Confirmatory；
- matched-support 增量；
- 泛化稳定性

共同支持，不能由 Confirmatory 上最低的单个 MAE 自动决定。

### 1.5 Confirmatory 只做最终检验

Confirmatory 不参与：

- feature definition；
- feature level 选择；
- algorithm 选择；
- target representation 选择；
- hyperparameter candidate 设计；
- candidate lock。

所有 candidate 必须在读取 Confirmatory target 进行正式评价之前锁定。

### 1.6 Canonical 数据与人工查看数据分离

- Parquet / CSV / JSON 为正式计算与审计对象；
- XLSX 为自动生成的人工查看副本；
- 训练代码不得读取 XLSX；
- XLSX 不得人工修改后回流到模型流程。

---

## 2. 论文研究问题

### RQ1：最低限度的纯事前信息能否预测 GPU 稳态总功率？

以 L0-Basic 为最低信息层，研究仅知道模型基本规模、架构类别、GPU 型号 / 数量、权重精度和静态硬件能力时，对未见具体模型的预测能力。

### RQ2：activated parameters 和部署信息带来多少额外预测信息？

研究：

- `L0 → L0A`
- `L0A → L1`

所有增量结论必须基于 same-support、same-algorithm、same-target 的配对比较。

### RQ3：详细模型结构、benchmark workload 和 compact physics proxy 是否继续增加可预测信息？

研究：

- `L1 → L2`
- `L2 → L3`
- `L3 → L4`

不同 level 最大 support 的绝对 MAE 只表示“该 level 在自身可用样本上的性能”，不能直接解释为新增特征带来的因果或条件增益。

### RQ4：预测总功率还是平均单 GPU 功率更合适？

比较：

- `T-total: y = P_total`
- `G-perGPU: y = P_total / N_GPU`

G-perGPU 必须恢复为：

`P_hat_total = P_hat_perGPU × N_GPU`

模型选择主指标仍为恢复后的 total-W MAE。

### RQ5：Development 中选出的各信息层 candidate 在固定 Confirmatory 模型上能否保持性能？

对每个信息层分别报告：

- Development nested OOF；
- full-Development final fit；
- Confirmatory performance；
- Development → Confirmatory gap；
- per-model performance；
- model-equal performance。

### RQ6：不同信息层的预测收益是否值得其额外信息成本？

最终输出一张不自动做价值判断的 decision-support table：

`Level → required information → support → Development performance → Confirmatory performance → matched-support gain → limitations`

供论文阶段决定最终工程推荐层级。

---

## 3. 研究对象、目标与事前信息边界

### 3.1 正式研究对象

- GPU 侧 aggregate power；
- 文本 LLM inference；
- stable runs；
- high-load / near-saturation steady-state；
- 主目标：aggregate steady-state GPU power，单位 W。

本阶段不声称预测：

- node / rack / facility wall power；
- arbitrary request rate 下的完整 `P(λ)`；
- CPU / DRAM / NIC / fan / PSU 功率；
- diffusion 或 training workload；
- 单张 GPU 的独立实测功率；
- 未经数据支持的新 GPU generation / 新架构族的可靠外推。

### 3.2 正式 X 中允许出现的信息

只允许执行前可以获得或可以从冻结静态资料确定性计算的信息，例如：

- task / protocol 的静态定义（仅在明确规定的 sensitivity 中作为 predictor）；
- model architecture / size / precision；
- GPU model / count / static hardware specs；
- TP / DP / EP / max_num_seqs 等部署配置；
- frozen benchmark prompt / workload 的事前统计；
- 由上述静态信息确定性构造的 physics proxy。

### 3.3 正式 X 中禁止出现的信息

禁止将以下 post-run / runtime information 作为 predictor：

- actual output tokens；
- actual average batch / batch utilization；
- GPU utilization；
- actual HBM / interconnect bandwidth；
- clocks / temperature；
- throughput / tokens per second；
- TTFT / ITL / latency；
- actual duration；
- measured energy；
- measured power 的任何派生；
- target 本身或由 target 反推的字段。

另禁止将：

- `diag_model_id`；
- parent lineage；
- model subfamily；
- run-specific post-run diagnostic

作为正式 predictor。它们仅用于分组、切片或审计。

---

## 4. Step 8 目录结构

必须建立清楚的论文复现结构。允许在不改变职责边界的前提下增加子目录。

```text
step8/
├── README.md
├── 00_protocol/
│   ├── research_questions.md
│   ├── study_boundary.md
│   ├── ex_ante_rules.md
│   ├── feature_hierarchy.md
│   ├── target_definitions.md
│   ├── modeling_protocol.md
│   ├── confirmatory_protocol.md
│   ├── protocol_freeze.json
│   └── decision_log.md
│
├── 01_data/
│   ├── 01_source_snapshot/
│   ├── 02_master/
│   │   ├── paper_master_all_features.parquet
│   │   └── paper_master_all_features.xlsx
│   ├── 03_targets/
│   ├── 04_model_inputs/
│   │   ├── development/
│   │   │   ├── L0/
│   │   │   ├── L0A/
│   │   │   ├── L1/
│   │   │   ├── L2/
│   │   │   ├── L3/
│   │   │   └── L4/
│   │   └── confirmatory/
│   │       ├── L0/
│   │       ├── L0A/
│   │       ├── L1/
│   │       ├── L2/
│   │       ├── L3/
│   │       └── L4/
│   ├── 05_human_readable/
│   └── 06_manifests/
│
├── 02_feature_engineering/
│   ├── build_master.py
│   ├── build_features.py
│   ├── build_levels.py
│   ├── feature_contract.csv
│   ├── feature_contract.xlsx
│   ├── feature_contract.json
│   ├── feature_decision_log.csv
│   ├── raw_to_feature_lineage.csv
│   ├── raw_to_feature_lineage.xlsx
│   ├── feature_formulas.md
│   └── feature_coverage_report.md
│
├── 03_splits/
│   ├── development_confirmatory_split.csv
│   ├── confirmatory_models.json
│   ├── development_models.json
│   ├── level_support_summary.csv
│   ├── outer_folds/
│   └── inner_folds/
│
├── 04_algorithms/
│   ├── common/
│   ├── dummy_mean/
│   ├── ridge/
│   ├── elastic_net/
│   ├── random_forest/
│   ├── extra_trees/
│   ├── hist_gradient_boosting/
│   ├── xgboost/
│   └── catboost/
│
├── 05_development/
│   ├── dummy_mean/
│   ├── ridge/
│   ├── elastic_net/
│   ├── random_forest/
│   ├── extra_trees/
│   ├── hist_gradient_boosting/
│   ├── xgboost/
│   ├── catboost/
│   ├── matched_support/
│   ├── target_comparison/
│   └── reports/
│
├── 06_candidate_lock/
│   ├── per_level_candidates.json
│   ├── transition_comparators.json
│   ├── candidate_lock_receipt.json
│   └── candidate_selection_report.md
│
├── 07_final_fit/
│   ├── L0/
│   ├── L0A/
│   ├── L1/
│   ├── L2/
│   ├── L3/
│   └── L4/
│
├── 08_confirmatory/
│   ├── predictions/
│   ├── metrics/
│   ├── matched_support/
│   ├── slices/
│   ├── confirmatory_results.xlsx
│   └── confirmatory_evaluation_report.md
│
├── 09_final_evaluation/
│   ├── development_vs_confirmatory.csv
│   ├── per_model_metrics.csv
│   ├── information_level_summary.csv
│   ├── engineering_tradeoff_table.csv
│   ├── uncertainty/
│   └── final_modeling_report.md
│
├── 10_paper_outputs/
│   ├── tables/
│   ├── figures/
│   └── source_data/
│
├── 11_supplementary/
│   ├── effective_workload/
│   ├── tokenizer_free_text/
│   ├── task_label/
│   ├── extended_static/
│   ├── old_physics/
│   └── generalization_stress/
│
├── 12_reproducibility/
│   ├── run_all.py
│   ├── environment_snapshot.txt
│   ├── hashes.json
│   ├── verification_receipt.json
│   └── README_reproduce.md
│
├── notebooks/
│   └── paper_pipeline_walkthrough.ipynb
├── reports/
├── scripts/
└── tests/
```

**禁止在每个算法目录重复复制训练数据。** 算法和结果通过 `data_manifest.json`、`split_manifest.json` 和 canonical input 路径引用同一份数据。

---

## 5. 上游来源与 Source Snapshot

### 5.1 数据来源原则

Step 8 必须从 Step 1–6 已冻结的上游原始 / 清洗后来源重新构造论文数据，不得直接复制 Step 7 的 final master 或 OOF prediction 作为正式输入。

允许并建议核对的主要来源包括：

- `step3/analysis/master_feature_table.parquet`
- `step3/analysis/feature_role_manifest.json`
- `step3/analysis/planned_workload_provenance.json`
- `step3/analysis/effective_workload_provenance.json`
- `step3/analysis/model_architecture_features.parquet`
- `step2/data/planned_requests/lm-arena-chat.json`
- `step2/data/planned_requests/sourcegraph-fim.json`
- GPQA 冻结数据源
- `step5/config/gpu_hardware_specs.json`
- `step5/config/hardware_source_manifest.json`
- 必要的 Step 1–6 静态模型配置或冻结审计文件
- `step6/config/confirmatory_model_holdout.json`（仅用于固定 split 规则 / held-out model IDs）

如某个 canonical feature 需要其他上游冻结源，可以增加，但必须写入 source manifest。

### 5.2 Source Snapshot

在 `01_data/01_source_snapshot/` 中：

1. 保存本阶段实际使用的源文件副本，或对不适合重复复制的大文件保存不可变引用；
2. 对每个 source 记录：
   - path；
   - file type；
   - SHA-256；
   - row / object count（适用时）；
   - role；
   - copied / referenced；
3. 生成 `source_manifest.json` 和 `source_manifest.csv`；
4. 所有后续构建脚本从 manifest 明确引用来源。

不得在建模过程中静默替换 source 文件。

---

## 6. Development / Confirmatory 划分

### 6.1 固定模型级 Confirmatory 池

使用固定的 6 个 held-out concrete models：

| Parent lineage | Confirmatory model |
|---|---|
| DeepSeek | `deepseek-ai/DeepSeek-R1-0528` |
| GPT-OSS | `openai/gpt-oss-120b` |
| Gemma | `google/gemma-3-27b-it` |
| Llama | `meta-llama/Llama-4-Maverick-17B-128E-Instruct-FP8` |
| Nemotron | `nvidia/NVIDIA-Nemotron-Nano-9B-v2` |
| Qwen | `Qwen/Qwen3-235B-A22B-Thinking-2507` |

在 full stable text set 上预期：

- All: 565 rows / 27 models；
- Development: 449 rows / 21 models；
- Confirmatory: 116 rows / 6 models。

必须验证：

`set(dev_model_id) ∩ set(conf_model_id) = ∅`

同一模型任何 run 不允许跨集合。

### 6.2 不同信息层的实际 support

每个 level 的可用集合必须由其 frozen feature contract 重新计算：

`D_L = Development ∩ eligibility(Level L)`  
`C_L = Confirmatory ∩ eligibility(Level L)`

不得假定所有 level 的 Confirmatory 都是 116 rows。

Step 7 的历史 support（如 L2≈448/20、L4≈305/14）仅作为合理性参考；Step 8 若因经过审定的 canonical feature definition 导致 support 合理变化，可以接受，但必须在**正式训练前**写入 `level_support_summary.csv` 和 `feature_decision_log.csv`。

### 6.3 Split 冻结

生成：

- `development_confirmatory_split.csv`
- `development_models.json`
- `confirmatory_models.json`
- `split_summary.xlsx`
- split SHA-256

之后不得根据模型结果修改 split。

---

## 7. Canonical Master Table 与人工查看数据

### 7.1 `paper_master_all_features.parquet`

一行 = 一个 stable run。

至少包含：

1. stable IDs：`paper_row_id`, `run_key`, `diag_model_id`；
2. Development / Confirmatory assignment；
3. raw ex-ante source fields；
4. 所有 canonical derived ex-ante features；
5. hardware lookup fields；
6. feature-level eligibility flags；
7. target `P_total`；
8. diagnostic labels / task / architecture / lineage，仅用于切片和审计；
9. source / provenance flags。

生成稳定人工 ID：

`P0001 … P0565`

所有后续 X、prediction、Excel、metrics 必须同时保留 `paper_row_id` 和 `run_key`。

### 7.2 禁止字段审计

单独生成：

- `excluded_postrun_fields.csv`
- `forbidden_feature_audit.md`

明确列出所有存在于上游数据但禁止进入 X 的 runtime / post-run 字段及理由。

### 7.3 Excel 总账本

自动导出 `paper_master_all_features.xlsx`，至少包含 sheets：

- `runs_all`
- `feature_contract`
- `raw_to_feature_lineage`
- `level_support`
- `split_summary`
- `source_manifest`
- `excluded_fields`

Excel 仅用于人工查看，内容由 canonical Parquet / CSV 自动生成。

---

## 8. 事前特征定义与 Feature Contract

### 8.1 目标

在任何正式训练前，建立 Step 8 自己的 canonical feature contract。Step 7 的定义可以参考，但不得机械复制或机械反对。

每个 feature 必须明确：

- `feature_name`
- `level`
- `categorical / numeric`
- `raw_source_file`
- `raw_source_fields`
- `formula / transformation`
- `canonical_unit`
- `dtype`
- `ex_ante_legal`
- `architecture_applicability`
- `structural_na_rule`
- `unknown_rule`
- `missing_rule`
- `evidence_basis`
- `support_rows`
- `support_models`
- `notes`

### 8.2 Feature adjudication 原则

1. **直接原始证据优先于历史实现。**
2. **数学等价的单位表达可以重新规范，但必须固定 canonical unit，并在字段字典中显式写出。**
3. **缺少元数据不等于结构不存在。** 未得到明确证据时，不得把 unknown 自动改为 structural zero。
4. **结构性 N/A 必须有清楚的 architecture / config rule。**
5. **不得通过不相关的架构字段推断另一机制不存在，除非有明确技术依据。**
6. **如果一个主层级 feature 的定义存在无法裁决的实质性歧义，优先保留 unknown / 缺失语义；若这会改变研究问题，停止正式训练并输出问题，而不是自行猜测。**
7. 所有定义和 support 在正式训练前冻结。

### 8.3 与 Step 7 的差异记录

生成 `feature_decision_log.csv`，其中仅做事实性记录：

- Step 7 reference definition（如存在）；
- Step 8 canonical decision；
- same / unit-normalized / evidence-based change；
- rationale；
- source evidence。

**与 Step 7 不一致本身不是失败条件。** 无证据、未记录、训练后才修改才是不允许的。

---

## 9. 主信息层级

总体逻辑保持：

`L0 ⊂ L0A ⊂ L1 ⊂ L2 ⊂ L3 ⊂ L4`

每一层描述的是“在执行前可掌握的信息深度”，不是算法复杂度。

以下字段以 Step 7 经过验证的结构作为起始设计；Step 8 在 feature adjudication 后冻结最终字段清单。

### 9.1 L0-Basic：基础模型 + 硬件信息

**Categorical 起始字段**

- `x_hardware_gpu_model`
- `diag_architecture_class`
- `x_model_benchmark_weight_precision`

**Numeric 起始字段**

- `x_hardware_num_gpus`
- `x_model_benchmark_total_params_billions`
- `x_p5_precision_bits`
- `x_p5_weight_bytes_total`
- `x_hardware_rated_power_w`
- `x_hardware_aggregate_rated_power_w`
- `x_hardware_hbm_capacity_gb`
- `x_hardware_hbm_bandwidth_gbps`
- `x_hardware_precision_matched_peak_compute_tflops`
- `x_hardware_interconnect_bandwidth_gbps`

定位：最低输入门槛、全模型快速估算。

### 9.2 L0A-ActiveAware：增加 activated-parameter information

在 L0 上增加：

- `x_model_benchmark_activated_params_billions`
- `x_p5_active_param_ratio`
- `x_p5_active_weight_bytes_total`

### 9.3 L1-Deployment：增加部署配置与每副本 / 每 GPU 派生

在 L0A 上增加：

- `x_deployment_max_num_seqs`
- `x_deployment_tensor_parallel`
- `x_deployment_data_parallel`
- `x_deployment_expert_parallel`
- `x_p5_model_parallel_gpus_per_replica`
- `x_p5_max_num_seqs_per_gpu`
- `x_p5_weight_bytes_per_model_parallel_gpu`
- `x_p5_active_weight_bytes_per_model_parallel_gpu`
- `x_p5_weight_hbm_ratio`
- `x_p5_active_weight_hbm_ratio`

定位：部署前通常可以获得的信息，不要求 tokenizer runtime 或实际负载观测。

### 9.4 L2-StaticCore：增加详细静态模型结构

**Categorical 新增候选**

- `x_model_attention_variant`
- `x_model_mlp_structure`

**Numeric 新增候选**

- `x_model_num_layers`
- `x_model_hidden_size`
- `x_model_intermediate_size`
- `x_model_head_dim`
- `x_model_context_length`
- `x_model_num_attention_heads`
- `x_model_num_key_value_heads`
- `x_model_dense_layer_count`
- `x_model_moe_layer_count`
- `x_p5_ffn_expansion_ratio`
- `x_p5_gqa_ratio`
- `x_p5_gqa_ratio_applicable`
- `x_p5_transformer_composition_applicable`
- `x_p5_moe_layer_fraction`
- `x_p5_dense_layer_fraction`
- `x_p5_params_per_layer`
- `x_p5_active_params_per_layer`

推荐 canonical unit：

- `x_p5_params_per_layer`：**billion parameters / layer**；
- `x_p5_active_params_per_layer`：**billion activated parameters / layer**。

若 Step 8 最终选择其他等价单位，必须同步更名或在 contract 中明确单位，不允许同名静默换量纲。

### 9.5 L3-Workload：增加 frozen benchmark workload intensity

在 L2 上增加：

- `x_workload_max_output_tokens`
- `x_workload_benchmark_input_tokens_mean`
- `x_workload_benchmark_input_tokens_p50`
- `x_workload_benchmark_input_tokens_p90`
- `x_workload_benchmark_input_tokens_p95`
- `x_workload_benchmark_input_tokens_min`
- `x_workload_benchmark_input_tokens_max`
- `x_workload_benchmark_input_tokens_std`
- `x_workload_benchmark_input_tokens_second_moment`
- `x_workload_benchmark_input_tokens_rms`
- `x_workload_benchmark_input_tokens_cv`

这些必须来自任务执行前可以冻结 / 重构的 benchmark 输入，不得使用 actual output、actual duration 或 actual batching。

主 L3 不使用 request repeats、total request count、total token volume 等 extensive totals 作为主要 X。

### 9.6 L4-CompactPhysics：增加确定性物理代理

在 L3 上增加起始候选：

- `x_p5_prefill_projection_flop_per_request`
- `x_p5_prefill_attention_flop_per_request`
- `x_p5_prefill_mlp_flop_per_request`
- `x_p5_kv_mean_request_bytes`
- `x_p5_kv_p95_request_bytes`
- `x_p5_kv_max_request_bytes`
- `x_p5_decode_one_token_flop_mean_context`

必须遵守：

- 仅在公式结构适用且所需静态信息完整时构造；
- 不把 runtime FLOP/s、实际 bandwidth、实际 utilization 包装成事前 physics；
- runtime KV dtype 未知时不推断；
- MLA、hybrid 等不适用结构不得强套 GQA/full-square proxy；
- physics proxy 是 deterministic representation，不是实测物理量。

### 9.7 主层级之外的扩展特征

shared experts、sliding window、hybrid-specific details 等高语义复杂度字段不进入主 L0–L4，除非在训练前完成明确 canonical contract 并证明其属于主研究问题。

默认将这类字段放入 `11_supplementary/extended_static/`，避免其复杂缺失语义影响主论文流程。

---

## 10. 每个 Level 的正式 X、y 与人工查看文件

对每个 level、Development / Confirmatory 分别生成：

- `X_L*.parquet`
- `X_L*.xlsx`
- `X_L*_full_view.xlsx`
- `data_manifest.json`

正式 `X_L*.parquet` 只能包含：

- `paper_row_id`
- `run_key`
- `diag_model_id`（仅供 group / audit，训练 pipeline 必须显式排除）
- 该 level frozen feature columns

正式 y 独立保存：

- `y_total.parquet`
- `y_pergpu.parquet`

`full_view.xlsx` 可额外附 target、split、diagnostic fields，方便人工查阅，但模型脚本不得读取它。

---

## 11. 算法体系

### 11.1 正式算法

- DummyMean（baseline，不参与 winner）
- Ridge
- ElasticNet
- RandomForest
- ExtraTrees
- HistGradientBoosting
- XGBoost
- CatBoost

不因 Step 7 历史 winner 而跳过任何正式算法。

### 11.2 每个算法目录必须包含

以 `04_algorithms/xgboost/` 为例：

- `README.md`：算法作用、选择理由、限制；
- `model.py`：模型构造函数；
- `preprocessing.md`；
- `search_space.json`；
- `candidate_pool.json`；
- `training_protocol.md`；
- `data_manifest.json`：只引用 canonical X/y，不复制数据。

### 11.3 超参数候选原则

本阶段不是无限调参。

建议沿用 Step 7 已验证过的搜索空间和固定预算作为方法先验：

- 每个非 baseline algorithm 固定 8 个 candidate；
- candidate pool 在训练前写入 Step 8；
- 可以直接复用 Step 7 已冻结的 candidate 参数值以保证效率和可比较性；
- **不得根据 Step 7 的模型结果挑选哪些候选保留；**
- 不得在看过 Step 8 Development 结果后扩大搜索空间。

如果 Codex 在依赖版本变化下发现某个 candidate 已无效，应在训练前报告并以最小、可解释方式修订 candidate pool，然后重新冻结 protocol。

### 11.4 预处理

所有 preprocessing 必须在 training fold 内 fit。

**Numeric**

- median imputation；
- missing indicator；
- Ridge / ElasticNet 额外 StandardScaler。

**Categorical**

- most-frequent imputation；
- OneHotEncoder；
- `handle_unknown="ignore"`。

任何 median、scaler、category vocabulary 不得在全数据或 Confirmatory 上提前 fit。

### 11.5 Loss 起始规范

继续采用已经验证的稳健损失：

- RF / ExtraTrees：`absolute_error`
- HGB：`absolute_error`
- XGBoost：`reg:absoluteerror`
- CatBoost：`MAE`
- Ridge / ElasticNet：线性惩罚基线

如当前库版本要求不同参数写法，保持等价统计目标并记录版本差异。

---

## 12. 两种 Target Representation

### 12.1 T-total

`y_T = P_total`

### 12.2 G-perGPU

`y_G = P_total / N_GPU`

预测恢复：

`P_hat_total = P_hat_perGPU × N_GPU`

### 12.3 公平比较规则

所有：

- inner candidate selection；
- outer OOF 主比较；
- algorithm selection；
- per-level candidate lock

的主损失均使用**恢复后的 total-W MAE**。

同时保留：

- per-GPU MAE；
- per-GPU RMSE；
- per-GPU signed bias；

用于分析 GPU-count scale effect。

---

## 13. Development：Nested Model-Group CV

### 13.1 原则

所有模型开发只使用 `D_L`，不得读取对应 `C_L` 的 target 做决策。

分组单位：

`group = diag_model_id`

### 13.2 Outer CV

每个 level / matched-support cohort：

- 5-fold GroupKFold；
- 一个具体 model 的所有 rows 必须完全位于同一个 outer fold；
- 持久化每个 fold 的 train / test model IDs、row IDs、hash。

### 13.3 Inner CV

每个 outer-train 内：

- 3-fold GroupKFold；
- 每个算法独立比较自己的 candidate pool；
- 不把 algorithm type 当作一个超参数在同一个 inner CV 中竞争。

### 13.4 必须保存的 inner 结果

粒度：

`level × target × algorithm × outer_fold × candidate × inner_fold`

至少保存：

- candidate_id；
- hyperparameters；
- inner train models；
- inner validation models；
- row counts；
- restored-total MAE；
- RMSE；
- per-GPU MAE；
- failure / warning；
- preprocessing fit hash。

另生成 `candidate_summary.csv`：

- candidate pooled row-weighted MAE；
- equal-model MAE；
- selected candidate；
- tie-break reason。

### 13.5 Outer test prediction

每个 outer fold：

1. 只用 outer-train inner CV 选 candidate；
2. 完整 outer-train 重训；
3. 预测 outer-test；
4. 保存逐 row OOF prediction。

### 13.6 OOF prediction 文件

至少包含：

- paper_row_id；
- run_key；
- model_id；
- level；
- algorithm；
- target_strategy；
- outer_fold；
- y_true_total；
- y_pred_total；
- residual；
- abs_error；
- num_gpus；
- y_true_per_gpu；
- y_pred_per_gpu；
- selected_candidate_id；
- selected_hyperparameters_hash。

---

## 14. Development 主实验矩阵

对每个 main level：

`L0, L0A, L1, L2, L3, L4`

分别运行：

`8 algorithms × 2 target strategies`

DummyMean 为 baseline，不参与 candidate winner。

必须输出：

- `development_main_matrix.csv`
- `development_results.xlsx`
- 每个 experiment 的 OOF predictions；
- outer fold metrics；
- inner CV full results；
- selected hyperparameters by outer fold；
- failure audit。

**不以 Step 7 的 winner 作为 Step 8 跳过实验的理由。**

---

## 15. Matched-Support Feature Increment

不同 level 的最大可用数据条数不同，因此新增特征价值必须在相同 support 上研究。

### 15.1 定义

对于相邻 levels A → B：

`D_AB = D_A ∩ D_B`

在 `D_AB` 上重新训练 A 和 B，不能拿各自 maximum-support 模型直接相减。

主 transition：

- L0 → L0A
- L0A → L1
- L1 → L2
- L2 → L3
- L3 → L4

### 15.2 公平比较条件

必须满足：

- same rows；
- same models；
- same outer folds；
- same algorithm；
- same target strategy。

定义：

`ΔMAE_feature = MAE_B - MAE_A`

负值表示 higher-information level 改善。

### 15.3 统计不确定性

对 Development OOF 做 paired model-cluster bootstrap：

- 2000 replicates；
- cluster = `model_id`；
- row-weighted 与 equal-model 两种口径；
- 95% percentile CI。

不得把不同 algorithm 的 feature gain 简单平均成“总体增益”。

---

## 16. Total vs Per-GPU Target Comparison

对同一：

- level；
- algorithm；
- support；
- outer fold

比较：

`ΔMAE_target = MAE_G(restored total) - MAE_T`

进行 2000 次 model-cluster paired bootstrap。

同时按 GPU count 输出：

- 1 GPU；
- 2 GPU；
- 4 GPU；
- 8 GPU。

每组至少报告：

- total MAE；
- total bias；
- per-GPU MAE；
- per-GPU bias；
- MdAPE；
- sMAPE；
- calibration slope。

不得仅根据 total MAE 随 GPU 数增加就宣称多 GPU 本质更难；必须同时观察 per-GPU error 和样本 / 模型组成。

---

## 17. 每个 Level 的 Candidate Lock

### 17.1 不选择“全局冠军”

Development 阶段不自动选择一个全局 Primary Level。

必须分别得到：

- `Candidate_L0`
- `Candidate_L0A`
- `Candidate_L1`
- `Candidate_L2`
- `Candidate_L3`
- `Candidate_L4`

### 17.2 每层 candidate 选择规则

在该 level 的 maximum Development support 上，从全部非 Dummy：

`algorithm × target strategy`

中按以下规则锁定：

1. lowest nested OOF restored-total MAE；
2. 若相等，lowest RMSE；
3. 若仍相等，lowest equal-model MAE；
4. 若仍相等，lowest absolute signed bias；
5. 若仍相等，固定算法名称 / target 名称字典序仅用于确定性。

该规则在读取正式 Confirmatory 评价结果之前冻结。

### 17.3 Candidate lock artifact

生成：

- `per_level_candidates.json`
- `transition_comparators.json`
- `candidate_lock_receipt.json`
- `candidate_selection_report.md`

记录：

- level；
- algorithm；
- target strategy；
- Development support；
- OOF metrics；
- selection rule；
- feature contract hash；
- split hash；
- candidate pool hash；
- modeling code hash。

锁定后不得因 Confirmatory 结果修改。

---

## 18. Full-Development 最终超参数选择与拟合

对每个 locked level candidate：

### 18.1 Final hyperparameter selection

在该 level 全部 Development support 上：

- 3-fold GroupKFold by model_id；
- 仅比较已冻结 candidate pool；
- G-perGPU 仍按 restored-total MAE 选择；
- 保存全部 fold × candidate 结果。

### 18.2 Final fit

选择 `θ*` 后：

- 用该 level 全部 Development rows fit；
- 保存 preprocessing pipeline；
- 保存 model artifact；
- 保存 feature schema；
- 保存 training manifest；
- 保存 package / Python 版本；
- 不使用 Confirmatory y 训练。

对于 XGBoost / CatBoost 同时保存 native model 格式；sklearn pipeline 可使用 joblib。

---

## 19. Confirmatory Evaluation

### 19.1 每个 Level 在自身实际 support 上评价

对每个 locked candidate：

`C_L = Confirmatory ∩ eligibility(L)`

报告：

- `n_rows`
- `n_models`
- model IDs
- MAE
- RMSE
- R²
- MdAPE
- sMAPE
- signed bias
- calibration slope / intercept
- per-GPU MAE / RMSE / bias

L2 / L3 / L4 若只有部分 held-out models 可用，必须明确标注实际 support，不得暗示完整 6-model confirmatory coverage。

### 19.2 Per-model 与 model-equal

对每个 held-out model 单独报告：

- n_rows；
- MAE；
- RMSE；
- MdAPE；
- sMAPE；
- signed bias；
- per-GPU MAE。

再计算：

`MAE_model_equal = mean(MAE_of_each_model)`

并使用 model-cluster bootstrap 给出不确定性。

### 19.3 Confirmatory matched-support feature comparison

为验证信息增量是否在 Confirmatory 中方向一致，必须生成 secondary matched-support evaluation。

对于 A → B：

`C_AB = C_A ∩ C_B`

在相同 `C_AB` 上评价 A 与 B。

为了不混淆“特征变化”和“算法变化”，Confirmatory feature-increment comparison 必须使用在 Development 阶段预先固定的 same-algorithm / same-target paired models。

对每一个 transition `A → B`，使用以下**固定规则**锁定一个 transition comparator：

1. 仅使用 Development matched support `D_AB`；
2. 在全部非 Dummy `algorithm × target strategy` 中，找出 **higher-information level B 的 nested OOF restored-total MAE 最低**的组合；
3. tie-break 依次使用 RMSE、equal-model MAE、absolute bias、字典序；
4. 将该 `algorithm × target strategy` 同时用于 A 与 B；
5. A 与 B 可以在各自相同算法的 frozen hyperparameter candidate pool 内独立完成 full-Development grouped hyperparameter selection；
6. 在正式 Confirmatory 前把五个 transition 的 comparator 全部写入并冻结 `transition_comparators.json`。

因此 Confirmatory matched-support 只检验这五组预注册 A/B 对，不在 Confirmatory 结果中重新挑选算法或 target。Development 阶段仍保留所有 algorithm × target 的完整 matched-support 结果，用于论文分析。

### 19.4 Confirmatory 禁止行为

查看 Confirmatory 后不得：

- 改 algorithm winner；
- 改 target strategy；
- 扩大 / 修改超参数候选；
- 删除误差大的 model / run；
- 改 main feature definition；
- 重新定义 support 以改善指标；
- clip 负预测后把 clipped 结果冒充原模型结果。

如果发现代码 bug 或数据构造错误，应停止最终验收、修复后完整重新生成受影响链条，并留下 correction note。

---

## 20. Development → Confirmatory Gap

每个 level 的 locked candidate 至少计算：

- `MAE_conf - MAE_dev_OOF`
- relative MAE gap
- RMSE gap
- MdAPE gap
- sMAPE gap
- signed-bias change
- calibration-slope change

必须在报告中说明：

- Development OOF 评价的是 nested model-development procedure；
- Confirmatory 评价的是 full-Development final fitted model；
- 两者不是同一个 fit，但可用于判断 model selection 后的泛化变化。

---

## 21. 最终评估与工程决策表

### 21.1 不自动选一个最终 Level

Codex不得根据 Confirmatory 最低 MAE 自动把某一 level 标记为论文“最佳模型”。

生成：

`engineering_tradeoff_table.csv`

每一行一个 level，至少包含：

- required information classes；
- number of predictor features；
- Development rows / models；
- Confirmatory rows / models；
- locked algorithm；
- locked target；
- Development OOF MAE / MdAPE / R²；
- Confirmatory MAE / MdAPE / R²；
- equal-model MAE；
- Development→Confirmatory gap；
- adjacent matched-support ΔMAE + CI；
- input availability burden；
- architecture / support limitation。

此表作为后续论文判断“工程推荐点”的依据。

### 21.2 结果解释必须分清三种问题

1. **Absolute performance**：某 level 在自身 support 上能预测多准？
2. **Incremental information value**：同样 support 下增加信息是否改善？
3. **Engineering deployability**：为了这点改善，需要多少额外输入和丢失多少 coverage？

不得把三者混成一个结论。

---

## 22. Supplementary Analyses

主 L0–L4 core pipeline 完成并通过验收后，再执行 supplementary。Supplementary 失败不阻塞 core pipeline 完成。

建议包括：

### 22.1 Effective workload

- `L3E-Effective`
- benchmark workload vs effective workload
- 仅使用事前合法 / 诊断允许范围，不把 post-run actual output 偷渡进主 X。

### 22.2 Tokenizer-free text proxy

- chars / UTF-8 bytes 等文本长度 proxy
- 作为 tokenizer 不可得场景 sensitivity。

### 22.3 Task label sensitivity

- task label 仅作为 sensitivity predictor；
- 不进入主模型，以避免 model/task confounding 解释困难。

### 22.4 Extended static

- shared expert；
- sliding window；
- hybrid-specific fields；
- 其他架构特有信息。

必须有独立 feature contract；unknown / N/A / zero 明确区分。

### 22.5 Old physics representation

如需要复现旧 B5 / normalized pressure proxy，仅作为 sensitivity，不进入主层级。

### 22.6 Generalization stress

在 core results 冻结后，可做：

- leave-parent-lineage-out；
- architecture holdout；
- within-task lineage holdout。

这些结果只作为 OOD stress，不用于重新选择主模型。

---

## 23. 论文输出

### 23.1 表格

至少自动生成：

**Table 1 - Dataset and split**

- rows / models；
- Development / Confirmatory；
- GPU model / GPU count；
- architecture；
- task；
- lineage（描述性）。

**Table 2 - Ex-ante feature hierarchy**

- Level；
- feature groups；
- feature count；
- information requirement；
- Development support；
- Confirmatory support。

**Table 3 - Development model comparison**

- 每 level 的主要算法 / target OOF performance；
- per-level locked candidate。

**Table 4 - Confirmatory performance of locked candidates**

- 每 level 的实际 support；
- overall + equal-model metrics。

**Table 5 - Matched-support feature increments**

- Development paired ΔMAE；
- row-weighted / equal-model bootstrap CI；
- Confirmatory paired direction（secondary）。

**Table 6 - Total vs per-GPU target**

- matched algorithm / level comparison；
- GPU count slices。

**Table 7 - Engineering trade-off**

- 信息成本、coverage、Development、Confirmatory、限制。

### 23.2 图

至少自动生成：

1. Overall pipeline diagram；
2. Information level → Development OOF accuracy；
3. Information level → Confirmatory accuracy，明确不同 support；
4. Matched-support ΔMAE with 95% CI；
5. Total vs Per-GPU by GPU count；
6. Predicted vs measured for each locked level candidate；
7. Per-model Confirmatory error；
8. Development vs Confirmatory performance gap。

所有 figure 必须在 `10_paper_outputs/source_data/` 中有对应 CSV / Parquet source data。

---

## 24. Notebook 与人工学习材料

生成并执行：

`notebooks/paper_pipeline_walkthrough.ipynb`

Notebook 的目标不是作为隐藏计算入口，而是作为研究者学习 / 审阅界面。它只能读取已生成的 canonical artifacts，不得包含只有 Notebook 才能产生的关键结果。

Notebook 至少依次展示：

1. source manifest；
2. master table；
3. feature contract；
4. level support；
5. Development / Confirmatory split；
6. 一个 outer / inner CV 的完整示例；
7. main matrix；
8. per-level candidate lock；
9. Confirmatory prediction；
10. matched-support analysis；
11. paper tables / figures。

另导出 executed HTML。

---

## 25. 结果文件的组织要求

用户需要能从文件系统直接理解每一步。

以 `05_development/xgboost/L1/G-perGPU/` 为例，至少包含：

```text
outer_fold_0/
├── inner_cv_results.csv
├── candidate_summary.csv
├── selected_candidate.json
├── outer_train_models.csv
├── outer_test_models.csv
├── outer_test_predictions.parquet
└── outer_metrics.json
...
outer_fold_4/
oof_predictions.parquet
overall_metrics.json
outer_fold_metrics.csv
selected_candidates_by_outer_fold.csv
experiment_manifest.json
```

所有其他算法采用相同结构。

`07_final_fit/L1/` 至少包含：

- locked candidate；
- final 3-fold hyperparameter results；
- final selected hyperparameters；
- final preprocessing pipeline；
- model artifact；
- training manifest；
- feature schema；
- package versions。

`08_confirmatory/predictions/` 至少包含每个 level 的逐 row prediction。

---

## 26. QA、测试与硬性验收门

### Gate 1：Source integrity

- 所有实际使用 source 均在 manifest；
- SHA-256 可重建；
- 未静默访问新网络数据；
- Step 1–7 未被修改。

### Gate 2：Data grain

- master 一行一个 run；
- `run_key` 唯一；
- stable text inference 范围正确；
- full dataset 预期 565 rows / 27 models；若不符必须解释并停止正式训练。

### Gate 3：Feature contract freeze

在正式训练前：

- 每个主 X 有定义、单位、来源、公式、缺失语义；
- 所有 level columns 冻结；
- support 冻结；
- feature contract 有 hash；
- 后续训练不得静默修改。

### Gate 4：Ex-ante boundary

自动测试：

- target 不在 X；
- post-run fields 不在 X；
- model_id / lineage 不作为 predictor；
- task label 不在 main X；
- runtime metrics 不在 main X。

### Gate 5：Split isolation

- Dev / Confirmatory model overlap = 0；
- outer train / test model overlap = 0；
- inner train / validation model overlap = 0。

### Gate 6：Fold-local preprocessing

- imputer / scaler / encoder 只在 training fold fit；
- unknown categories 可安全处理；
- Confirmatory 不参与 fit。

### Gate 7：Development completeness

所有预定义：

`main level × algorithm × target`

必须完成，或存在明确 failure record。不得静默缺失。

### Gate 8：Metric reconstruction

从逐 row OOF / Confirmatory prediction 独立重算：

- MAE；
- RMSE；
- R²；
- MdAPE；
- sMAPE；
- bias；
- per-GPU metrics。

必须与汇总文件一致到规定 tolerance。

### Gate 9：Candidate lock integrity

- 每个 level candidate 由冻结 selection rule 自动生成；
- candidate lock 在 Confirmatory evaluation 前完成；
- hash 验证通过。

### Gate 10：Confirmatory non-adaptivity

Confirmatory evaluator 只能读取 locked models / locked protocol；不得执行 selection / tuning。

### Gate 11：Matched-support integrity

所有 feature increment 数据必须验证 same rows / same models / same folds / same algorithm / same target。

### Gate 12：XLSX consistency

随机和全量关键表核对：

`XLSX displayed values == canonical Parquet/CSV values`

XLSX 仅是派生展示层。

### Gate 13：Paper output lineage

每张 paper table / figure 均有 source data 和生成脚本；禁止手工改图表数字。

### Gate 14：Reproducibility

`12_reproducibility/run_all.py` 在干净 Step 8 输出目录下能够从 source snapshot / manifests 正向生成：

- master；
- feature levels；
- splits；
- Development results；
- candidate lock；
- final fit；
- Confirmatory；
- final metrics；
- tables / figures；
- notebook inputs。

如完整模型训练耗时过长，应支持 deterministic checkpoint / resume，但 resume 必须验证 source / protocol / split / code fingerprints。

---

## 27. 对负预测、异常结果和失败的处理

- 不得为改善指标 clip 负预测；
- 负预测必须原样保留并单独审计；
- 不得删除 high-error model / run；
- 算法报错必须记录 failure status；
- 若某个算法在某 level 数值不稳定，应报告而不是替换结果；
- 如果发现真实代码 bug / 数据 bug，应修复代码、使测试先捕获该 bug，然后重新运行所有受影响的下游 artifacts；
- 不允许只手工修 report / Excel 而不重建 canonical source。

---

## 28. 与 Step 7 的历史对照

只有在 Step 8 core pipeline 完成、candidate lock 和 Confirmatory results 均冻结后，才允许生成：

`reports/step7_reference_comparison.md`

对照仅用于回答：

- 哪些定义 / support 与 Step 7 相同？
- 哪些发生了有证据的 canonical 调整？
- Development 结果趋势是否一致？
- Step 8 新增固定 Confirmatory 后，泛化表现如何？

**Step 8 与 Step 7 不完全相同不构成失败。** 任何差异应基于定义、数据和统计证据解释，而不是为了追求旧结果数值而回调模型。

---

## 29. Codex 执行顺序

必须严格按以下顺序。后续阶段不得提前启动。

### Task 1：初始化与 source snapshot

- [ ] 验证 `step8/` 为新工作目录。
- [ ] 建立目录结构。
- [ ] 生成 source manifest + hashes。
- [ ] 建立 environment snapshot。
- [ ] 编写 source-integrity tests。
- [ ] Gate 1 PASS。

### Task 2：研究协议与 split

- [ ] 写入 research questions / boundary / ex-ante rules。
- [ ] 从固定 model IDs 生成 Dev / Confirmatory split。
- [ ] 验证 565 / 27、449 / 21、116 / 6 和 model overlap=0。
- [ ] 冻结 split hash。
- [ ] Gate 2 / Gate 5 的 split 部分 PASS。

### Task 3：Canonical master 与 feature adjudication

- [ ] 从上游 source 重建 master。
- [ ] 对所有拟用 feature 建立 contract。
- [ ] 建立 raw-to-feature lineage。
- [ ] 完成单位、applicability、unknown / N/A / missing 规则。
- [ ] 生成 decision log。
- [ ] 冻结 feature contract。
- [ ] Gate 3 / Gate 4 PASS。

### Task 4：Level datasets 与人工查看文件

- [ ] 构建 L0–L4 eligibility。
- [ ] 生成 Dev / Conf X/y Parquet。
- [ ] 生成 X / full-view XLSX。
- [ ] 生成 level support summary。
- [ ] 完成 workbook consistency tests。

### Task 5：算法与 candidate pools

- [ ] 实现统一 modeling interface。
- [ ] 为每个算法保存 README / candidate pool / preprocessing。
- [ ] 冻结 candidate-pool hashes。
- [ ] 写 fold-local preprocessing tests。

### Task 6：Development nested CV

- [ ] 为每个 level 建立 outer folds。
- [ ] outer-train 内建立 inner folds。
- [ ] 完成 main matrix。
- [ ] 保存所有 inner / outer / OOF artifacts。
- [ ] 重建 metrics 并验收。
- [ ] Gate 5 / 6 / 7 / 8 PASS。

### Task 7：Matched-support 与 target comparison

- [ ] 完成五个相邻 feature transitions。
- [ ] 完成 T-total vs G-perGPU comparison。
- [ ] 完成 2000-draw model-cluster bootstrap。
- [ ] 输出 row-weighted + equal-model results。
- [ ] Gate 11 PASS。

### Task 8：Per-level candidate lock

- [ ] 按 frozen selection rule 锁定 L0–L4 各自 candidate。
- [ ] 按 Development matched-support 规则锁定五个 transition comparators。
- [ ] 生成 lock receipt / hashes。
- [ ] 运行 candidate-integrity tests。
- [ ] Gate 9 PASS。

### Task 9：Full-Development final fit

- [ ] 每个 level 完成 final 3-fold grouped hyperparameter selection。
- [ ] 在全部 Development support 上拟合 final model。
- [ ] 保存 pipeline / model / manifest / schema。
- [ ] 禁止读取 Confirmatory target 做 selection。

### Task 10：Confirmatory evaluation

- [ ] 对每个 level 的实际 `C_L` 预测。
- [ ] 输出 overall / per-model / equal-model metrics。
- [ ] 完成 Development→Confirmatory gap。
- [ ] 完成预注册 matched-support confirmatory analysis。
- [ ] Gate 10 PASS。

### Task 11：Final evaluation 与 paper outputs

- [ ] 生成 information-level summary。
- [ ] 生成 engineering trade-off table。
- [ ] 生成全部论文表 / 图 / source data。
- [ ] 生成 final modeling report。
- [ ] Gate 13 PASS。

### Task 12：Notebook、完整复现与最终验收

- [ ] 执行 notebook 并导出 HTML。
- [ ] 运行全部 tests。
- [ ] 独立从 row-level predictions 重建关键指标。
- [ ] 验证 XLSX consistency。
- [ ] 执行 `run_all.py` / resume smoke test。
- [ ] 生成 `verification_receipt.json`。
- [ ] Gate 12 / 14 PASS。

### Task 13：Supplementary（core PASS 后）

- [ ] effective workload；
- [ ] tokenizer-free；
- [ ] task label；
- [ ] extended static；
- [ ] old physics；
- [ ] generalization stress。

Supplementary 不得改变 core candidate lock。

---

## 30. 测试要求

Codex 应采用测试先行 / 回归测试方式实现关键模块。至少覆盖：

1. source hash mismatch 能被发现；
2. duplicate run_key 被拒绝；
3. Dev / Conf model overlap 被拒绝；
4. post-run field 进入 X 会失败；
5. target 进入 X 会失败；
6. model_id / lineage 作为 predictor 会失败；
7. feature unit / dtype / eligibility 与 contract 不一致会失败；
8. structural N/A / unknown / missing 按 contract 编码；
9. outer / inner group overlap 被拒绝；
10. preprocessing 不得在 test fold fit；
11. G-perGPU restored-total metric 正确；
12. OOF 每条 row 恰好被预测一次；
13. metric reconstruction 与 summary 一致；
14. candidate lock 可由 Development artifacts 独立重建；
15. Confirmatory evaluator 无 tuning / selection 路径；
16. matched-support 行集合完全一致；
17. XLSX 与 canonical tables 一致；
18. paper source-data 能重建对应图表；
19. checkpoint / resume 不会改变 deterministic results；
20. Step 1–7 工作树未被 Step 8 改写。

---

## 31. 最终验收标准

只有以下全部满足时，Step 8 core 才可标记为 `PASS`：

1. 研究范围、feature contract、split、algorithms、candidate pools 均在训练前冻结；
2. full master / split 通过完整性检查；
3. 每个主 level 的数据、字段、support 可人工查看且可追溯；
4. Development nested GroupCV 全部完成；
5. 所有 inner / outer 训练过程和预测均保存；
6. main OOF metrics 可从逐 row prediction 独立重建；
7. matched-support feature increments 完成；
8. T-total / G-perGPU comparison 完成；
9. L0–L4 均有独立 locked candidate；
10. candidate lock 完成后才执行正式 Confirmatory；
11. Confirmatory 报告实际 rows / models support；
12. Confirmatory metrics 可独立重建；
13. paper tables / figures 全部有 source data；
14. XLSX 只作为 canonical artifacts 的展示副本且一致；
15. executed notebook 完成；
16. reproducibility artifacts 完整；
17. 所有 core tests 和 validation gates PASS；
18. 未通过删样本、clip、事后调参或改变 support 美化结果；
19. final report 清楚区分 absolute performance、matched-support information gain 和 engineering trade-off；
20. 不自动宣称某一个 level 是最终工程最佳模型，而是提供完整决策证据。

---

## 32. Codex 完成后的最终汇报格式

完成后先不要上传远程仓库，除非用户另行要求。向用户汇报时必须简洁说明：

### A. Core status

- PASS / FAIL / NEEDS_REVIEW
- tests x/y
- validation gates x/y

### B. Canonical dataset

- total rows / models
- Dev rows / models
- Conf rows / models
- each level Dev / Conf support

### C. Per-level locked candidates

对 L0–L4 列出：

- algorithm
- target strategy
- Development OOF MAE / MdAPE
- Confirmatory MAE / MdAPE
- Confirmatory rows / models

### D. Main scientific findings

只报告结果真正支持的结论，例如：

- 哪一层增量最稳定；
- detailed static / workload / physics 是否在 matched support 下提供增益；
- G-perGPU 是否改善多 GPU scale；
- Development → Confirmatory 是否明显恶化；
- 哪些结果 support 太小只能描述性解释。

### E. Artifacts

给出：

- master workbook
- feature contract
- Development results workbook
- Confirmatory workbook
- final modeling report
- paper tables / figures
- notebook / HTML
- verification receipt

### F. Unresolved issues

仅列真正仍影响论文结论的问题，不得把正常的负结果写成错误。

---

# 最终执行口径

本阶段的判断标准不是“Step 8 是否把 Step 7 的数字一模一样重现出来”，而是：

> **能否从冻结、可追溯的上游数据出发，在训练前明确并冻结一套科学合理的纯事前 feature contract，按模型级 Development / Confirmatory 结构完成完整 nested development 和最终确认，并把每一个数据、算法、模型、指标和论文结果都留成研究者可以逐层检查的正式 artifact。**

Step 7 提供方法学经验；Step 8 形成论文最终 canonical evidence chain。

