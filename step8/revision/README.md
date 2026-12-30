# Step8 六层 GPU 参考功率推理与适用性核查

调用方明确指定层级，并传入该层按冻结口径构造的事前特征。每行输出对应**一个部署、需求充分供应时、全部 GPU 在稳态窗口内的平均功率**。确认集属于历史复现。合成用例检验新部署可调用性，外部部署的误差仍需独立实测。训练数据中的稳态筛选不证明硬件饱和。

## 验收结论

六层均为**修订并通过**。修订仅在独立调用入口增加校验，模型、特征和功率换算沿用原实现。全部 596 条层级预测记录的原生值与合计 W 均与独立原管线和归档逐值相等。每层的“输入反例”统计不同的非法输入测试，另有三种工件故障测试。合成样例和历史复现均未产生非有限值或非正功率。

|层级|A–F|确认集行 / 模型|原生 / 合计最大绝对差|超差行|合法样例 / 输入反例|工件故障拦截|逐行与复核记录|
|---|---|---:|---:|---:|---:|---:|---|
|L0|修订并通过|116 / 6|0 / 0|0|6 / 21|3|[逐行](evidence/differences_L0.csv) · [复核](evidence/comparison_L0.json)|
|L0A|修订并通过|116 / 6|0 / 0|0|6 / 23|3|[逐行](evidence/differences_L0A.csv) · [复核](evidence/comparison_L0A.json)|
|L1|修订并通过|116 / 6|0 / 0|0|6 / 25|3|[逐行](evidence/differences_L1.csv) · [复核](evidence/comparison_L1.json)|
|L2|修订并通过|107 / 5|0 / 0|0|9 / 33|3|[逐行](evidence/differences_L2.csv) · [复核](evidence/comparison_L2.json)|
|L3|修订并通过|107 / 5|0 / 0|0|9 / 37|3|[逐行](evidence/differences_L3.csv) · [复核](evidence/comparison_L3.json)|
|L4|修订并通过|34 / 2|0 / 0|0|6 / 42|3|[逐行](evidence/differences_L4.csv) · [复核](evidence/comparison_L4.json)|

六个候选在六个独立受测进程中分别实载，独立复核另启六个进程。42 个合法样例逐项核对原生值、合计 W 与回归器输入，181 个非法输入和 18 个工件故障按预期拒绝。8 项原有非训练测试通过，335 个关键原件的 SHA-256 在初始基线、回归前、回归后三次一致。全程没有训练或重新拟合预处理。详见[总回执](evidence/summary.json)。

低额定功率合成测试尤其说明了物理适用性边界。双卡参考额定合计 480 W 的假设输入，L3 返回约 887.47 W，原始数值完整保留。对外推场景须结合具体设备和实测判断，正值标志只表示通过正数检查。

## 一、用本地冻结模型推理

在仓库根目录 `D:\Agent\codex\算电协同\computational_load_to_power` 的 PowerShell 中执行。六条命令各自独立，示例文件只含该层具名特征。各层无优先顺序。

```powershell
.\step4\.venv\Scripts\python.exe -B -m step8.revision.predict --level L0  --input step8/revision/examples/L0.json
.\step4\.venv\Scripts\python.exe -B -m step8.revision.predict --level L0A --input step8/revision/examples/L0A.json
.\step4\.venv\Scripts\python.exe -B -m step8.revision.predict --level L1  --input step8/revision/examples/L1.json
.\step4\.venv\Scripts\python.exe -B -m step8.revision.predict --level L2  --input step8/revision/examples/L2.json
.\step4\.venv\Scripts\python.exe -B -m step8.revision.predict --level L3  --input step8/revision/examples/L3.json
.\step4\.venv\Scripts\python.exe -B -m step8.revision.predict --level L4  --input step8/revision/examples/L4.json
```

Python 批量调用采用同层 DataFrame。传入列可以乱序，返回顺序与输入行一致。JSON 入口要求单个对象，拒绝重复键。Python 示例同样从仓库根目录运行。

```python
from pathlib import Path
import pandas as pd
from step8.revision.predict import ReferencePower, load_input

model = ReferencePower("L3")
row = load_input(Path("step8/revision/examples/L3.json"))
print(model.predict(pd.concat([row, row], ignore_index=True)))
```

