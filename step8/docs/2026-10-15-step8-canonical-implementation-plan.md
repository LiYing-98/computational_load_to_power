# Step8 Canonical Paper Modeling Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (recommended for this plan) or superpowers:subagent-driven-development after the human reviews this plan. Execute task-by-task; checklist steps require real verification. One fresh whole-branch review at the end of native execution.

**Goal:** 从冻结Step1–6来源建立新的论文canonical建模链，六个信息层分别开发、锁定、确认性评价，提供同support增量与工程信息成本证据；不预设全局Primary。

**Architecture:** 使用显式 `Context(repo_root, work_root)` 的Python管线。来源快照、特征contract、split、候选池、结果registry及每阶段回执形成有向依赖；训练模块仅读取当前新Step8的Development X/y。Confirmatory预测与标签评价分离，六层和五个transition配对模型全部预先锁定，统一预测冻结后才计算结果。CLI负责唯一驱动、进程核实和指纹断点；Notebook仅解释和读取已生成产物。

**Tech Stack:** 已存在的Python3.12.14、NumPy2.3.4、pandas3.0.1、scikit-learn1.7.2、PyArrow；XGBoost/CatBoost优先使用本机现有依赖（Task1核实版本及synthetic可用性），不修改Step1–7环境。静态XLSX使用openpyxl，Matplotlib出论文图，nbclient/nbconvert执行并导出Notebook；unittest测试，无新增云计算或GPU模型权重下载。

**Spec:** `step8/00_protocol/Codex_Step8_Canonical_Paper_Modeling_Taskbook.md`，对应用户2026-10-15提供的同名任务书。外部原件SHA256=`f88337a7a89676de0e69dff5e783e85a798bf95dde2c66f389fc5a73cf6205b0`。副本仅规范换行，原件与副本hash分别记录。

**Current status:** `approved / executing`。2026-10-16用户以“按计划继续”确认。本计划不是已冻结的feature contract或已完成实验；从Task1开始实施。

## Global Constraints

