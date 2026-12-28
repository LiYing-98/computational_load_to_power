# 量级取证记录与数据缺口

2026-12-28 检索。可计算的原值与处置详见 [evidence.csv](../data/evidence.csv)，候选用途见 [parameters.csv](../data/parameters.csv)。查阅公开来源、项目本地文档及指定原包，未取得运营商内部能源管理系统或电表明细。样本为目标检索结果，不能作总体分布或代表性抽样。

## 检索范围及核验方式

1. 检查本地 External、docs、research 和原执行包所在目录。核对机外 IT v1.0.1 的 README 与修订回传、制冷 v1.0.2 的 cooling/model.py 第 24、131–132 行及 PSD 源码和接口。未找到可用于本次取证的同站末端辅助分表文件。原 PSD day.csv 的 Git blob 为 98fc0d2540392344918a198fa3bf4dc22c5d1c57，改列名后与本轮合成日逐行一致。
2. 通过[国家标准平台](https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=4AAF5CA9387980A1FEA1FA47ABA503BA)核实 GB 40879—2021 元数据。全文预览受限，使用[中文转录](https://www.gb-gbt.com/PDF/Chinese.aspx/GB40879-2021)及[英文转录](https://www.chinesestandard.net/PDF.aspx/GB40879-2021)交叉查阅 5.3。核实[深圳标准状态](https://std.samr.gov.cn/db/search/stdDBDetailed?id=07E6E38E850AAD8BE06397BE0A0A5579)及[深圳市政府原文](https://www.sz.gov.cn/attachment/1/1435/1435894/10821244.pdf#page=20)，DB4403/T 367—2023 为深圳推荐性地方标准，2023-10-01 实施。仅用于边界和分表设计。
3. 国内按“数据中心 其他辅助设施 年耗电量 主机房面积”“机房 照明用电 年耗电量”“智算中心 分项计量 节能验收”等题词检索节能审查、能源审计、可研、专项核查、企业报告及改造案例。D01、D02 按原始表格和算式复核。润泽两份证券核查为同一工程，另一份记 X02。廊坊联通与润泽为不同项目，不因城市相同合并。
4. 英文按 data center benchmarking case study lighting kW measured、submetered lighting kWh UPS、energy audit、RSF auxiliary plug loads 等检索 LBNL、DOE、NREL、期刊论文。读取[原始工程报告](https://datacenters.lbl.gov/sites/default/files/Energy%20Efficient%20Data%20Centers%20Report%20to%20CEC_2004.pdf)及[新加坡论文全文页](https://www.academia.edu/81726272/Case_study_of_data_centers_energy_performance)。Facility A 两室不可当作两个独立站。NREL 混合分组不拆算。部分论文仅可访问题录，例如[数据中心能效案例及节能运行](https://www.telecomsci.com/zh/article/doi/10.11959/j.issn.1000-0801.2019036/)，没有以摘要填报功率。
5. 核对 [DOE 设计指南](https://www.energy.gov/sites/default/files/2024-07/best-practice-guide-data-center-design.pdf#page=36)第 6.4 节、AXIS 和 Xtralis 原厂规格。另查门禁、机柜动环选型资料，未采用接口最大电流或最大带载作正常均值。M01 共用控制 240 W、排水工作 1,000 W 和占时 2% 为明示假设，待分表补证。

## 缺项的处理

证据表中 coverage_h 是该行计算实际使用的时基。设计年、普通周只对相应情景有效。partial_mean_kW 只表示该局部子项。若工况、覆盖期、主机房投运面积、入口电量或 IT 设计容量无法匹配，对应数值列留空。全开点测不能写入平均值列。设备交流适配损耗先在设备边界内计入，外部供配损耗另由 PSD 计入一次。

全站辅助均值、每平方米密度和两个比例可同步核算的独立实测站点为零。M01 的三个占比均为人工情景推算值，不能充当观测。[情景输入](../data/engineering.json)中只有三种部件状态功率引自 C01–C03，台数、同时工作比例及转换效率均为人工假设。不同站点、不同覆盖范围的照明、安防、排水用电不相加。未用 PUE 残差、显热、制冷或 IT 占比反推辅助功率。