`native` 为原回归器输出，`total_w` 为部署卡组合计 W。G-perGPU 的原生单位为 W/GPU，原函数只乘一次 `x_hardware_num_gpus`。L3 的 T-total 原生单位为 W，直接作为合计。GPU 数量归一化不代表测量了各张卡。返回的 `physically_positive` 仅检查正值，无法保证物理合理性。有限的零或负值保留原数且标为 false，应停用该参考值并调查。非有限输出报错。超过额定功率的预测也按原值交付，额定功率是参考规格。合计不含实例倍乘、CPU、整机或机外负荷。详见[目标定义](../00_protocol/target_definitions.md)和[原还原函数](../scripts/metrics.py)。

## 二、逐层实算与调用依据

表中示例为一组**合成**双卡 B200 部署的六种信息粒度。模型规模 14B，bfloat16，L1 起 TP=2、DP=1、EP=1、并发上限 96。L2 起 40 个稠密层、GQA、gated MLP。L3 起计划请求长度 128 与 384 tokens 各占一半，输出上限 2048。L4 假定事前已知 KV 元素为 2 字节。数据仅用于验证调用。表中功率展示至小数点后六位，逐值验收使用未舍入结果。

|层级及有序输入示例|数值＋类别 → 变换后维度|算法与原生目标|原完整工件，点击定位|示例原生值|示例总 W|原入口缺口及处理|
|---|---|---|---|---:|---:|---|
|[L0](examples/L0.json)|10＋3 → 19|XGBoost / G-perGPU|[F_841a2fe9497f3a04d24e10a9](../07_final_fit/unique_fits/F_841a2fe9497f3a04d24e10a9/full_fit/model_pipeline.joblib)|799.208069|1598.416138|卡数类型、额定合计矛盾，增加入口检查|
|[L0A](examples/L0A.json)|13＋3 → 22|CatBoost / G-perGPU|[F_c6357fc2cf9d2472c83038f8](../07_final_fit/unique_fits/F_c6357fc2cf9d2472c83038f8/full_fit/model_pipeline.joblib)|725.697922|1451.395843|同前，另核激活规模与派生量|
|[L1](examples/L1.json)|23＋3 → 32|CatBoost / G-perGPU|[F_e3c4f0af9e06961f29af2899](../07_final_fit/unique_fits/F_e3c4f0af9e06961f29af2899/full_fit/model_pipeline.joblib)|633.522287|1267.044574|增加并行、分片和并发派生量校验|
|[L2](examples/L2.json)|40＋5 → 54|RandomForest / G-perGPU|[F_b8578d197a39367ce63e4133](../07_final_fit/unique_fits/F_b8578d197a39367ce63e4133/full_fit/model_pipeline.joblib)|591.173937|1182.347874|增加结构适用性与层组成校验|
|[L3](examples/L3.json)|51＋5 → 65|RandomForest / T-total|[F_95000eccb96da47b4fe1d005](../07_final_fit/unique_fits/F_95000eccb96da47b4fe1d005/full_fit/model_pipeline.joblib)|1151.973668|1151.973668|增加事前长度分布一致性检查，合计直接返回|
|[L4](examples/L4.json)|58＋5 → 66|XGBoost / G-perGPU|[F_8568556dfa8d0bd08e66de50](../07_final_fit/unique_fits/F_8568556dfa8d0bd08e66de50/full_fit/model_pipeline.joblib)|551.543152|1103.086304|拦截缺失或不适用的物理特征，核对可验证公式|

环境为 Windows、Python 3.12.14。仓库根目录的 `step4/.venv` 提供 sklearn 1.7.2 等依赖，原 `_backend_packages()` 在模块搜索路径末尾加入 `step5/.packages`，解析 XGBoost 3.0.5 和 CatBoost 1.2.8。以 `-m` 从仓库根目录启动，让反序列化可找到 `step8.scripts.engine`。详见[实际环境及导入路径](evidence/environment.json)。审查快照省略二进制，迁移时须保有原完整 Pipeline。缺件、哈希或层级不符会直接报错，只能用相同指纹的可信原件恢复。

