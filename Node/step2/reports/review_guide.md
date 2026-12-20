# 复核导读

> 本页记录原研究复核过程。公开文件可按[公开版校验方法](../reproducibility/README.md)独立复算。文中涉及原始缓存、历史快照和原始输入的步骤需要原研究环境。

复核对象是 Node_step2 广覆盖版。建议从一个缺口和一个有效配对开始，再核对覆盖率、计量边界、数值和系统误差。正文由作者撰写，数字通过结构化表和独立复算核对。本次为同一执行者的独立代码复核，未聘请第三方或使用新硬件。

## 1　从一格追到原始证据

在 [planning_lookup.html](../planning_lookup.html) 选择研究范围和设备。所有数字均有条件。查证按以下关联进行。

1. [范围](../coverage_scope.csv)中 device_id 是盲于结果的检索单元。P01–P43 为板卡，P44–45 为机柜，N01–N10 为案例。两类前缀不能互相折算。X 开头是后发现的扩展，单列在[扩展表](../coverage_extensions.csv)。设备 ID 和参数 ID 是两个命名空间，扩展编号不能直接作参数编号。
2. [全矩阵](../coverage_matrix.csv)以 target_id 定位。看 denominator、port、state、board、grade、deployment。core 172 格，diagnostic 172 格，rack 2 格，server_case 20 格。每格给出代表参数，all_variants 用空格分隔，可查其他条件。D 行 source_id 是核型或排除线索，不能解释为数据来源。
3. [完整参数](../analysis_parameters.csv)有 199 个部署或状态变体，含诊断及扩展。用 parameter_id 查行，按 source_id 到[来源表](../source_register.csv)找 URL、本地文件、定位和校验值。B 有实测派生和厂家近似之别，查看 evidence_type 与 measurement_status。target_measured 表示有相应来源的报告量，不能升为目标项目实测。C 应再按 donors 找供体实测行，使用 donor_source、donor_url 和 donor_locator。
4. [同组配对](../analysis_pairs.csv)以 pair_id 和具体 cards、devices、policy 确认。相同两个端点在不同卡组的使用方式可能不同。TP2 等子组需用表内 S0_W，不能将 s0_id 对应整组的 group_W 直接减掉。C 的 comparable 只对供体假设成立。评价真实配对用 grade 属于 A 或 B 的记录。
5. [整机案例](../analysis_server_bases.csv)按 case_id 查。矩阵中的 N01-Nb 之类指向同名案例的原状态字段。只有原状态 b 可用时，N0_W 仍为空。N06 只有单侧描述，N10 有互斥假设，均不计中心值。X10 不进入 10 个案例。
6. [观察表](../analysis_observations.csv)有 54 条，可能来自同一个研究的其他状态。对查询结果中没有值的来源，须继续按原因区分状态未明、板型不符、样本重复、实际访问受限、计量域未确认。

## 2　独立复核点

| 对象 | 第二条计算路径 | 核对结论 |
|---|---|---|
| H100 四卡和单卡 | 直接从原始 JSONL 按文件、条件和物理设备对应关系汇总。每卡 40 点时，将参与卡总和除 40 | 12 个同条件配对一致。TP4 默认增量 215.51375 W/组。负小差不截断 |
| B200 裸空闲 | 复核 18 个数值与 233.2 W 极值，读取论文图 4 的矢量几何及坐标顺序 | 均值 184.86778 W，图读约 138 W。两个来源分列。S1 仍缺 |
| 持模和离线 | 流式读取归档元数据，核传入清单哈希后对最后两个事件做 mJ 与 s 差分。逐文件重读离线试验 | 21 个长窗仅 7 张实体卡，另 36 张离线卡的 2,160 次有效试验均复核 |
| RTX PRO 6000 服务器版 | 从原 CSV 按引擎筛选，并核对方法页中的 60 s 和 5 Hz | 16 个 vLLM 臂，未混入两臂 Ollama 或 Max-Q 板 |
| MI300X、MI250X、Max 1100 | 抽取脚本前八项，对照 SPX 定义、OLCF 两页及 Intel 规格页 | 998 W/8 卡，双 GCD 只记一个模块，50 W 厂家近似和 300 W 额定分开 |
| H100 NVL 拒绝项 | 核对 Qwen-run.py 第 377–378 行先后顺序及 471 行中 11 个复用值 | 服务启动前且另有后台，113 W 不能作为 S1 或 S0 |
| 发布资料转述 | 对照 SGLang 功能建议、A1 原报告与 StepSplit 原始文件 | SGLang 没有新测量。180 个请求记录中四个量被引用 139、24、11、6 次 |
| 认证选件与整机 | 用原认证 JSON 及 3.0、4.0 规范核对。再抽查 KIT、BNL、双 RTX PRO 原文 | 248 个唯一选件均未填为板级 S0，10 例无严格 N0 |
| 遮蔽法和情景 | 在独立脚本中重算 7 个持模目标的 3 条反推路径。绝对功率法复核混合节点总计 | 无同产品泄漏。349.8 kW 与 8 个有符号偏差场景均一致 |

