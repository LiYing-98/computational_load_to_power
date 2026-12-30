# External_Cooling_step2 v2.1.2 三次专项修正

在本地“算电协同”项目中执行。续 4 负责制冷子模型，主程序调用与业务输入由续 6、续 7 分别处理。本包为本轮任务输入，模型和既有数据从本地仓库读取。无需联网查设备参数。

1. 阅读 [专项修正任务书](Codex_External_Cooling_step2_v2.1.2_三次专项修正任务书.md) 及 [执行细则](EXECUTION.md)。Word 版用于存档，正文同源。
2. 对照 [验收矩阵](templates/acceptance.csv) 的 20 项目标，先在新成果目录建立执行台账和测试计划。对照旧程序复现问题。不要动旧成果、旧测试或用户未提交的修改。
3. 按目标修改候选程序、补测，运行随包检查和独立复算。发现失败或证据缺口就继续修复，直到同一最终源码通过复验。脚本不能替代对研究结果和证据的逐条判断。
4. 提交成果到项目内 External/Cooling/step2/revision_3/，留待审查。此处“提交成果”指本地交付，不执行 Git 提交、推送或冻结。

若本地已有同名工作成果，先核实版本并保全，使用新的运行批次名。执行包放在独立工作目录，避免生成物写回包内。将本包原始 ZIP 或清单及检查工具副本随成果归档，确保离线复查可用。

## 最短执行路径

使用 CPython 3.12 标准库。以执行包根为当前目录，替换命令中的大写占位路径，Windows 可直接使用带双引号的绝对路径。B 是只读的 revision_2 目录，N 是同级 revision_3，不能把 B 填成 revision 或 step2。切勿把多个版本同时添加到 PYTHONPATH。

```text
python -B -X utf8 checks/run.py "B" --out "N/runs/before"
python -B -X utf8 checks/run.py "B" --candidate "N" --out "N/runs/first"
python -B -X utf8 checks/run.py "B" --candidate "N" --repeat-of "N/runs/first" --year "N/runs/year" --winter "N/runs/winter" --out "N/runs/final"
```

三行分别用于改动前、候选实现后、正式交付前。中间须完成程序开发、两组年度输出、自编检查、报告和矩阵。命令使用新输出目录。失败时保留原记录并改用新批次，若源码或配置变化，重新执行候选首轮和受影响年度。每次查看退出码及该轮 summary.json，核对 stage、ok。

- baseline 通过表示成功复现旧版限制。
- candidate 通过表示随包 91 项组合检查与旧 36 组回归符合预期。
- release 通过还要求两轮结果一致，旧域年度与重启、新域逐时对照、交付矩阵及证据文件检查通过。其余独立测试仍需本地完成并审查。

任何一项必验目标未通过，均不得标注“全部完成”。不得以调低标准、篡改输入、直接导入期望结果等方式通过检查。缺少实际业务年或现场实测时，明确列为后续验证，完成其余工作。
