# 1.1.1 运行环境与复算范围

## 选择入口

下列命令均在 `JointPower/step2/revision_1_1_1` 下执行。对仅有复审包的读者，工作目录为解压后直接包含 `manifest.json` 的目录。使用 Python 3.12，保留断言，不设置 `PYTHONOPTIMIZE`。

| 目的 | 命令 | 范围 |
|---|---|---|
| 仅核原件 | `python -I -S -B -X utf8 review/offline.py --integrity` | 核对清单身份及清单内每件文件的大小和摘要 |
| 完整离线复验 | `python -I -S -B -X utf8 review/offline.py` | 先核原件，再独立核算交付的事件、计量、验收与故障证据。无需私有权重。只运行 `--quick` 不能代替此项 |
| 完整项目实算 | `python -B -X utf8 review/replicate.py` | 需完整项目、既有业务、专业模型和历史对照资料。重新调用模型生成 16 轨物理结果并对照。可用项目解释器 `../../../step4/.venv/Scripts/python.exe` 替代 python |

完整项目入口在 `local/rebuild_<时间戳>/` 下建立独立输出、业务索引与日志。按 C、D、B、A 依次运行，每场景先完成 compat750，再运行其他轨迹。可用正整数环境变量 `JP_WORKERS` 限制其余轨迹的并发数，默认 2。已有交付轨迹须保留在本版 `results/`。新轨迹完成封存后才读取对应交付件作对照。该入口重算的是 [16 轨计划](../JointPower_step2_revision_执行包/reference/tracks.csv)，专项故障注入另见 [恢复试验](rec_tests.md) 和 [日志复验](../reports/log111.md)。两类复验均不能据此判断现场预测误差。

实算完成后核查每条轨迹的事件压缩文件、刻钟、小时、日、月和训练表，并分别用原 Step2、首轮 revision、1.1 的对照程序复核。对照所需的历史目录是原项目 `JointPower/step2/results`、`JointPower/step2/revision` 和 `JointPower/step2/revision_1_1`。新运行的标识、进程、实际耗时和相应摘要允许变化。是否保留完整入口电量、有效热态和计时记录分别查 `summary.json` 与 `measurement_status.json`。检查出错时保留新目录和对应日志。

## 依赖与取得方式

完整项目运行采用 Windows x64、Python 3.12.14、numpy 2.3.4、pandas 3.0.1、scipy 1.18.1、scikit-learn 1.7.2、joblib 1.6.0、pyarrow 25.0.1、psutil 7.2.2。完整软件清单见 [环境快照](../audit/protect/before.json) 中的 meta.packages。实际解释器在项目相对路径 step4/.venv/Scripts/python.exe。离线复审只需 Python 3.12 标准库，验证的是交付证据及计算关系。

[逐轨依赖表](dependencies.json)由每条 binding.json 的 dependencies 生成，按照相对路径、原件 SHA-256 和使用轨迹排列。还须保留原始 Workload/step2/results 各场景、站点、主机、完整业务版本和气象。复审归档不分发私有权重、完整上游业务库或本地解释器。调用方应从课题组授权的完整仓库和原研究数据保管方取得相同摘要的原件，再按原路径装入。[本轮只读基线](../audit/baseline111/fixed.json) 为 `revision_1_1`，提交 `9282fc52f11964b6955548bb4627a0cd47eab30e`。[首轮对照](../audit/protect/anchor.json) 为 `revision`，提交 `ff4f08b95282c2dfe53ac4f0777d85ad9cff0a60`。其余专业版以逐文件摘要为准。

尤其要核对两个未随公开版本分发的管线文件。下表路径从项目根目录起算。

| 用途 | 模型文件 | SHA-256 |
|---|---|---|
| C、D，L1 | `step8/07_final_fit/unique_fits/F_e3c4f0af9e06961f29af2899/full_fit/model_pipeline.joblib` | `e0bfa34fbaf3da4fe31d9c6525948534fc7c19eebd65489a7c45587b409c12c3` |
| A、B，L3 | `step8/revision_2/model/F_50745942c01f83988fbb2ce1/full_fit/model_pipeline.joblib` | `37e67bd69edab243d6b760db5ba7f5d6d23f982479cd3c254074c80c9144ef42` |

- 推理参考功率使用 S8R2.1，比例为 raw_ratio_v2。需要 step8/07_final_fit/unique_fits 中对应 fit_id 的模型管线、step8 冻结架构与参考数据、step8_exp_1_2 的模型文件和参考表。A、B 全年使用 L3 与 B3，C、D 短窗使用 L1 与 B3。L3 还需要 step8/revision_2/model 下的相应管线。36 种组合的独立测试还需要其他冻结工件。
- 主机与训练沿用 Step1 revision_1_3_2 及其原 CPU、节点、集群、训练 Step7 revision、S01 F 配置和上游参数。机外 IT、供配电、辅助和制冷的脚本、站点及能力参数见依赖表和各轨版本。制冷为 cooling21/2.1.2。
- 每轨配置与有效采用值保存在 binding.json、selection.json.gz、effective.json 和 training.json。完整研究环境中额外依赖原 Step2、Step1 的发布检查文件与参考解包材料。执行包里的对照程序只作验算，不参与模型预测。
- 缺失工件须恢复对应授权版本。不得把降级模型、离线公式、一条归档曲线替代上述实算，也不能把实测遥测作为同一任务的事前输入。