原始缓存留在本机。脚本只比较物理设备的同一性，生成表使用等值匿名代号。复核脚本不导入主分析模块。见[独立复算代码](../tests/independent_review.py)、[结果](../audit/independent_review.json)、[自动测试](../audit/test_receipt.json)和[全流程回放](../reproducibility/replay.json)。

## 3　来源和状态审计

- **原始输入**　11 张 CSV 的原哈希见 [原始 11 张输入的校验值](../reproducibility/input_hashes.csv)。包中 45 个入口只确定检索方向，原控制实验的 2,834 行、校准 180 行等不直接充当覆盖分母。时间以北京时间定稿，检索与下载留 UTC。未给实验日期的地方用原版本或文件指纹，不用访问日假冒采样日。
- **检索**　[查询记录](../audit/search_log.csv)中 round=1 为首轮，round=2 包含核型、补漏与冲突复查，不按同源转述累计实测支持。完整检索索引保留在原研究目录，公开表按查询 ID 和目标 ID 给出检索次数与状态。no_parseable_hits 仅表示未取得可解析条目。source_register 中核型引用仅支持存在性或别名，不表示已核对该网页全部参数。
- **外部证据**　[检索与获取清单](../evidence/retrieval.csv)共 324 个文件请求键，278 个留存字节指纹，46 个没有成功保存。后者含 32 份经作者其他归档补齐的试验文件。两种子摘要由对应子目录另取。Perlmutter 表 II、Koszczał 表 3 通过网页 PDF 核表，但独立下载受限，离线复算以[人工摘录](../evidence/server_extract.csv)为准，离线脚本不能重新验证论文原页。部分下载虽返回成功，实际为导航或验证页，见来源表 access。不能以成功下载数表示有效来源数。
- **手工判定**　规范名称和形态取自 [devices.psv](../evidence/devices.psv)。[首轮](../evidence/observations.psv)和[补查](../evidence/round2.psv)为有值摘录。[第一批](../evidence/unknown.psv)与[第二批](../evidence/unknown2.psv)为异板型、无状态或不可用项。PSV 按竖线分隔，value 内逗号可表示多卡或报告区间，由 kind、method 和 condition 判定。重新运行不会伪造新的在线检索。
- **原件约束**　[NOTICE](../NOTICE.md)保留各实验原授权。外部原稿、网页、日志和历史研究文件未收入公开版。不得据公开页面可访问推定可以重新分发全部数据。正式引用时查来源登记、版本与页表。

## 4　字段和计算规则

| 字段 | 解释 |
|---|---|
| state、requirement | S0 未分配或裸空闲，S1 服务清醒无请求，M-post 任务后保留，M-engine 离线引擎静置。C-ctx、M-load、GAP、Sleep 不替代它们 |
| mid_W、planning_W_rounded | 未取整中心值和整数规划示例。先按未取整值作差再显示。空值不表示零 |
| equivalent_cards、group_W | 来源涉及的折算组规模及该条件的合计。仅多个实体重复单卡实验时，组仍为一张。未知规模不推合计 |
| low_W、high_W、range_definition | 数据点极值、设备均值极值、窗口极值、作者区间或供体情景。不能跨行解释为同等概率的上下界 |
| n、sample_meaning、independent_units | 原始读数或报告项的数量及含义，与独立卡数分开。C 行的样本来自供体，目标有效观测为零 |
| power_limit_W | 受测限额、来源静态清单或类比假设。看 version、extra 与 hypothesis，不能视作统一 TDP |
| method、bias_note、eligibility_note | 统计与风险。再撤去 6 个弱条件目标后可用 31 格，仍包括有约束的短窗 |
| card_hours、project_card_hours | 项目卡时未知保持空。示例权重不回填主矩阵 |
| scenario_id、mid、unit | 按行核对 kW、W、kWh 或 MWh。13 系列是异源或跨状态压力比较，14 系列仅同组卡侧 |

## 5　可直接检查的失败条件

- 程序拒绝未装卡主机充当 N0、重复物理卡或上级功率表、遗漏卡、跨节点指派、不同状态代填、将合并非 GPU 与分项并计。基准、测量域和部署是否相符必须由使用者依机器记录确认，代码不能从一个瓦数自动识别真实物理端口。
- 缺读、能量计回退、零增量、驱动会话变化、倒序时间和跨状态窗口均由[计量测试](../tests/test_accounting.py)构造并拒绝。原始数据中的 DP2 非零利用率点见[原始核验](../audit/raw_validation.json)。两次计算中该卡的其余样本不改变权重。
- 遮蔽试验用同一来源族、同状态的供体。正偏差为高估。有效折数不足时分母缩小并保留空值。计算方案、失败的限额外预测、供体集合与被藏产品见[逐折记录](../analysis_holdouts.csv)。
- 校验图按相同文件名找 [figures/data](../figures/data) 下的 CSV。PNG 用于浏览，SVG 用于缩放。图 1 为选定部署示例，图 2 的两栏互不配对，图 3 为假设情景，图 4 的空白有物理含义。图 5 的手段比较不等于外部预测，图 6 的功率和延迟来自不同实体。图 7 左右是原文案例和配置假设，图 8 展示板间差异，图 9 为合成分配。
