# External / Cooling / Step2

双工况制冷功率模型 `cooling2/2.0.0`，研究审查稿。所有结果来自具名合成情景或上游合成算例。当前不具备现场设备独立精度结论。

| 阅读目标 | 入口 |
|---|---|
| 研究结论与图表 | [8 页报告](report.pdf) · [含数据链接的正文](report.md) |
| 验收和开发中发现的差异 | [分项结论](acceptance.md) · [机器可读结果](review/acceptance.json) |
| 接入续6 | [API](API.md) · [单窗与恢复示例](demo.py) · [文件批量](bridge.py) · [R1b 对账](review/r1b.csv) |
| 冷源参数依据 | [推导、引用与外部检验](evidence.md) · [证据台账](data/evidence.csv) |
| 保留历史成果 | [上游版本与原版回归](legacy.md) · [工作区核验](review/preservation.json) |
| 任务原件 | [开场](review/kit/START_HERE.md) · [执行版任务书](review/kit/Codex_External_Cooling_step2_研究任务书.md) · [驱动摘要](data/year_2026_01/input_summary.json) |
| 复审定位 | [运行清单](review/runs.md) · [文件校验](review/SHA256SUMS.txt) |

## 直接运行

在本目录中运行，使用 Python 3.12。模型、批量、测试、独立复算与结果重建只需标准库。制图使用 Pillow 13.0.0 和中文字体。PDF 使用 ReportLab 4.4.9、Pillow 和 Deng.ttf、Dengb.ttf，外部字体目录可用 C2_FONTS 指定。原始运行环境详见 [generate.json](review/generate.json)。无需访问网络或设置令牌。

```sh
python -B -X utf8 test_cooling2.py
python -B -X utf8 demo.py --out demo_new
python -B -X utf8 bridge.py --data demo_new/batch --strategy capacity --out bridge_new
```

## 独立复算已有结果

输出路径需选未使用的名字。局部检查只读包内测试输入，实际调用程序和判据。两个独立审计程序只读原始输入与被审结果，不导入被审模型。所有比较保留未舍入值。建议再按下节从头生成。

```sh
python -B probes.py probes_new.json
python -B review/kit/checks/check_probes.py probes_new.json
python -B independent.py --data data/year_2026_01 --run results/fixed --out fixed_check.json
python -B independent.py --data data/year_2026_01 --run results/capacity --out capacity_check.json
python -B seasonal_audit.py --data data/year_2026_01 --run results/seasons --out seasons_check.json
```

## 从原始驱动重建

```sh
python -B review/kit/examples/make_year.py data_new
python -B run.py --data data_new --strategy fixed --results results_new
python -B run.py --data data_new --strategy capacity --results results_new
python -B run.py --data data_new --strategy fixed --results results_new --restarts checkpoints_new
python -B run.py --data data_new --strategy capacity --results results_new --restarts checkpoints_new
python -B studies.py seasons --data data_new --results results_new
python -B studies.py sensitivity --data data_new --results results_new
python -B charts.py --results results_new --out figures_new
python -B make_report.py report_new.pdf
```

绘图和排版分别读取年度表及本版 Markdown 正文。最终报告中的数值解读已按本次结果撰写。改用其他参数时需重新核对结论。`run.py` 仅用于任务书的完整合成年，不接收缺口或混合时长作为合格年。一般时序请按 [API](API.md) 传递。

`rebuild.py` 也可在临时目录独立生成并核对归档文件。将以下命令中的 fixed 依次替换为 capacity、seasons、sensitivity、checks，同时更改输出文件名。压缩文件比较解压内容，时间戳不影响检查。

```sh
python -B rebuild.py fixed --out fixed_rebuilt.json
```

## 保留旧版的专项核对

在原项目相对路径运行下列三条命令。若只持有本阶段独立压缩包，已有全部年度与季节仿真所需材料。旧版回放、跨版本和续6样例对账另需 [Cooling 466652b](https://github.com/LiYing-98/computational_load_to_power/tree/466652b3e2d18ebb42453099a380461c6457c90d/External/Cooling/step1/revision) 和 JointPower R1b 的本地来源与结果。不要用其他版本直接替代。旧版回放独立进程执行，避免同名模块混载。

```sh
python -I -B -X utf8 legacy.py --repeat
python -B -X utf8 dx_compare.py --repeat
python -B -X utf8 crosscheck.py --out crosscheck_new
```

## 年度输出索引

- [固定温度](results/fixed/)与[能力策略](results/capacity/)目录同构。hourly.csv、quarter.csv、monthly.csv 为逐时、刻钟和月汇总。summary.json 为年度统计，end_state.json 为完整末态。
- [固定切换](results/fixed/switches.csv)和[能力切换](results/capacity/switches.csv)只列真实切换及保护，events.csv 补充初始化与启停。exceptions.json 列保护、缺口、越带。segments.csv.gz 为完整的等值步游程，start_s 从年初算，repeat 为原生步数。duration_s 已含全部重复步。trace.sha256 每行核对一个刻钟返回对象，含各分段和状态。
- [三季轨迹](results/seasons/)含 72 小时输入、分段压缩明细、事件、驱动窗和汇总。[敏感性](results/sensitivity/)提供 14 组结果与缺口清单。[审查目录](review/)另存未通过的开发样例和复验，最终有效批次以 [验收说明](acceptance.md) 为准。

资料仅存本地，等待科研审查。
