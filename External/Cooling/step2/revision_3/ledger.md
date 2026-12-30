# v2.1.2 执行台账

先保全版本与复现旧行为，再改程序。预期见 [20 项测试计划](plan.csv) 及随包定量反例。连续量按绝对 1e-6 或相对 1e-9，热量按任务书的热流尺度，控制分支和计数严格相等。保留失败轮次，源码变化后以新批次重算。实测和业务年另列。

## 实际执行与证据索引

- 先解压并检查 [START_HERE](kit/External_Cooling_step2_v2.1.2_三次专项修正执行包/START_HERE.md)、正式任务书正文、细则及工具，建立 plan.csv 和原模板。随包清单 15/15、两版指定锚点 10/10 一致。运行环境 CPython 3.12.14，使用 -B -X utf8，各轮独立解释器。旧项目工作区只读，未切换分支。
- [原始状态](runs/snapshot/state.json)记录原有工作区及四组文件综合 SHA-256。tests/protect.py 先行记录，使用前两次已回读的 Git 树逐文件检查。对照版与 v2.1.0 来源分别参见 [revision_2](runs/snapshot/revision_2.json)、[revision](runs/snapshot/revision.json)。未从未提交的当前分支猜测模型版本。
- [before](runs/before/summary.json)和[独立旧版 control](runs/control/summary.json)以各自新目录复现限制，旧参数组和 36 项结果相同。[开发首轮](runs/first/summary.json)通过包测，仍需迁移历史测试和定向试验。
- [正式首轮](runs/candidate2/summary.json)绑定最终九份源码、配置与资产。正式目录为 directed、confirm、history_02、joint_05、reckon2、year、winter、annual_logs、annual_audit。旧程序与现程序改动见 [model.diff](reports/model.diff)。本轮全部输入、候选源码和旧测试都在不同路径。
- [独立复验](runs/preflight.json)核对上述摘要、两轮 555 次定向调用的 9 份 JSON 和解压后完整轨迹。H02 只引用已经完成的首轮和独立检查，正式 release 在矩阵完成后另起新批次。未改变旧测试与随包工具。

## 首差和纠正

| 证据 | 定位 | 纠正及复验 |
|---|---|---|
| [历史首次边界](runs/history_01/edges/summary.json) | 两种策略各三组出现 diagnostics 缺键。step 返回诊断，导出窗行过滤了诊断，batch 未补传 | batch 恢复同一诊断。文件端使用独立 JSON。保留原断言，22 组全过。补严禁用配置拼写、停机台数和温度绝对下限，FC 初始偏好不能跳过正常进入。初版源码及首批年度在 runs/development 原样留档，修正后完整重算。 |
| [定向第 133 次调用](runs/pilot/trace.jsonl.gz) | H=1、请求 300、外温 18.565842800258956℃，按截短十进制 67.6566 算出的热能力为 299.9999999999999，独立检查误期望 DX。生产按输入相乘 K 为 67.65660000000001，等号成立，实际 FC | 保留[原检查](runs/pilot/test_original.py.txt)，独立预期直接从 ε、密度、比热和总风量推算，未放宽等号，见 [阈值](runs/directed/thresholds.json)。原程序此处无修改。 |
| [断点试验](runs/joint_01/summary.json)及[文件试验](runs/joint_02/summary.json) | 缺少断点的报错先由时钟检查触发，原测试只匹配 state。其次 JSON 温域数组与内存元组直接比较失败 | 核对原时钟拒绝消息，统一 JSON 结构后仍逐值核对。joint_03、04 是局部检查，joint_05 完整重跑。 |
| [独立留出](runs/reckon2/summary.json) | 临时故障副本能分别触发四个目标首差 | 仅保留故障摘要、首差与恢复结果，正式程序与最终首轮相同。 |

## 工作区并行改动

[中途全仓检查](runs/after/state.json)发现对比原始状态多 27 条工作区记录，原始全仓相等断言失败。初次只留了状态计数与摘要，无法从之后持续变化的文件列表确定中途那 27 条的逐项构成。[中途排查](runs/changed.json)中近期新增候选都落在另一研究目录 step8/revision，按最终可见文件反推中间列表未获精确匹配，保留排查脚本 tests/explain_status.py 作为失败尝试，不用于验收。

[末次专项核验](preservation.json)重新读取完整状态。仅剔除当时 step8/revision 下新出现的 60 条未跟踪记录后，剩余原始状态字节摘要精确等于开工前，分支、HEAD、索引一致。前、中、末三次对 External（本目录除外）、JointPower、Workload、cluster 的 21,394 个原有文件按路径和 SHA-256 核对一致。V01 据此确认原制冷与上游目录保全。没有修改并行目录，不主张其他项目始终静止。工作区取证依赖当时原机环境，异机复核以留存记录和锁定提交为准。

## 未验证范围

年度与联合输入为指定合成试验。未获得同站同期真实全年业务、同步 AC 电表和可校准的设备低温运行曲线。现场精度、真实业务覆盖率及整站计量仍待验证。

## 交付前第二人逐项复核

另一复核者逐行检查 20 个 ID、引用文件与报告数值。12 表旧字段按字符串复查一致，逐小时变化及温区、留出试验、计量和历史映射均与正文相符。发现矩阵中的三个复跑目录名前缀不满足脚本约束，已分别改为 history_review、joint_review、reckon_review。第 3 节的固定策略表已明确写出 17℃ 的共同初态与原八步序号，重新排印并核对 8 页 PDF。初稿不作为交付依据。正式检查另行执行，避免用矩阵自证最终结果。

针对 S06 的半步字面条件，另在 2.5 秒精确修改电上限。两种策略的 FC 与 DX 各可供 350 和 356.097013 kW，均改选 DX 一次。剩余半步拆成两段 1.25 秒后状态相同，两次独立进程的完整 JSON 逐字节相同。主报告第 4 节的 2+3 秒例用于补充不等切分。
