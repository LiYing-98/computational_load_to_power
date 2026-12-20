# Node_step4　研究成果导读

**专项修订版**　从[专项 PDF](revision/report.pdf)、[修订报告](revision/report.md)进入[逐窗复算](revision/supplement.md)、[修订清单](revision/changes.csv)和[分项验收](revision/acceptance.json)。在本目录使用已配置的研究环境执行一次下列命令，重建本阶段数据、两张根目录汇总、十组图及复算结果，并比较两次输出。

~~~text
python -B -X utf8 run.py --replay
~~~

公开材料可用标准库执行 `python -B -X utf8 reproducibility/review.py`，生成范围与外部交叉检查见[重建说明](revision/README.md)。J4 只读作 W/通道，调档 P90 每对计一次。审核规则见[清单说明](approval/README.md)。

**首先看[两页摘要](decision.pdf)与[中文报告](report.pdf)。** 对 GPU 加速的 LLM 推理，精确配置匹配口径下 659 项适用目标仍无直接可移用的封装值。唯一核实的裸空闲为一台普通双路服务器 20.85 W。已有的同机数据可比较运行档位，仍不能给出已证实的停接与卸载收益。原研究和本轮推论的界限见[审查回执](tests/independent.md)。

本地原包的 README.md 按原字节保留。GitHub 首页另列[专项验收入口](README.md)。本文件和 [results/README](results/README.md) 承担研究版说明。支持本地相对链接的查看器可打开[网页报告](report.html)或[网页摘要](decision.html)。PDF 内保留外部来源链接。本地表格在 Markdown 和 HTML 中可点击。

## 按目录查找

|入口|说明|
|---|---|
|原始任务书（仅本地）、[输入回执](audit/check_inputs.json)、[版本差异](audit/upstream_changes.csv)|启动版本、旧项目对象与本机差异。历史成果只读|
|[锁定范围](scope/targets_v1.csv)、[扩展](scope/extension.csv)、[覆盖矩阵](parameters/coverage.csv)|104 组、728 条、659 项适用。不要用新增线索缩小分母|
|[检索](evidence/search.csv)、[来源](evidence/sources.csv)、[实体](evidence/hosts.csv)、[部署](evidence/deployments.csv)|查找版本、摘要、计量边界、原始平台和拒用理由|
|[状态窗](evidence/windows.csv)、[通道](evidence/socket_readings.csv)、[对照](evidence/pairs.csv)|原始量的单位、起止和状态证据。新实验要求先核实实装和逐路覆盖|
|[状态参数](parameters/states.csv)、[正式原机表](parameters/approved.csv)、[候选差值](parameters/contrasts.csv)、[分布](parameters/pair_summary.csv)|代理和正式值分列。零与缺失不同|
|[空闲专题](idle/report.md)、[Kestrel 专题](kestrel/report.md)、[新增实测专题](newpairs/report.md)、[ORFEO](orfeo/minutes.csv)|原始复算、图表取数、时钟敏感性与局限。专题所列配对是总表的子集|
|[评分汇总](validation/summary.csv)、[逐条预测与拒答](validation/predictions.csv)、[验证说明](validation/README.md)|P 事前、K 标定、X 诊断的测试分母和依赖|
|[查询](results/lookup_guide.md)、[18 例结果](results/planning_answers.csv)、[场景核算](results/scenarios.md)、[字段字典](results/field_dictionary.csv)|批量和单条入口、物理节点去重、功率与电量单位|
|[补测](measurement_plan/README.md)、[验收](reproducibility/acceptance.json)、[重放](reproducibility/replay.json)|E0–E8 方案与空表，无设备执行。复现实测资料要求见下|
|[程序](run.py)、[依赖](reproducibility/requirements.txt)、[输入指纹](reproducibility/input_manifest.csv)、[公开版文件清单](reproducibility/public_manifest.csv)|清单不含本身与本地原始下载缓存。不得把原始缓存直接打包公开|

图表在 figures/，每张图有同名 PNG、SVG 和可复算 CSV。依次为 [01 范围](figures/01_coverage.png)、[02 硬件](figures/02_idle.png)、[03 状态](figures/03_candidates.png)、[04 扫描](figures/04_scans.png)、[05 模型](figures/05_models.png)、[06 规模](figures/06_scale.png)、[07 同机](figures/07_paired.png)、[08 留出散点](figures/08_holdout.png)。

## 本机重放

工作目录为研究仓库的 Node/step4。使用 Python 3.12，实际环境见[版本](reproducibility/environment.json)。本机运行解释器位于仓库的 step4/.venv/Scripts/python.exe，原项目虚拟环境未安装新包。以下用 python 表示相同环境的解释器。不要用 -O 关闭断言。

~~~powershell
python -B -X utf8 check_inputs.py --repo ../..
python -B -X utf8 run.py --replay
python -B -X utf8 lookup.py --input examples/planning_cases.csv --output results/planning_answers.csv
python -B -X utf8 tests/independent.py
python -B -X utf8 src/frozen4.py
~~~

第一轮重新解析本地资料和日志，第二轮从 Kestrel 派生窗与空闲提取数重算，同时重新读取其他来源，比较数据表和图件指纹。run.py --fast 可只重算第二轮，--tests 可只做验收。前两者都会刷新派生表。--tests 仍需历史原始资料。单独运行 lookup.py 不用下载。src/frozen4.py 使用本机启动前清单，不能在启动后补建或将它当成外部机器的基线。不要重新运行预登记覆盖已锁定范围。

报告 Markdown 属人工综合判读，不由模型自动改写。导出时运行 python -B -X utf8 src/delivery4.py，再运行 node src/print4.cjs 和 python -B -X utf8 tests/check_delivery.py，公开回执与交付清单按[专项步骤](revision/README.md)刷新。排版程序使用本机 Playwright、Edge 和微软雅黑，文稿分块发生变化时会检查页数与溢出。参阅[数据恢复、许可与验收范围](reproducibility/README.md)。

本次发布仅供复核，未发送补证邮件、开设付费设备或运行下一阶段。冻结与否留待研究负责人决定。
