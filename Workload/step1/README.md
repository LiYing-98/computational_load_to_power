# 年度算力业务建模 · Step1 科研审查

[中文研究总报告](reports/final_research_report.md) · [训练样本](reports/history.md) · [抽样验证](reports/sampling.md) · [接口核查](reports/interface.md) · [验收汇总](audit/validation_summary.csv) · [审查与复算说明](review/README.md)

**审查范围**　2025 年业务验证序列，含历史特征、训练提交试验、50 MW 参考业务复算、在线及批量配对试验、接口读写和独立验收。未进行正式年度生产排程、训练模板迁移或全年全站功率联算。当前成果供独立科研审查。

[下载本阶段审查包](review/Workload_step1_review.zip) · [压缩包 SHA-256](review/Workload_step1_review.zip.sha256) · [发布文件清单](review/files.csv) · [原始证据缺口](audit/unresolved.md)

| 需要审查的问题 | 主要发现 | 复核数据 |
|---|---|---|
| 训练规模覆盖 | 超过 64 卡的作业占 91.0249% 卡时。没有据此删减业务 | [39 档规模](results/training/history/by_gpu.csv) · [模板差距](results/training/history/power_gap.csv) |
| 提交波动 | 周提交数变异系数由历史 0.542 降至回抽中位 0.076 | [百批回抽](results/training/sampling/bootstrap_comparison.csv) · [年度提交](results/training/sampling/period_decisions.csv) |
| 参考运行 | 活动实例数逐时一致，服务量逐时绝对误差各小于 0.0005 次 | [参考复算](results/reference/summary.csv) · [8,760 小时误差](audit/web_hourly_differences.csv) |
| 在线与批量 | 逐周归一化年均在线 26.5553%。β20% 使综合年均达到 46.5553%，β90% 有 18.13% 的批量到达量超期 | [配对分布](results/proposed/distributions.csv) · [队列](results/proposed/summary.csv) |
| 调用边界 | 只检查连续比例传输、物理占用及时间，不对功率精度下结论 | [字段](audit/interface/fields.csv) · [版本](audit/interface/versions.csv) |

![不同批量强度下的实际执行比例](figures/inference/02_duration.png)

**程序验收**　607 项通过、0 项失败、2 项证据不足。缺少上游完整原始筛选日志及网站逐作业运行证据。[逐项记录](audit/acceptance.csv) 给出容差、差异及参考来源。网页无法完整展现的明细可从压缩包查阅。

## 离线核对

在本目录用 Python 3.10 或以上版本执行以下命令。只使用标准库，无需网络或原始执行包。

```console
python -B -X utf8 review/verify.py
```

该命令核对公开文件的字节与摘要，以及历史规模、提交追溯、推理分布、逐窗队列和验收汇总。完整生成及原始对照另需研究执行包，具体见 [审查说明](review/README.md)。本目录只包含 Step1 发布内容，原有仓库占位文件不属于审查包。

## 从原始输入重新运行

完整重算需要原始执行包和仓库内对应版本的上游模块。将原包解压至下列路径或将 --bundle 改为本机实际的解包目录。在 computational_load_to_power 根目录，使用已安装依赖的 Python 环境执行一条命令。

```powershell
python -B -X utf8 Workload/step1/run_all.py --bundle "Workload/step1/source/Workload_step1_执行包"
```

Windows，Python 3.12.14，NumPy 2.3.5，pandas 3.0.1，Pillow 13.0.0。制图使用 Windows 中文字体（微软雅黑）。版本和路径见 [environment.json](audit/environment.json)。不安装外部依赖，不联网，不执行 Git 操作。脚本从自身位置定位输出目录，从当前工作目录解析可选的包路径。省略参数使用 [study.json](configs/study.json) 的相对路径。该入口对应本次固定快照，报告解释和图例也针对该版本。若变更输入或上游接口，请另立版本并重新审查文字和阈值。

