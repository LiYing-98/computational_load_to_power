# JointPower 第 1 阶段 · 训练与在线推理混合业务下的智算中心全站功率预测

**主算例 E3 的入口日电量为 17,097.927 kWh，最大需量为 795.220 kW，出现在北京时间 13:15 至 13:30。** 日负荷率 89.59%，供配电损耗 759.768 kWh，日 PUE 1.292299。混合站有 100 台推理机和 8 台训练机。仪表边界为站内配电变压器上游。

[中文报告 PDF](report.pdf) · [Markdown 正文](report.md) · [日指标](results/run_01/daily.csv) · [窗口明细](results/run_01/evidence.csv) · [情景差异](results/run_01/differences.csv) · [验收对照](review/验收对照.md)

|研究问题|复算结果|
|---|---|
|加入训练业务|E3 相较 E1 多 103.009 kWh，峰值提高 26.063 kW。共享 IT 保持四组。|
|两个作业提前 10 小时|E4 最大需量降低 26.063 kW，峰窗不动。入口少用 2.866 kWh，训练量及台时不变。|
|室外温度整体偏移|E5L 与 E5H 的日电量分别变化 -333.304、+337.261 kWh。|
|训练在运差额 200 W/台|E6 使 IT 增加 6.400 kWh，入口增加 8.293 kWh。|
|用固定比值替代联合曲线|固定 1.30 低估峰值 18.925 kW，同日匹配法低估 23.524 kW。两法均有 3 个并列峰。|

## 独立科研审查

[复审说明与校验范围](review/README.md) · [改参算例的完整输出](audit/one_case/) · [正式示例运行](audit/example_batch/)

## 离线复核

在仓库的 JointPower/step1 目录或解压后的本 README 所在目录运行。使用 **Python 3.12**，本机验收版本 3.12.14。计算和测试均只依赖标准库。`upstream/` 附上游原始文件的最小副本，使用 `grid_snapshot` 重建推理，真实调用训练、共享 IT、风冷、辅助与供配电程序。不需要网络、权重、原始遥测或原机绝对路径。下列命令使用任一可用的 Python 3.12 解释器替代 `python`，输出均用新目录或新文件名。

```text
python -B -X utf8 review/verify_files.py
python -B -X utf8 review/check_chain.py --first results/run_01 --repeat results/run_02 --out review/recheck.json
python -B -X utf8 reproduce.py --root upstream --out replay_01
```

第一条核实复审 ZIP 内的文件清单，适用于复审包和仓库目录。第二条复算两批归档中的分项、状态、峰值、热平衡和各组差值。第三条从零开始，依次执行任务包自检、示例、28 项单测、两次批处理和原验收器。成功回执位于 `replay_01/review/accept_01.json`。新一批不用与归档共用任何结果缓存。本机正式运行的命令、进程返回值与耗时见 [执行清单](review/execution.jsonl)。

## 单次调用及输入替换

```text
python -B -X utf8 example.py --root upstream --data inputs/one_case
python -B -X utf8 study.py --root upstream --data sources/execution/JointPower_step1/data --out results/new_01
```

在完整仓库本地目录运行时，`--root ../..` 指向原始工作树，`--root upstream` 指向独立副本。`--only E1 E3` 可单独选情景。交给后续程序的接口为 `study.run(root, data, out, only=None)`，四个参数依次为已有模型根目录、可替换输入目录、新输出目录、可选情景名列表。返回汇总表字典和按情景组织的时序记录。当前接口限定一个完整合成日和自然刻钟，热过程内部用 5 秒步长。只给年度总量、请求或 Token 总数时不能调用完整预测。

- [数据字典和替换示例](inputs/数据字典.md)列出字段、时间、来源、缺失、单位和限制。[原始固定输入](sources/execution/JointPower_step1/data/)供正式基准，`inputs/one_case` 调整了首窗需求，不能拿它通过原固定算例验收。
- [推理继承](audit/inference.md)、[训练继承](audit/training.md)、[设施计量](audit/facility.md)说明调用关系。推理主批使用原模型发布点。完整本地模型另以 artifact 和 frozen 两个入口逐窗计算，结果在 [audit/live](audit/live/)。其中包含调用证据和版本，不附权重。复算权重需要原仓库、受信模型及兼容环境，命令见推理说明。
- [本地版本差异](audit/研究继承与版本.md)和[前后摘要](audit/upstream_after.json)记录实际核查范围。`inventory.py` 和 `prepare_slice.py` 是本机归档辅助程序，普通复审无需运行。公开版程序调用证据使用工作目录占位符，复算时用命令参数指定新位置。
- [正式第一批](results/run_01/)和[第二批](results/run_02/)均保留八张结果表、输入摘要、完整 calls 目录和清单。`windows.csv` 用于对外数据接口，`evidence.csv` 提供逐窗电热与状态字段，`coverage.csv` 列每项覆盖，`peaks.csv` 列全部峰窗，`deltas.csv` 给同窗差值。`pue.csv` 只含 E3 与两种简化法。
- [图件](figures/)含 7 张矢量 PDF、PNG、制图数据及作业时间。复排本次固定研究报告可运行 `python -B publish_report.py --out report_copy`。仅复排需要 ReportLab 4.4.9、Poppler 的 pdftoppm 和 Windows 等线、Arial 常规及粗体。其他系统可设置 JP_FONT_Regular、JP_FONT_Bold、JP_FONT_Latin、JP_FONT_Num 指向相应 TrueType 字体。正文解释专用于归档日，修改输入后应重新分析，不能用固定报告生成器自动下结论。

## 研究结论范围

这是指定配置和日程的情景计算。训练按 M0 用 GPU 及 CPU 代理近似整机，基准在运差额取 0，非作业时段按状态表明确断电。机内剩余、共享设备分组、房间风冷、照明和供电效率均受给定假设限制。尚无独立同站实测精度、年电量、实际节能率或可靠容量结论。技术检查通过，待科研负责人独立审查。

训练参数沿用既有 DOE / NLR / ALLIANCE 研究材料。[署名及声明](upstream/Training/step7/revision/audit/NOTICE.md)与[资料使用范围](upstream/Training/step7/revision/audit/rights.md)随附。
