# 推理池模型沿革、调用与复核

**联合模型的推理池在固定输入下覆盖 96 个自然刻钟，服务器日用电量 12,876.708559 kWh。** 用本地两条模型路径分别重算，两者与发布网格的服务器功率最大同窗绝差均为 0 kW。三条路径复用了同一组研究模型。这项检查只能验证程序和参数的继承关系。

以下历史路径相对于研究仓库根。此次读取的是本地原件，阶段结果为原报告记录。联合模型没有重训历史算法，也没有把旧服务器时序作为预测输入。

## 从原始数据到集群

|阶段与本地证据|历史结论及本次取舍|
|---|---|
|GPU 1 至 3，`step1/reports/phase1_5_audit_summary.md`、`step2/reports/phase1_6_audit_summary.md`、`step3/reports/phase1_7_feature_completion_report.md`|从 ML.ENERGY V3 筛得 694 次文本推理，其中 565 次稳定运行。可事前获得的工作量特征分批重建，支持集随特征组合而变。CPU 读数有计量域和选择性缺失问题。|
|GPU 4 至 7，`step4/reports/phase2_0_baseline_report.md`、`step5/reports/phase3_enhanced_modeling_report.md`、`step6/reports/phase4_power_model_report.md`、`step7/reports/phase5_hierarchical_modeling_report.md`|由按模型分组的基线，经过硬件和负荷特征探索、开发与确认分离，再比较不同信息层和单卡、组总量两种预测目标。各阶段最小误差的样本集合与选模程序不同，不能直接排名。|
|GPU 8，`step8/09_final_evaluation/final_research_report.md`、`step8/reports/completion_handoff.md`、`step8/02_feature_engineering/feature_contract.json`|565 次运行、27 个模型。开发 449 次、21 个模型，历史确认 116 次、6 个模型。沿用集群指定的 L1，26 列事前特征经 CatBoost 先预测单卡、再按实例卡数还原参考组总量。历史确认组总功率 MAE 221.672 W，中位绝对百分比误差 10.343%。确认集已在历史阶段查看。|
|变需求，`step8_exp_1/reports/final_research_report.md`、`step8_exp_1_2/reports/final_research_report.md`、`step8_exp_1_2/reports/prediction_api.md`|72 个扫描组的代理工况改变并发上限。相对吞吐、外部到达率、GPU 利用率及相对功率各有独立定义。B3 ExtraTrees 预测相对功率 k，ρ=1 时按定义取 1。参考点不构成功率上限。固定并发下改变真实请求供给的迁移待验证。|
|CPU 1 至 3，各阶段 `CPU/step*/reports/final_research_report.md`|第 1 步中给定卡数后，加入实测 GPU 功率对顶层区 0 与 2 的 CPU 代理 MAE 影响小于 0.03 W。第 2 步中三次会话的本机会话常量在留出运行上的 MAE 分别为 1.70、0.76、0.45 W。第 3 步核查后，跨机预测仍缺逐运行型号与计量证据。本次直接按给定同质服务器组汇总 C。|
|节点 1 至 3，`Node/step1/reports/final_research_report.md`、`Node/step2/reports/final_research_report.md`、`Node/step3/report.md` 及 `reports/revision.md`、`reports/host_revision.md`、`reports/hardware_revision.md`|分清整机端口、设备分项、裸空闲、持模驻留和未参与。第 2 步 172 个板级目标中 47 个能给条件值。第 3 步修订硬件信息和认证主机冲突后，仍无跨配置通用非 GPU 常数。|
|节点 4 与 5，`Node/step4/revision/report.md`、`Node/step5/report.md`、`Node/step5/revision/report.md`、`Node/step5/revision/patch52/report.md`|CPU 代理从本机会话常量改用另两机常量，495 窗 MAE 从 0.686 增至 8.865 W。节点 5 的程序 5.2 延用 5.1 科研底表。事前规划与独立标定的 B、R 正式覆盖各为 0/824。未知机器的 C、R 只能作为有明确来源的条件输入。|
|节点 6，`Node/step6/report.md`、`revision_6_1/report.md`、`revision_6_2/report.md`、`src/engine6.py`|程序为 6.2，研究结论沿用 6.1。L1 × B3 在 415 对中的 330 个有支持历史配对上，逐级等权 GPU 组总功率 MAE 为 359.68 W，平均绝对百分比误差 19.71%。这是跨配对的历史 GPU 结果，不能当作服务器、集群或全站误差。|
|集群，`cluster/step1/README.md`、`live.md`、`report.md`、`src/build.py`、`src/engine.py`、`src/live.py`|服务器群按模板清点各物理卡。每个实例的组总功率乘实例数。每台 CPU 和机内剩余项各计一次。集群尚无独立合格的现场验证窗，程序复算通过不改变证据等级。|

## 程序继承范围

`prediction_code/step1/README.md` 与 `docs/计算口径与导出字段.md` 描述的 V0.1 已实现两项 B200 部署的发布点查询和分组核算。继续核查 `prediction_code/step1/v0_2/docs/模型继承与输入口径.md`、`v0_2/gpu/provider.js` 和 `v0_2/src/engine.js`，可确认本地 V0.2 已可自建部署、调用内嵌的树模型、使用研究点表或用户自备曲线。给定单实例参考吞吐和单位转换条件时，程序可把分时请求率或输出 token 速率换成相对需求。模型名、任务名及输入输出长度不直接进入 L1 的 26 列。

V0.2 缺少训练计算与设施联算，服务器之后的机外 IT、制冷、辅助、损耗及入口字段仍为空。此次用 Python 联合原型连接各研究模块，没有改动便携程序。联算接口接收逐服务相对需求，未提供按年度业务总量生成负荷的能力。