- 用户明确终止旧任务；不接续 `step8_old`，不从其中复制代码、特征表、模型、预测、统计或断点。旧语义阻塞单不自动继承到新阶段。
- 只写新的 `D:/Agent/codex/算电协同/computational_load_to_power/step8`。Step1–7保持只读；Git中用户原有移动/删除状态不恢复、不清理、不混入提交。
- 本目录首次检查为空。当前计划、任务书副本及进度文件是本次生成的可识别规划材料；Task1接受这些已登记规划文件，遇到其他来源不明结果必须停止，不能覆盖。
- 正式范围：stable高负载文本LLM inference、aggregate GPU steady-state W。不是node/CPU/设施、逐卡独立标签、Training/Diffusion或任意负载P(lambda)。不下载全量raw timeline或模型权重。
- 上游Step3 master共有694条，stable正式集合预期565/27；永久Dev449/21、Conf116/6。计数不符停止正式训练，不调整六held-out模型补齐计数。
- 固定Conf IDs：deepseek-ai/DeepSeek-R1-0528；openai/gpt-oss-120b；google/gemma-3-27b-it；meta-llama/Llama-4-Maverick-17B-128E-Instruct-FP8；nvidia/NVIDIA-Nemotron-Nano-9B-v2；Qwen/Qwen3-235B-A22B-Thinking-2507。
- 六主层L0/L0A/L1/L2/L3/L4平等研究，不预注册Primary，不按Conf最低MAE自动推荐某层。L2X不进入主矩阵。
- 特征以原始证据裁决；推荐两个per-layer参数量统一为billion parameters/layer，遵守新任务书§9.4。每个字段有来源、公式、单位、dtype、适用性、N/A/unknown/missing、support。未知不等于0，attention variant不能单独证明另一机制不存在。
- 主特征定义、support、split、算法、预处理、原8候选和选择规则全部在首次正式fit前冻结。允许预先有证据、已记录的canonical差异，不以追平Step7数值为目标。
- X禁止target、runtime、model_id/lineage/subfamily、主层task标签、extensive totals；三个identity列可存为metadata，但engine明确排除。
- 原8算法：DummyMean基线1候选，不参winner；七非baseline各8候选。完整复用Step7冻结候选参数值作为方法先验，不读取其winner/metric/OOF来选池。
- 各算法独立nested5outer×3inner GroupKFold，group=model_id；相同support复用同一fold。G-perGPU所有选择均以恢复后的total-W pooled row MAE评分。
- 每层winner tie顺序：MAE、RMSE、equal-model MAE、abs(signed bias)、algorithm/target字典序；不得遗漏equal-model这一层。
- 五个transition comparator：仅根据D_AB上higher level B的非Dummy最优同一规则选algorithm/target；该组合用于A/B双方。两边最终调参独立，但配对双方都在同一个D_AB训练，避免训练support混淆特征增益。
- Confirmatory沿用历史已暴露集合，不声称新盲测。数据工程可将源target原样复制到封存的master/y；特征裁决不读取target值作决策，训练禁止混合master和Conf y。日志明确区分数据搬运与正式建模评价，不制造“从未接触过标签”的叙事。
- Bootstrap固定2000、seed20261015、model_id有放回，95%percentile；row/equal-model均报告。Estimator seed20261015；候选池原始采样seed和参数值不重新抽样。
- Inner/final候选参数的完全相同MAE以RMSE、equal-model MAE、abs bias、candidate_id依次确定性打破平局；算法/target之间仍按§17.2的名称顺序。
- 缺失/未定义指标为null及原因；负预测原样保留。不得删除难模型或按结果更改support。
- XLSX一向派生，永不作为计算输入；长成员列表若超展示能力，应明确引用完整canonical membership文件，不静默截断。
- 14 core gates全部通过才core PASS；补充分析此后执行，不参与core锁定，失败/不适用单独记录，不撤销真实core PASS。
- 真正bug按新任务书§19.4/27保留correction note、旧证据和受影响依赖图，重新生成全部受影响链条；不能只改报告或为分数好看重调参。
- 不自动上传GitHub，不新建聊天或发消息到其他聊天。原旧自动化已PAUSED；新 `step8-canonical` 今日16:00起每4小时当前线程接续。审批未完成时自动化不得代替人类确认。

## Design Choices / Alternatives

1. **推荐：新的模块化Python CLI + 明确依赖回执。** 保持用户指定目录，可小范围复用已有环境与公开候选协议，但不复用旧Step8代码/结果；可靠断点、独立验证和只读Notebook易分离。
2. Notebook主导全部计算会使可重跑、门禁和断点隐藏在交互状态中，不满足“Notebook不是唯一计算入口”；不采用。
3. 拷贝旧Step8或直接改Step7结果工作量较少，但违反新任务书来源边界且容易继承旧Primary/语义与结果；不采用。

## Review Focus

1. 原始config缺键、null、explicit false及矛盾信息：未知不能被attention类别或缺值误判为结构不存在；Task3以原始来源fixture逐条测试。
2. 某outer-train整列缺失、新category、dtype/unit漂移：列序、missing indicator和fold-local fit必须可审计，Task4/5测试完整边界。
3. 同算法target但训练support不同的A/B：不能冒充公平Conf增量；comparator必须绑定同D_AB、同C_AB及各自参数选择证据，Task7–10测试。
4. Windows路径、源文件换行、源revision或环境变化、历史PID复用：不能误读旧目录或复用失配checkpoint，Task1/6/12注入错误并验证无外部写入。
5. 部分模型已有Conf预测、代码bug修正或旧回执残留：禁止局部评价反馈选择与静默重封；Task8–12测试时序、不可变锁、correction记录和下游失效。

## File Ownership and Interfaces

