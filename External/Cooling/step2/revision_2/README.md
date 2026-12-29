# External Cooling Step2 v2.1.1 二次专项修正

**候选程序和规定合成年验收通过，可供续6离线回放。** 同一 400 kW 热上限扰动下，前 60 分钟切换 59 次降到 1 次。14.99℃ 下 IT 从 150 升至 614 kW，第二窗可从 5 秒延续到 900 秒。现场精度未验证，2025 年业务覆盖待上游。本目录为本地科研审查稿，未替换或冻结正式模型。

## 复审顺序

| 目的 | 文件 |
|---|---|
| 机理、结果及限制 | [10 页研究报告](report.pdf) · [含原始数据链接的报告](report.md) |
| 从原版定位改动 | [生产源码差异](reports/model.diff) · [基线树](runs/01/version.json) · [保全记录](preservation.json) |
| 核查通过与未完成项 | [验收说明](acceptance.md) · [24 项矩阵](验收矩阵.csv) · [机器汇总](runs/02/summary.json) |
| 运行和接入 | [续6 API](handoff/API.md) · [调用和重启示例](handoff/example.py) · [上游数据盘点与接收条件](handoff/business.md) |
| 物理与时序 | [模型](src/cooling21.py) · [参数与校验](src/settings21.py) · [批量入口](src/bridge21.py) · [年度驱动](src/years21.py) |
| 原始输入与工具 | [任务入口](kit/External_Cooling_step2_v2.1.1_二次专项修正执行包/START_HERE.md) · [B](configs/B.json) · [C](configs/C.json) · [原包](External_Cooling_step2_v2.1.1_二次专项修正执行包.zip) |
| 修正 A | [62 分钟敏感性](runs/02/arithmetic/reentry.csv) · [逐 5 秒真实调用](runs/02/native_checked/) · [边界与重启](runs/02/edges/summary.json) |
| 修正 B | [阶跃后窗](runs/02/arithmetic/transient.csv) · [步长对照](runs/02/arithmetic/fine_minus_main.csv) · [逐项误差](runs/02/arithmetic/detail.json) |
| 全年和接口 | [年度对照](runs/02/annual.csv) · [年度和三季复算说明](reports/independent.md) · [误差](runs/02/audit/errors.csv) · [续6回放](runs/02/joint/summary.json) |
| 复现性 | [整套命令](runs/03/commands/) · [逐组年检和重启命令](runs/03/year_logs/) · [重建对账](runs/repeated.json) · [原字节清单](SHA256SUMS.txt) |

## 独立审查包内即可执行

在解压后的 revision_2 目录中，用 CPython 3.12 运行。离线校验、模型、示例和数值程序仅需标准库。无需连接远端。校验包括文件摘要、源码版本、两批各 286 份计算结果和两幅图。原始归档不含父仓库。用新的输出目录，不覆盖以往批次。

```sh
python -B -X utf8 verify211.py
python -B -X utf8 handoff/example.py runs/example_review
python -B -X utf8 tests/coverage211.py --data runs/02/business/example --out runs/coverage_review
```

实际运行使用 CPython 3.12.14，时区 +08:00。直接调用配置样例显式写明 b=0.005。正式年度回归严格沿用原始输入，按缺省值 0.005 计算。两种来源均记录，配置指纹不同，不能混用断点。

## 在既有项目的干净工作副本中一键重跑

目录应为 External/Cooling/step2/revision_2，同级 revision 来自 [819a7c4](https://github.com/LiYing-98/computational_load_to_power/tree/819a7c4ad9cdfaf61554e560c201541ebbd6c5f8/External/Cooling/step2/revision)。保留其中 data、examples、kit、history、runs/03 等基线证据。上游盘点依赖原项目的 JointPower 与 Workload，若其内容更新，应按当前文件另作解释。审查包不附带这三部分历史目录。所有输出写到新的 runs 子目录，不能使用旧目录重跑。

```sh
python -B -X utf8 rerun.py --out runs/04
```

如仅核对数值可追加 --no-charts。完整重建由 core 和 supplemental 两部分顺序执行，也可分别传 --part core 和 --part supplemental，对同一新批次依次运行。前者先验包和旧版，随后候选、历史检查、原生步、年度、重启与独立年检。后者运行边界、联合输入、数据盘点、数值复核与汇总，并由当轮表格绘图。矩阵的单项命令以 runs/04 为例，依赖前一步文件，不能在已存在同名输出时重复调用。相对基线示例命令中 &lt;step2&gt; 表示 revision_2 所在父目录。

四条无动作年度用 ../revision/runs/03/qa_year，C 另取 ../revision/data/C.json。下面两条分别可在新路径独立检查已交付的年度表，或复核原算例的候选程序。

```sh
python -B -X utf8 kit/External_Cooling_step2_v2.1.1_二次专项修正执行包/checks/compare_year.py ../revision/runs/03 runs/02/year runs/year_review.json
python -B -X utf8 kit/External_Cooling_step2_v2.1.1_二次专项修正执行包/checks/check_cases.py candidate --baseline ../revision --model src --out runs/candidate_review
```

绘图使用 Pillow 13.0.0，自动选择微软雅黑等中文字体或指定 C211_FONT。重新排印研究报告用 ReportLab 4.4.9、Pillow 和等线 Deng.ttf、Dengb.ttf，默认 Windows Fonts，可由 C2_FONTS 指向字体目录。PDF 内容由 report.md 及其中引用的第二轮已审查图表生成。系统软件与字体未打包。

```sh
python -B -X utf8 tests/make_report211.py review_print.pdf
```

## 批次说明

runs/01 原始基线、开发轨迹与首差记录保留。runs/02 为报告依据，使用 native_checked 的独立配置重算和 summarize_fixed 的解压内容摘要核验。runs/03 为最终程序在新目录的完整复验，其所有子命令成功。两轮核心结果一致。详见[失败留痕](acceptance.md)。本次只修改本目录，未提交、推送或冻结。