## 三、输入契约与物理边界

[原特征契约](../02_feature_engineering/feature_contract.json)的 `levels.<层级>.columns` 是该层完整字段及原顺序，`numeric` 和 `categorical` 是预处理分列顺序。分别读取各层，尤其 L2 新类别会插入前部。`features[]` 按 `feature_name` 索引，查 `dtype`、`canonical_unit`、`formula`、`unknown_rule`、`structural_na_rule`、`missing_rule` 和 `architecture_applicability`。可对照[原逐字段字典](../02_feature_engineering/feature_contract.csv)、[公式及单位](../02_feature_engineering/feature_formulas.md)和[事前适用性裁决](../00_protocol/feature_adjudication_evidence.md)。

- 只传本层全部标准列。数值按 float64 口径，计数字段可传整数或整数值浮点数。字符串数字、布尔卡数、无穷、空白类别、重复列、缺列、额外列会被拒绝。类别用非空字符串。保留架构大类 `diag_architecture_class`。禁止传入历史身份、观测标签、运行吞吐、能量与时长。未知值用 JSON null 或 DataFrame 缺失值，允许的未知进入原填补器。真实零与结构性不适用零依各字段定义解释。不能用 0 填未知。
- L0 的 GPU 数量须为正整数。额定合计、精度和权重字节数遵循原公式。支持未见 GPU 名称。精度已定义的名称须匹配原位宽，未见类别的语义、规格和派生口径由上游保证。峰值计算能力缺少匹配时允许缺失。L0A 起激活参数量须已知且不超过已知总量。两层均不接收并发字段。
- L1 起 DP 为正整数且整除卡数，模型并行卡数为 N/DP，每卡序列上限为并发上限/N，权重按模型并行卡数分摊。HBM 容量用十进制 GB，带宽用十进制 GB/s。TP、EP 按各自定义，EP 可跨 DP。权重/HBM 比值可超过 1。
- L2 起要求有效层数。每层参数量单位为十亿参数/层。GQA 适用标记为 1，比例为 Q 头数/KV 头数。MLA 或 hybrid 编码为 0/0，未知注意力按原规则保留双缺失。纯 Transformer 的稠密和 MoE 层数之和为总层数，组成标记为 1。明确独立混合调度的组成标记、两类计数及占比都为 0。未知组成的适用标记及占比保留缺失。未知与明确不适用的依据由上游保证。
- L3 起输入事前计划的请求长度统计和输出上限。分位数可为小数，标准差为总体标准差，二阶矩等于均值平方加方差。tokenizer、请求集和统计产生时间由调用方核实，模型入口只能检查数值内部一致性。
- L4 要求纯 GQA、已知 gated 或 non_gated、完整长度、已知 KV 精度以及七项物理特征齐全。仅覆盖原公式支持的稠密或经证据确认的纯路由专家结构。入口核对投影、注意力、稠密 MLP、解码与 KV 三项的可判定关系。KV 元素字节由部署或配置确定，不能从权重精度推算。专家宽度、激活专家数、无共享专家的证据及部署 dtype 未全部列在输入中，上游须按原定义确认。未知条件不得自行补值。

数值预处理保持原中位数填补和训练期缺失指示。L0–L3 的数值索引 8（从 0 开始，精度匹配峰值）有缺失指示，L4 没有训练期缺失指示。类别按原众数填补、字符串化、独热编码。未见类别在该字段的独热块全零，多种新类别可能共享编码，且原树在外推区间可能给出相同输出。训练极值、词表和库存行不构成运行时准入清单。模型不会自动选择层级、补造标准特征或改变预测值。

## 四、从原入口到修订入口

原 [master.py](../scripts/master.py) 第 119–166 行的精度映射、GPU 查表、历史资格筛选属于制表。[levels.py](../scripts/levels.py) 第 12–27 行要求与历史身份一致，[confirmatory.py](../scripts/confirmatory.py) 第 102–170 行要求固定确认集成员和完整回执。上述流程保留原校验。下游 [JointPower 随附的 Grid](../../JointPower/step1/upstream/cluster/step1/src/engine.py) 第 64 行起按固定组合精确查找，查表限制由下游接入方处理。

