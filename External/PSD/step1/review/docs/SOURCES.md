# External_PSD_step1 供配电效率参数依据

**本阶段采用两条等效供电路径。** `eta_IT = 0.95` 和 `eta_nonIT = 0.98` 是可修改的规划情景值。前者覆盖供电入口至 IT 设备交流输入端，后者覆盖供电入口至未经过 UPS 的制冷及辅助设备电输入端。两者均包含相应的上游损耗分摊，不能再叠加一遍变压器、UPS 或线路损耗。

## 1. 项目计量边界

按本轮决定，PSD 独立接收 `it_kW`、`cooling_kW` 和 `other_aux_kW`。负荷齐全时同时输出 `center_kW` 与 `supply_loss_kW`，前者已包含后者。辅助设备自身用电留待单独建模。以下项目资料仅用于确认字段和边界，本阶段不调用上游模型。

- [原制冷研究报告“适用范围”](https://github.com/LiYing-98/computational_load_to_power/blob/466652b3e2d18ebb42453099a380461c6457c90d/External/Cooling/step1/revision/review/v102/report.md#L25-L29)说明服务器电源和机内风机损耗已计入 IT，空调风机用电已计入制冷。机房显热不能直接作为辅助电功率。
- [原制冷接口“输入、缺项与外部连接”](https://github.com/LiYing-98/computational_load_to_power/blob/466652b3e2d18ebb42453099a380461c6457c90d/External/Cooling/step1/revision/API.md#L74-L78)说明完整 IT 的交流输入边界及制冷用电字段。原 IT 与制冷小计只供对账，不再作为额外负荷。

## 2. 能从公开资料中确认什么

| 资料与查阅位置 | 可核对的数据 | 使用限制 |
|---|---|---|
| 维谛技术[《运营商全直流供电方案》](https://www.vertiv.com/48d6bb/globalassets/documents/white-papers/vertiv_operators_full_dc_power_solutions_white_paper_339754_0.pdf#page=4)，正文第 3 页图 5、第 4 页表 1 | 传统交流 UPS 示例中，变压器、UPS、IT 设备整流器、主板 DC/DC 分别列为 99%、96%、95%、94%，表列全链路 84.8% | 终点在主板变换器输出端。后两级位于本项目 IT 计量边界以内 |
| 施耐德电气 [Galaxy VL UPS 技术手册](https://productinfo.se.com/galaxyvl_iec/990-91377_galaxy-vl-technical-specifications-for-iec/English/#page=19)，990-91377K-001，第 19—20 页效率表 | 500 kW 机型、400 V、正常运行，25%、50%、75%、100% 负载率的效率依次为 96.6%、97.1%、96.9%、96.6% | 仅为特定设备在指定条件下的效率。不能混用 ECO 模式，也不代表整条支路效率 |
| 施耐德电气 [Trihal 产品目录](https://download.se.com/files?p_Doc_Ref=NRJED315663EN&p_File_Name=Trihal+Catalog_NRJED315663EN_030418.pdf&p_enDocType=Catalog#page=69)，第 69 页 NX1/SCB13 系列电气参数表 | 1000 kVA 规格列出空载损耗 1.275 kW、120℃ 额定负载损耗 7.315 kW | 提示空载损耗和负载条件的影响。单台铭牌数据不能直接确定现场全年综合效率 |

## 3. 为什么选取 95% 和 98%

按维谛表内四个显示值连乘，得到 84.87072%，与其表列 84.8% 有小差异。保留原表和复算值，两者都包含服务器内部变换。只取前两级得到 99% × 96% = 95.04%，未单列外部配电损耗。将 84.8% 用于已有的 IT 交流输入会重复计量。

为了说明默认值的量级，可假设变压器、正常运行 UPS、其余配电环节分别为 99%、97%、99%。则 IT 路径约为 95.07%，不经过 UPS 的路径约为 98.01%。其中其余配电环节的 99% 为说明性假设，三项组合未经同一现场标定。计算时直接使用 0.95 和 0.98，不按这些示例逐级计算或拟合负载曲线。

**解释限制。** 固定效率模型把损耗近似为负荷的固定比例，不能刻画持续带电时的空载损耗。参数敏感性说明输入假设对结果的影响，不能用来证明现场预测精度。
