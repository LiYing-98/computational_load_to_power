# 算例、独立验收与交付细则

## 一、可复算的输入

三个 CSV 均为**合成数据**，不参加参数取证。保留输入原件，在成果目录编写 `study.py --data <KIT>/data --out <新目录>`。用同一版本和相同原始输入实际运行两次。新批次不覆盖旧批次，原始输入不得从上一批输出回读。以下三张核心表用 UTF-8 CSV，单行表头，保留足够精度，所有比例写小数。允许加解释列，机器核对要求两批核心表逐文件字节一致。日志、时间戳、绝对路径另存。

- `data/day.csv` 从[原 PSD 合成日](https://github.com/LiYing-98/computational_load_to_power/blob/463e5e2450dd4a1a503fd4b1826075ba4e56d3cd/External/PSD/step1/review/data/day.csv)保留起点、秒数、IT、制冷四列。第五列改名 `profile_only_kW`，只作分时对照及等电量均值计算。原文件 Git blob 为 `98fc0d2540392344918a198fa3bf4dc22c5d1c57`。96 窗连续，逐窗 900 秒。08:00 等日间时刻的 16 kW 以及夜间 8 kW 均非实测先验。
- `data/cases.csv` 规定顺序。对 `omit, half, base, high, double` 五组，初始均值 B₀ = Σ(旧辅助功率×时长)/Σ时长 = 296/24 kW。将倍数乘 B₀ 作为 `fixed_kW`，以同一批窗口实际调用新模块。仅 `profile` 使用原分时序列，作为对照项，不能据此给模型增加时间驱动功能。
- `data/load.csv` 在 IT 设计容量为 950 kW 的独立合成算例中改变负荷率。保持制冷 98 kW，面积 2000 m²，q = 2.45 W/m²，调用新模块面积模式。0% IT 时仍有其他设施用电。该试验刻意固定制冷，不能据此建立制冷响应规律。

研究脚本可用独立的双支路公式或只读调用 PSD 计算入口与损耗，不得将其写进辅助核心。程序必须实际调用新模型生成辅助结果。检查器是外部验证工具，研究脚本不得读取检查器代码、参考数组或回执作为结果。

## 二、三张核心结果表

### 1. windows.csv

依 cases 原顺序，每组依 day 原时间顺序，合计 6 × 96 = 576 行。时间戳使用原字符串，时长用十进制整数秒。

```text
scenario,start,duration_s,it_kW,cooling_kW,other_aux_kW,other_aux_kWh,center_kW,supply_loss_kW,center_kWh,delta_kW,relative_delta
```

计算 I、C、B 同窗末端输入的入口 P 和损耗 L。分别按时长积分。所有情景共用同一个基准 `base`。`delta_kW` = 本组 P 减同窗基准 P，`relative_delta` = 该差值除以同窗基准 P。保留方向。`profile` 也按分时减固定的方向导出。若正文改用固定减分时，标清方向。

### 2. summary.csv

每组一行，共六行。前三项电量均按时间积分，差值均以 `base` 为基准。

```text
scenario,other_aux_kWh,center_kWh,supply_loss_kWh,peak_kW,peak_start,max_abs_delta_kW,max_abs_relative_delta,delta_kWh,relative_delta
```

- `peak_kW` 为本组最大 15 分钟平均入口功率，`peak_start` 为等值并列峰值最早的原始窗口起点。用未舍入数据判定。对浮点尾差可用有理数复核。另加一个数学等值但末位不同的并列峰值本地回归测试，不改 PSD。
- 两个 max_abs 字段分别对逐窗有符号功率差及相对差取绝对值后求最大。不能用两组峰值相减替代。`delta_kWh` 为本组入口电量减基准电量，`relative_delta` 为日电量差除以基准入口电量。零分母留空，本包基准均为正。
- 核对 `base` 与 `profile` 的辅助日电量、入口日电量、损耗日电量分别一致，而时段差非零。另由 `base` 与 `omit` 的差核对忽略辅助用电的影响。报告同时给出最大同窗功率差与实际峰值差。

### 3. load.csv

五行，保持输入顺序。IT 末端功率 = 设计容量 × 负荷率。`aux_inlet_kW` 由同一情景有、无辅助用电时的入口之差计算。最后两列分别为 B/P 与 (B/0.98)/P。

```text
load_fraction,it_kW,cooling_kW,other_aux_kW,center_kW,supply_loss_kW,aux_inlet_kW,terminal_share,inlet_share
```

所有行应有相同的辅助末端功率，入口贡献为 5 kW。对比 0% 和 100% 两端，解释为何相同绝对偏差在低负荷时更值得关注。报告可另给允许相对影响 ε 时的条件 |ΔB| ≤ 0.98 ε P基准，不擅自设定统一通过阈值。

## 三、证据与参数另表提交

按 `docs/EVIDENCE.md` 检索。复制 `templates/` 表头到成果 `data/` 再填报。模板可扩列，空缺注明原因。每条证据以唯一 evidence_id 标识，URL 或本地资料路径须配具体页、表或数据行。参数的 evidence_ids 用逗号分隔并按 CSV 引号规则保存。参数 usage 选择 `scoped`（仅限定范围推荐）、`scenario`（显式情景）或 `excluded`（不采用）。同站反推标注局限。不得让演示数值进入默认配置。

在 `report.md` 中明确最终推荐模式及理由。没有合适统计数据时，先利用可核实的工程资料或典型部件构造透明估算，交代覆盖与未覆盖项。仍然无依据时，保留查找记录、排除原因、空参数表及待补数据。无需虚构一个 q 才能通过程序验收。实际取证和额外工程算例单独存放，不得改变标准试验输入。

## 四、判定与回传

1. `accept_api.py` 要求四组 13、29、7、28 项分别通过，共 77 项。分组为单点有效、单点拒绝、时序有效、时序拒绝。另交本地测试与手算说明。
2. `check_psd.py` 只读调用冻结模块，检验面积、固定优先、显式零、未知的单点及不等长双窗。结果 verified 才可写兼容已验证。缺少原版时恢复到独立只读副本或如实标注 unverified。不得用替代函数冒充真实接口。
3. `check_study.py` 无参或只带 --out 时仅对执行包自检。带 --run、--repeat、--out 才按有理数分项损耗独立核算两批结果并校验一致性。失败保留回执和改动原因，以新编号重跑。成功要求命令退出码 0 且回执 ok 为 true。
4. 单列参数证据、程序测试、PSD 兼容、合成研究复算、现场验证五项状态。脚本不判定证据可靠性，也不能单凭文件相同证明真实双跑。保留两次命令、版本、开始结束时间和独立日志。记录研究过程中实际检索范围和数据访问限制。
5. 交付 `README.md`、`report.md`、源码、示例、测试、图表、数据、两批结果及 `review/` 下的回执、复审索引和文件清单。另打包轻量复审 ZIP，包含最小复现材料与验收原件，排除自身、无关站点数据、凭据及整个上游仓库。说明异机如何复现及哪些步骤需原版 PSD。完成后在新目录解压自检，向用户汇报结果位置和未决问题。
