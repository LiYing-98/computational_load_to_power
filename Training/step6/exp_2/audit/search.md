# T01 增量调查与停止理由

检索日为 2026-12-27，时间按 UTC。检索对象是节点供电约束和训练，不把用户的历史推理流程重跑一遍。[查询与定位](queries.csv)保留 87 批的 250 个操作，其中 101 个是关键词或全文检索，其余是原页、页内查找与链接定位。入口列对检索给当批首个可见命中，对定位给目标页。命中数是当批返回的不同网址数，不能相加当论文数。另有[原件访问记录](retrieval.csv)、[取舍与出处](sources.csv)、[执行包原线索](leads.csv)及[署名与使用范围](rights.md)。先核查项目归档、公开目录与原表，再看是否改变标签资格或容量结论。

## P1 各方向的增量

| 方向 | 本次查证 | 改变的内容与停止点 |
|---|---|---|
| 目标 Kestrel | n1–n4、c29、c31–32。核对 [312](https://data.nlr.gov/submissions/312)、[302](https://data.nlr.gov/submissions/302)、[配置表](https://www.nlr.gov/hpc/kestrel-system-configuration)、[原论文](https://arxiv.org/pdf/2604.07345v1) | 312 是 2026-04-10 的第 2 版压缩档，变更列指向 README，目录更新到 12 月不代表新增传感器。302 所见第 1 版，月分区重读。重建相对时间与十通道共同有效段，未补得 N。 |
| 独立训练或微调 | p1–p8、p10–p28、p30–50。对训练整机、PDU、NVML、GPU breakdown 搜索，并追查全文、附件、作者页面、GitHub、Zenodo 和数据集入口 | 新增 HD、KIM、BZ 的表内功率或电量对照。只在原表内核算。控制域、刷新与配对完整性仍不足。详见下节。 |
| 相容部件 | c1–33。检索 XD665、9554、Slingshot、DDR5、PMIC、NVMe、风扇、液冷、交换及电源路径，组合料号、状态和输入端 | 形成 60 种条件化双网卡与盘组小计。供电坐标和 DIMM 候选可复核。没有逐机装配、流量或风扇转速证据，不用其他机型填缺。 |
| Latif、ISCA | p9、p29、p46。复读 [Cooling Matters](https://arxiv.org/pdf/2507.16781v1) 表 I、II 和 [后文](https://www.mdpi.com/2673-2688/7/7/232) 表 1、数据声明 | 前者给八卡合计与 IPMI，后者的 H100 值以每卡列示。首行 437.8 W × 8 = 3502.4 W，与 3503 W 接近，运行时长也对应。查重，不收为新配对。两个公开代码入口未取到可核原流。 |
| VIN | p6、p9、p46。[Koszczał 等](https://doiserbia.nb.rs/img/doi/1820-0214/2025/1820-02142500023K.pdf)方法和表 1–3 | WT310E 与软件通道的标称读数节奏有说明。四卡列可逐项重加，活动卡与已装卡可区分。未得到各支路、封装覆盖与有效掩码，保留为表值。 |
| Kestrel 与 XD665 | n2、c3、c6–9、c12–13、c16、c18、c24、c29–33。对照平台清单、[XD665 原件](https://support.hpe.com/hpesc/public/api/document/a50007004enw)与 [TOP500](https://www.top500.org/system/180345/) | 确认候选分支及配置约束冲突。网页表格曾把 p.8 料号抽成 R4K64A。实际 PDF pp.8、15 对应 R4K46A，另核网卡手册。库存比例不分给作业。 |
| 内存、网络、存储 | c1、c4、c7–12、c15–17、c19–23、c26–29。查原厂规格、计算器和测试条件 | [Slingshot 原表](https://support.hpe.com/hpesc/public/api/document/a50002546enw?v=1774479057000)与 [7450 PRO 表4](https://sg.micron.com/content/dam/micron/global/public/documents/products/technical-marketing-brief/7450-nvme-ssd-tech-prod-spec.pdf#page=7)可给工作点。内存同代但不同组织、插槽和负载，不能直接选瓦数。 |

## 新训练平台与原始定位

1. [Hodak、Gorkovenko、Dholakia 公开文稿](https://www.researchgate.net/publication/339475144_Towards_Power_Efficiency_in_Deep_Learning_on_Data_Center_Hardware)，[会议 DOI](https://doi.org/10.1109/BigData47090.2019.9005632)。SR670，四块 V100 PCIe 32 GB，双 Xeon 6142，400 GB。TensorFlow 1.13.2，ResNet v1.5、ImageNet、半精度。BMC 取电源输入与输出，原文说明电源滚动 30 秒、每秒读一次，GPU 与 CPU 另读。p36、39、43 对 §IV–V 原表重复定位，p42 的单表页不计新实验。[Lenovo LP0923](https://lenovopress.lenovo.com/lp0923.pdf)表 19 的双冗余额定不能当成实测各进线。电量格两次读值分别位于 [sr670.csv](sr670.csv) 与 [读回复算](../tests/hd_readback.csv)，按表内显示末位的一半传播。表1默认值、重列的不限功率、默认频率和批量 512 只保留一份。固件优先性能的时长不同，作为独立的表格工况保留，不称独立作业。仅给总能量而未给配套 GPU 数值的组合工况不纳入。双机只列整组。RAM 列表头及表7标题有歧义，以列示批量和正文定位，不以可疑列补功率。
2. [Kim 等原文](https://doi.org/10.3390/app16073129)，pp.3–4、7–8。表1有四种资源比例的墙侧结果，表3给单独和并发业务 GPU 项。只按 1∶1 对照，逐格复读，H、J 含训练。工作项不等于覆盖全部实装卡，排除表1与任意单跑、CPU 分配或基线拼接。时长见 100 与 120 秒不同描述，不能据此复原同一掩码。图1中的基线加增量不视作 N。J 的四个一位小数值反算跨度 7.7 W，表内为 7.6 W，末位舍入可以解释，原值并列保留在 [kim_readback.csv](../tests/kim_readback.csv)。
3. [Bouza、Bugeau、Lannelongue 原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC10661046/)表 9–11、14–15。对电表非空的三个设备分别保留六个主实验及五个变体。GPU 工具值按机器列优先，进程列并列，变体若未注明模式就保留未明。Wh 换算为 J 后用表列时间折算，各次不拼接。对应同表行未必能证明工具和表计来自同一有效秒，故只作工具对照。表10中 LaBRI、个人电脑的工况比一分钟电表间隔更短。表11是 kWh，表14–15 是 Wh。Gemini 部分占用、Rosenblatt、Colab 无相应电表值或有外推，均不建标。
4. 其他入口包括 [ESAIL](https://hawaii.ziti.uni-heidelberg.de/blog/esail-sl-power/)、[HotCarbon 方法与代码](https://github.com/hm-green-it-lab/hotc2026/blob/main/README.md)、[GPU-Z 板功率](https://zenodo.org/records/23585227)、[H200 短迹](https://huggingface.co/datasets/simgar/h200-power-workload-traces-10MHz_5s/blob/main/README.md)。按测量系统、板级数据和任务身份筛查，未发现可核的逐次目标 N、全卡 G 与共同掩码。未运行作者工程。推理或混合工作负载不拆成纯训练标签。

## 负结果与 P2

| 来源 | 处理边界 |
|---|---|
| Eagle | 保留 BUTTER-E、调度与遥测同源关系。原两种时钟解释差 6 小时，缺独立校时与进线证据。原 34,599 刻钟没有并入本轮。 |
| CMU、MLPerf、BNL | [KiltHub](https://doi.org/10.1184/R1/29067572.v2)与[原始平台](https://arxiv.org/abs/2412.08602)可能重复。中位数、处理过的节点序列、含互连分摊的 tot_power 都不能代替同机全卡配对，不叠加互连。 |
| Elsayed | [Figshare](https://doi.org/10.6084/m9.figshare.31654879.v1) 与论文归为同族。沿用 95 个表头、72 份去重的旧审查，未确认独立 N。 |
| AcmeTrace | [公开仓库](https://github.com/InternLM/AcmeTrace)缺可证的逐任务物理键，禁止按最近时间拼表。 |
| ENERGY STAR 与推理 | 原认证空闲及在线业务机型不满足状态可比，未重做原来的 969 条配置或推理实验。 |
| HPE 与 Delta 电源 | 继承五项原件索引及四条支路的 16 个负载点。额定、坐标和电压分开，未采用 XD685 满载点替代 XD665。新增的是曲线共同支持、分支差异和扰动分析。 |

P2 主要按历史缺口与本轮可见资料定向筛查，未逐套重新下载。各项原始入口、旧称及重访条件见 [leads.csv](leads.csv)。后续若取得可核的进线映射、同运行全卡采样、标定或同状态部件输入，可沿这张表重新开查。

## 访问受阻与替代路径

- 数据集连接入口查询未取得可用条目，改用公开网页及站点定向检索。GitHub 公开查询中 Cooling-Matters 及 README 返回 404，System-Level-H100-Vs-B200-Profiling 当时显示 main、体量 0，README 未取到。只报告所见状态。
- 直读 PDF 的首批连接超时。再次按公开网址只读取得 8 份带完整尾标记的 PDF，记录摘要。Latif 第一份截到 25 MiB，已排除，另取 31,930,065 字节的完整 v1。出版社 PDF 的网页打开受阻时，改查出版社公开下载及原文 HTML，IOP 文稿另读 PMC。VIN 直接文件连接中断，使用原站 PDF 可见文本核表。
- Micron 多个直链返回非 PDF 或拒绝访问。SSD 用[原厂文本](https://assets.micron.com/adobe/assets/urn%3Aaaid%3Aaem%3Ad133a40b-b36c-4b17-b768-659acc4d4bca/renditions/original/as/7450-nvme-ssd-tech-prod-spec.pdf)和[同表经销商副本](https://www.mouser.com/datasheet/2/671/7450_nvme_ssd_tech_prod_spec-3476020.pdf#page=7)互核。D96 图 13 脚注与图表文字对应关系有疑义，补查原页截图仍未取得，未报其数字化结果。没有从位图测像素估功率，全部定量源用表与正文明确数值。
- 检索停止于已发现材料均能判明缺项、重复或口径不适用。结论只覆盖现有工作树、可访问档案和本次检索，不能声称不存在其他公开资料。未请求私有权限或联系作者。
