# Node_step5 5.1 查核与使用说明

[八页专项报告](report.pdf)　[可点击的正文](report.md)　[修订明细](changes.csv)　[全表版本差异](file_changes.csv)　[30 组验收](acceptance_matrix.csv)　[验收回执](acceptance.json)

## 版本和取证

先把专项执行包解压到研究仓库外，核对 checksums.csv 的九个输入。包指纹、现场 HEAD、分支、未提交状态摘要及归档标识见[现场](tests/original/worktree.json)。本地研究仓库与[公开审查锚点 344c810](https://github.com/LiYing-98/computational_load_to_power/tree/344c8104643bf93fe443bdf3137b8827fc6fd7c7/Node/step5)的 Git 历史不同。本次以本地 351 个研究文件为起点，对比归档回读中的[356 个文件](tests/original/manifest.csv)，共享文件无字节差异，另五个属审查附加文件。旧版副本在本机本阶段 .runtime/revision5/baseline，旧单测实际运行在另外的 experiment/Node/step5 副本。原始缓存、临时副本、个人路径和 Git 状态明细不纳入交付清单。原始输入与预登记保持不变。

旧版四条命令的[运行日志](tests/original/checks.json)、[外部工具回执](tests/original/tools.json)、[问题重现](tests/original/legacy_cases.json)、[静态诊断](tests/original/table_checks.json)、[复算](tests/original/recalculation.json)与修订版[运行日志](tests/revised/checks.json)、[严格核验](tests/revised/table_checks.json)、[独立复算](tests/revised/recalculation.json)各自保存。诊断计数不相加，旧程序成功重现问题只构成旧版取证。旧探针限定 18 个文件的精确字节，不运行在新版本上。

## 使用现有 Python 3.12 环境

以下在 Node/step5 根目录运行。标准库核对无需上游，执行前先检查已交付的文件清单。完整重放需要[缓存与依赖](../reproducibility/README.md)，不会联网。请保留上游和预登记的原版本。

~~~text
python -B -X utf8 reproducibility/review.py
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 src/compressed5.py --check
python -B -X utf8 src/trace5_compute.py --verify
python -B -X utf8 run.py --replay
python -B -X utf8 run.py --replay
~~~

从包目录执行以下外部检查。OLD 和 NEW 分别代入旧版精确副本与本地阶段绝对路径。

~~~text
python -B -X utf8 verify_step5.py --step5 OLD
python -I -S -B -X utf8 probe_legacy.py --step5 OLD
python -B -X utf8 recalc.py --step5 OLD
python -B -X utf8 verify_step5.py --step5 NEW --strict
python -B -X utf8 recalc.py --step5 NEW
~~~

[完整重建](../run.py)每次执行 24 条子命令。按[初次指纹](tests/first_fingerprints.json)与[旧版](tests/original/replay_current.json)对比。原 258 项扩为 309 项。第一次比较新版自身时，收集器还算入刚写入的三份运行回执，引起[清单检查报错](tests/revised/replay_diagnostic.json)。309 个共同产物没有变化。排除回执自引用后另作[连续第一轮](tests/revised/replay_A.json)和[连续第二轮](tests/revised/replay_B.json)，均再次对照首轮的逐项指纹。

重放指纹覆盖数据、图表、测试、标准查询和本轮复算。现场时间、进程耗时、Git 现场摘要、手撰材料、运行回执、渲染元数据及 PDF 不作确定性重算项。冻结检查单独保存，运行日志的过程耗时统一显示为 elapsed。没有对数值尾差做散列豁免。页面使用 python -B -X utf8 src/html5.py 和 node src/print5.cjs 离线生成，按各文件实际章节数检查。reproducibility/review.py 的 --tables 只校验表关系，不代替完整清单验证。维护者使用 python -B -X utf8 reproducibility/seal.py 在验证、文档和冻结检查完成后重新封存，随后再运行默认 review.py。清单自身不参与自己的散列。

## 按证据查验

|范围|原始键和验证入口|
|---|---|
|A1、A2|[字典](../results/field_dictionary.csv)、[回降示例](../examples/reverse_queries.csv)、[全量查询](tests/bidirectional.csv)、[独立逐键审查](../reproducibility/review_relations.py)。D 是终点减起点。只有 S02 的 cut_W 兼容别名从 −D 改为 D，显式查询的削减始终取起点减终点|
|B1|[完整输入](tests/approval_inputs.json)、[四入口结果](tests/approval.csv)、[逐需求补充表](../validation/target_map.csv)、[全量一致性](tests/entry_consistency.csv)。只在内存使用合成审批|
|B2、B3|[明细及契约](tests/account/README.md)、[测量导入](../measurement_plan/README.md)，覆盖卡组、规模、停发、排空、卸载及连续调档|
|C1|[原文逐字段](../audit/bw_pdf_fields.csv)、[五档留出](blackwell/calibration_errors.csv)、[常量下界](blackwell/bounds.csv)、[留出折](blackwell/folds.csv)、[遗漏量](blackwell/omission.csv)|
|C2a|[原始遥测与交集说明](orfeo/mask/README.md)、[各窗差异](orfeo/mask/comparison.csv)、[独立积分](orfeo/mask/independent.csv)、[正午共享](orfeo/mask/noon_support.csv)。原始缓存本轮齐备，受限原件不随成果复制|
|C2b|[路线比较](orfeo/routes/README.md)、[同支持误差](orfeo/routes/summary.csv)、[留出键](orfeo/routes/keys95.csv)、[删机](orfeo/routes/leave_host.csv)。legacy 为旧掩码，revised 为仅排除 Sum 主约束，split 为先隔离支撑|
|C3|[表 VI 两位精度](orfeo/rounding/inputs.csv)、[逐点边界](orfeo/rounding/points.csv)、[换卡对照](orfeo/rounding/differences.csv)。原表 Other 保留上游 R_Wh 字段名，单位 Wh/千生成词元|

## 后续如何理解资格

每行使用模式、物理计数对象、边界、依赖和互斥组须一并读取。记录键、模型名、实际部署键不能混用。eligible_X_95 只表示时间覆盖，formal_direct、formal_split 和 formal_residual 才记录对应路线的正式资格。来源端点、diagnostic_W 和比例试算不与正式值求和。直接 B 和分项 C+R 都合格时分别保留两条路线记录，默认展示直接 B，可指定 route，绝不相加。K 扩台须显式允许情景且关闭正式资格。没有动作证据时不返回时限或保证值。

正式登记为空。[准入程序](../src/admission5.py)对 records、events、sources、evidence、checks 作关联。审批事件绑定记录指纹，记录另绑定来源、证据和适用证明的内容指纹。相同导入按键去重，最高修订号须给出唯一决定。K 的 time_scale_s 是评价时间尺度，标定起止、目标起点使用同一时间轴的秒数，并查父窗与读数键。正式时钟、校验人员和迁移依据须由独立审核确认。内容指纹只验证版本关系，不能替代来源真实性和授权人员身份审查。没有预设同卡型等价回退。已有目标缺少必要值时[绑定输入](../parameters/target_bindings.csv)留空。

本次不涉及外部发布、新硬件实验或后续阶段。正式冻结由研究负责人决定。