- `scripts/context.py`：`Context(repo_root:Path, work_root:Path)`，写路径仅在新step8内，角色化读路径，禁止step8_old与历史结果输入。
- `scripts/sources.py`：`snapshot_sources(ctx, specification)->SourceManifest`；副本/引用、SHA、role、count、revision。
- `scripts/protocol.py`：`freeze_protocol(ctx, decisions)->FrozenProtocol` / `verify_protocol(ctx)`；完整聚合freeze只在Task5末生成。
- `scripts/master.py`, `features.py`, `levels.py`：`build_master(ctx,sources)->DataFrame`；`adjudicate_features(ctx,sources)->FeatureContract`；`build_inputs(ctx,master,contract,split)->InputManifest`。
- `scripts/splits.py`：`assign_split(master,heldout)->DataFrame` / `group_folds(rows,n_splits)->DataFrame`，绝不调用标签作划分。
- `scripts/engine.py`：`build_pipeline(algorithm,parameters,level_spec,controls)`；`fit_preprocessing_evidence(pipeline,train_ids)->dict`；各04_algorithms/model.py仅包装统一接口，不复制数据。
- `scripts/metrics.py`：`metrics_from_predictions(frame)->dict`，总/归一化/等模型、定义及undefined原因。
- `scripts/development.py` / `run_pipeline.py`：`run_experiment(ctx,experiment_id)->Receipt`；候选×inner/outer原子回执与唯一进程owner。
- `scripts/comparisons.py`：`pair_predictions(a,b,definition)` / `cluster_interval(pair,seed=20261015,replicates=2000)`，严格identity和sign。
- `scripts/selection.py`：`lock_candidates(ctx)->LockReceipt`，六层与五transition一次冻结。
- `scripts/final_fit.py`：`fit_locked_registry(ctx)->FinalFitReceipt`，绑定真实训练support与原候选池。
- `scripts/confirmatory.py`：`freeze_all_predictions(ctx)`后`evaluate_locked_predictions(ctx)`；评价函数无fit/tune/selection路径。
- `scripts/paper_outputs.py`, `notebook.py`：来源CSV、静态表图、报告、只读执行Notebook/HTML。
- `scripts/validate.py`, `supplementary.py`：14gate独立核对；core之后的补充registry/失败隔离。
- `12_reproducibility/run_all.py`：统一CLI；stage、resume、verify-only、输出路径均显式，无隐藏Notebook依赖。
- `reports/progress.md`, `execution_ledger.md`, `pipeline_state.json`, `matrix_progress.json`, `matrix_failures.json`：接续/审批/进程/真实完成数；禁止用PID历史值代替process_identity。

## Acceptance Map

| Taskbook Gate | Owner task | 真实验收证据 |
|---|---|---|
|1 source|1|源快照逐项SHA、角色、readonly基线、篡改拒绝|
|2 grain|2–3|stable565/27、唯一run、拒绝重复/计数失配|
|3 contract|3–5|每字段完整contract、单位与support、聚合prefit freeze|
|4 ex-ante|3–4|列白名单及禁用字段注入失败|
|5 split/CV|2,6–7|固定6ID、内外全部membership无交叉|
|6 preprocessing|5–6|每fold fit统计/类别/row hash及隔离测试|
|7 complete Dev|6–7|96主单元与额外同support单元registry完整，无静默失败|
|8 metrics|6,10,12|独立公式逐row复算，不使用训练器的metric函数作验证|
|9 locks|8|六winner和五comparator从Dev重建、字节hash及时序|
|10 nonadaptivity|9–10|全部fit/pred先于评价，evaluator无调参/选择路径|
|11 pairs|7,10|D_AB/C_AB、fold、algorithm、target、训练样本均相符|
|12 XLSX|4,12|关键表逐cell、全部X主键、显示范围及视觉核验|
|13 paper lineage|11|7表族/8图族source_data、数字和图源一致|
|14 reproducibility|12|初次真实从源顺行全链、synthetic CLI全链与真实resume无额外fit|

## Task 1: Workspace, snapshots and source integrity

**Files:** `scripts/context.py`, `scripts/sources.py`, `tests/test_sources.py`, `01_data/01_source_snapshot/`, `01_data/06_manifests/source_manifest.{json,csv}`, `12_reproducibility/environment_snapshot.txt`，Step8内.gitattributes/.gitignore。

