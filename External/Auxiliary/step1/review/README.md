# 辅助系统功率模型独立科研复审索引

研究交付 v1.0.0，2026-12-28。**建议固定均值优先，不内置面积系数。技术验收通过，待独立科研审查。**

[研究报告 PDF](../External_Auxiliary_step1_辅助系统功率建模研究报告.pdf) · [报告正文](../report.md) · [验收汇总](acceptance.json) · [复现命令](../README.md) · [任务书](kit/Codex_External_Auxiliary_step1_研究任务书.md) · [原始执行包](External_Auxiliary_step1_研究执行包.zip)

| 建议复审问题 | 核查路径 |
|---|---|
| 证据能否支持固定功率、迁移 q 或判断实际 IT 相关性 | [检索与限制](search.md)、[17 行证据](../data/evidence.csv)、[8 行参数](../data/parameters.csv) |
| 站点、部件及人工假设是否分开 | [原值与假设](../data/engineering.json)、[工程核算](../estimate.py)、[计算结果](../results/engineering_02.json) |
| 固定优先、显式零、缺项是否保持 | [核心](../auxiliary.py)、[示例](../example.py)、[单元测试](../tests/)、[API 回执](api_02.json) |
| 实际 PSD 源码是否一致、只送入五列 | [兼容核查器](kit/check_psd.py)、[原始回执](psd_02.json)、[范围核对](scope.json) |
| 是否把分时列误加到固定值，日总与峰值是否分开 | [研究程序](../study.py)、[逐窗](../results/run_03/windows.csv)、[汇总](../results/run_03/summary.csv)、[曲线](../figures/profile.png) |
| 负荷率分母及两种占比是否正确 | [原始输入](../inputs/load.csv)、[结果](../results/run_03/load.csv)、[图](../figures/load.png) |
| 逐窗复算、峰值并列与可重复性 | [随包双跑验收](study_02.json)、[独立核算源码](../audit.py)、[核算 03](audit_03.json)、[核算 04](audit_04.json)、[回归测试](../tests/test_study.py) |

## 批次及过程

- [自检](kit_01.json)只验证原包。两个正式结果批次为 [03](../results/run_03/) 和 [04](../results/run_04/)，程序、输入、核算器与全套 Python 源码指纹一致。各自从原始数据读取，不读其他批次。
- 首轮 01、02 同样通过。[首轮回执](study_01.json)与所有过程保留。首轮运行期间另行编写 audit.py，早期工程算例日志也曾记录绘图程序中间版本。这两个脚本均未参与标准出表。研究脚本与核心未变。全套源码定稿后重验，四批对应三表逐字节一致。没有失败回执或待修正的技术项。
- [运行日志](logs/)列出命令、进程、起止时间、退出码、标准输出与错误输出。<STEP> 为工作目录，<KIT> 为独立解压目录，内容与 review/kit 相同，<ROOT> 为仓库根目录。[版本记录](environment.json)含摘要。验收器生成的绝对项目路径保留在原始回执内。
- [交付清单](delivery.sha256)按 step1 相对路径逐文件校验，排除自身、复审 ZIP 和打包后回执，防止自引用。复审 ZIP 包括该清单、原包、正文、脚本、结果及验收记录，未含其他研究目录。独立环境运行 verify.py，需复查真实 PSD 时另传冻结文件。复审材料中的旧阶段相对链接需在完整仓库内打开。

本次仅做辅助系统正常运行等效估算及对 PSD 的只读检查，不涉及全链预测、上游模型修改、上传或冻结。
