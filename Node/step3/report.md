# 服务器整机空闲功率与非 GPU 基础功率

## 01  规划清单能够支持哪些判断

**同一款加速器没有唯一的服务器开机功率。** 八卡 H100 的一组 PDU/DCIM 中位数为 1,860 W，另一项实验两台服务器的 IPMI 均值相差 390 W。CPU、散热、通道和统计量都在改变。应按实装配置与端口分别给出预算。当前证据不足以建立跨平台通用的非 GPU 常数。

![服务器目标覆盖](figures/01_scope.png)

[图 1 数据](figures/01_scope.csv) · [184 项冻结需求](parameters/coverage.csv) · [原始分母](scope/targets_v1.csv)

### 可引用的范围

1. 清单固定为 52 个服务器、2 个集成平台、5 个共享系统、1 个外置机箱方向。在 60 项原报整体空闲需求中，7 项有试验或认证点，另有 3 项厂商工具估算。4 项只有严格下界，46 项未取得目标值。含估算的方向参考率 16.67%。
2. 单看 52 个服务器方向，2 项达到原报条件 A，3 项为受限试验 B，3 项为工具 B，A+B 参考率 15.38%。任何一款有值只表示存在可追溯的配置分支。其余子型不能自动使用。
3. 20 个重点待机目标缺服务就绪、零请求和交流全路的联合证据。全部严格裸空闲和可靠非 GPU 差额仍为空。在冻结清单内仅 GL32 在额外假设下可算差额点，比例 1/52。其余 3 个差额条件界也不具有实测约束力。

先确定每台实装数量，再算开机台数。清单不全时给条件分支，保留缺口。本文的方向均等权。没有项目清单，不推断市场占有率，也不将已覆盖小计当作全部负荷。

[两页决策摘要](decision.md) · [整机表](parameters/whole.csv) · [查询结果](results/planning_answers.csv) · [复现说明](results/README.md)

## 02  数据范围、检索进展和去重

先执行输入校验，再锁定方向与目标。原研究输入快照为 0d63fb2。本次对照 [3f402d2 修订前版本](reproducibility/baseline/public_manifest.csv)。原包内 7 个运行窗与本地 3,319 行窗口库按 run_id 回连，N_W 全同，共有列仅 group_key 前缀有差异。10 个文献汇总按 summary_id 回连，共有列相同。[版本](audit/versions.csv) · [字段复核](audit/local_node1.csv) · [冻结指纹](reproducibility/freeze.json)

**分母先于取数。** 中文厂商 24 个入口、国际平台 36 个入口。按设备方向保留 60 项整体空闲需求、52 项严格裸空闲、52 项非 GPU 和 20 项 S1。以 target_id 去重。证据另按实际配置、试验、状态、测点、窗口和统计量编号。历史 H100、B200 分别有 274、291 个运行记录，八卡组共 128 条，仅用于安排优先次序。

| 证据并入顺序 | 60 项的点值 / 仅界 | 新增原报试验点记录 | 新增实验族 / 保守来源组 |
|---|---:|---:|---:|
| 历史在清单内的交集 | 0 / 1 | 历史试验点 6，含 X10 | 5 / 5 |
| 第一轮，逐方向和种子评测、认证 | 5 / 4 | 3 | 3 / 1 |
| 第二轮，低卡数、国产、冷却、数据集等 | 10 / 4 | 18 | 13 / 8 |
| 第三轮，回到原表、仪表与互斥条件 | 10 / 4 | 0 | 0 / 0 |

后两列含扩展。首轮另有 MI300A 两机型六认证档，第二轮加入同一厂商工具 19 档。表中按证据渠道归轮，下载完成时点另存。新增 21 条原报试验点合并为 16 个实验族，含约数、最小值与一个分摊案例。将同一评测站全部并组只剩 9 个新来源组，独立硬件数量仍不可确认。

### 检索到什么程度

主检索 220 条，解析 2,528 个未去重索引条目，5 次无可解析命中。60 个方向都有中文与英文第一轮记录，22 个定向入口均有结论。按 URL 交叉索引，检索摘要不作功率实测。专题检索与主检索存在重叠，未叠加为独立来源数。[分批检索索引](evidence/search_index.csv) · [逐方向](evidence/seed_review.csv) · [22 个入口](evidence/lead_review.csv) · [三轮复核](audit/third_round.csv)

