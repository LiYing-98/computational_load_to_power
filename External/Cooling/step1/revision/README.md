# 单区传统风冷功率预测与柔性调节 · Step 1 v1.0.1

**本地专项修订已完成，待独立科研复审。** 本目录是独立模型根目录。[复审索引](review/README.md) · [研究报告 PDF](output/pdf/External_Cooling_step1_v1.0.1_专项修订研究报告.pdf) · [报告 Markdown](report.md) · [接口文档](API.md) · [验收汇总](review/acceptance.json)

保留原 5 秒和 2.5 秒离散控制回归，修复输出切分、无关策略、长窗、变容量缺项和无效配对基准问题。固定控制周期试验单列。全部输出均为合成规划情景，未验证现场精度或签约容量。原模型、IT 和其他上游均保留原状。没有提交、上传或冻结。

## 1　从复审包开始

解压后进入包含 `cooling/` 与 `adapter.py` 的目录。普通计算无外网、上游工程、原始任务包或第三方依赖。已用 CPython 3.12.16 完成两次正式运行及一次独立目录复现。命令中的 python 可替换为当前解释器路径。复算文件请用未占用名称，程序不会覆盖原输出。

```shell
python -B -X utf8 verify.py
python -B -X utf8 examples/call.py
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 failures.py --out review/faults_new
python -B -X utf8 independent.py --exports results/run_01 --out review/recomputed_new.json
```

`verify.py` 检查交付清单、导出内容、代码及回执绑定。`independent.py` 使用独立方程从输入重建，不导入正式求解器。对照成果在[主批次](results/run_01/)和[重复批次](results/run_02/)，详见[逐文件比对](review/repeat.json)。审核既有摘要时应保留原始换行和字节。

## 2　一键重跑或单键回放

```shell
python -B -X utf8 study.py --out results/run_new
python -B -X utf8 independent.py --exports results/run_new --out review/independent_new.json
python -B -X utf8 verify.py --exports results/run_new --compare results/run_01
python -B -X utf8 run.py --template demo --baseline --out results/baseline_new
python -B -X utf8 run.py --case configs/interior.json --out results/interior_new
python -B -X utf8 run.py --template demo --replay C1 C 0.10 15 --refine --out results/strict_new
python -B -X utf8 supplement.py --out results/fixed_new fixed --mode C --dt 0.625
python -B -X utf8 supplement.py --out results/shift_new shifted --start 50400 --mode C --pre 15
```

最后三条分别回放 2.5 秒严格网格、5 秒固定控制下 0.625 秒积分、14:00 事件提前 15 分钟预冷。strict 的退出码表示轨迹计算完成，是否履约看 `result.json` 的 `feasible`。系统版本或压缩库变化可能影响原始字节，跨环境应结合独立数值复算判断。

## 3　底表导航

| 研究问题 | 数据与脚本 |
|---|---|
| 输入与计量 | [采用参数](data/parameters.md)、[实际配置](results/run_01/effective.json)、[时标设定](results/run_01/timing.json)、[IT 接口回执](review/link_01/connection.json) |
| 每个调度步、15 分钟、小时、日 | [原逐步轨迹](results/run_01/trace.csv)、[窗均值](results/run_01/windows.csv)、[小时](results/run_01/hourly.csv)、[主摘要](results/run_01/metrics.csv)、[守恒](results/run_01/conservation.csv) |
| 严格响应与网格变化 | [5 秒 273 键](results/run_01/flex.csv)、[2.5 秒 273 键](results/run_01/refined/flex.csv)、[对照](results/run_01/grid_resolution.csv)、[主策略切换](results/run_01/switching.csv) |
| 请求与观测隔离 | [时钟对照](results/run_01/diagnostics/discrete_clocks.csv)、[额外观测](results/run_01/diagnostics/cut_observations.csv)、[基准降容](results/run_01/diagnostics/baseline.json) |
| 三种履约 | [8 键判定](results/run_01/response.csv)、[数值比较](results/run_01/response_convergence.csv)、[固定周期底表](results/run_01/fixed/)、[连续性](results/run_01/fixed/continuity.csv) |
| 预冷与全日峰值 | [13 键摘要](results/run_01/scenarios.csv)、[分窗热电量](results/run_01/shifted/balances.csv)、[回放文件](results/run_01/shifted/) |
| 原稳态与惯性试验 | [几何](results/run_01/geometry.csv)、[效率](results/run_01/cop_sweep.csv)、[热容](results/run_01/heat_capacity.csv)、[阶跃](results/run_01/step_summary.csv)、[迁移](results/run_01/transfer.json) |
| 复算与验收 | [测试映射](review/testing.md)、[完整复算回执](review/independent_01.json)、[隔离运行](review/portable_01.json)、[原件保护](review/protection.json) |

压缩表为 gzip 内的 UTF-8 CSV。fixed 下文件名前缀由策略及积分秒数组成，0p625 代表 0.625 秒。cycles 为逐控制周期，steps 为逐积分步。shifted 文件名由事件起始秒、策略、预冷分钟组成。各批次 completed.json 收录输入及所有导出摘要，清单自身另由验收回执绑定。

## 4　图表、联调和进一步核对

```shell
python -B -X utf8 figures.py --exports results/run_01 --out figures_new
python -B -X utf8 review/check_report.py --out review/report_numbers_new.json
python -B -X utf8 make_pdf.py --out output/pdf/report_new.pdf
python -B -X utf8 review/compare_runs.py --out review/repeat_new.json
python -B -X utf8 review/portable.py --name portable_new
```

[六幅 SVG](figures/)由正式数据和修前实测回执产生。仅重制 PDF 需要 ReportLab 及微软雅黑常规、粗体字体，可用 `--font-dir` 指向含 msyh.ttc 和 msyhbd.ttc 的字体目录。原报告可直接阅读。`review/portable.py` 隔离复制计算所需文件，不使用旧结果求解，随后对照主批次。`review/lineage.py` 在有父目录 v1.0.0 时才可重跑历史导出比对。

实际联调需要原冻结 IT 目录，在同仓库运行 `python -B -X utf8 connect.py --out review/link_new`，也可传 `--it-root "<IT>"`。随包保留联调输出和摘要，未复制上游模型。执行包检查器由委托方单独保管。若持有独立执行包，在其根目录运行下列命令，STEP 始终指旧版 step1，REV 为其 revision 子目录。既有修前基准取自 [before_01](review/before_01/)，不覆盖。

```shell
python -B -X utf8 check_revision.py --phase after --step "<STEP>" --prior "<REV>/review/before_01" --exports "<REV>/results/run_01" --out "<REV>/review/after_new"
```

两轮验收、联调、独立复算及命令退出码均保存在 [review](review/)。[SHA256 文件清单](review/SHA256SUMS.txt)覆盖交付树，不含清单自身、临时目录、外层 ZIP 和压缩包核验回执。
