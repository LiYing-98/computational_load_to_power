# v2.1.1 二次专项修正验收记录

[验收矩阵](验收矩阵.csv)保留执行包的全部 24 项，23 项通过，1 项待上游。D01 通过表示证据等级已区分。**设备和场站实测精度仍未验证。** J03 缺少可追溯的 2025 年完整输入，本轮不计算实际年度业务覆盖率。

## 四项分别判断

| 类别 | 结论 | 主要依据 |
|---|---|---|
| 程序 | 规定控制和接口检查通过，可交续6离线调用 | [候选 36 组](runs/02/new/checks.json)、[22 组边界检查](runs/02/edges/summary.json)、[专项独立对照](runs/02/arithmetic/summary.json) |
| 合成年 | 指定无动作 B、C 四条全年均通过 | [年度结果](runs/02/annual.csv)、[12 表原字段核对](runs/02/year_compare.json)、[独立热量误差](runs/02/audit/errors.csv) |
| 真实业务 | 待上游，不能由合成年替代 | [数据盘点](runs/02/business/inventory.json)、[缺项与后续命令](handoff/business.md) |
| 现场能力与精度 | 未验证 | 未获得独立同型设备净显冷、整机电表、运行状态、同期机房实测及真实站点留出时序 |

## 执行批次与版本保全

- [初始验包与旧版复现](runs/01/baseline_log.json)保留 14 项执行包校验、12 项指定基线校验和原版 24 组实际结果。首次运行于 CPython 3.12.14，系统时区 +08:00。随包旧版记录由另一平台和 Python 补丁版本生成，比较其 results 数值、状态及事件，未要求环境描述文本相同。无同口径差异。
- [发布树核对](runs/01/version.json)只读比较 819a7c4 指定子树与本地 revision。1400 个本地文件的 Git 对象均相符。远端另有 test.txt，不属于研究输入。[现场保全](preservation.json)在开始和完成计算后核对本地 HEAD、分支、索引、修订范围外状态记录及旧制冷、机外 IT、PSD、辅助、JointPower、Workload 目录的路径和文件 SHA-256 合并摘要。未改动原有未提交成果。
- [第二轮](runs/02/summary.json)是正文采用的最终模型证据。[第三轮](runs/03/summary.json)在空的新目录独立重建。两轮对照 286 份数据文件，包括四条年度轨迹、重启、逐步和分钟试验、独立算术、联合回放以及接口示例，内容全部匹配。两图也完全一致。[对照记录](runs/repeated.json)和各轮 tables_sha256.json 采用解压后数据校验 .gz，归档 SHA256SUMS.txt 校验原始字节。不同轮次是重复计算，不是额外独立年度或实测样本。
- 包内检查脚本未改动。生产路径不导入测试或参考答案。候选原生步验收点的 first_out_s 为相对于该子段的时刻，旧程序中相对整个调用窗的子段时间改由 window_first_out_s 提供。顶层 first_out_s 仍相对调用窗。原小时及刻钟越带定位通过复验。

## 首差、诊断和失败记录

| 位置 | 原因与处理 | 核验 |
|---|---|---|
| [旧版容量反例](runs/02/old/fixed_T_400_0.0.json) | 第 2 分钟独立上限不足退出，两版均转 DX。第 3 分钟新锁阻止无余量重入，旧版返回 FC | [原生步](runs/02/native_checked/new/)及[敏感性](runs/02/arithmetic/reentry.csv) |
| [旧版 614 kW](runs/02/old/fixed_150_614_5s.json) | 后窗第 5 秒原值负荷 607.261444、请求 615.983666、FC 能力 613.109046 kW 热，旧程序停止。新程序实际供冷 443.32315 kW 热并继续积分 | [修正后](runs/02/new/fixed_150_614_5s.json) |
| [初次边界试验](runs/01/edges_dev01/summary.json) | 整数直传与 CSV 浮点输入使部分步 hold 序列化不同，导致检查值不一致。用同型输入定位后恢复原测试输入。生产入口先校验再统一浮点表示 | [修正摘要](runs/01/development/version_change.json)及[最终全状态](runs/02/edges/summary.json) |
| [初次独立核对](runs/01/arithmetic/summary.json) | 补测脚本复用了前一策略配置，导致非活动策略也写入默认值。首差为首分钟的 uid 与校验值，模型未改。改为每例独立复制原配置 | 旧 native 目录保留，按 [native_checked](runs/02/native_checked/) 与[首差明细](runs/02/arithmetic/detail.json)判断 |
| [汇总程序首次检查](runs/02/commands/summarize.json) | 汇总脚本误用压缩文件摘要核对解压内容摘要。已按记录口径解压后比对，不改变原轨迹 | [更正后](runs/02/commands/summarize_fixed.json)与[独立重放](runs/03/commands/summarize.json) |

**切换工具电量字段的口径。** 随包 check_cases.py 中第一小时切换按前 60 项计算，但 first60_kWh 在 62 项序列上使用 seq[:-1]，实际包含第 61 分钟。保留随包原值，报告采用 [reckon211.py](tests/reckon211.py) 按前 60 项与末两项分别积分，并与 5 秒原生步对账。原工具的模式、切换和保护验收不受该电量字段影响。

## 容差与限制

临界判断和计数精确。连续量要求绝对差不超过 10⁻⁶ 或相对差不超过 10⁻⁹。供冷后的热残差按实有时长计算，绝对阈值 10⁻⁶ kJ，或与 max(1 kJ, Σ[(|Qload|+|Qact|)Δt]) 的比不超过 10⁻⁹。数值非零首差与验收失败分开报告。年度独立程序重建驱动时出现浮点舍入量级的差异，旧年度 12 表与候选原字段比较未出现任何数值差异。步长细化另见[同条件差值](runs/02/arithmetic/fine_minus_main.csv)。

本轮未执行生产站级替换、PSD 全站计量或业务重排。实际输入到位后，先确认时间和物理边界，再使用 [coverage211.py](tests/coverage211.py) 复核。审查前保留候选状态，不能将本轮的 0.005 设为经现场验证的控制定值。
