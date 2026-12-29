# External_Cooling_step2 v2.1.1 二次专项修正

在算电协同项目现有制冷会话内执行。包内提供任务、复现实验和独立核验工具，候选程序及正式验收结果由本地 Codex 生成。

1. 阅读 [二次专项修正任务书](Codex_External_Cooling_step2_v2.1.1_二次专项修正任务书.md) 和 [执行细则](EXECUTION.md)。同名 Word 供存档。以本轮 Markdown 为准。不要重新执行旧任务书中对其他目录的写入操作。
2. 确认项目根目录和只读 v2.1.0 基线。执行包宜解压到项目之外。所有新增研究结果写在 `External/Cooling/step2/revision_2/` 下。严禁覆盖 `revision/`、修改 JointPower 或 Workload。不要向远端推送。
3. 用受信任的本地源码和 CPython 3.12，从解压包根目录开始。检查器仅需标准库。以下路径换成实际绝对路径。Windows 可用 `py -3.12`。每次选择新的运行目录，命令不要覆盖已有输出。

```sh
python -B -X utf8 checks/verify.py
python -B -X utf8 checks/verify.py --baseline "/repo/External/Cooling/step2/revision"
python -B -X utf8 checks/check_cases.py baseline --baseline "/repo/External/Cooling/step2/revision" --out "/repo/External/Cooling/step2/revision_2/runs/01/old"
```

4. 原版 24 组检查用于复现既有行为，其中包含预期的震荡和中断。先保存原始输入、逐步输出、首个失效时刻。再在新目录开发 v2.1.1，独立进程加载新版。下面假设程序在 `src/` 下且入口模块名仍为 `cooling21`，如更名按实际设置。读取的 C 组场景仍取自基线，候选程序用自己的实现和等值物理参数。

```sh
python -B -X utf8 checks/check_cases.py candidate --baseline "/repo/External/Cooling/step2/revision" --model "/repo/External/Cooling/step2/revision_2/src" --module cooling21 --out "/repo/External/Cooling/step2/revision_2/runs/01/new"
python -B -X utf8 checks/compare_year.py "/repo/External/Cooling/step2/revision/runs/03" "/repo/External/Cooling/step2/revision_2/runs/01/year" "/repo/External/Cooling/step2/revision_2/runs/01/year_compare.json"
```

5. 先生成新版年度表再运行最后一条。新版 36 组检查和年度 12 张表核对只覆盖任务书的部分要求，仍需完成 [验收矩阵](templates/验收矩阵.csv) 中的边界、回归、切窗、重启、接口和输入覆盖检查。禁止将工具自检结果写成程序验收通过。
6. 缺少实际业务或测量数据时，列明仍可验证的范围，继续全部独立工作。按 [交付提纲](templates/交付提纲.md) 提交。等待科研审查，不自动替换续6模型或冻结候选版本。
