初次 C/D 四次计算返回 0。进程核对误把 Windows 虚拟环境启动器 PID 当成解释器 PID，首个 C 为 37556 与 12036，均从 0 秒开始。现分开保留两个 PID，按断点时标和前缀建立进程链，重跑四次。旧进程回执见 logs/history。

## 本轮实算与复验

以下路径按 revision 工作目录解释。日志中的 ROOT 表示完整项目根。具体次数、传参、版本、退出状态、进程和用时见 logs 及 audit/processes。以下分批命令用于记录本轮执行方式，不能在已有正式输出的目录重复起算。另行复跑按 README 的 review/replicate.py 使用新路径。

~~~powershell
python -B -X utf8 tests/runner.py
python -B -X utf8 tests/series.py short cross B
python -B -X utf8 tests/series.py state
python -B -X utf8 tests/queue_a.py
python -B -X utf8 tests/annual.py watch
python -I -S -B -X utf8 tests/judge.py
~~~

- 原发布快照逐件核对 834 个文件。Step1 的 SHA256、独立复算和 target 比较记录在 logs/jp132_*。Step2 输入按 A～D 分别由原 check_inputs.py 复审。原版压力、绑定、站点、追溯与验收问题在隔离目录复演，结果目录保留原脚本摘要。
- 短程 C、D 各两条，B、A 分别六条。A 的重启切点为 15,724,800 秒，B 为 5,097,600 和 5,184,000 秒。annual.py 按出现的进程回执逐轨调用 verify.py，另对 A、B、C 总计 14 条跑原 check_results.py。D 由业务原件和实际时间切片单独核查。原包 check_runs.py 的完整核验见 logs/kit_full.json。
- 既有 49 份原程序和 40 份关联源文件另与本轮源码对照。登记步骤见 contracts/parameters.md。进程命令的 Python 版本及源文件摘要绑定到脚本，业务、设备、设施、缺项、查询、恢复与负例由各自专用复核器检查。测试脚本增补后更新源码登记并重复守卫。关闭断言不可作为验收环境。
- audit/plan.csv 在计算前沿用任务书的 64 项计划。各专项按其各自用例 ID 执行。逐例预期和来源在汇总时合并到 audit/test_plan.json，随后锁定再对照每条回执。未把汇总整理时间当成事前预注册。对不适用的数值误差、位置等保留空值。拒绝以对应阶段、错误类型或约定原因判断，父测试进程成功退出与被测命令拒绝分别保留。
- 实验、归档、解包和独立验算为不同命令。review/replicate.py 的另建路径已抽测 C 额定和 D 兼容，完整 16 轨本轮按上述分批方式生成。正式包外复核含解包后 30 条命令，精确退出状态和用时查 review/offline_receipt.json。

## 问题及修复记录

1. 设施探针的共享嵌套测试数据和旧初态干扰、控制步数口径与预期报错匹配，见 audit/site/initial_failure.json、logs/history/site_fields_* 和 contracts/site.md。隔离后重跑并按分项复验。
2. 复合改参测试原预期仍按 13 卡触限。改用 keep 后训练卡低于 650 W，实际为 8 卡。按源功率重建独立预期，同一输入重复计算。初版证据见 audit/core/first_combined.json 和 logs/history/core_one_*。
3. 额外 C 恢复试验与冻结 Step1 切点不一致时有 294 段和 297 段，不能按行硬比。增算同切点副本 step1align，包含第 86,391、86,413、172,799 秒等位置。297 段与原函数逐段入口最大绝对误差为零。原年度额外恢复试验另保留，见 audit/state/proof.json。
4. 首次执行故障注入时追溯文件尚未生成，出现 FileNotFoundError，未算作有效拒绝。补齐真实轨迹查询后重跑全部 25 项，损坏测试按指定原因返回非零，恢复后重验。历史路径已脱敏。
5. README 的 CLI 起点初写为整数文本 0，实际 CLI 要求 ISO 时标，见 logs/smoke_cli_initial_query.json。已修正示例并实跑全部五个命令。记录命令输出时，旧日志标准化过程把嵌套 JSON 引号的反斜线误改为路径分隔符，已拆分路径与诊断文本处理，重跑查询。首刻钟含 450 秒暂停点，断点前后各返回 450 秒，修正复核器对单段 900 秒的错误假设。另修复汇总器内部旧版回执变量和计划变量重名问题。以上未变更物理结果。
6. 包内预检回执仅说明预检时样本可移植。最终以包外 SHA256SUMS.txt、receipt.json、offline_receipt.json 为准。修订期间无业务重生成、模型重拟合、原件覆盖、发布或冻结。
7. 第一次正式解包的实调回读通过，随后完整离线命令中断。原断点检查脚本在导入时直接读取第一个命令行参数，带 --record 或 --state 调用未暴露，无参数独立复验抛出 IndexError。已在 tests/compare.py 加载原脚本时传入解包目录并恢复调用者参数，扩充快速检查，保留初次失败索引 audit/delivery/first_attempt.json。修改仅作用于复核入口。
