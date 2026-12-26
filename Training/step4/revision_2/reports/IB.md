# I、B　卡组身份与业务输入校验

## 审查结论

**两项均通过接口验收。** 同名但物理卡数或卡号冲突的观测已不能给出组评分。B0 同时声明具体业务将拒绝整份计划，缺少参数但输入合法时仍保留未知。未更改历史参数、计划、测量或功率计算公式。

| 新增试题 | 原入口实跑 | 修订入口实跑 | 结论 |
|---|---|---|---|
| I01–I05，各两种时钟 | 10 次给分，未作双侧物理核验 | 6 次核实卡号，2 次仅核实数量，2 次旧观测缺物理证据 | 正常评分保持，身份等级分列 |
| I06–I14，各两种时钟 | 18 次全部给分 | 18 次拒绝，均无可用分数 | 一行矛盾即可否决所选组 |
| B01、B02、B07 | 3 次有参数 | 3 次有参数，层级、业务与参数编号符合输入 | 即使数值相同，仍需区分业务 |
| B03–B05 | 2 次清空业务后估算，1 次按缺参处理 | 3 次拒绝，均未生成预测、电量或续算状态 | 查参数前检查所有组 |
| B06、B08 | 2 次合法未知 | 2 次合法未知，分别为 4 和 16 运行卡时 | 功率和电量留空 |

项目口径共计 28 次评分加 8 次生成。旧版重放、函数和命令行交叉检查、另行设计的 40 次补充检查不重复计入任务书 44 次。观测和冲突均为合成用例，只检验接口，不代表新增实测作业或预测精度。

[预案](../audit/ib_protocol.md) · [原行为](../audit/ib_frozen.json) · [修订实算](../audit/ib_actual.json) · [两版逐项对照](../audit/ib_cases.csv) · [补充检查](../audit/ib_extra.csv)

## I　先确认评分对象

[评分函数](../src/plan_evaluate.py)在提取指定组后，先调用[物理身份检查](../src/identity.py)核对所选组所有预测与观测行，再作时间排序、支持筛选和积分。组内不同时段、未通过观测掩码的行、交集外的行也检查。其他组不参与当前评分。原有计划编号、情景、种子、计量域、起点和时区约束继续生效。自然钟要求时间锚点和计划标识，缺锚点时只能显式选择相对评价。

计划的 `groups[].cards` 是物理卡号列表。事件和观测的 `cards` 是数量，接受正整数或其十进制整数字符串。`card_ids` 为单号或升序闭区间，多个片段用英文逗号连接。允许次序不同和相邻片段不同。先逐段检验格式、倒序、重叠和重复，再合并相邻区间，比较完整集合。仅报编号时由区间推算数量。若同时报数量则必须相符。组名相同也不能在后续时段换卡。

- 仅在两边每行均有一致编号时记 `verified`。两边数量完整一致，但至少一行仅报数量时记 `count_only`。至少一行两项均缺时记 `unverified`。空单元格、缺省或空值视为缺证。未缺报的其他行仍须通过全部检查。
- 每个窗口及汇总带出整组选定记录的 `identity`，并对 `prediction` 和 `observation` 两侧分别报告 `rows`、`ids`、`count_only`、`missing` 行数。三类互斥，和为总行数。这是行级证据覆盖，不代表有效秒占比。示例可查[混合缺报](../results/ib/extra/obs_partial_unknown/cli/scores.csv)与[仅一行有编号](../results/ib/extra/obs_partial_count/cli/scores.csv)。
- 显式矛盾直接抛出异常，包含组名、预测或观测侧、当前组内的原始行序号（从 1 起）和原因。即使前一行正确也不能挽救整组。见[第二行换卡的回执](../results/ib/corrected/I14_calendar/receipt.json)。

### 对照反例

预测为 0–15 号 16 张卡。I06 声明 0–3 号 4 张，I07 声明 16–31 号 16 张。旧版均给出 4 个刻钟、3,600 秒与 8,788.924684 W 的整组 MAE。新版分别检出数量及编号冲突。自然和相对两种时钟判定相同。其余拒绝情形含单独报错数量或编号、重复、重叠、编号与数量不一致、倒序区间及后续行换卡。

[I06 原版](../results/ib/frozen/I06_calendar/cli/scores.csv) · [I06 修订](../results/ib/corrected/I06_calendar/receipt.json) · [I07 原版](../results/ib/frozen/I07_relative/cli/scores.csv) · [I07 修订](../results/ib/corrected/I07_relative/receipt.json)

