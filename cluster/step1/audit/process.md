# 执行顺序、工作区与纠错记录

## 工作区

在唯一的 `cluster/step1` 执行。用户附件保留原件，另在本阶段 `.runtime/kit/cluster_step1_kit` 隔离解压。先读入口和提示，再核对任务书、契约、证据、探测、样例、表头、检查脚本和数据。无适用的额外 AGENTS 约定。45 个文件与压缩包逐件一致，44 个受 SHA256SUMS 管理。原始执行包仅在本地留存。公开版保留[原验收表](acceptance_original.csv)及[复算说明](../reproducibility/README.md)。

先执行 [自检](preflight.json) 和 [原表探测](probe_before.json)，之后登记 [研究协议](protocol.md) 和 [环境](environment.json)。已知自检对账值，未将这些值写成预测逻辑。业务代码不访问外部验收器和答案。脚本对照和外部检查分别运行。

工作分支 codex/mlenergy-phase6-step8，HEAD 为 fff442288570957431b7394fbb74d5a543d927fd。登记时简短状态含 12,728 条删除、3 条修改、102 条未跟踪，包括新阶段入口。仅记录现状，不还原、提交或清理。原始列表留于 .runtime/work。通过本地发布回读仓库的 git ls-tree -r 核对参考提交 9ae4a85bc26f624dec39d8d776d5924a12532afa，按 Git blob 字节计算核对原文件，310/310 匹配。见[回读摘要](release.json)。

[保护脚本](../reproducibility/protect.py)在建模计算前和全部上游读取后分别以 before、after 执行。上游研究树的 95,667 个文件哈希及路径完全一致，包含原研究目录及明确登记的额外依赖。目录排除清单、1,086 条冻结记录校验与整表摘要见[前](freeze_before.json)、[后](freeze_after.json)。完整本机清单留在 .runtime/work。交付另保留 [1,099 个使用或验证的研究文件](inputs.csv)、[实调来源](live/sources.csv)、[历史来源](history_sources.csv)及前后探测。Git 工作状态在 cluster 外前后一致。解释器、临时目录、常规缓存和版本库元数据不当作研究数据。实调只在本阶段的临时副本写缓存。

## 开发、回归及纠错

1. [第一次运行](run_suite_01.json)在 Windows 创建文件硬链接时发生 WinError 5，未发布结果文件。后续检查因文件缺失同样失败。[原日志](suite_01/logs/batch_cases.json)保留。Windows 改为同目录临时文件写完后原子重命名，保留拒绝覆盖。第二次 [267 条通过](verify_02.json)。最终采用 [suite_03](suite_03/logs/verification.json) 及 [单独复验](verify_03.json)。三次输出写入不同目录，外部检查程序与预期值未变。
2. [首次压力试算](commands/study01.json)在把一台 H2 从组内拆出时，分组加法顺序改变使浮点末位不同，精确等号触发断言。改按协议对 W 用原单位绝差 ≤ 10⁻⁶，台数、卡数和未变的整数 C、R、B 仍精确相等。[复跑](commands/study02.json)与[补齐独立状态样例后的最终运行](commands/study03.json)均通过。
3. 变体检查发现极小负数可能下溢为零、接近参考点的高精度比例可能被舍入命中。文件入口增加十进制回读一致性检查。统一时区解析，拒绝偏移分钟溢出等异常时标。CSV 强制唯一非空时序主键。未知卡状态不再产生有歧义的全量运行瓦数。增加同一部署键冲突特征检查。
4. 实调适配器把服务、部署、卡位按结构化值绑定，避免连字符造成的重名。对等值的冻结特征沿用原始数字表示。保留 [4 次缓存变体](live/cache_probes.json)、[模型调用复核](live/verification.json)、[最终日实调](commands/day_live02.json)。旧版命令日志与最终研究结果分开。
5. [45 个标准库单测](commands/unittest02.json)、[256 组随机交叉核算](random.json)、[63 个单条进程与批量及内存逐字段回查](three.csv)、[干净目录复建](rebuild.json)、[独立科研复核](scientific_review.md)单独留存。核心程序的数值一致性、场景的可计算性和现场精度分开判断。D05 需要独立实测才可解除。

`audit/commands/` 保存主命令、退出码及输出。包内运行器的命令以隔离解压目录为起点，主程序以本阶段为起点，模型工件回放另用独立进程。公开日志中以 <repo> 代替本机仓库路径，其余内容与本地一致。前后扫描分别使用 `python -B -X utf8 reproducibility/protect.py before` 和 `python -B -X utf8 reproducibility/protect.py after`，两者会拒绝覆盖已有基线。日常复核请使用[离线入口](../reproducibility/README.md)。
