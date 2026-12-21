# Node_step5　非 GPU 功率与剩余项　·　5.2 程序修正

**5.2 审查入口**　[修订报告](revision/patch52/report.md)　·　[26 项验收](revision/patch52/acceptance_52.csv)　·　[机器回执](revision/patch52/acceptance.json)　·　[复现命令](revision/patch52/commands.md)　·　[冻结文件](revision/patch52/frozen_diff.csv)　·　[变更清单](revision/patch52/changes.csv)

本轮修正审批、撤销交接、整机情景核算、动作判据和 Sum 核验。程序版本为 5.2，科研底表和交接列结构沿用 5.1。37 W 等合成数只用于测试。P 和 K 各自的 B、R 正式覆盖仍均为 0/824。X 各 6/824 仅供回查。建议在隔离副本执行复核，保留本地真实登记。

[两页决策摘要 PDF](decision.pdf)　·　[20 页研究报告 PDF](report.pdf)　·　[报告网页版](report.html)　·　[Markdown 正文](report.md)　·　[5.1 历史验收](reproducibility/acceptance.json)

**5.1 历史入口**　[专项报告 PDF](revision/report.pdf)　·　[专项报告及底表](revision/report.md)　·　[30 组验收](revision/acceptance_matrix.csv)　·　[机器回执](revision/acceptance.json)　·　[差异与复算](revision/changes.csv)　·　[网页导读](GITHUB_REVIEW_GUIDE.md)

**建议先测整机输入 N 和全部实装卡 G，直接标定 B=N−G。** 若要解释变化来源，另采全部 CPU 封装 C 并计算 R=B−C。两种方法当前在事前 P 及独立标定 K 各自的正式覆盖均为 0/824 个 B 问题。没有跨机通用瓦数，也没有合格排空、卸载、重启及实际调档的限时收益。

一台双卡 Blackwell 的 8 个相邻档，固定 B 的平均绝对漏算为 15.25 W，固定 R 为 10.625 W。ORFEO 七个主机名的同日 416 个三路留出分钟，同支持两路均值 MAE 均为 15.61 W；直接法用更多开发时间后为 14.26 W。两项是不同类型的事后诊断 X，不能混算，也不能作为未知服务器的事前误差。 先切分原始支撑后为 15.63 和 14.28 W。删机或改变训练门后可反转。查阅[查核约定](revision/README.md)了解方向、授权、卡组和同窗边界。

## 读表顺序

|问题|入口|
|---|---|
|决策与研究依据|[八问摘要](decision.md)、[研究正文](report.md)、[主要结论的独立验算](reproducibility/public_check.json)|
|范围与版本|[预登记](scope/protocol.md)、[需求与分母](scope/targets_v1.csv)、[历史回查](history/report.md)、[变动详情](history/versions.csv)、[开工环境](audit/start.json)、[冻结检查](audit/final_history.json)|
|检索与计量|[检索式和追查](evidence/search.csv)、[来源族](evidence/sources.csv)、[主机](evidence/hosts.csv)、[部署](evidence/deployments.csv)、[测点](evidence/channels.csv)、[总窗表](evidence/windows.csv)、[配对表](evidence/pairs.csv)|
|空闲与配置|[全部 67 条参考](parameters/base.csv)、[8 项复核](audit/idle_recheck.csv)、[L1–3](validation/inventory_summary.csv)、[主机配置控制](validation/control_metrics.csv)、[两柜候选](parameters/rack.csv)|
|正式资格及缺证|[逐问题](validation/all_targets.csv)、[按状态和用途](parameters/coverage.csv)、[两路覆盖](validation/route_coverage.csv)、[条件值](parameters/conditions.csv)、[分组](parameters/group_stats.csv)、[变化](parameters/changes.csv)|
|主要路线比较|[Blackwell](reports/blackwell.md)、[误差与尾部](validation/bw_metrics.csv)、[同测试样本](validation/bw_common_errors.csv)、[分项抵消](validation/bw_cancellation.csv)、[单日漂移](orfeo/drift.md)、[配对误差](orfeo/drift_paired.csv)|
|补充取证与反例|[双卡实验台、PDU 与分位数](trace/report.md)、[压缩推理](compressed/report.md)、[散热对照](cooling/report.md)、[桌面与 HPC](extra/report.md)、[TPB 条件差](history/tpb_conditional_X.csv)|
|应用与交接|[查询结果](results/planning_answers.csv)、[集群](results/scale.csv)、[混合](results/mixed.csv)、[误差传播](validation/gpu_error.csv)、[交接接口](results/step6_interface.csv)、[字典](results/field_dictionary.csv)、[联合补测](measurement_plan/README.md)|

图 01–10 分别展示覆盖、基线分解、部署档位、跨窗波动、路线对照、集群、同档重复、开发/留出散点、标定敏感性和训练门槛与舍入敏感性。每个图在 [figures](figures/) 均有同名 CSV、SVG 和 PNG。较大 CSV 应用支持 UTF-8 的表格或程序打开，标识列按文本读取，括号、负号和空白保留。空白不是零。

## 如何重现

在 Node/step5 根目录使用 Python 3.12，保持断言开启。运行环境见 [runtime.json](reproducibility/runtime.json)，本机采用仓库内 step4 的已有虚拟环境，路径指向仓库第一层 step4。分析还利用工作区已有 .deps 包。Windows 字体为 Microsoft YaHei。阅读 PDF 不需要 Python。

### 仅校验派生表