**Interfaces:** 输入新任务书及明确Step1–6来源清单；输出SourceManifest、environment与readonly manifest。Step7只允许必要protocol角色。

- [ ] 写失败测试：`test_unknown_existing_result_refused`、`test_source_byte_change_refused`、`test_read_role_cannot_open_step8_old_or_step7_results`、`test_write_escape_and_old_stage_refused`。只允许已登记规划文件，新增未知model/result文件应拒绝。
- [ ] 用 `python -m unittest discover -s step8/tests -p test_sources.py -v` 观察RED；不得扫描或修改真实旧stage来制造fixture。
- [ ] 实现Context和snapshot；主要源包括Step3 master/role/planned与effective provenance/architecture、planned/effective frozen fields、Step2输入请求、GPQA冻结源、Step5 hardware specs/source manifest、Step6 holdout；按实际需要登记Step1–6其他静态config/原始定义。小文件复制保持字节；大文件不可变引用+SHA。不引入新网络下载。
- [ ] 受限GPQA原文、tokenizer大文件与凭据不加入可发布成果；使用本地冻结引用及hash，在复现说明披露访问前提。不要为了secret-scan测试在fixture写真实或能匹配有效格式的token。
- [ ] 记录当前Git身份、仅Step1–7的content基线、外部任务书原始SHA、副本SHA、包版本。旧Step8移动属于用户已有Git状态，既不恢复也不混入后续提交。所有Python运行设置PYTHONDONTWRITEBYTECODE=1。
- [ ] GREEN后Gate1 PASS；只提交当前任务明确文件，不add整个仓库。正式模型尚未训练。

## Task 2: Protocol draft and permanent split

**Files:** `scripts/protocol.py`, `scripts/splits.py`, `tests/test_split.py`；00_protocol研究问题/范围/规则；03_splits固定名单、assignment/summary/hash。

**Interfaces:** 读取源metadata与stable标志，不按target值筛选；输出SplitManifest与协议草案，完整protocol_freeze仍待Task5。

- [ ] 测试预期All565/27、Dev449/21、Conf116/6、交集0；字面六ID写入测试，交换/重复ID、重复run或失配计数均FAIL，不自动选替代held-out。
- [ ] RED→最小实现stable文本scope、run_key排序与P0001…P0565、model_id固定划分→GREEN。target仅复制封存，不参与分组或特征裁决。
- [ ] 写六RQ、GPU口径、无Primary规则、历史Conf暴露声明、候选与comparator选择规则草案；冻结split，记录Gate2/Gate5 split部分。后续阶段不得改名单。

## Task 3: Canonical master and feature adjudication

**Files:** `scripts/master.py`, `scripts/features.py`, `tests/test_feature_contract.py`；02_feature_engineering三个入口、contract JSON/CSV/XLSX、decision_log、lineage、公式/coverage；master Parquet；禁用字段清单。

**Interfaces:** 从Task1 SourceManifest和Task2 SplitManifest确定性生成master与FeatureContract，不读历史final master/OOF。

- [ ] 先测试 `test_billion_per_layer_14_over_40_is_point35`、`test_missing_config_is_unknown_not_absent`、`test_explicit_disabled_window_is_na_with_evidence`、`test_attention_variant_alone_cannot_set_shared_expert_absent`、`test_missing_llama_not_fabricated`、`test_mla_hybrid_no_gqa_proxy`。明确未知与N/A fixture，不能用待测builder生成expected。
- [ ] RED→实现来源明确的raw字段和确定性派生→GREEN；核对权重精度/运行KV dtype区别、vendor硬件静态值与实测区别，缺匹配能力不伪造precision-matched值。
- [ ] 为每个正式feature填写§8.1全部列；物理proxy公式仅在适用且原始信息完整时计算，hybrid composition的N/A必须有源证据。Detailed Llama缺失不填猜值。
- [ ] benchmark workload使用已冻结请求/长度统计与其provenance；明确实际读取的是原始请求、冻结token长度还是已有上游统计，不假称重新分词。主X不含repeats/总量；不读actual output构造特征。
- [ ] 参照Step7的协议/语义文档写same/unit-normalized/evidence-based decision log，不读其final结果表。无法裁决且改变研究问题的主字段停止正式训练、报告；非必要复杂扩展留supplementary。
- [ ] contract、lineage、ex-ante禁字段测试GREEN，产生数据与contract内容hash；Gate3/4部分证据完成，尚无正式fit。

