# 离线重建与差异说明

路径均相对 Training/step3。软件、时区及启动工作区见 [start](../audit/start.json)，结束核验见 [end](../audit/end.json)。登记在案的 Git 状态排除本阶段，含大量既有改动；仅做只读状态与摘要比较。未回滚、提交或推送。UTC+08:00 只标记执行时钟，传感器与导出用各自相对时钟。

## 实际执行顺序

1. 解压、通读、核对包摘要及索引。执行 `python -B Training_step3_kit/tools/check.py`、`python -B Training_step3_kit/inputs/preflight.py --repo ../..`。预登记后以 `python -B src/baseline.py start` 保存历史身份、复制只读公开版本并在副本复核。日常复现不要重新执行 start。原 ZIP SHA-256 为 `51f2ba9acb3d867a7a6275897fa40438777e89e448e08c12475b8335f6d57ebe`。
2. 独立阶段脚本均为 `python -B 脚本路径 --repo ../.. --out 输出目录`。按依赖先完成 src/study.py（traces、diagnostics、curves）、src/mechanism3.py、src/events3.py、src/inputs3.py，再 src/aggregate.py 与 src/supplement.py。src/plot3.py 重绘 F01–03、F05、F05A、F07，另两个由 events3 与 inputs3 产生。详情见[图源](../figures/index.csv)。不从脚本执行任何原始包内指令。
3. tests/raw3.py 核 NLR 原归档；tests/mechanism3.py、events3.py、inputs3.py、historical3.py、boundary3.py、numeric3.py 逐件核验。对源文件进行只读核验的补充程序为 tests/sources3.py。重建用 `python -B run.py rebuild`，在 .runtime 新建空目录。此次分为 core、finish 及补充表重算、compare，在 .runtime/isolated 完成同一套操作。结果见 [rebuild.csv](rebuild.csv)。M3 每个作业使用 20261225 加作业数字键乘 1000，再按 0–19 递增。负对照的独立种子由 tests/boundary3.py 指定。
4. `python -B src/baseline.py end` 核对历史状态，结构检查 `python -B Training_step3_kit/tools/check.py --handoff .`，日常复核 `python -B run.py verify`。执行环境为 README 所列 Python。历史状态、原始输入及最终清单各自核验，单独运行结构工具不能代替科研复核。综合检查表由 src/delivery.py 按分支合并。验收登记与收据仅用于当前研究交付。

## 校验范围

[inputs.csv](inputs.csv) 中 repo_path 相对研究仓库根，包含历史成果、NLR 缓存、约定和包内文件等 1,150 项。另以 [up_mech](../audit/up_mech.csv)、[up_events](../audit/up_events.csv)、[up_events_review](../audit/up_events_review.csv)、[up_cost](../audit/up_cost.csv) 与 [NLR 归档](../audit/raw_archive.csv) 对 1,439 个附加索引键核对，不与前表相加计独立输入。W/ 前缀指研究仓库的父级，# 后为归档内部路径。源对象不随成果复制。公开版核对清单包括整体与部分本地版的不同文件，原件对照见 audit/versions.csv。

[outputs.csv](outputs.csv) 逐一登记相对于阶段根的正式文件，不含自身、最终回执、执行包、缓存和临时重建输出。最终回执另记清单摘要。重建覆盖 124 个按程序产生的结果、图件、分支报告及独立核验。原始启动与结束状态、预登记、人工主报告和文献判读、策划说明、总索引与验收由清单保护，不计入该 124 项。原始输入和软件版本变化时优先查缺件、字体及数值库，不以放宽标准使差异消失。
