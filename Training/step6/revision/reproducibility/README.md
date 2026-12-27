# 复现、对账与回退

本次以任务包原件和源项目历史缓存离线运行。执行包在仓库外展开，SHA-256 为 `93a639c07565465c8de88ec8a71cb0b83c0f123a3964b2f0a63151f0c545e7b1`。先读入口与正式任务书，再用工作清单限制研究范围。52 项包内校验通过。历史记录作为证据，未重训或改动旧阶段。

## 三种核对

在修订根目录运行，使用未关闭断言的 Python 3.12。依赖版本见[环境清单](environment.json)。本次 pandas 为 3.0.1，使用项目已有环境。指定计算器输出连同可选历史部分与任务包的控制对象逐字段相等。时区使用 America/Denver，制图沿用 Microsoft YaHei。更换字体、操作系统或软件版本可能改变图像字节，必须另记差异。

```powershell
$py = '../../../step4/.venv/Scripts/python.exe'
$kit = '../../../../.runtime/Training_step6_revision_93a639c0/Training_step6_revision'
$env:REVR_KIT = (Resolve-Path -LiteralPath $kit).Path
& $py -B -X utf8 src/verify.py
& $py -B -X utf8 "$kit/tools/check.py" --handoff .
& $py -B -X utf8 src/verify.py full
```

1. 默认检查只依赖标准库和[交付摘要表](files.csv)，逐件核对字节数和 SHA-256。该表排除自身、隐藏目录和本地缓存。手写文稿、预案、设计表、原件授权说明等静态内容也由此核验。
2. 执行包检查目录、试题回执和规划投影，不判断物理计量资格。正式回执见[交付日志](handoff.json)及[情景核验](planning.json)。原版的两项专项退出 1 见[修前总账](../tests/before/summary.json)。保留原响应，不把预期缺陷当作新通过。初始工作树预检退出 1 见[初检](pre_local.json)。
3. full 在 .runtime 下新建时间戳目录，独立进程运行原版和修订版，重建统计及图表，与本次交付比较。无需改变生产入口或正式输出。需保留本机原项目布局、[选用记录](../audit/inputs.csv)指向的历史回读副本、原提交 Git 对象、.runtime/fixed、仓库外任务包和历史本地缓存。不得在冻结目录直接运行会写文件的命令。只有交付文件的环境可做第 1 种核对，另有原任务包可做第 2 种。不能凭公开快照声称原流已复跑。

## 输入和复跑范围

- [工作树保护](../audit/begin.json)记录初始提交、目录外状态摘要和 603 个受保护路径的摘要或缺失状态。初检有 20 个不同、6 个缺件。核实固定提交的每个 Git 对象标识及 SHA-256 后再取 362 件原字节，见[预检](pre_fixed.json)和[末检](end_fixed.json)。回读后还检查全部选用来源、原路径和预案未变。不同工作树的快照有实质变化时比较会停止，防止把换版当作原复现。
- 原始数据不随成果复制。核查来源见[授权说明](../audit/NOTICE.md)、[时钟档案](../audit/timechain_archives.csv)、[调度和测量来源](../audit/timechain_sources.csv)、[积分摘要](../audit/regrid.json)、[训练输入](../results/measurement/coverage.json)和[硬件索引](../audit/transfer_inputs.csv)。为保留原授权说明的相对链接，sources.csv、audit/files.csv 和 NLR_NOTICE.md 分别取自固定 Step6 的 audit/sources.csv、audit/sources/files.csv、audit/NLR_NOTICE.md。它们的定位均相对于原版。这里的 audit/files.csv 是历史来源账，本次交付清单在 reproducibility/files.csv。
- [命令表](replay.csv)的 program 为实际脚本摘要，input_hash 对应[输入集合](input_set.json)，output_hash 为该命令的输出相对路径和复跑 SHA-256 所构成字典的摘要。两种字典都按键排序、UTF-8、保留非 ASCII 文本并使用 Python 默认 JSON 分隔符。逐件记录见[复跑差异](comparison.csv)，各子进程标准输出、错误和退出码位于 logs。标记 $REPO、$FIXED、$OUT、$KIT 表示仓库、固定输入、输出和任务包。
- 公开表复算将执行包控制数仅用于验后比对。额外实现用十进制和原列核论文，以独立区间游标及整数瓦微秒核 295 的三路交集，以非 pandas 的四窗组合和精确求和核小时尺度，再以 Step1 的 598 路实际缓存重切 Step5 时间交集。见[59 条统计对账](../audit/recalc.csv)及[扩展为 94 条的总表](../audit/rechecks.csv)，不能将两者相加。
- 第一次整套复跑后，交叉审阅发现短尾距作业结束时间误按 900 秒。改按真实窗长并要求末六小时内外之和恰等于全体。局部复跑后，在第三个空目录重新执行全套 15 个进程。两次完整运行除时间戳外仅 support.csv 的短尾分组改变。最终 150 件中 142 件逐字节一致，2 件只差 UTC 记录时刻，6 件只差固定根与输出目录别名。对后八件均先严格限定字段才比较其余全部内容。其余研究指标、试题返回及九幅图无差异。
- 运行器先用固定版 base.py 和测试目录布局验原型。独立情景再用修订目录的轻量读取模块单独验证，二者使用相同受保护表。CPU 和节点规划入口在不同进程。主例可执行 `python -B prototype/scenario.py plans/requests/SD.json`。非法请求的非零退出码保留拒答原因。

## 版本与回退

[源文件摘要](changes.csv)、[CPU 差异](../cpu_patch/changes.diff)和[原型差异](../prototype/changes.diff)对应本次副本。CPU 的通用模块和候选表与 Step6 补丁原字节相同。失败及处置见[问题表](../audit/attempts.csv)。停止本轮入口后，指向固定提交的 Step6 原始入口即可回退。若要复核原问题，用新输出目录运行原工具，省略 --revision。原有浮点误报、容器异常和部署缺项随原版恢复。全程未替换历史工作树或生产程序。