以下命令不需要网络、其他研究阶段或未公开原件。第一条仅用 Python 标准库，逐行核对接口、资格、关联键、历史分位数和功率算式，重新按留出档拟合模型，逐格重建时间掩码长度，并验证文件清单。后两条查询可在不写文件的情况下使用。

```bash
python -B -X utf8 reproducibility/review.py
python -B -X utf8 lookup.py --input examples/planning_cases.csv
python -B -X utf8 lookup.py --json '{"use_mode":"X","target":"dB22","gpu_or_platform":"RTX PRO 6000 Blackwell","installed_gpus":2,"active_gpus":1,"cpu_sku":"Xeon Platinum 8558","sockets":2,"from_state":"S2","to_state":"S2","from_req_s":4,"to_req_s":8,"source_id":"S02","model":"gpt-oss-20b","boundary":"BMC_IPMI"}'
```

单条示例按支持单引号 JSON 的终端展示。旧版 Windows PowerShell 可直接用上一行 CSV 模式。计算依据为硬件、部署、来源、边界、状态和负荷。case_id 仅用于回传，review_note 不参与决策。CSV 默认一行一个查询，方案互斥时可一对多。单条示例的实际结果在 [single.csv](results/single.csv)。

### 带缓存的全流程

```bash
python -B -X utf8 run.py --replay
python -B -X utf8 lookup.py --input examples/planning_cases.csv --output results/planning_answers.csv
python -B -X utf8 -m unittest discover -s tests
python -B -X utf8 reproducibility/review.py
```

[5.1 重放步骤](reproducibility/commands.csv) 含 24 项调用。5.2 仍用原命令，新增重放日志保存在 .runtime/replay52，历史回执保留原样。本轮实际执行的范围见[命令记录](revision/patch52/commands.md)。重放会重写本阶段生成表和图，保留预登记、原件、冻结上游和手写报告。使用本地缓存的 Step3、Step4 等原始文件及历史发布回读件，缺这些资料时请使用标准库核查。无需 Git 写入。首次登记与最终冻结对比不在重放链里，避免把新的现场变成历史起点。不要以重跑 scope5.py 或 frozen5.py --start 覆盖初始记录。两次全流程输出摘要见 [determinism.json](reproducibility/determinism.json)。早期 255 项与最终新增的散点 3 件分开留档。

HTML 和 PDF 为另行排版成果。已运行 Python 版 Mistune 3.3.4 的 src/html5.py，再以 Node.js 24.16 的 src/print5.cjs 调用 Playwright 和无头 Edge 离线打印。见 [排版回执](reproducibility/render.json)。打印文件会含生成元数据，PDF 不属确定性重算表。网页保留本地链接，PDF 采用固定分页，外部网址仍指向原文。

## 查询和准入

5.2 的签批端点需附上带来源定位的状态、有效秒、掩码、覆盖率和资格。补录及准入细节见[报告](revision/patch52/report.md)。导出会按当前登记和补录重新评分，成功前旧表失效。对照候选列与选中值禁止相加。

- P 只接受设备、策略、目标状态及计划负荷。K 另需 host_id、calibration_ref、独立且更早的同机证据。X 支持指定 S02 v2 部署的 B2、R2、dB22、dR22、cutB22、cutR22 端点。双卡原报只能按相同口径读取。改变 TP、精度或电源上限可能改变功率，拒绝不匹配的记录。其他 X 记录按原始键在专题表查看。
- count 是开机物理数量，另给 active_nodes 时按开机子集；count_unit 为 node 或 rack，hours 为小时，instances 为同机实例数。未明示允许情景时，原报值不做多台或时长外推。柜级需明确 allow_scenario，未知构成返回互斥候选，不挑选默认。P 模式 N 可在显式情景的 components 传入同边界核算项，详见 [核算代码](src/account5r.py) 和 [输入测试](tests/query_results.csv)。
- [准入登记](parameters/registry.json) 现无正式 B/R 参数。候选需按证据指纹、版本、范围、逐次评审及撤销记录匹配。新增值必须先经过单独审查，不能把代理列改名成实测。合成测试在内存建立、批准和撤销记录，测试输出不纳入研究表。冻结快照的独立复核会阻止未经审查的资格变化。
- 交接表的 row_type、value_type、use_mode 联合识别记录。表中每一行只承载一种量，按 dependencies 和 record_keys 找明细。reference 是历史 N 或工具，window 是条件量，contrast 保留后减前，incomplete 保存缺证或不可用算术，proxy 为 TPB 等诊断，demand 为 5,502 个问题及拒用依据。B 已含 C，B 和 C+R 二选一。alternative_group 约束同基准或同查询的多种表达。cut_W 是反向端点对照。保持 15 分钟与分钟、代理与原报、B_NG_W 与 B_NGC_W 分开。
- 全窗总表包含未过时长门的行。ORFEO 用 mask_NG 或 mask_NGC 关联 [区间表](orfeo/intervals.csv)，取每个 UTC 目标窗与该掩码所有片段的交集。原始主次计量口另有 alt 掩码。每路功率按相邻观测线性积分，双封装汇总只做共时检验。X 的采样周期敏感性不能取代硬件刷新和校时证据。J3 等用 [独立片段](extra/intervals.csv)，双卡台用 [合并表支撑](trace/intervals.csv)，压缩实验用 [共同尾窗](compressed/masks.csv)。集群放大表只是一组独立假设，不得相加。

## 原始材料和复取边界

执行包摘要、输入差异、网络回执和回放限制见 [复现说明](reproducibility/README.md)。第三方缓存、历史 Git 状态文本和限制再分发的材料只留本机 .runtime，不属于可转交内容。当前未形成 Git 提交、上传或下一阶段结果。