通过的合成主分可独立用常数观测手算。外给一小时，组内 16 张卡，只有一次首段亏电。各刻钟预测均高于给定的 500 W。全段 MAE 等于 `16 × 615.5839489568319 − 16 × 35.026156206901526 − 500`，为 8,788.924684 W。仅使用 origin_s 为 0、min_coverage 为 0.95、scale_s 为 900 的四个共同窗，不叠加偏移或其他尺度。[正常评分原始输出](../results/ib/corrected/I01_calendar/cli/scores.csv)

## B　先确认输入含义

[生成入口](../src/plan_generate.py)在读取组对应的参数、验证续算游标和绘制相位前逐组检查。B0 适用于业务未知。`business` 可省略、填空串或仅含空白，输出空串。显式 JSON null、数值、布尔值、列表及对象均拒绝。任何去除首尾空白后非空的字符串均与 B0 冲突。输入对象原样保留，状态摘要仍按原计划生成。未变更模型等级、业务或参数编号，也不尝试按其他硬件补值。

| 示例 | 实际路径 | 整组结果 |
|---|---|---|
| B01/B02 | B0，业务空串或省略，S01_B0_4_full | 2,469.629644 W，2.469629644 kWh |
| B03/B04 | B0 填 LoRA 或 SD | 拒绝，原版曾清空再给出与 B01 相同数值 |
| B05 | B0 填 LoRA，编号未标定 | 拒绝，原版曾登记为 4 个未知卡时 |
| B06 | B1 四卡 LoRA，编号未标定 | 合法缺参，未知 4 卡时 |
| B07 | B1，SD，S01_SD_4_full | 2,469.629644 W，2.469629644 kWh |
| B08 | B0，H800，16 卡，编号未标定 | 合法缺参，未知 16 卡时 |

表中卡时由四个刻钟的 active_unknown_h 仅相加一次。B0 四卡与 B1 扩散数值相同源自该档历史只有扩散，不支持将其当作四卡 LoRA 的标定。合法无参原因保留 `unavailable_registry`，多组部分缺参保留已知分项，整池功率和电量留空。多组有一处 B0 业务矛盾时，即便该组无参数也拒绝整个计划。

[原 B03 组输出](../results/ib/frozen/B03/cli/groups.csv) · [修订 B03](../results/ib/corrected/B03/receipt.json) · [B05](../results/ib/corrected/B05/receipt.json) · [多组合法缺参](../results/ib/extra/multi_no_parameter/cli/pool_900.csv) · [第二组冲突](../results/ib/extra/multi_bad_unknown/receipt.json) · [续算冲突](../results/ib/extra/resume_bad/receipt.json)

### 旧计划的处理建议

合法原计划继续沿用同一版本参数、日程和种子，未修改计划可续算。有冲突的旧计划应先核实业务。若确实未知，明确去掉误填业务后再以 B0 生成。若已知则使用对应层级与参数，缺少支持时保留未知。更改计划后须从原点重建状态，不能沿用旧计划游标。旧观测卡数和卡号缺失仍可按上述条件评价，但不得宣称已核实物理身份。

## 程序复核

在修订二目录运行。以下分别用新生成和评分命令，比较原版时把 `src/` 换为 `../revision/src/` 并另用新的独立输出目录。原计划和参数表均只读。

~~~sh
python -B src/plan_generate.py --plan ../revision/plans/catalog/S01_LoRA_16_headless_S.json --registry ../revision/registry/parameters.csv --seed 2412 --out .runtime/example_generate
python -B src/plan_evaluate.py --intervals .runtime/example_generate/intervals.csv --observed results/ib/corrected/I01_calendar/observations.csv --group g --clock calendar --out .runtime/example_score
~~~

[36 题适配与交叉核对](../tests/ib_cases.py)从本轮导出的无答案 audit/inputs.json 读题，每题、每版在独立子目录运行。函数和命令行共用入口。评分题先生成实际组事件，再调用评分函数和命令行。生成题对计划副本依次应用 set 与 drop，再调用生成函数与命令行。预期只在运行完成后与实际值对照。[补充用例](../tests/ib_more.py)另跑 40 次，其中 28 次评分、12 次生成，覆盖部分行缺项、跨行矛盾、卡数格式、缺时间锚点、后续掩码失效、整份计划拒绝和状态续算。

在 [results/ib](../results/ib/) 中按 frozen、corrected、extra 和试题编号查证。每个 receipt.json 记录入口摘要、组别或计划、命令参数、函数抽取值、命令行结果、退出码和输出指纹。入口文件名按 version 选择，参数表位置以 registry 相对仓库根路径为准。评分案例另存实际事件和合成观测。成功执行的函数原始值见 function.json，命令行原始产物见 cli 子目录。程序主动拒绝返回 2，标准错误以 REJECT 开头，并核对拒绝目录无本次有效输出。旧版行的 REPRODUCED 只说明旧行为可复现。