[原推理链](../scripts/engine.py) 的 FeatureSelector 按字段名取列，实际推理不依赖历史身份。原生管线能够接受三类新部署，但会把部分非法值交给类型转换、填补器或回归器。修订集中在 [predict.py](predict.py) 与 [validation.py](validation.py)。运行时按已核准的注册表与[任务书指纹](pins.json)选择显式层级，先核对完整工件字节，再反序列化同一份字节，校验输入后调用原 Pipeline 和 restore_total。离线复核会读取带成员表的候选锁，生产推理不读该成员表。

[修订前逐层证据](baseline/before.json)与[复跑原入口](evidence/probe.json)提供相同的基准。边界复审发现的冲突及复现值见[原始反例](baseline/review_reproducers.json)，涵盖非二元适用标记、架构与层组成矛盾、长度区间非恒定却给出零方差。新增校验在回归器之前拒绝这些输入，逐例拒绝理由见各层 actual 文件。原冻结成果、资格及算法保持原样。

## 五、总验收

```powershell
.\step4\.venv\Scripts\python.exe -B -X utf8 -m step8.revision.accept
```

命令在本目录的 `evidence/` 重建本次验收证据。以[总验收回执](evidence/summary.json)的本次完成状态和进程退出码为准。失败返回非零，检查 `failures`。原始工作区基线保存在 [originals.json](baseline/originals.json)，来源交叉核验见 [provenance.json](baseline/provenance.json)。分支 `codex/mlenergy-phase6-step8`，HEAD `fff442288570957431b7394fbb74d5a543d927fd`。任务书引用的远端提交未出现在本地 Git 对象库。核对本地发布记录、292 个与发布清单重叠的文件及附录六个 SHA-256，均匹配。原工作区已有大量删除、未跟踪文件和三处跟踪修改，明细与统计口径见基线。未执行 Git 还原或提交。

- **A** [原件核查](probe.py)和[独立复核](independent.py)按主候选锁、最终绑定、汇总回执及两级工件回执追溯。每层分别在新进程实载，检查算法、维度、拟合状态和 SHA。隔离副本模拟缺失、损坏和同算法错层。交替调用三对同算法层。
- **B** 按各层清单定位确认集 X，历史键仅在入口外对齐。先保存两路原生与总 W 实算，再由[比对程序](compare.py)检查未含标签的冻结预测、摘要和成员，容差为 rtol=1e-12、atol=1e-10。逐行结果包含三方的原值与差异。
- **C–E** [逐层实测](exercise.py)先在隔离状态调用新部署，之后才读取确认集 X。隔离段通过 Python 文件审计和 Parquet 读取拦截限制数据访问，记录拟合尝试、实际打开的模型文件、Pipeline 与回归器调用及逐行变换向量 SHA。该检查针对本调用链。独立进程重建成员和数值边界，直接运行原 Pipeline，再拆分三步执行，独立按目标计量。合成越界例为 9000 GB/s，开发集为 3350–8000 GB/s。新类别用 Synthetic-BX。低额定功率例专测原样返回。
- **F** 比较基线和本次前后关键原件、代码、环境及 Git 状态。[跨层回归记录](evidence/regression.json)和[原有测试日志](evidence/original_tests.log)列出已执行项。原先包含 fit 的训练测试和补训入口不参与验收。

证据按层级命名。将下表中的 L3 替换为其他层名即可查阅同类证据。

|证据|内容|
|---|---|
|[cases_L3.json](evidence/cases_L3.json)|无历史身份的合法标准输入，含乱序、缺失、越界、未见类别及适用性样例|
|[actual_L3.json](evidence/actual_L3.json)|封装实算、逐例反例与失败原因、调用轨迹、原生与合计值|
|[independent_L3.json](evidence/independent_L3.json)|独立进程、工件身份、开发集范围及组合未见证明、原管线实算与分步核验|
|[differences_L3.csv](evidence/differences_L3.csv)|逐行历史对齐、原生和总 W 的三方差异|
|[comparison_L3.json](evidence/comparison_L3.json)|数值与向量复核、归档摘要、最大差异及超差数|