## Task 4: Level inputs, supports and viewing workbooks

**Files:** `scripts/levels.py`, `scripts/workbooks.py`, `tests/test_inputs.py`, `tests/test_workbooks.py`；01_data/04_model_inputs、03_targets、05_human_readable、03_splits/level_support_summary.csv。

**Interfaces:** 消费master/contract/split；输出每level Dev/Conf X、各split y_total/y_pergpu、DataManifest、真实support与查看副本。

- [ ] RED测试：target/task/lineage/model_id混进predictor、列序/单位/dtype不符、eligibility按y筛选均失败；完整主键/模型归属与master一致。
- [ ] 实现六层递进列清单、逐层eligibility和D_L/C_L；历史448/20、305/14仅比较参考，不强行凑数。明确未知可fold内插补与必须完整才能构造的physics条件。
- [ ] X仅三个metadata+contract白名单；y分离。生成每个X/X_full_view XLSX与data_manifest；master账本包含§7.3七张要求表。单个算法只引用manifest，不复制训练数据。
- [ ] 测试全空列、NaN/None/空字符串/布尔、长run_key、JSON成员列表、数字单位与Excel列序；长列表提供完整canonical成员文件并显式引用，禁止静默截断。
- [ ] 所有12正式X的row-key逐条一致，关键master/结果表全cell一致；实际渲染并检查入口/关键范围，记录所见而非声称逐cell视觉查看。Gate12输入部分通过。

## Task 5: Eight engines, metrics and complete pre-fit freeze

**Files:** `scripts/engine.py`, `scripts/metrics.py`, `tests/test_engine.py`, `tests/test_metrics.py`；04_algorithms八目录及common；00_protocol候选/controls/metric definitions、protocol_freeze.json。

**Interfaces:** LevelSpec+候选→fold-local pipeline；row预测→固定metric schema。全部freeze后供Task6调用。

- [ ] Synthetic测试先RED：numeric median+missing indicators、Ridge/ElasticNet scaling、categorical most-frequent+OHE ignore unknown、整列缺失保持schema、metadata被排除；测试fold-test数值极端变化不改变训练统计。
- [ ] 实现八算法；RF/ET/HGB absolute_error，XGB reg:absoluteerror，Cat MAE。实际synthetic运行全部backend，native roundtrip证明兼容；任何版本/候选修订必须在真实训练前明确记录。
- [ ] 输入层将None/pd.NA规范为计算器可识别的missing，不把字符串nan当类别；numeric imputer保留全空列并以0占位+missing indicator处理无median情形，canonical原表仍为unknown。OHE采用dense输出以统一八backend；CatBoost禁默认写catboost_info，图/Notebook缓存只写当前Step8运行目录。
- [ ] 精确保留七算法各8候选与Dummy1候选；只借用Step7公开冻结pool/search-space/target/hierarchy语义，不看历史winner。04_algorithms各目录写README/model.py/preprocessing/search_space/pool/training_protocol/data_manifest。
- [ ] 冻结运行控制：每backend线程1、最大并行3、random seed20261015、HGB禁隐式随机early-stopping验证集、线性solver/iteration等prefit显式控制；不覆盖候选中冻结参数。
- [ ] 手算测试total/perGPU恢复、MAE/RMSE/R2/MdAPE/sMAPE、prediction−observation bias、calibration pred=a*obs+b、equal-model、零分母/常数target的null与原因、负预测不clip。
- [ ] 聚合source/split/contract/support/hierarchy/候选/controls/CV/选择/evaluation规则与代码环境hash，write-once complete protocol_freeze。原始confirmatory labels不参加任何选择。所有前置gate与测试通过，才允许Task6首个真实fit。

