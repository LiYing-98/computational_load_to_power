# External Cooling Step2 独立科研审查索引

研究稿 v2.0.0。程序与合成年验证通过，设备精度及真实场站适用性待验证。本次提供科研审查材料，尚未冻结。

[正式任务书](kit/Codex_External_Cooling_step2_研究任务书.md) · [研究报告](../report.md) · [报告 PDF](../report.pdf) · [分项验收](../acceptance.md) · [续6调用接口](../API.md) · [完整复审包](../External_Cooling_step2_review_v2.0.0.zip)

| 复审核查项 | 可追溯证据 |
|---|---|
| 物理假设与适用域、K 与 a 的证据等级 | [参数说明](../evidence.md)、[证据台账](../data/evidence.csv)、[机房与设备参数](../data/year_2026_01/annual_case.json) |
| 完整 IT 输入、被动散热与主动移热的边界 | [配置和参数](../settings2.py)、[双工况程序](../cooling2.py)、[冬夜及缺口样本](boundaries.json) |
| 两策略同源对照、保护与气象缺口 | [固定温度](../results/fixed/summary.json)、[能力切换](../results/capacity/summary.json)、[42 个分歧小时](different_hours.csv)、[K 为 60 的保护事件](K60_protections.csv) |
| 结论对参数的敏感性 | [14 组情景](../results/sensitivity/cases.csv)、[冬季、过渡季及夏季压力试验](../results/seasons/summary.csv) |
| 年度 5 秒独立复算、热闭合及断点复现 | [独立实现](../independent.py)、[固定核验](fixed_audit.json)、[能力核验](capacity_audit.json)、[季节核验](seasonal_audit.json)、[跨日跨月恢复](restarts/) |
| 版本继承和续6实际调用边界 | [历史对照](../legacy.md)、[新版 DX 回归](dx_01/repeat_02/summary.json)、[续6暖天对账](r1b.csv)、[调用示例](../demo.py) |

## 复算与发布说明

按[运行清单](runs.md)和[复现命令](../README.md)复核。下载复审包后进入 step2 目录，执行 `python -B -X utf8 verify_delivery.py` 即可核对[清单](SHA256SUMS.txt)与验收记录。重新执行历史模型回放和续6对账时，还需按版本取得对应上游目录。

研究报告和初始交付说明保留本地研究完成时的状态。公开副本将 [final_run.json](final_run.json) 失败堆栈中的两处本机目录改为相对路径，保留失败原因和复验结果。本目录补充发布索引及 Git 换行保护规则，并同步更新校验清单与压缩包。模型、输入、原始执行包、实验数值和验收判定均未更改。仓库原有的 test.txt 未纳入研究文件清单。
