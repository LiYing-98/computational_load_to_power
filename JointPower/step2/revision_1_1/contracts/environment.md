# 模型依赖与取得方式

完整项目运行采用 Windows x64、Python 3.12.14、numpy 2.3.4、pandas 3.0.1、scipy 1.18.1、scikit-learn 1.7.2、joblib 1.6.0、pyarrow 25.0.1、psutil 7.2.2。完整软件清单见 ../audit/protect/before.json 中的 meta.packages。实际解释器在项目相对路径 step4/.venv/Scripts/python.exe。离线复审只需 Python 3.12 标准库，验证的是交付证据及计算关系。

[逐轨依赖表](dependencies.json)由每条 binding.json 的 dependencies 生成，按照相对路径、原件 SHA-256 和使用轨迹排列。还须保留原始 Workload/step2/results 各场景、站点、主机、完整业务版本和气象。正式归档不分发私有权重、完整上游业务库或本地解释器。调用方应从课题组授权的完整仓库和原研究数据保管方取得相同摘要的原件，再按原路径装入。只读历史版本用 ff4f08b95282c2dfe53ac4f0777d85ad9cff0a60 的 JointPower/step2/revision，其他专业版以逐文件摘要为准。

- 推理参考功率使用 S8R2.1，比例为 raw_ratio_v2。需要 step8/07_final_fit/unique_fits 中对应 fit_id 的模型管线、step8 冻结架构与参考数据、step8_exp_1_2 的模型文件和参考表。A、B 全年使用 L3 与 B3，C、D 短窗使用 L1 与 B3。L3 还需要 step8/revision_2/model 下的相应管线。36 种组合的独立测试还需要其他冻结工件。
- 主机与训练沿用 Step1 revision_1_3_2 及其原 CPU、节点、集群、训练 Step7 revision、S01 F 配置和上游参数。机外 IT、供配电、辅助和制冷的脚本、站点及能力参数见依赖表和各轨版本。制冷为 cooling21/2.1.2。
- 每轨配置与有效采用值保存在 binding.json、selection.json.gz、effective.json 和 training.json。完整研究环境中额外依赖原 Step2、Step1 的发布检查文件与参考解包材料。执行包里的对照程序只作验算，不参与模型预测。
- 缺失工件须恢复对应授权版本。不得把降级模型、离线公式、一条归档曲线替代上述实算，也不能把实测遥测作为同一任务的事前输入。