## Task 6: Complete Development main matrix

**Files:** `scripts/development.py`, `scripts/run_pipeline.py`, `tests/test_development.py`, `tests/test_process_lock.py`；05_development按algorithm/level/target组织结果。

**Interfaces:** 读取frozen Development X/y及OuterFoldRegistry；生成96完整主实验和inner/outer/OOF证据，失败明确。

- [ ] RED测试独立algorithm调参、inner三fold候选完整、pooled restored-total选参不是perGPU或fold均值、每eligible OOF row仅一次、模型无跨fold、缺失候选/失败不得静默跳过。
- [ ] 原子checkpoint fingerprint覆盖source/contract/X/y/keys/split/folds/pool/code/版本；损坏、代码变更、partial write拒绝复用。单owner lease绑定PID+CreationDate+command，不只PID；实际存活则等待不重启。
- [ ] 每inner保存§13.4的RMSE/total MAE/perGPU MAE、组/row counts、warning/failure、preprocessor fit证据hash与candidate汇总/tie原因；每outer保存完整选参、train/test IDs、test prediction、metrics。OOF具有§13.6全部字段。
- [ ] 先synthetic全backend和单个真实baseline验证断点复用；再运行六层×八算法×两target=96，不按历史结果跳算法。运行时冻结核心code，后台隐藏窗口、日志和进程owner持续写当前Step8。
- [ ] 所有96回执及内外group/budget/OOF独立复算，Gate5/6/7/8真实通过；真实失败则保留记录并阻止locks，不把失败candidate删掉求winner。

## Task 7: Development matched-support and target comparison

**Files:** `scripts/comparisons.py`, `tests/test_comparisons.py`；05_development/matched_support、target_comparison、reports、workbook。

**Interfaces:** 定义D_AB与同support OuterFoldRegistry，输出完整逐algorithm/target pairs及2000draw结果，为Task8选择comparator提供唯一来源。

- [ ] RED测试不同keys/models/folds/algorithm/target被拒绝，delta=高−低、负为改善；bootstrap同一次模型抽样用于双方，重复抽样保留cluster重复次数。
- [ ] 计算五transition真实D_AB，为A/B生成同support实验registry。仅当support、X、fold、pool与代码指纹全部相等时复用现有单元；典型额外32单元、core总128仅为预期，不强迫实际支持域凑数，不采用旧224方案。
- [ ] 完成所有正式pair（五transition×八algorithm×两target=80）；target pair覆盖主与新增同support同层，计数按冻结registry验证。Bootstrap2000、seed20261015，row/equal-model95%percentile均输出。
- [ ] 输出GPU1/2/4/8 total/perGPU MAE/bias、MdAPE/sMAPE/calibration及runs/models组成，不把规模效应当GPU数量因果影响。生成完整Development结果XLSX，逐cell/视觉验收。
- [ ] 独立不同实现复算所有OOF、paired point/CI；Gate11 Development部分PASS后才Task8。

## Task 8: Six per-level locks and five transition comparators

**Files:** `scripts/selection.py`, `tests/test_selection.py`；06_candidate_lock四正式artifact。

**Interfaces:** 仅读取已验收Development与冻结规则，输出six candidates+five comparator definitions与immutable receipt，未生成Conf预测。

- [ ] RED测试七非Dummy×两target全竞争、排除supplementary与baseline、按MAE/RMSE/equal-model/absbias/字典序tie；输入结果重排不改变winner。
- [ ] 各层最大D_L独立锁候选，不出现全局Primary。每transition以D_AB上B的最优algorithm/target锁一组，同组合同时供A/B；不得比较A/B各自不同行为的winner作增量。
- [ ] comparator记录D_AB train keys/models/folds、C_AB expected keys（仅metadata）、feature schema、pool、selection理由与hash。锁之前任何Conf prediction/evaluation artifact出现都拒绝；锁write-once。
- [ ] 独立从Development证据重建six+five；Gate9 PASS，下一步拟合registry冻结。

## Task 9: All final full-Development fits

