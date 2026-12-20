# 认证主机实装数冲突及 L3 Huber 复核

在 969 条入选配置中，22 条的实装 CPU 颗数超过申报插槽，涉及 18 个认证编号和 5 个原分组平台。原始字段、入选标记和历史结果全部保留。仅在评分时排除疑点，总体 MAE 降低 6.92 W。保持这批评分对象不变并从训练集移出疑点，MAE 又增加 0.35 W。误差下降主要源于评分对象与权重改变，不能据此宣布模型精度提高。

## 一、核对对象与判定

按 [原配置表](../audit/host_rows.csv) 的 eligible=True 筛选，逐条比较 n_cpu 与 sockets_supported。[全量检查](../audit/host_revision_screen.csv) 包含未触发项，未触发只说明该项检查通过。[疑点表](../audit/host_revision_flags.csv) 保留各档认证原值和逐编号 API 地址。产品规格用于核对可能的硬件范围，实装情况和测量位置仍需原测试材料。

| 认证编号或系列 | 配置数 | 原填颗数 / 申报插槽 | 证据与处理 |
|---|---:|---:|---|
| Cisco 3627026 低档 | 1 | 2 / 1 | [C225 M8](https://www.cisco.com/c/en/us/td/docs/unified_computing/ucs/c/hw/c225m8/install/b-cisco-ucs-c225-m8/m_overview.html) 为单路，申报型号写明实装一颗。单节点实装数冲突。 |
| Cisco 4437499 三档 | 3 | 2 / 1 | [C240 M8](https://www.cisco.com/c/en/us/products/collateral/servers-unified-computing/ucs-c-series-rack-servers/ucs-c240-m8-rack-server-ds.html) 支持双路，申报型号注明双路。待核插槽字段。 |
| Cisco 4441881 三档 | 3 | 4 / 2 | 计算节点与机箱计量范围待核，见下节。 |
| Dell 与 Dell EMC R4715、R5715、R6715、R7715 高档 | 8 | 2 / 1 | [厂商规格](https://www.dell.com/en-us/infohub/articles/dell-poweredge-17th-generation-rack-server-portfolio-performance-vs-optimized-vs-specialized) 为单路，需核实高档实装。 |
| Dell 与 Dell EMC R6725-1P、R7725-1P、R7725xd-1P 高档 | 6 | 2 / 1 | [R6725 与 R7725](https://www.dell.com/en-us/infohub/articles/dell-poweredge-17th-generation-rack-server-portfolio-performance-vs-optimized-vs-specialized) 和 [R7725xd](https://www.dell.com/en-us/shop/ipovw/poweredge-r7725xd) 系列支持双路。1P 变体另核，不能用系列能力替代实装证据。 |
| Supermicro 3543887 高档 | 1 | 4 / 2 | 首列型号 [SSG-121E-NES24R](https://www.supermicro.com/en/products/system/datasheet/ssg-121e-nes24r#page=1) 支持双路。核心字段 64 为 [6530 单颗 32 核](https://www.intel.com/content/www/us/en/products/sku/237249/intel-xeon-gold-6530-processor-160m-cache-2-10-ghz/specifications.html) 的两倍，别名、实装和字段含义均待核。 |

## 二、Cisco 4441881 的计量范围

[ENERGY STAR 认证页第 1 页](https://www.energystar.gov/productfinder/product/certified-enterprise-servers/details/4441881/export/pdf/download#page=1) 给出 UCSX-X210C-M8、机架式、插槽 2、典型配置 4 颗。[Cisco X210c M8 规格表 1–2](https://www.cisco.com/c/en/us/products/collateral/servers-unified-computing/ucs-x-series-modular-system/ucs-x210c-m8-compute-node-ds.html) 指出该型号是支持 1 或 2 颗处理器的计算节点，X9508 机箱可容纳至多 8 个节点。原表三档均记 3 个 2800 W 电源，与 [X9508 机箱供电规格](https://www.cisco.com/c/en/us/td/docs/unified_computing/ucs/x/hw/x9508/install/b-ucs-x9508-install/m-ucsx-9508-chassis-overview.html) 相容，无法据此得出实际在测节点数。

| 档位 | CPU | 认证核心字段 | 原 SERT idle W | 原折外预测 W | 有符号误差 W |
|---|---|---:|---:|---:|---:|
| low | 6505P | 48 | 1352.4 | 406.42 | -945.98 |
| typical_or_single | 6737P | 128 | 1466.6 | 420.65 | -1045.95 |
| high | 6787P | 344 | 1575.1 | 474.15 | -1100.95 |

[Intel 单颗核心数](https://www.intel.com/content/www/us/en/ark/products/series/240357/intel-xeon-6-processors.html) 依次为 12、32、86。认证核心字段均为相应单颗的四倍，可能混用了汇总值与单颗值。原表 declaration_single 为 Yes，multi_node_count 空缺。需补测量接线、机箱实装、原始 SERT 报告和共享功耗分配规则。不得把三档直接当作四路单节点、认定为整机箱总功率，或按 2、4、8 等假定数量折算。

## 三、保持原平台分折的三种对照

原 main 池按平台留出 P0–P4，每个配置恰好评分一次。复用 L3_full 的全部变量、预处理、Huber 算法与参数。每一训练折及每个评分层各自重算权重，先使平台等权，再令平台内不同 same_hardware 键等权，最后平分同键重复记录。14 条 Dell 疑点在本版共用一个平台及一个硬件键，不能按 14 个独立平台计数。各路按原填 n_cpu 分层，平台可跨层，因此平台数不可直接相加。汇总按全部折外预测一起计分，未剔除非正预测。平均有符号误差为预测减记录值，负值表示低估。

| 对照 | 层别 | 配置数 | 平台数 | MAE / W | 平均有符号误差 / W |
|---|---|---:|---:|---:|---:|
| 原始 | 全部 | 969 | 146 | 76.27 | -16.91 |
| 原始 | 单路 | 462 | 80 | 38.34 | -6.16 |
| 原始 | 双路 | 444 | 92 | 70.80 | +3.89 |
| 原始 | 四路 | 63 | 19 | 237.36 | -105.36 |
| 仅评分排疑 | 全部 | 947 | 145 | 69.35 | -10.39 |
| 仅评分排疑 | 单路 | 462 | 80 | 38.34 | -6.16 |
| 仅评分排疑 | 双路 | 426 | 90 | 71.12 | +3.25 |
| 仅评分排疑 | 四路 | 59 | 17 | 193.11 | -68.64 |
| 训练及评分排疑 | 全部 | 947 | 145 | 69.69 | -11.52 |
| 训练及评分排疑 | 单路 | 462 | 80 | 38.12 | -5.26 |
| 训练及评分排疑 | 双路 | 426 | 90 | 71.56 | +1.29 |
| 训练及评分排疑 | 四路 | 59 | 17 | 193.27 | -75.88 |

六个核对值与任务书参考均在 0.005 W 以内。仅评分排疑沿用全部原预测，训练及评分排疑只对相同折内的剩余训练配置重拟合。四路 MAE 的样本与权重效应为 -44.25 W，同一评分集上重新拟合的效应为 +0.17 W。双路仅评分排疑后 MAE 略升，同一排疑规则对各层影响不同。单路未移出评分对象，其变化全部来自重拟合。

另做 [单编号诊断](../validation/host_revision_diagnostic.csv)，保留原拟合，仅在评分中移出 Cisco 4441881 三档。其余 966 条的总体 MAE 为 69.6851 W，四路 60 条为 193.2695 W。两项取两位小数均与上表训练及评分排疑结果相同，但后者对应另一次拟合，总体与四路分别为 69.6947、193.2749 W。该平台对结果影响较大，诊断结果不能用作删除依据，也不能按多组结果简单相减推算单条因果贡献。

## 四、规划使用与复算

C 配置估算保留认证主机同口径的条件试算。四路清除疑点后的评分仅余 17 个平台，仍有较大误差和低估，需实机或同配置依据补证。疑点原值只作对照，不直接填入单节点规划参数。该分析不新增 A 整机参考或 B 同步差额证据。

基线 3f402d2234c57507cd2950ad13029f95e24f3d85。在 Node/step3 下执行 `python -B -X utf8 src/host_revision.py`，使用公开原表、原折清单和归档预测离线复算，无需原始网页副本。程序核对分折文件摘要、训练及评分身份、原预测和指标。原始三档以冻结快照为准，在线页面可能更新。人工核查的来源和字段定位见 [证据表](../evidence/host_revision_sources.csv)。

- [折内拟合与评分构成](../validation/host_revision_folds.csv) 记录训练清单键、排除项和各自数量。
- [逐条评分](../validation/host_revision_predictions.csv) 每个配置在全部及所属层各列一次，汇总前按 case 和 stratum 筛选。
- [分层误差](../validation/host_revision_metrics.csv) 给出与任务书参考的未取整差额。另见 [检查明细](../validation/host_revision_checks.csv) 和 [输入摘要](../validation/host_revision_checks.json)。
