# JointPower Step2　年度连续功率预测与联合验证

**提交科研复审　｜　未冻结　｜　synthetic · planning · formal=false**

[主报告 PDF](reports/JointPower_step2.pdf)　[Markdown](reports/report.md)　[验收矩阵](acceptance_matrix.csv)　[48 项明细](audit/subtests.csv)　[结果入口](results/)　[后端说明与数据字典](contracts/api.md)

先读报告第 1、8、9、10、11 页和 [限制说明](reports/issues.md)。A 2025 全年 135.018526 GWh，B 2040 闰年 5.445791 GWh，实际连续运行及跨进程独立重启。B 供冷请求累计 40 秒未满足，入口覆盖完整、室温未越限。C 为连续跨日 72 小时，D 只实调开年 72 小时。不能把 A/B 的差额归因为单独的年份影响。全部为工程规划结果，无实测精度结论。

## 离线复核

Python 3.12 标准库，在完整复审 ZIP 的解压根运行。无需本地模型权重。不得使用 -O。完整验收会打开约 400 MB 文件并解压大表，耗时随磁盘、并发和 CPU 变化。分卷恢复前核对包外 SHA256SUMS.txt。单一完整 ZIP 与分卷二选一。

~~~powershell
python -I -S -B -X utf8 verify.py --files
python -I -S -B -X utf8 verify.py C/base
python -I -S -B -X utf8 review/offline.py
~~~

第一条查全部清单摘要，第二条重建 C，第三条包括全部十套事件、窗口与实体交叉核算和专项离线验收。分卷可在包外使用以下命令还原到不存在的 ZIP 和新目录。

~~~powershell
python -I -S -B -X utf8 review/restore.py restored.zip unpacked
~~~

完整复审包和分卷的 SHA 见 review/receipt.json、parts.json、SHA256SUMS.txt。包外回执不递归放入包内。index.json 记录完整相对路径与摘要，不含清单本身。审查时应对照 [预交付验证](audit/delivery/independent.json)、[原数据及分卷检查](audit/business/negative.json)、[原始基线核查](audit/baseline/) 和 [真值隔离](contracts/api.md)。离线核查从独立封存的业务物理账、逐卡档案、实调回执、有效秒与热态重建，不能重新生成缺失权重对应的模型预测。

## 原工程带权重实调

以下命令在仓库根执行。需要完整本地业务原件、JP-1.3.2、可信 S8R2.1 与 raw_ratio_v2 工件和训练、设施原依赖。项目 Python 版本及包清单在 audit/baseline/before.json，单轨依赖摘要在 binding.json。六份 L 权重不能靠公开精简包重建。以下为完整十轨运行与原接口交叉检验的编排命令，会在 local 下按时间戳建立独立副本，不碰正式目录。会执行多年实算，请按数十分钟预留资源。

~~~powershell
& .\step4\.venv\Scripts\python.exe -B -X utf8 JointPower/step2/rerun.py
~~~

本轮按下述单轨接口和专项脚本实际执行。上述顺序复跑脚本也会对比事件、训练、刻钟、小时和汇总的签发值。数值环境或 gzip 软件版本不同可能引发字节差异，此时应先按量纲、完整性与离散状态独立排查。下列命令可任选运行，路径务必使用新目录。

~~~powershell
$py = '.\step4\.venv\Scripts\python.exe'
$n = 'JointPower/step2'
$t = "$n/local/run_$([guid]::NewGuid().ToString('N'))"
& $py -B -X utf8 "$n/run.py" inspect --config A --source Workload/step2/results/A_baseline_2025 --cache "$t/cache"
& $py -B -X utf8 "$n/run.py" resolve --config C
& $py -B -X utf8 "$n/run.py" simulate --config C --out "$t/C" --cache "$t/cache"
& $py -B -X utf8 "$n/run.py" simulate --config B --out "$t/B" --cuts 5097600 5184000 --cache "$t/cache"
& $py -B -X utf8 "$n/run.py" simulate --config A --out "$t/A" --cuts 15724800 --cache "$t/cache"
& $py -B -X utf8 "$n/run.py" simulate --config D --hours 72 --out "$t/D" --cache "$t/cache"
& $py -B -X utf8 "$n/run.py" simulate --config B --run restart --stop 5097600 --cuts 5097600 5184000 --out "$t/B2" --cache "$t/cache"
& $py -B -X utf8 "$n/run.py" resume --config B --run restart --checkpoint "$t/B2/checkpoints/5097600.json" --stop 5184000 --cuts 5097600 5184000 --out "$t/B2" --cache "$t/cache"
& $py -B -X utf8 "$n/run.py" resume --config B --run restart --checkpoint "$t/B2/checkpoints/5184000.json" --cuts 5097600 5184000 --out "$t/B2" --cache "$t/cache"
& $py -B -X utf8 "$n/run.py" query --config A --out "$n/results/A/base" --start "2025-07-29T14:45:00+08:00" --seconds 900 --host I0000001 --slot 0 --instance G01_000001 --cache "$t/cache"
& $py -I -S -B -X utf8 "$n/JointPower_step2_执行包/controls/check_results.py" --case B --export "$t/B" --audit Workload/step2/audit/B_leap_2040
& $py -I -S -B -X utf8 "$n/review/package.py" "$t/pack"
~~~

将 A 或 B 命令加 --run low 或 --run high 并更换输出目录即进行单条压力测试。同一时序不分月并行启动热状态。其余专项和实调对照见 [业务与展开](contracts/business.md)、[部署选择](contracts/choices.md)、[训练与非 GPU](contracts/hosts.md)、[设施](contracts/plant.md)、[敏感性](contracts/stress.md)。原始执行包见 source 与 JointPower_step2_执行包，包内控制值只由验收进程读取。tests 下脚本用于对应子项研究，protect、issue、matrix 等只适用本次研究建档，不能代替 verify.py。

## 研究阅览顺序

- results/{A,B}/base 为年度主算，restart、low、high 是并列独立轨迹。C、D 的 base 为 72 小时。季度或按月追溯可读刻钟、小时和日月表，具体主机、部署、任务使用 query。
- [A 高峰、低谷和模式切换](reports/A_trace.csv) 与 [B 同类追溯](reports/B_trace.csv) 连接到业务、部署和全年事件数据。按对应时段及 host_id 查 audit/expand 下同窗原模型的逐卡核验。
- [日差](reports/tables/daily_delta.csv)、[分月分项](reports/tables/monthly.csv)、[峰值与同窗对比](audit/stress/comparison.csv)、[计时](reports/tables/timing.csv)、[最大误差](reports/tables/absolute_errors.csv)。原始十进制比例和 64 项规则在原始输入与 selection.json.gz 中保留。
- 图形由 reports/plots.py 使用 Matplotlib 绘制，表由 reports/notes.py 生成，PDF 与 Markdown 由 reports/research.py 使用 ReportLab 同源排版。系统中文字体 Microsoft YaHei，可用 JP_FONT 指定可嵌入的中文字体文件。若需复画应先建立工作副本，更新后重新生成清单。
- local 仅为可丢弃的计算索引、试验和解压复核副本，不进入复审包。未上传 GitHub，未改历史冻结标识。