**Files:** `scripts/final_fit.py`, `tests/test_final_fit.py`；07_final_fit/六level与transition_comparators/A_B。

**Interfaces:** 消费锁，生成候选及所有配对模型的final fit registry/receipt。每个fit带实际训练support，不读Conf y。

- [ ] RED测试所有原8候选×3fold独立选参且按恢复total MAE；同模型所有rows同fold。拟合registry缺任何预注册项不得打开评价门禁。
- [ ] 六level按各自D_L调参并fit；每comparator双方都在D_AB调参并fit，同algorithm/target但参数可独立选。可复用完全同训练输入/算法/target/pool/folds/schema/hash的fit；不能因同名或同参数就复用不同support。
- [ ] 保存全部final candidate/fold证据、selected params、train rows/models、pipeline/joblib、XGB/Cat native模型、schema和包版本。Development serialization roundtrip仅是保存核验，不算泛化性能。
- [ ] 完整核对锁≤各fit完成时间，registry全部有效，Conf target未用于选择；全部fit完成才Task10。

## Task 10: Frozen Confirmatory evaluation and paired evidence

**Files:** `scripts/confirmatory.py`, `tests/test_confirmatory.py`；08_confirmatory逐row、metrics/slices/matched_support/workbook；09 gap/per-model。

**Interfaces:** label-free预测读取Conf X与已锁fit；全部预测统一freeze后，独立评价器才读取Conf y。

- [ ] RED测试缺fit/锁改hash/旧schema/缺预测/Dev row混入/duplicate key时拒绝；evaluator无fit、tune、select调用路径，负预测和所有eligible样本原样保留。
- [ ] 统一产生六层C_L和五comparator双方C_AB预测，不在模型之间先看分数；freeze全部预测与fit/source/lock关系。正式评价事件另记，不称历史未见标签。
- [ ] 报告每层真实runs/models/IDs、overall/model-equal/per-model及GPU/architecture/task描述性切片、cluster CI；小group显式限制。主表不同support不直接减作特征收益。
- [ ] 五Conf pairs只用预注册同algorithm/target、同D_AB拟合双方、同C_AB，报告方向/ΔMAE及row/equal bootstrap，不用它重新挑选模型。Dev→Conf gap清楚区分nested procedure与final fitted model。
- [ ] 逐row/summary独立重建、负预测审计、结果查看版验收，Gate8 Conf/Gate10/Gate11 Conf通过。

## Task 11: Paper tables, figures and engineering decision support

**Files:** `scripts/paper_outputs.py`, `tests/test_paper_sources.py`；09三个summary/tradeoff/report，10_paper_outputs/tables/figures/source_data。

**Interfaces:** 仅读frozen core证据，生成任务书§23的七主表与八图类、六RQ和§32要求的事实报告。

- [ ] 测试每表/图source直接绑定canonical预测/指标、不同support不冒充gain、Conf最低MAE不会生成Primary标记；改图源/漏模型会被验收发现。
- [ ] 七表：dataset/split；hierarchy；Development；six-level Conf；matched increments；target/GPU count；engineering tradeoff。保留complete algorithm matrix与inner/outer evidence索引。
- [ ] 八图：pipeline；Dev levels；Conf levels带support；matched delta/95CI；target×GPU count；各locked level observed/predicted；per-model error；Dev/Conf gap。每图有sourceCSV/Parquet，所有六候选真实覆盖，单位/尺度/缺失/样本量明确。
- [ ] Tradeoff区分absolute performance、same-support information gain、information burden/coverage，不自动选工程冠军。报告等模型与row误差异质性、历史暴露、同族具体模型划分非base-weight隔离、bootstrap条件性与多重比较限制、已知GPU生态边界。
- [ ] 逐图实际视觉检查，修正布局必须保持source绑定；报告数字逐一追源，Gate13 PASS。

## Task 12: Read-only notebook, independent gates and final review

**Files:** `scripts/notebook.py`, `scripts/validate.py`, `tests/test_validation.py`, `tests/test_resume.py`；notebooks/执行ipynb和HTML；12_reproducibility全套；reports最终QA/review。

