# 版本、研究边界与先后顺序

## 划定历史基线

依据执行包 [输入清单对应结果](versions.csv) 中的 35 个对象，固定到 [提交 109def48](https://github.com/LiYing-98/computational_load_to_power/tree/109def48e2e59bc60dfc8ef0436b5484fecfddc2)。本机研究工作区的实际分支为 `codex/mlenergy-phase6-step8`，HEAD 为 `fff442288570957431b7394fbb74d5a543d927fd`，与指定发布快照分开核查。开始时 Step5 为空，范围外已有 12,728 条删除、3 条改动、115,883 条未跟踪状态。见 [起点](start.json)、[计算前复测](begin.json) 和 [结束读回](end.json)。未检出替换、清理、暂存、提交或推送历史对象。读取本地项目指引并检查了工作区和研究路径的祖先目录，未找到另行适用的 AGENTS.md。项目总导读的在线推理口径只作背景。

执行包文件名为 Training_step5_研究执行包.zip，SHA-256 见 start.json。检查路径后先暂存解析入口，读到 START_HERE 的仓库外要求后，已将本轮独立解压目录移至工作区根的 `.runtime/Training_step5_kit_0b228f71/Training_step5`。原 ZIP 和既有工作树均只读。正式任务书 Markdown、任务表、FIELD_GUIDE、模板说明、题包和检查程序为核查对象，Word 为同题归档版。附图只作历史对账，不用于新预测。

本地首检 30 项 PUBLIC、4 项 LOCAL_VARIANT、1 项 DIFFERENT，预检按设计返回 REVIEW。逐项对比发现差异只在 CPU 调研导读、训练第二阶段调研和 Z12 的发布说明或上游链接、X09 许可说明、72 条本机成员编号及 69 条轨迹摘要。许可采用明确原包条款。未拿本地非公开定位键作解释变量。由历史发布回读目录取固定副本，逐项按字节数、SHA-256 和 Git 树对象号复核，写入本轮私有缓存后重新预检 35/35 PUBLIC。可比性结论见 [差异逐项记录](differences.csv) 和 [固定版预检](preflight_fixed.json)。旧目录一律不回写。

## 继承与不继承

| 资料 | 本轮采用的事实或规则 | 使用边界 |
|---|---|---|
| Training/step1、step2 主报告，step2/nlr、src/nlr.py | 同一来源的原始运行、物理代号、双顶层累计能量、四卡同窗、首尾和掩码 | 不把派生、重采样、同一作业各主机当作独立作业 |
| Training/step2/revision 的 Z12 | 重用主机按代号配对，逐机极差与跨作业均值极差含义不同 | 同代号缺资产、角色、独占和固件证明 |
| Training/step4 作业、时钟与第二次修订主报告及验收 | 继承负责人冻结决定，第二次修订优先。沿用路线 B、严格历史和缺参不补零原则 | 不套用 GPU 历史代表选择或预测误差。未重拟合 GPU、时长、整机或设施项 |
| CPU/step3 的 README、硬件清单与审计 | 7 项硬件档案，10 个原调研入口。TPB 双路 6426Y 仅参考，BW1/2 双路 8558 有研究级链接，BW2 单列深度空闲禁用。Kestrel 是平台级双路 EPYC 9554，4 张 H100。见 [硬件表](external/hardware.csv) | 原表 CPU 型号、实装路数、支持路数和候选型号分列。ML.ENERGY H100 的特定 RAPL 代理及 B200 缺项、WattGPU+ 零值均不能补作训练参数。10 入口的已验证完整封装运行数均为 0 |
| Node/step4 决策与 revision 报告 | 同域同机空闲加增量需要真实配对。旧推理 495 窗、三会话的局部及迁移差异提示复用风险 | 不把推理常数、迁移误差或每颗空闲值放入训练估计。未新增在线推理试验 |
| Node/step5、step6 导读和 cluster/step1/evidence | 同物理服务器共享量只计一次，保留已知小计和未知，防止已有非 GPU 合计与 CPU 重算 | 不追加功率到现有节点、集群或预测程序。未把程序验算当训练实测 |

## 先后顺序

[初始预案](protocol.md) 和 [登记时间](registration.json) 先于本轮分折和定量分析。先检查所有作业和各次图面及两张专题图，再落 [读图记录](reading.md) 与 [当时图件摘要](plots_before_statistics.json)。[首轮探索](exploratory.md) 用于分钟节律与高位主机追溯。[锁定预测](forecast_lock.json) 在新评分之前保存。[评分后诊断](supplement.md) 与 [短周期核算](shortcycle.md) 明示发生在评分后，均不改变入选、估计、阈值或服务顺序。重放读取原登记，不伪造新的事前登记。所有分析是已有数据上的回顾开发验证。

## 全部旧数据的只读边界

[历史保护清单](../reproducibility/protected.csv) 覆盖前阶段继承清单、第二次修订正式及公开发布对象、执行包各项、指定输入、NLR 压缩包和全部 598 个对齐缓存，以及 X09 和硬件资料。另见 [两份补充论文](external/other_protected.csv)。校验依据为实际读取的输入、保护清单内容哈希及 Step5 外的 Git 状态指纹。该检查不声称对盘上所有无关文件做全盘字节审计。