扩展不改分母。20 个新增配置键中，19 个服务器类包含 14 个原报点、3 个工具点、1 个仅界、1 个隔离模型，余下为等效节点。可靠差额及严格裸空闲仍为零。另有 4 个配置具异源差额试算。F07 的 410–510 W 与旧 Perlmutter 同平台，单列区间，不计为新配置。[扩展](scope/extension_counts.csv) · [来源合并](scope/mapping.csv) · [增量](scope/increments.csv)

## 03  从电表到核算式

以物理服务器为单位。N_b 为参考态 b 的整机总量。G_b 为覆盖该台全部物理加速器的功率之和。B_b = N_b − G_b。若 CPU 域 C_b 独立可辨，R_b = B_b − C_b。DRAM 默认留在 R_b。若原表已含在 CPU 域，不再扣除。交流输入减板卡遥测的差额含转换损耗与测量差异。

> N(t) = N_b + [G(t) − G_b] + ΔC_b(t) + ΔR_b(t)  
> N(t) = B_b + G(t) + ΔC_b(t) + ΔR_b(t)

二式共享同一台机器和同一个 b。已知整体非 GPU 增量时，以它替代两个分项增量。任务分配 4 卡的八卡主机仍须包括其余 4 卡。模型若直接返回任务组总功率，不能在单卡项复加。关机节点另立状态；外置交换机、独立存储、CDU 和设施冷却单列，本研究不作 PUE 换算。

### 状态与证据逐条判定

| 判据 | 本阶段处理 |
|---|---|
| 原报空闲 | 保留原文和端口。IPMI、iLO、BMC 为读数渠道，缺传感器位置时不能认作 AC 全路 |
| 严格 N0 | 开机且主机空闲、实装确认、全卡 S0、后台、驱动与策略、窗口、全路和匹配测点均有直接证据。逐项 yes / no / unknown |
| 其他状态 | 仅上下文、运行后持模、引擎驻留、在线服务就绪无请求、短间隙、睡眠与关机分开。零利用率或没有请求均不充分 |
| T1 / T2 | 同机同态全卡逐区间作差，或以相同覆盖、相同权重的能量或均值作差。原报等权均值不重建分位 |
| T3 / T4 / T5 | 同表差只说明数量级；异源、工具与外推仅作假设；无法分离须留空 |

严格状态和卡功率覆盖是两个判断。全卡瓦数不全仍可能有严格整机值，状态不详仍可能有同窗差额。对应测试分别新增合格记录、撤销状态证据、删除一张卡。现有数据无 N0 或 T1/T2。按 reference_id 复核状态、计量域、统计量与全卡数，分列差额资格与 GPU 对接资格。

适用性从同条件 A、近似 B、条件估算 C 到缺点值 D。证据类别另设。原报点、区间、单侧界和缺值互斥；边界不补中点。来源状态与是否搜索单列。实装数、温度、PSU、采样周期等未给出时保留未知。未证同态不合并同名机型。

[判据明细](audit/strict.csv) · [计量长表](evidence/observations.csv) · [双路径核算与测试](reports/accounting.md) · [回查原文](evidence/record_sources.csv)

## 04  历史案例如何衔接

原十例有 6 个整机点、4 个同时有全卡数值、3 个另有 CPU 数值、0 个严格裸空闲。6 点含比例折算。扩展 X10 不进入十例。本次从四列 GPU、历史摘录和比例表重算。[原值与复算](audit/history_recalc.csv) · [表头映射](audit/headers.csv)

| 编号 | 设备与状态 | 原口径 W/台 | 当前用途 |
|---|---|---:|---|
| N01、N02 | Perlmutter，四卡 A100 | 385.60、359.73 | Cray PM 空闲汇总，同源两节点 |
| N03 | vinnana，4 张 Quadro RTX 5000 | 314.693 | 双路 4210，384 GB DDR4，空闲电源数待核 |
| N04 | KIT，8 张 A100 PCIe 40 GB | 648 | 测试前 4 分钟，IPMI 分位后跨运行汇总 |
| N05 | BNL，双 EPYC 9354，8 张 H100 | 1,860 | 1 分钟采样中位数，后门换热另计 |
| N06 | ASRock Rack，8 张 B200 | >2,900 | 评测端口未详，严格下界 |
| N07、N08 | Lenovo 两款 B200 | 缺 | 3 和 4 个 WT500 运行窗 |
| N09 | 两张 RTX PRO 6000，Qwen TP2 | 约 759 | 双路 8558，512 GB DDR5，持模比例折算 |
| N10 | ASUS 典型底座与单一选件 | 缺 | 不计装机点，互斥场景另列 |
| X10 | Charg，8 张 A100 SXM4 | 2,421 | BMC 无 GPU 工作，未验证上下文 |