**Interfaces:** 消费完整core产物，输出14项逐条PASS/FAIL证据和core状态，尚未执行supplementary。

- [ ] Notebook按§24十一项顺序解释，展示一个完整outer/inner例子，读取结果而不训练/改锁/产生独有关键结果。顶到底执行并导出HTML，实际查看表/图/末尾验收状态。
- [ ] 独立NumPy公式/标量model-cluster draws复算所有关键metrics/CI；exact support、fold与候选预算全核验。validator对不同artifact schema分别验证所承诺字段，不以缺列当0、不通过放松断言过关。
- [ ] 故障注入：source/OOF/lock/pool/code hash变更、缺inner candidate、额外预测、错fold、workbook错值、图源错值、premature Conf、reused PID均失败；仅隔离fixtures，不修改正式冻结文件制造故障。
- [ ] 初次实际从空output完整运行的每阶段receipt+日志作为forward-run证据；synthetic CLI全链做清洁输出测试；真实 `run_all.py --resume --verify-only` 必须fit计数0、产物hash不变。清楚区分完整真实执行、合成smoke及缓存复用，不把synthetic当真实实验。
- [ ] 关键workbook全cell和全X主键/行数核对；独立source tables/报告数字重建、Step1–7字节基线一致、secret scan、完整suite、14gates全部通过。保存environment/hash与重现说明，不改旧venv/旧stage。
- [ ] 本线程native执行后按executing-plans仅派一次fresh-context全分支review，read-only，最有能力的可用review model；检查本计划Review Focus与rulings。重分级后一次Important/Critical修复，逐项RED→GREEN回归和全suite；minor如实登记，不再派第二review。
- [ ] 若模型/数据真实bug，按correction note保留旧证据并重建全部受影响链条，不能只改receipt哈希或报表。更新报告/Notebook最终状态后重验其hash与视觉，不留stale pending或未证实的PASS。
- [ ] core全部验收才 `core_status=PASS`。此后才允许读取Step7最终历史结果做§28对照；Step8数值保持独立，不导入历史预测或回调模型。

## Task 13: Supplementary only after core PASS

**Files:** `scripts/supplementary.py`, `tests/test_supplementary.py`；11_supplementary六子目录与独立registry/contract/receipts。

**Interfaces:** 只消费core的已锁protocol作为参考及允许来源；补充结果从不写回core候选或主表数字。

- [ ] 先测试core非PASS禁止启动、supp失败不修改corePASS、supp不能改core lock。冻结独立supp feature contract、support、candidate budgets和实验registry，不因补充分数反馈改主模型。
- [ ] 五feature sensitivities：effective workload、tokenizer-free chars/bytes、task label、extended static、old physics。各在合法适用support与对应core reference配对；只复用来源/keys/folds/schema/pool/code指纹匹配的结果。unknown/N/A须源证据、不能沿用attention分类猜shared experts。
- [ ] Effective工作量查明事前合法来源，不能把actual output引入；若某项无合法证据或不足group，则明确FAIL/NOT_APPLICABLE并解释，不伪造输入或数据。
- [ ] OOD stress限Development，使用core已选algorithm/target与冻结final参数，不扩大搜索；leave-parent、architecture、within-task lineage。每case按真实group数判断可执行性；post-hoc压力测试，不称新盲测、不用于选主模型。
- [ ] 报告所有supp的PASS/FAIL/NOT_APPLICABLE及数值/范围，保留negative findings；core事实不因其失败改写。完成需要的supp尝试/限制记录后停止研究，当前自动化暂停，不自动推送GitHub。

## Execution handoff

推荐 **Native：本线程按本计划逐任务执行，最后一次独立全分支审查**。不做逐任务多代理重复审查。请用户确认本计划后执行；无需逐Task再次询问。实施中的决策按任务书证据原则记录到decision log，只有实质歧义、外部授权或破坏性操作再提问。

本计划的规划材料可先保存；实现/正式训练/协议freeze仍未开始。定时触发不构成对计划的批准。