输入为由研究者另行提供的原执行包解包目录中含 preflight.py 的那一层，保持原文件名。按 [experiment.json](configs/experiment.json) 读取研究配置。首验和末验检查校验清单。只读使用仓库内 Training/step7/revision/parameters/frozen.csv、JointPower/step1/revision 的读取器与样例配置、续1变负荷接口资料。具体源文件摘要见 [输入清单](audit/input_inventory.csv)、[模板证据](results/training/history/quality.json) 和 [接口版本](audit/interface/versions.csv)。E141 只提供参考参数，E159-web-3 与续7情景各自成账。原始档案指针、对照表和验收答案均不参与需求生成。

## 目录与程序

|任务书交付|实际文件与重算方法|
|---|---|
|入口与记录|run_all.py 全链执行。audit 下 initial_state.json 和 first_preflight.log 为首次现场记录。全仓状态清单只留本地。每次另存 run_*.log，并更新 run_status.json、统计、结果、报告和图。仅覆盖本阶段同名生成文件，若保留不同实验应使用独立副本。|
|历史与容量|src/history.py 输出 results/training/history/、figures/history/ 和 [历史报告](reports/history.md)。按秒核时间，按卡秒核总量。|
|训练验证|src/sampling.py 输出 results/training/sampling/、figures/sampling/ 和 [抽样报告](reports/sampling.md)。提交表保留抽序和源库号，rejected 仅记最后未取项。bootstrap_trace 用于复核每次抽样及置换。|
|推理|src/inference.py 与 src/common.py 输出 results/reference/、results/proposed/。前者为等效请求，后者按等效满负荷实例小时。两者共享 proposed 下的源周、配对索引、分布和绘图数据。每种情景逐窗见 hourly，逐批次去向见 batch_ledger，event_hour=8760 表示年界结转。|
|制图与汇总|src/visual.py 生成 figures/inference/ 与绘图表。src/report.py 合并 src/report_text.md 中的本次解释和重算的表格，生成 reports/final_research_report.md、audit/visual_check.png 和 audit/delivery.csv。|
|接口|src/interface.py 分开运行原检查器、连续读写、独立时间核算与反例。字段表、版本和数据见 audit/interface/，说明见 [接口报告](reports/interface.md)。|
|独立验收|tests/check_results.py 使用独立进程读取生成结果和验收材料，输出 audit/acceptance.csv、web_hourly_differences.csv 和 results/training/reference_hours.csv。tests/boundaries.py 检验规则。sampling.validate 反查样本与统计。所有检查组见 audit/validation_summary.csv。|

输出 CSV 为 UTF-8，部分含 BOM。按原标识读字符串，卡秒和队列整数刻度避免在表格软件中截断。重复试验在 audit 内的临时目录重新生成历史、抽样和推理业务文件并逐份比较 SHA-256。对照衍生表、图和时间戳不参加业务一致性判定。独立校验器可在本目录单独用 `python -B tests/check_results.py source/Workload_step1_执行包 .` 复核已生成文件。必验失败时入口以非零值结束，保留日志和已生成的结果，应先看最新的运行状态和时间，不能拿旧报告判定新运行。证据不足单独记录。

## 随机流和边界

- PCG64 的年度训练流为 SeedSequence([2026,k])，k 为 98、99、100。按目标时、原行、分钟顺序交替抽取。回抽与破坏关联对照分别取 [2026,201,i]、[2026,202,i]，i 从 0 至 99。
- 推理种子 2025 抽 53 个源周。3000 至 3099 各做一次全局与逐周配对。换种子 2027 重建六条推理路径验证结构，保留检查摘要。训练不同种子的结果见三段提交与百次回抽。
- 时间均按北京时间和左闭右开区间处理。前史按 8,760 小时平移，周模板和全年结果按不同维度追溯。未开展正式训练排程、功率模板迁移或联算。完整研究范围见 原包内的 `Codex_Workload_step1_研究任务书.md`。
