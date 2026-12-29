# JointPower Step1 专项修订 R1a、R1b

**本地专项验收通过，待独立科研审查。** 原 E3 入口 17,097.927 kWh，最大自然刻钟需量 795.220 kW。新六台机合成日入口 662.158 kWh，需量 40.268 kW。新场景中 47.08% 的运行推理 GPU 电量依赖代理或插值。以上是程序复算与人工情景结果，不能据此认定现场精度。

[中文报告 PDF](output/pdf/report.pdf) · [Markdown 正文](report.md) · [输入输出字典](interface.md) · [验收回执](review/verified/acceptance.json) · [独立数学复核](review/independent.json) · [任务书](sources/kit/JointPower_step1专项修订任务书与后续研究安排.md) · [联调规范](sources/kit/续6致续7_JointPower年度联算接口说明_v1.0.md)

## GitHub 独立复审

[公开版说明](review/README.md) · [下载复审包](review/JointPower_step1_R1ab.zip) · [ZIP 校验值](review/JointPower_step1_R1ab.sha256) · [解压复核](review/unpack.json)

## 建议审查顺序

|审查问题|证据|
|---|---|
|修订是否保留原基准|[R1a 说明](r1a/README.md)、[16 表逐件核对](r1a/results/review/tables.csv)、[状态缺失与制冷反例](r1a/results/review/changes.csv)|
|250 W 如何影响全站|[三档日统计](r1a/results/review/rp_daily.csv)、[逐窗增量](r1a/results/review/rp_deltas.csv)|
|原模型与规划补值是否分开|[实调说明](rho_evidence/README.md)、[推理双批回执](rho_evidence/check_01/summary.json)、[24 点与锚点](rho_evidence/check_01/run_01/planning/points24.csv)、[拒绝样例](rho_evidence/check_01/run_01/planning/negative.csv)|
|训练与设施能否对账|[训练、热状态与供电](site_evidence/README.md)、[33 项核验](site_evidence/verify_03/checks.json)、[物理占用与业务反例](evidence/invalid/rejections.csv)|
|规划如何处理非整刻钟|[混合日输入](cases/mixed/)、[事件段](results/batch_A/mixed/segments.csv)、[刻钟](results/batch_A/mixed/windows_15min.csv)、[小时](results/batch_A/mixed/hourly.csv)、[汇总](results/batch_A/mixed/summary.json)|
|缺口与不确定性|[方法覆盖](results/batch_A/mixed/method_coverage.csv)、[代理压力试验](results/sensitivity/summary.csv)、[制冷中断](results/batch_A/weather_gap/summary.json)、[空特征缺件](results/batch_A/empty_features/model_inventory.json)|
|独立运行结果是否一致|[批次 A](results/batch_A/runs.csv)、[批次 B](results/batch_B/runs.csv)、[重复摘要](review/verified/repeat.csv)、[小样字段核对](review/verified/kit_compare.csv)|

原两小时业务只走输入与推理分支。另用同一输入整体提前 12 小时构造日内控制例 within_day，不涉及跨日热状态交接。mixed 使用联调包首日 24 小时推理及天气序列，另给定 11:50 至 12:10 训练，T1 结束后保持空闲。no_job_off、no_job_idle 分别为空作业且整池断电、空闲。borrowed 测试匹配情景参数替换。equal_execution 保持总执行量不变。unloaded 测试卸载、待机、同机多推理及非运行卡。artifact 使用原 Cluster 示例的新特征。missing_key、empty_features、weather_gap 预期产生缺口。以上均为预先写明的试验条件。

## 离线复审

在本 README 所在的 `revision` 目录打开终端。Python 3.12，保持断言开启，使用新输出路径。前三条仅需标准库。压缩包应先解压至独立的短路径，保持 JointPower/step1/ 的层级。若使用包内根目录的 `verify.py`，先在解压根目录运行 `python -B -X utf8 verify.py`。

~~~text
python -B -X utf8 review/independent.py --out review/my_check.json
python -B -X utf8 accept.py --out review/my_accept
python -B -X utf8 r1a/replay.py --out r1a/my_replay
~~~

