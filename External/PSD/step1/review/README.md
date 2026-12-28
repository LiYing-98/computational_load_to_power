# 供配电 Step 1 独立科研复审索引

版本 v1.0.0，研究日期 2026-12-28。**技术验收通过，等待独立科研审查。** 未推送、未冻结。全部样本为人工或合成数据。

[PDF 报告](../External_PSD_step1_供配电功率建模研究报告.pdf) · [可检索正文](../report.md) · [验收汇总](acceptance.json) · [复现说明](../README.md) · [原执行包](External_PSD_step1_研究执行包.zip)

## 建议核对顺序

| 复审问题 | 主要证据 |
|---|---|
| 站内变压器上游至末端的损耗是否只计一次 | [研究任务书](Codex_External_PSD_step1_研究任务书.md)、[边界](../docs/boundary.md)、[原始参数材料](docs/SOURCES.md)、[核查记录](sources.md) |
| 未知、真实零值和完整性是否区分 | [正式模型](../psd.py)、[调用示例](../example.py)、[四窗输出](../results/run_01/partial.json)、[测试](../tests/) |
| 手算与扰动是否符合两条路径 | [基准、反例及四项变化](../results/anchors_01.json)、[核对代码](../anchors.py) |
| 合成日峰值、损耗及十组情景是否重算 | [输入](../inputs/)、[研究代码](../study.py)、[第 1 批](../results/run_01/)、[第 2 批](../results/run_02/) |
| 是否逐时比较、按时长累计并保留方向 | [情景表](../results/run_01/sensitivity.csv)、[图 1](../figures/inlet.png)、[图 2](../figures/difference.png)、[独立有理数程序](../audit.py) |
| 逐窗及全期是否平衡 | [复算 01](balance_01.json)、[复算 02](balance_02.json) 的 maxima、day、scenarios、windows |
| 规定验收和版本是否一致 | [自检](kit_01.json)、[API](api_01.json)、[双批](study_01.json)、[版本](environment.json)、[执行日志](logs/)、[范围](scope.json) |

原执行包的 13 个成员在本目录按原名展开。[原包清单](SHA256SUMS.txt)列出其余 12 个文件。另有[交付清单](delivery.sha256)，路径均相对 step1，排除清单自身、独立复审 ZIP 和打包后回读记录，避免自引用。ZIP 内含完整研究、输入、脚本、测试、报告及回执。解压后进入 step1 并运行 `python -B -X utf8 verify.py`。

## 执行过程与局限

原包检查、研究程序、本地测试、手算、两批导出、独立核算及正式验收均首次通过，无失败回执或作废批次。PDF 初次排版时部分数学负号缺字，改用字体支持的减号并重新渲染检查，公式与计算文件未变。任务书原件中的指令用于记录原始研究要求，归档中重跑请使用上级 README 的新编号。

基准模型适用于本轮规划假设。科研复审重点为效率边界、简化程度与外部调用规则。未获得现场负载分布、分支计量或模式切换数据，不能给出实测误差或承诺容量。旧 IT 与制冷成果仅只读核对，不参与本轮计算。
