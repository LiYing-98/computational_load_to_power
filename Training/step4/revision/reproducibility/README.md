# 专项修订复现与查证

## 固定资料

- 以 [Step4 公开版本 0906534ff3bc1aafe6ae2f88240b0fcc9bd4fffe](https://github.com/LiYing-98/computational_load_to_power/tree/0906534ff3bc1aafe6ae2f88240b0fcc9bd4fffe/Training/step4) 为科研基线。原本地目录没有同名修订成果。接收的专项修订包 SHA-256 为 `1c07354ef50d76381351d52f424a1fce26953a9475f49a024b62f6d495b097b1`。解压在仓库外的项目工作区 `.runtime/Training_step4_revision_kit_1c07354e`。35 份材料含校验表，研究前先读执行入口、任务书、字段、诊断手算题和原版报告、验收、方案及问题台账。审查线索和图仅在独立计算后比对。
- [本地预检](../audit/preflight_local.json)为 CORE_ONLY，219 项核心全部匹配，9 项上游全部匹配。[独立公开副本](../audit/preflight_public.json)位于原 Step4 下 `.runtime/release_step4/readback`，为 PUBLIC_FULL，清单本身及 929 项全部一致。其不含上游 9 项，另从本地和两个独立上游版本取证。只核对清单外既有 test.txt 的指纹，不当作研究成果。两版核心 216 项共用，差异仅 README、reproducibility/inputs.csv、reproducibility/outputs.csv。分别为公开阅读说明、原始缓存标识处理和随之更新的摘要。没有混用清单。[原版 review 回执](../audit/historical_review.txt)涉及历史 405 项，不计入新验收。
- [上游对照](../audit/upstream.csv)含 Step3 原版 `4ddc29ffe15c85bb4dfd2f47794ef612801cc3f7` 的 4 项与专项修订 `32cd8f492788dd403181bde04b0b8807364b58ab` 的 5 项，均核对本地和对应独立回读版本。更早资料沿用[原版清单](../../reproducibility/inputs.csv)。本轮[保护清单](../audit/inputs.csv)共 2,991 项，以项目工作区为根，含原 1,638 项输入、本地 219 项、公开回读目录 931 项、168 个测量网格与执行包 35 项。此为完整保护范围，部分只读指纹。没有重新采集。
- [起始状态](../audit/start.json)与[结束状态](../audit/end.json)含本地 Git 分支、头提交、时区和修订目录外状态计数及摘要。保留现有改动。比较 Git 状态时排除 Training/step4/revision，内容再以保护清单核验。不能据此对清单外所有文件做内容承诺。实际环境为 Windows、Python 3.12.14、NumPy 2.3.4、pandas 3.0.1、Matplotlib 3.11.1、SciPy 1.18.1、Pillow 12.3.0，使用系统微软雅黑，时区 +08:00。计划时区不代替来源时区。
- [总约定](../audit/r04_protocol.md)与 R01、R02、R03 分项协议见 [SHA-256 登记](../audit/protocol_lock.json)，[分组审计](../audit/group_audit.csv)逐折核对 390 组、68,575 条身份与分工，复核来源、受限级、硬件、卡数、结束约束、重复及跨组泄漏。完整名单保留在 [原划分](../../audit/splits.csv)。R02、R03 的读图记录属于首次人工核对，自动重放只重建支撑图表。

## 从干净目录重放

命令见[入口](../README.md#本地运行)。不使用 Python 的 -O 优化选项，以保留断言。运行时关闭字节码写入，数学库单线程，绘图缓存仅在修订目录下。全过程无网络依赖。命令与日期见[总重放](commands.json)和[独立重复](independent.json)。已使用的输出目录请保留，重试选新的空目录。程序异常会停止相应命令并记录返回码。个别历史副本不可得时不应修改固定基线，可单独查看正式结果并在副本上复核不依赖缺项的分支。完整预检严格依赖两个副本和原输入，单独的网络公开文件无法替代受限网格。跨系统、字体、浮点或换行差异都可能引起字节差异，先定位键及原精度，再判统计是否相同。

| 主程序 | 独立核验 | 核验依据 |
|---|---|---|
| [R01](../src/r01.py) | [窗口、接续和年度](../tests/r01_check.py) | [七组适配](../tests/r01_fixtures.py)实际调用生成器，另跑旧题、拒绝项、独立区间原函数及日历乘法 |
| [R02](../src/r02.py) | [独立交叠](../tests/r02.py) | 主算用分钟聚合，复核由 Step3 A 协议刻钟和 support 区间直接积分，另含 D01、D02 |
| [R03](../src/r03.py) | [独立配对](../tests/r03.py) | 上游配置、原分钟、完整模型排除与 D03 交集去首 |
| [R04](../src/r04.py) | [集合筛选](../tests/r04.py) | Step3 原分钟和有效区间、上游全程值、逐字段集合差与直接能量复核 |
| [R05](../src/r05.py) | [直接公式](../tests/r05.py) | 逐项核原参数、启动解析式、方波周期余段、越界及参数键。另有 R01 生成的 50 项年度检查归本栏 |

独立复核指从替代数据路径或不同算法再算，不代表外部机构或新样本验证。诊断分支和外部情景不互相标定。R02 实际先按 `--part seal`、`--part view`、`--part score` 分步执行。R03 按 `--lock` 生成名单、`--visual` 读图，再汇总。整套重放按相同顺序自动重建，不利用审查图拟合。R04 先锁定筛选路径和预测，再读窗口，原 relative_pct 的有符号口径单独核对。修订接口和旧版差异见[使用说明](../plans/README.md)。

## 核对结果

[逐文件比对](byte_compare.csv)覆盖 662 件可重建成果，含新图、实调回执、统计与关键预检。662 件逐字节一致。报告、人工判读、协议、运行时刻、代码和索引属于单独归档。全套 [2,559 项复核](../audit/rechecks.csv) 均为 PASS，独立验证命令另对照五个分项检查表。合成题自检本身不能代替实际调用，见[实际结果](../results/r01/fixtures/fixture_actual.json)。[全成果摘要](outputs.csv)以修订目录为根，逐项保留原字节数与 SHA-256，排除清单自身和临时重放目录。R01—R05 的结论、审查线索、对照保留与修改理由见[修订对照](../results/changes.csv)及[主报告](../reports/main.md)。