第一条从业务输入、原调用和事件台账独立核对 11 个单日与日内情景，不导入联算程序。第二条检查两次规划运行、联调包、原基准以及专项回执。第三条完整重建 R1a，默认只读 `../upstream` 和 `../results`。包内附原 Step1 的离线切片和原 16 张结果表。人工失效试验及数学验收不等同于实测性能。R1a 归档的 aux.json 是 Windows 保留名，在仓库和复审 ZIP 中以 auxiliary.json 存放，公开日志键同步更新，文件内容保持原字节，根目录清单逐项映射。

## 本地重新实调

从本机完整项目的 revision 目录运行。使用 `../../../step4/.venv/Scripts/python.exe` 替换下列 python。实调需要受信的 Node、Cluster、Step8、B3、Training 与 External 目录、兼容依赖和登记权重。缺权重时不能用联调包点表代替。离线复审包不分发 GPU 权重、第三方模型库及完整训练数据。

~~~text
python -B -X utf8 planning.py cases/mixed --out rerun/mixed
python -B -X utf8 planning.py sources/kit/fixtures/mini_2h --inference-only --out rerun/mini
python -B -X utf8 rho_checks.py --out rerun/rho
python -B -X utf8 site_checks.py --out rerun/site
python -B -X utf8 make_cases.py rerun/cases
python -B -X utf8 batch.py --negatives --cases rerun/cases --out rerun/invalid
python -B -X utf8 batch.py --cases rerun/cases --out rerun/A
python -B -X utf8 batch.py --cases rerun/cases --out rerun/B
python -B -X utf8 accept.py --first rerun/A --repeat rerun/B --out rerun/accept
python -B -X utf8 sensitivity.py --base rerun/A/mixed --out rerun/sensitivity
python -I -B -X utf8 sources/kit/checks/recheck_frozen.py --root ../../.. --out rerun/points
python -I -B -X utf8 sources/kit/checks/check_baseline.py --root ../../.. --step .. --out rerun/points/baseline.json
~~~

accept.py 的 first、repeat 参数指定两批规划输出，其余专项按当前目录中的正式归档作对照。换机验收时原输入应保持相同字节。报告排版另用带 ReportLab 4.4.9、pypdf 和 Poppler 的 Python 执行 `python -B render_report.py --out output/reprint`。默认等线和 Arial，也可设 JP_FONT_D、JP_FONT_B、JP_FONT_L、JP_FONT_N。文字针对本次已验收输入，改情景后应重新分析。

## 版本及研究边界

- [解压及内容清单](evidence/kit_read.csv)包含 51 件，完整解压且逐件对原 ZIP 和包内 50 项 SHA-256 校验。原包摘要见 [开始记录](evidence/before.json)。[结束记录](evidence/after.json)复核原 Step1 的 2,562 件与上游 1,792 条清单，其中 1,780 件在机，12 条上次已缺。本轮依赖的 62 项注册清单及 Cluster live.py 均匹配。
- [发布回读比对](evidence/published_9945bdfd.csv)共 785 件。665 件同字节、100 件有差异、20 件仅在发布路径可见，差异涉及路径脱敏、说明、辅助文件名、回执及复审工具等。旧版核心计算代码、输入和两批原表一致。当前分支早于实际工作树，不据此回退。未修改、冻结或发布历史阶段。
- Python 3.12.14、scikit-learn 1.7.2。联调包参考使用 3.12.16。独立脚本冻结点表、区间表字节一致，E1 结构化回执一致，运行元数据仅 Python 补丁版不同。权重、版本、请求原文及摘要在各算例 model_inventory.json、run_manifest.json、raw_inference/ 中。
- `sources/kit` 为原封不动的规范、样例和参考脚本。未执行其跨日整链重放、年度样例生成和全年制冷。原任务书中的后续设计只作接口背景。单日规划限定原训练平台和演示风冷，不处理同机同时训推。输出均为情景，未作现场精度或节电承诺。
- 正式结果只认本文列出的目录。本地 checks_dev、results/run_01、review/check_01 及早期探针属于开发过程，不随复审包分发。本地保留原始日志，公开副本以路径占位符表示本机目录。
