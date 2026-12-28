# 参数原文核查记录

核查日期 2026-12-28。以下数值由本次查阅厂商公开原文核对。原摘录保存在 [docs/SOURCES.md](docs/SOURCES.md)，没有修改。研究只使用任务书配置的两项路径效率。

| 原件及位置 | 本次核对结果 | 模型解释 |
|---|---|---|
| 维谛技术[《运营商全直流供电方案》](https://www.vertiv.com/48d6bb/globalassets/documents/white-papers/vertiv_operators_full_dc_power_solutions_white_paper_339754_0.pdf#page=4)，印刷第 3 页图 5 与第 4 页表 1，PDF 第 4、5 页 | 变压器、UPS、IT 整流、主板变换显示 99%、96%、95%、94%，原表总值 84.8%。显示值乘积 84.87072%。差异成因无法从显示精度确定。 | 仅前两级乘积为 95.04%，不含单列线路分摊。后两级已在 IT 交流计量点之内。 |
| 施耐德电气 [Galaxy VL 技术规格](https://productinfo.se.com/galaxyvl_iec/990-91377_galaxy-vl-technical-specifications-for-iec/English/#page=19)，990-91377K-001 第 19–20 页 | 500 kW、400 V、正常模式的 25%、50%、75%、100% 负载率分别对应 96.6%、97.1%、96.9%、96.6%。 | 只使用正常模式对照量级，ECO 与电池模式未混用。 |
| 施耐德电气 [Trihal 2018 产品目录](https://download.se.com/files?p_Doc_Ref=NRJED315663EN&p_File_Name=Trihal+Catalog_NRJED315663EN_030418.pdf&p_enDocType=Catalog#page=69)，第 69 页 NX1/SCB13 | 1000 kVA 型号空载 1275 W，120 ℃ 负载损耗 7315 W，换算为 1.275 和 7.315 kW。 | 仅说明存在固定损耗，不能据此推定整站全年效率。 |

本地只读查阅制冷 v1.0.2 [报告](../../../Cooling/step1/revision/review/v102/report.md)第 25–29 行及[接口](../../../Cooling/step1/revision/API.md)第 74–78 行。计量口径与[上游版本](https://github.com/LiYing-98/computational_load_to_power/tree/466652b3e2d18ebb42453099a380461c6457c90d/External/Cooling/step1/revision/)所列边界一致。全站输入只用 I、C、A 三项，不引入上游小计。

0.99 × 0.97 × 0.99 = 0.950697，0.99 × 0.99 = 0.9801。末级 0.99 是解释量级的假定。未在同一场站识别这些分项，不作现场最优参数判断。