## 推理输入、聚合与限制

1. `inference.preflight` 在模型调用之前核查站点、情景、完整时间轴和物理清单。需求表的服务列须与部署对应。若显式提供站点、原始序列和情景键，均逐行核对。无逐机标识时，按声明的互斥同质台数进行核算。提供主机号时，与同场训练库存查重。
2. `inference.predict` 通过独立子进程调用 `src.build.bind` 和 `src.engine.solve`，供给 `Grid` 的是输入目录中的原始发布点。主批严格按发布点查找。超出范围、输入缺失和无法识别的键保留原因、实际可算分项与其他时窗，不替换成最邻近点。可查看每次调用的 `requests.jsonl`、`responses.jsonl`、`instances.csv`、`stdout.json` 和 `call.json`。
3. A、B 分别有 80 和 30 个四卡实例。C、D 分别有 60 和 120 个单卡实例。合计 290 个实例占 620 卡。卡组合计功率已含组内所有运行卡，不能再乘卡数。800 卡中其余 40 卡裸空闲、110 卡驻留、30 卡未参与，本例功率分别为 4.0、20.4、3.6 kW。单卡 P0123 在 ρ=0.25、0.50、0.90、1.00 时分别预测 604.352、581.291、706.621、635.186 W，保留回升和下降。
4. 既有集群模型可按同一物理边界使用 G + B 或 G + C + R。本阶段要求展示 CPU 与机内剩余的独立贡献，适配器仅接收各组完整的 split 输入。直接 B、叠加 B、跨组非 GPU 池及缺少 C 或 R 均拒绝，避免虚构拆分。示例 C 合计 28.15 kW、R 合计 25.35 kW，后者含机内存储、网络、风扇和电源损耗。三类非运行卡及 C、R 的瓦数均为情景输入。

## 本次权重复核

从同一份布局及逐服务需求独立重建 E1。两种实调各在新进程运行，使用 Python 3.12.14 的 `step4/.venv/Scripts/python.exe`。将适配器的临时目录定向各自输出子目录，禁写字节码。上游 `cluster/step1/src/live_pins.json` 列出 62 个依赖，已逐个通过本机 SHA-256 对照。两路只装载各自需要的部分。

|模式|输入和计算|核对结果|
|---|---|---|
|grid_snapshot|仅需 Python 标准库、`cluster/step1/src/` 的 `__init__.py`、`build.py`、`clock1.py`、`engine.py`、`io1.py` 以及执行包布局、需求和网格|两批主计算均按此路径调集群程序。|
|[artifact](live/artifact_01/summary.json)|L1 CatBoost 和 B3 ExtraTrees 实调，逐项核对 61 份依赖。|96 窗一致。服务器最大绝差 0 kW，单实例卡组最大绝差 1.14 × 10⁻¹³ W。|
|[frozen](live/frozen_01/summary.json)|从历史 Candidate_L1 的预测列取绝对参考，实调 B3，逐项核对 17 份依赖。|96 窗一致。服务器最大绝差 0 kW，单实例卡组最大绝差 1.14 × 10⁻¹³ W。|

每条实调路径有 1,248 条模板中的实例记录，按部署、负荷、服务、模板、卡位、版本及模式复用 72 次实际 Node 请求。59 项处于观测邻域，13 项为定义参考。逐条检查了 `uses_measured_reference=false`。Node 返回的 `partial` 指单实例请求没有独自覆盖其余实装卡和 B。只提取有定位的 `G_group_W`，其余卡和 C、R 由集群补齐，最终全部 96 窗为情景结果。可用 `request_sha256` 将 `instances.csv` 对应到 `node.jsonl`。逐窗差见 [artifact](live/artifact_01/comparison.csv) 与 [frozen](live/frozen_01/comparison.csv)。

权重仅从受信任的现有研究环境加载。相对模型位于 `step8_exp_1_2/03_modeling/artifacts/full__B3_extra_trees.joblib`，绝对模型位于 `step8/07_final_fit/unique_fits/F_e3c4f0af9e06961f29af2899/full_fit/model_pipeline.joblib`，冻结预测位于 `step8/08_confirmatory/predictions/Candidate_L1.parquet`。实际源文件摘要分别在 `audit/live/模式_01/模式/verified_sources.json`。复审包可在没有这些权重时核对发布点，不能据此声明重新执行了权重推理。

在完整仓库的 `JointPower/step1` 中执行下列命令，输出目录须使用新编号。网格和权重路径相互独立，权重无法调用时不进行静默替换。

```powershell
$python = (Resolve-Path '../../step4/.venv/Scripts/python.exe').Path
$data = 'sources/execution/JointPower_step1/data'
& $python -B -X utf8 inference.py --root ../.. --data $data --mode artifact --out audit/live/artifact_repeat
& $python -B -X utf8 inference.py --root ../.. --data $data --mode frozen --out audit/live/frozen_repeat
& $python -B -X utf8 -m unittest discover -s tests -p test_inference.py -v
```

[七项局部测试](dev_infer/tests_01.txt)用临时输入副本检查程序。T01 将 A 首窗从 0.25 改至 0.50，只有 A 的 80 个实例输入改变，按两个网格点之差计算和实际重跑的服务器增量均为 6.878505068340 kW。T02 将 A 首窗改至 0.10，该窗缺少 900 秒服务器合计，保留 B、C、D 服务和全部未运行卡、CPU 与机内剩余。重复时刻、跨站、跨情景、同机冲突和不完整分解均被拒绝。推理与设施联合响应另见全链测试。
