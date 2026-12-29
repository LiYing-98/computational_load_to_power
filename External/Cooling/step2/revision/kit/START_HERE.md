# External_Cooling_step2_revision 本地执行入口

在现有算电协同项目的制冷研究会话中执行。执行包是任务和核验工具。正式模型、参数调研、适配器、年度研究及验收由本地 Codex 完成。

1. 先读[专项修订任务书](Codex_External_Cooling_step2_revision_专项修订任务书.md)全文，再读[执行细则](EXECUTION.md)。Word 和 Markdown 是同一任务书，执行时以 Markdown 为准。旧报告解释问题来源，凡涉及参数路径和控制修正，以本轮任务书为准。
2. 在仓库外解压，定位已有项目根目录。原版目录记为 C2，修订成果根目录为其子目录 revision。只把新研究成果写入修订目录。已有同名内容时妥善衔接并保留旧记录。不要将原版目录递归复制进其 revision 子目录，也不要对父目录做含 revision 的递归校验。无须切换分支或覆盖用户工作。
3. 建议在 Python 3.12 的独立进程中执行下列命令，工作目录均为解压后的包根。Windows 可用 py -3.12。将路径占位符替换为实际完整路径。工具只使用标准库。先核验包清单，再复现原问题。
4. 先修复程序并用 B 组独立测试，再形成参数证据表并执行 C 组年度比较。保留原始导出、命令、通过与失败记录。测试脚本不可作为生产库，不允许修改验收答案迁就程序。

## 第一步　确认工具和基线

```sh
python -B checks/verify_package.py
python -B checks/physics.py selftest
python -B checks/switching.py selftest
python -B checks/interfaces.py selftest
python -B checks/switching.py baseline "/repo/External/Cooling/step2"
```

自检仅验证工具，baseline 只验证 8 条旧版轨迹。其余旧版问题按 [旧审查说明](reference/README.md) 复现。因上游版本差异无法运行时，记录原因、对应输入和替代试验，继续其余工作。

## 第二步　生成即将交给新程序的输入

在新修订目录下选择全新运行子目录 R。下列 R 为占位符，可用绝对路径，不要覆盖原文件。先建 R，保持 R/qa_year 不存在。Windows PowerShell 旧版重定向可能输出 UTF-16，可用 Python subprocess 以二进制写标准输出。

```sh
python -B examples/make_year.py "R/qa_year"
python -B checks/physics.py generate > "R/physics_inputs.json"
python -B checks/switching.py generate > "R/switch_inputs.json"
```

生成器只产生物理测试配置和年度 IT、气象输入。不得将 qa_year 配置注册为产品推荐参数。阅读 [18 组设备计算](checks/physics.md)、[17 组切换轨迹](checks/switching.md)、[16 组接口检查](checks/interfaces.md)，在修订目录编写适配器调用真实计算程序。每次运行分别输出原始结果和校验所需的 JSON。适配器不得自行计算期望答案。

## 第三步　验证实际输出

```sh
python -B checks/physics.py check "R/physics_actual.json"
python -B checks/switching.py check "R/switch_actual.json"
python -B checks/interfaces.py check "R/interfaces_actual.json"
python -B checks/year.py "R/B/fixed" fixed --fixture
python -B checks/year.py "R/B/capacity" capacity --fixture
```

A 和 C 组若全年完整，可对相应目录取消 --fixture，仅校验驱动、时间、能量和汇总。B 组必须用 --fixture。若 C 组有缺口，另做有效前缀和缺口检查，不能将有缺口的年表送作完整年验收。详见 [年度说明](checks/year.md)。

## 第四步　提交待审成果

使用 templates 下的参数台账、验收矩阵和交接提纲，补足未由脚本覆盖的试验。向用户报告运行目录、可复现命令、解决和未解决问题，以及续6能否受控调用。不得自动冻结、改动联合模型、改动业务或擅自向远端推送。