[Perlmutter 表 II](https://escholarship.org/content/qt67z0d2wn/qt67z0d2wn_noSplash_41a9ea10e63866d2f57ae393135fcbc1.pdf#page=9) 的原始 Idle 行保留 NIC。表内其他已扣基准的动态量不能再减一次。[vinnana 表 3](https://doiserbia.nb.rs/img/doi/1820-0214/2025/1820-02142500023K.pdf#page=12) 与 [KIT 表 4.1](https://publikationen.bibliothek.kit.edu/1000191383/177131571#page=85) 的传感器和统计方式不同，详见下一节。

[硬件补录](reports/hardware_revision.md) 区分 N03 出厂 4 电源和复测 2 电源。[N09 原文](https://arxiv.org/pdf/2609.29707v2#page=2) 确认双卡、驱动 610.57、禁用 CPU 深睡，持模无请求。前后各 300 s，按报告比例得 1,245 × 61% = 759.45 W。保留取整误差，另 3 个组合用平均能量除平均耗时再乘比例，仅检查假设敏感性。[持模折算](audit/resident.csv) · [X10 原表](https://charg.cloud/articles/a100-node-power-draw)

Node_step2 的 199 条参数对应 172 项需求，16 个可比较标记含 2 个 C 类比。A800、H800 不升级。事前模型保留任务组 GPU 绝对值。运行记录、任务卡数与设备安装规模各自独立。

## 05  B 路径的新增信息与局限

![不同端口的整机与差额](figures/02_summary.png)

[图 2 数据](figures/02_summary.csv) · [算术复核](validation/comparisons.csv) · [正式及说明列](parameters/non_gpu.csv)

N01 四卡合计 214.30 W，整机减全卡为 171.30 W，再扣 CPU 52.30 W 得 119.00 W，进一步扣独立 DRAM 74.40 W 后为 44.60 W。N02 相应为 220、139.73、86.93、11.87 W。两节点 B 的均值及中位数均为 155.515 W，观测范围 139.73–171.30 W，相差 31.57 W。CPU 只差 0.5 W。只支持这一对节点的差异，无法识别剩余设备来源。

N03 为 314.693 − 50.255 = 264.438 W，再扣 RAPL 46.967 W 得 217.471 W。即使名义采样率一致，也未证明空闲有效窗及时间权重相同。N04 按 287 W 或 279 W 两种卡侧口径分别得 361、369 W。二者不可相加，均不能解释为逐点差额的 P85。

新增 [Frontier 讲义](https://www.olcf.ornl.gov/wp-content/uploads/energy_consumption_2025.pdf) 的 4 个 MI250X 模组约 360 W，620 W 减后约 260 W，扣 CPU 约 35 W 后余 225 W。8 个 GCD 不作 8 张物理卡。[Glinda](https://www.craigulmer.com/data/2023/231004_glinda_standup.pdf) 250 − 30.72 = 219.28 W，系统刻度约 25 W。另有 [DGX-2](https://journals.sagepub.com/doi/pdf/10.3233/APC200091) 单点 2,340 − 768 = 1,572 W，以及 [Sierra](https://kennyweiss.com/papers/Bertsch25.ijhpca.pdf) 分摊行 500 − 162 = 338 W。

共 8 个 T3 汇总案例，含 7 个单服务器口径案例和 1 个分摊案例。未获得同一设备同参考窗的完整同步标签，不能据此训练通用 B 模型。[内存回归](validation/b_revision.csv) 用 710 − 400 = 310 W 验证正式差额，撤样后仍为 0/52。

## 06  H100、B200 与低卡数推理机

![八卡功率按测点分组](figures/06_eight.png)

[八卡对照数据](figures/06_eight.csv) · [实装取证专题](reports/field_evidence.md)

### H100 的三类证据

- [BNL 表 1](https://arxiv.org/pdf/2412.08602#page=10) 报告 N05 为 1,860 W。[正式版第 4 页](https://escholarship.org/content/qt6rm197hd/qt6rm197hd.pdf) 支持 HGX、2 颗 EPYC 9354、6 个 C13 输出口及后门另路。100 台同条件约 186 kW。未证各路逐秒同步，不能直接给 P03 的 AC 输入或 DGX 值。
- [液冷与风冷论文](https://arxiv.org/html/2507.16781v1) 的 F01、F02 分别为 1,780、2,170 W，平均和中位数均为 1,975 W。双路 CPU 也从 9474F 变为 9534，风扇分别 4、8 个。IPMI 差 390 W 不能全归因于液冷，更不能由两机定义总体区间。
- [Dell 试验](https://www.principledtechnologies.com/Dell/PowerEdge-XE9680-NVIDIA-H100-GPU-chatbot-TCO-science-0525.pdf) 和 [MI300X 报告](https://www.principledtechnologies.com/Dell/PowerEdge-XE9680-AMD-Instinct-MI300X-accelerators-chatbot-TCO-science-0525.pdf) 报 4,802、4,998、4,802 W。后两项实装同为 8 卡，分配不同。仪表与引擎状态未知，隔离高值，不填 Gaudi 3 的 GL16。

### B200 只能保留下界

[ASRock Rack 第 5 页](https://www.servethehome.com/asrock-rack-8u8x-gnr2-syn-b200-review-nvidia-hgx-b200-8-gpu-server-intel-xeon/5/) 指向 N06，8 块 B200 和 10 块 ConnectX-7，整机略超 2.9 kW。图文追查未得到可信中心。2,900 W 本身违反严格界，3,000 W 未违反也不能证实。Lenovo 两个液冷或风冷平台的负载记录不填空闲。

### 其他卡型为什么应逐例使用

[单 L4 的 iLO](https://www.servethehome.com/hpe-proliant-dl145-gen11-review-an-amd-epyc-8004-edge-server-nvidia/4/) 读数 Z03 为 110 W，CPU 报告约 28–29 W 但未证同窗。F05 三张 T4、F06 四张 Quadro RTX 6000 分别 156、234 W，均为样本最小值，不能替代均值。Dell R770 单张 H100 NVL 仅有 500 W 以上量级，截图通道互相冲突，未采用中心或严格界。

GL29、30、23 的八卡 H200 分别见 [ASRock](https://www.servethehome.com/asrock-rack-6u8x-egs2-h200-nvidia-hgx-h200-ai-server-intel-xeon-review/5/)、[Aivres](https://www.servethehome.com/aivres-kr6288-nvidia-hgx-h200-server-review-intel-xeon/5/)、[Supermicro](https://www.servethehome.com/supermicro-sys-821ge-tnhr-8x-nvidia-h200-gpu-air-cooled-bluefield-intel-xeon-astera-broadcom/5/)，均大于 2 kW。[ASUS 八卡 B300](https://www.servethehome.com/asus-xa-nb3i-e12-review-a-massive-8x-nvidia-b300-gpu-server/6/) 正文大于 3 kW，同源 IPMI 截图右栏显示 3,692 W，按显示数字取值，分辨率 1 W。极值时间不一致，不作整小时均值。

## 07  国产设备、集成平台和整柜

![厂商空闲功率工具控制变量](figures/03_huawei.png)

[图 3 数据](figures/03_huawei.csv) · [华为计算器](https://info.support.huawei.com/computing/tools/ftpa/enterprise/ascend-computing) · [配置输入和工具复核](evidence/cn3/README.md)

### 控制输入能解释工具响应

19 档均来自一个厂商工具，含 17 个服务器档、2 个计算柜档。Atlas 800 型号 3000 的双路 5250、16 条 64 GB 主机不选 NPU 为 234.88 W。加 1、2、4、6 张 300I Pro 后为 310.67、386.46、538.04、689.62 W，四档折算均增加 75.79 W/张。该数是配置器系统输入响应，不能拆成板卡功率或供电损失。

Atlas 800I A2 与 800T A2 在图示 24 条档分别为 1,431.91、1,474.47 W。前者普通负载滑块置零时输入仍为 1,656.38 W，空闲输入保持 1,431.91 W。两个字段相差 224.47 W。CPU 深睡与就绪服务须分别询价。国内品牌的 [浪潮 NF5468M5](https://www.servethehome.com/inspur-systems-nf5468m5-review-4u-8x-gpu-server/7/) 则有八张 V100、208 V PDU 710 W 实测，不能转记为国产 NPU。NF5488M5 的 1,100 W 不能填 NF5488A5。

### 不能按节点或板卡相加的情形

MI300A 的 CPU、GPU 与 HBM 属共享域。两款 Supermicro 证书从低、典型到高配置分别为 1,039.5 / 1,149.8 / 985.5 W 和 1,348.3 / 1,332 / 1,551.8 W，只给整机。Atlas 900 A3 每节点 8 卡。厂商情景 [HW15 与 HW16](results/rack_answers.csv) 分别为 8 节点 34,748.27 W/柜和 4 节点 18,171.62 W/柜，只乘开机柜数。8 节点另有供电分组疑点，互联柜与 CDU 未核，不填 CN04。

[GB200 原报模块](https://raw.githubusercontent.com/NVIDIA/srt-slurm/main/docs/cpu-power-telemetry.md) 两个通道 539、534 W 指向同一模块，平均 536.5 W。减 204、198 W 两卡及 Grace 96 W 后余 38.5 W。不得相加两个模块通道或扩至 NVL72。玄思外置箱需单独量输入。[共享系统表](parameters/integrated_shared.csv)

## 08  认证主机如何建立对照

从 [ENERGY STAR](https://data.energystar.gov/d/qifb-fcj2) 重新获取 446 个认证 ID，1,270 行配置和 248 个选件与输入逐项一致。按数据集元信息使用 4.0 规则，逐台测试版本仍待证。SERT 版本、证书日期和可选卡清单均不能单独认定拆卡或实装。[规范 §3.9.1](https://www.energystar.gov/sites/default/files/2025-04/ENERGY%20STAR%20Version%204.0%20Computer%20Servers%20Final%20Specification.pdf#page=17)

| 递进筛选 | 配置 | 证书 | 处理 |
|---|---:|---:|---|
| 全量 | 1,270 | 446 | 正值 1,266，四个零值隔离 |
| 机架 | 985 | 347 | 不与塔式、刀片分摊混用 |
| 机架正值 | 981 | 345 | 移出集成 MI300A 六行 |
| 排除集成 | 975 | 343 | 再移出两张四节点证书六行 |
| 宽口径比较 | 969 | 341 | 146 个近重复平台组，中位数 172.40 W |
| 按选件拆除规则可作 H 对照 | 297 | 101 | 32 组。其余 672 行未列选件，物理拆卡未经逐台核验 |

主键采用认证 ID 和配置档。245 个缺失 config_id 不作主键。32 个处理器名称保留原字及可辨字段。三张证书的电源额定值疑似把 kW 写入 W 栏，遮蔽 9 行；3360732 的 8 × 64 GB 与 5.12 GB 矛盾，未回写乘积。410 个正值完整三档组中有 138 组不单调，不能作低中高区间。

DELL 与 DELL EMC 的 R7725 同档合并防泄漏。八个已知硬件字段相同的 180 组中，131 组跨规范系列，106 组有非零差。4675354 与 4689494 高档差 151.8 W，4481133 与 4481078 高档为 586.1 与 1,445.5 W，差 859.4 W。机型、电源、DIMM 和液冷能力都可能不同。

[专项核查](reports/host_revision.md) 发现 22 条配置的实装 CPU 颗数超过申报插槽，涉及 18 个认证编号。Cisco 4441881 单节点最多两颗，申报四颗，机箱范围待核。保留原值。

### APA 选件路径

248 项对应 122 个证书，其中 245 项连三档、3 项连一档，形成 738 个候选。证书 3722090 假设同一典型主机，116.6 加 H100 选项 63 得 179.6 W，或加 L40S 选项 24.5 得 141.1 W。两项互斥，卡数与转接范围未知，不能再叠加板卡 S0，也不能按八卡放大。HPE 工具入口需接受许可，未代为签约。同系 EPA、厂商表及 SPECpower 未证实目标装卡。

[配置审计](audit/host_rows.csv) · [APA 逐项关联](audit/apa_joins.csv) · [主机专题与全部定位](reports/host_analysis.md) · [HPE 补查](evidence/host_advisor/README.md)

## 09  增加哪些事前信息最有用

![主机分组验证](figures/04_error.png)

[图 4 数据](figures/04_error.csv) · [完整指标](validation/host_metrics.csv) · [按字段配对](validation/host_increment.csv)

| 主机条件与方法 | MAE | 绝对误差中位 | P90 | 有符号偏差 | 平均绝对相对误差 |
|---|---:|---:|---:|---:|---:|
| M1 总体中位数 | 155.86 | 103.30 | 301.38 | −69.43 | 72.29% |
| M1 按实装 CPU 颗数 | 116.91 | 75.70 | 242.32 | −44.86 | 50.27% |
| M2 CPU、内存、盘，Huber | 90.46 | 54.41 | 193.20 | −19.50 | 36.37% |
| M2 加厂商、电源和液冷 | 76.27 | 46.39 | 160.03 | −16.91 | 30.94% |
| 同上，留一厂商 | 94.10 | 57.28 | 181.00 | −9.66 | 38.14% |

除百分数外单位为 W，偏差为估计减实测。前四行按平台留出，按组等权。完整字段 OLS、Ridge、Huber 的 MAE 分别为 99.02、87.46、76.27 W。完整 Huber 改成配置等权为 63.97 W。保留一项非正原始预测用于审计，查询拒用。按拆卡规则的 297 行中，L2 到 L3 仅从 66.71 降到 66.35 W，增加复杂度收益不稳定。

[按实装颗数复核](validation/host_revision_metrics.csv) 后，若仅评分排疑，总体 MAE 为 69.35 W，训练和评分均排疑为 69.69 W。四路从 237.36 W 变为 193.11、193.27 W。变化主要来自评分样本和权重。

单项 Ridge 对比优先 DIMM 条数 115.18 W 和 CPU 颗数 116.93 W。仅总内存 127.51 W。M1 增加 CPU 颗数后 93 组改善、53 组变差。系数不宜解释为固有部件功率。未取得每台精确 NIC、散热策略或 BIOS，L3 仅覆盖可用字段。

训练折内编码和补缺，固定超参数。用内层分组预测残差的 5% 和 95% 分位构造经验带。完整 Huber 留平台命中 89.99%，平均宽 344.32 W；留厂商为 85.80%、330.77 W。该带仅适用于认证主机样本，不能作为实装置信区间。

## 10  由主机向装卡机器迁移的证据门

### M0 与 M1 的实装检验

取 26 个服务器原报点记录，合并重复为 24 个配置键、23 个平台。先保存留出组，再按端口、统计类型和状态选供体。未明端口、非目标统计或派生值不作独立真值。先在实验族内取中位数，再对平台等权。保守划分把同评测站整组留出。每一级都没有能独立评价的同条件预测，命中 0/23，误差不可评价。

逐级遮蔽实装 L1 的卡型、板型与数量，再加 L2 的 CPU 和内存，L3 加机型和冷却。自然样本字段齐全的记录数为 22、11、11。原库包含查询自身，分支有不同功率的记录数为 6、4、4。共同字段齐备的 11 条在三级均有 2 条数值冲突，来自相同配置不同试验列。未获完整 BOM 的条目不据此认定精确命中。[遮蔽](validation/masking.csv) · [供体清单](validation/installed_predictions.csv)

放宽至同评测站不同机器，用同类 208 V APC PDU 原报值逐机留出。S09、S11、Z01 真值 790、710、1,100 W，其余两机中位数为 905、945、750 W，偏差 +115、+235、−350 W。覆盖 3/23 平台、3/24 配置或 3/26 记录。MAE 233.33 W，中位绝对误差 235 W，P90 为 327 W，平均偏差 0 W，平均绝对相对误差 26.49%。三机均八卡，分组回退至卡数后与总体方法相同。高分位不稳定，零平均偏差来自抵消。

### M2、M3 与 M4

- M2 仅在认证主机比较。实装缺同口径独立真值，未训练通用 N、B、集成或共享系统回归。
- M3 需要 H、全卡 G 和安装修正 U。ASUS RS720A-E11-RS24U 的 [底座线索](https://www.servethehome.com/asus-rs720a-e11-rs24u-2u-amd-epyc-7003-series-server-review/5/) 约 180 W，[四卡配置](https://www.servethehome.com/asus-rs720a-e11-rs24u-review-amd-epyc-7763-and-nvidia-a100-in-2u/5/) 约 530 W。CPU 和内存接近，电源、气流、是否无卡及端口未统一。只在压力假设 U=0 时，用 35.875 或 34.875 W/卡得 323.5 或 319.5 W，与 530 的差不能归为风扇或真实 U。
- M4 反向从约 530 W 扣相同供体，得 386.5 或 390.5 W，均为 C 级。供体来自 KIT 另一台八卡机器的两种读数。不能把它们扣回本机再加回作为独立预测。若同一 G 先加后减应先抵消，不能将误差独立叠加。

[安装压力试算](validation/installation.csv) · [主机迁移压力](validation/host_transfer_stress.csv) · [实装评价](validation/installed_metrics.csv)

## 11  仍无法建立同步差额的原因

### 硬件端口、时序与记录冲突

[Kestrel 附录](https://arxiv.org/pdf/2604.07345) 的每插槽空闲均值 64.1 W，每卡 72.5 W。两插槽与四张卡合计 418.2 W，尚缺其他负荷。模拟设置 420 W 不能用作交流实测，338.6 W 属每插槽压测。[OEDI 8651](https://data.openei.org/submissions/8651) 的 302 份 NVML 和 302 份 RAPL 表头都没有独立整机列。

[L22 原始数据](https://doi.org/10.1184/R1/29067572.v1) 的训练 116,644 行、测试 4,218 行没有空闲标签和同窗全卡功率，且 BNL 来源与 N05 重叠。GPU 任务吞吐量和运行最低点都不能填空闲。两套 MI325X 截图八个物理 Socket 约 1,059、1,049 W，只有卡侧。Karolina 组件模型为 180 + 420 + 520 = 1,120 W，GPU 最低值按 8 × 55 得 440 W，与模型差 20 W。模型内差额 700 W 单独保留，不算实测。[逐项取证](reports/field_evidence.md)

[九条 S08 混合负载](reports/mixed.md) 仅作时间诊断。核对 18 个 LFS 对象，转换 UTC，按较粗周期取共同区间，去重并排除冲突秒。重叠 1,702 s，有效 1,699 s，最长缺口 3 s。首尾各去 10% 后为 1,361.6 s，单轨均值变化最大 10.32 W。卡侧时标前移一秒、保持原位、后移一秒时，整机低于可见 GPU 的时长分别为 2、15、24 s。未截零。此为桌面 RTX 4090 混合运行，不能补服务器参数。

### 异源全卡情景对结果的影响

| 原报记录 | 供体 parameter_id | 假定每卡 W | B 的条件结果 W/台 |
|---|---|---:|---:|
| N05 H100 | A1_multi_gpu_bare_idle | 71.706625 | 1,286.347 |
| N06 B200 | E18 | 138 | >1,796 |
| N06 B200 | A1_b200_dose_response_bare_idle | 184.867… | >1,421.057，保守截位 |
| N06 B200 | A1_b200_dose_response_flag_bare_idle | 184.438… | >1,424.488，保守截位 |

这些假设都要求本机全部卡处于供体策略与 S0，对本机尚未证实。B200 三档同属裸空闲证据，不是 S0 与 S1 的配对。每卡假定偏高 1 W，八卡差额偏低 8 W。严格界计算以未取整值为准。将低值与高值分支拼成实测区间会低估证据差异。

[全部估算与来源](parameters/estimates.csv) · [单侧界筛查](validation/one_sided.csv) · [时钟诊断](reports/mixed.md)

## 12  从样例查询到项目台账

18 个输入生成 26 行互斥分支或缺项，[逐字段核对](validation/planning_revision.csv) 均未改变。结果含输入、单位、端口、来源、方法、等级、条件小计和下一项补证。默认只用指定状态和测点，as_reported 在各自原测点下展开。指定数值按单位和数值比较。未知值不匹配，200.0 W 不命中 2,000 W。[原始问题](examples/planning_cases.csv) · [全部回答](results/planning_answers.csv)

| 案例 | 可交付结果 | 还要补什么 |
|---|---|---|
| P01–04 八卡 H100 | N0 或交流 B、精确 N 未命中。N05 和两种 IPMI 仅供回查 | 每台服务器实装清单、输入通道、卡状态 |
| P05–07 八卡 B200 | ASRock 同配置千台 >2,900 kW，严格值和服务 B 空 | 同策略零请求就绪窗口与全卡读数 |
| P08–09 L4、L40S | 不能代用 iLO 或按张数倍乘 APA | 对应板型的交流空闲报告 |
| P10 Perlmutter | 两行仅给 T3 171.30、139.73 W | 同权窗口，仍保留节点内部测点 |
| P11–12 国产方案 | 800I A2 五个分支 1,400–1,463.83 W，百台 140–146.383 kW。MTT S4000 缺 | 逐台模组数、料号和内存配置 |
| P13–14 集成与整柜 | MI300A 三个档位单列。NVL72 无整柜值 | 柜侧总量、交换与冷却范围 |
| P15 800 张 A100 | 每台 4 张需 200 台，按 F11 约 88 kW。每台 8 张需 100 台，AC 未证 | 逐机核配和全部输入 |
| P16–18 其他方向 | 液冷 B200、MI300X、玄思外置箱缺同态值 | 清单对应测点的独立空闲试验 |

[F11 原始评测](https://www.servethehome.com/asrock-rack-2u4g-rome-2t-review-amd-epyc-and-4x-gpu-server/5/) 是四卡 PCIe 40 GB、208 V PDU 约数。N04 虽提供八卡布局证据，IPMI 统计仍不满足 AC 目标。不能因台数减半认定基础功率减半。

### 同一设备如何衔接运行

仅在合成验收中，四卡 S0 整机 900 W，四卡合计 280 W，B 为 620 W。切换至四卡待机合计 480 W，假设非卡不变，整机 1,100 W。运行全卡 2,000 W、CPU 增量 60 W、其余增量 40 W，由 S0、待机或 B 均得 2,720 W。两卡各 500、另两卡分别 120 和 70 W，非卡增量为零时整机 1,810 W。缺任一所需增量则保留未知。这只检验核算，不产生真实设备预测成绩。

[合成台账](results/account_paths.csv) · [查询验收](validation/lookup_tests.csv) · [接口和字段](results/README.md)

## 13  规模影响与审查结论

![同向偏差放大](figures/05_impact.png)

[图 5 数据](figures/05_impact.csv) · [百台与千台](results/scale.csv) · [混合项目](results/mixed.csv)

按设备类型分别用单机 W × 开机台数 ÷ 1,000 得 kW；以单机 W × 开机台时 ÷ 1,000,000 得 MWh。只对给定时长换算。以 N05 原报状态为条件，100 台为 186 kW，1,000 台为 1,860 kW，全年持续分别约 1,629.36 和 16,293.6 MWh。N06 同规模仅能给出大于 290、2,900 kW。

混合示例假定 60 台 S11 开 8,760 h，40 台 S09 开 4,380 h，另 20 台 GL11 开 8,760 h。按已知两型同时开机，小计 74.2 kW，按给定台时小计 511.584 MWh。台数覆盖 100/120，台时覆盖 700,800/876,000。未覆盖 20 台、160 张卡、175,200 台时，未覆盖功率未知。不能将小计当作系统总量。系统偏差不会随样本量自动抵消。

### 分项建议，待负责人审查

**A** 建议冻结现有条件参数、来源、缺口和覆盖分母。未确认的睡眠、服务待机或全量裸空闲不能承诺。**B** 建议冻结核算、证据分级和诊断表。可直接衔接运行绝对 GPU 的新增目标为 0，暂缓融合参数。**C** 建议冻结查询程序、主机比较与验证范围。保留主机模型、同站留出和异源假设供方案试算，不给未见实装设备精度承诺。

[预留接口](results/step4_interface.csv) 按 reference_id 读取状态、全卡与 CPU 覆盖、DRAM 范围、测点、单位、定位与缺项。N01、N02、N03、F03 的 C 只作原报告读数，B_summary_W 和 R_summary_W 与正式列分离。后续需要同机开机、逐路输入、全卡与插槽域共同时间戳和空闲状态日志。本阶段未启动 CPU 动态、其余增量或集群实测研究。

[专项修订](reports/revision.md) · [总体验收](validation/integrity.json) · [历史只读指纹](reproducibility/history.json) · [版本与执行日志](reproducibility/run_log.json)
