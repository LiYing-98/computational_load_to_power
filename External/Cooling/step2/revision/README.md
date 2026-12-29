# External Cooling Step2 v2.1.0 专项修订 · 科研审查稿

**程序及指定年度验收通过。** 六项物理输入可直接计算干式自然冷却。能力策略在工程估算组全年比固定策略多耗电约 77.75 kWh。工程估算假定 3 台各 34 m³/s，未通过真实设备或场站精度验证。版本尚未冻结，正式切换由续6决定。

| 审查目标 | 入口 |
|---|---|
| 结论、计算推导与局限 | [10 页 PDF](report.pdf) · [含跳转的报告](report.md) · [年度策略对照](runs/01/年度策略对照.csv) |
| 验收 | [验收说明](acceptance.md) · [验收矩阵](验收矩阵.csv) · [机器结果](acceptance.json) · [独立复算方法](independent.md) |
| 物性与工程假设 | [来源及排除理由](evidence.md) · [台账](data/参数证据台账.csv) · [具名参数表](data/profiles.json) · [工程配置](data/C.json) |
| 接入 | [续6调用、时标和缺口](API.md) · [文件示例](examples/file_case/) · [结果](examples/file_result/windows.csv) · [联合输入回放](runs/03/joint/closure/summary.json) |
| 基线 | [原始任务入口](kit/START_HERE.md) · [历史对照](history.md) · [测试迁移表](history/migration.csv) · [原目录保全](preservation.json) |
| 重建 | [第三轮命令及退出记录](runs/03/logs/) · [代码指纹](runs/03/environment.json) · [对比项](runs/03/rebuild.json) · [文件摘要](SHA256SUMS.txt) |

## 1　从解压后的本目录执行

使用 64 位 CPython 3.12，原环境为 Windows、Python 3.12.14。模型、年度计算、验收与重建对账只需标准库。画图需要 Pillow 13.0.0 和系统中文字体，优先使用微软雅黑或等线，另支持苹方和 Noto Sans CJK。重排 PDF 需 ReportLab 4.4.9 和 Deng.ttf、Dengb.ttf，默认 Windows Fonts 目录，可用 C2_FONTS 指定字体目录。这些软件和系统字体未打包。随包有历史必需快照、原始专项压缩包及解压的 kit。无需联网或读取父仓库。若另行刷新历史快照才需要原本地仓库和 Git 对象。

在新解压的短路径目录中打开终端，先验收交付内容。避免编辑器先改写换行符。随后从零重建。每次使用尚未存在的输出目录，禁止覆盖历史批次。

```sh
python -B -X utf8 verify21.py
python -B -X utf8 replay21.py --out runs/04 --reference runs/01
```

无绘图库时在第二行追加 `--numeric-only`，资源受限可再加 `--workers 1`。第一条核对实际归档文件及三轮证据，第二条独立生成所有数值、校验和图表，结束核对 242 项，差异落在新目录 rebuild.json。第三轮使用最终运行器，46 条子命令均返回 0。重建时不会再次生成报告、封包或改写发布校验表。

## 2　按审查顺序定位各步骤

[一键运行器](replay21.py)是实际执行顺序和依赖的完整清单。[日志](runs/03/logs/)逐项记录执行目录、命令、起始时刻、耗时、返回码和输出。用本目录替换日志中的 `<revision>`，新输出目录替换 `<run>`。下列是可选的分步核对方法。矩阵中引用 runs/04 的单项生成命令按相应步骤使用，需先生成上游输入，在独立空目录复现，不要在同一目录重复生成。

1. 检查 kit 和自测，独立运行 history.py，复现旧版缺陷。A 组来自 history/01/isolated/C2，不能用新版 H=0 替代。限读历史快照。
2. 由 kit/examples/make_year.py 生成 qa_year，调用物理与切换 generate，probe21.py 输出实值。接口用 interface21.py。下列命令直接复查交付的实值和 23 项迁移测试。

```sh
python -B -X utf8 kit/checks/verify_package.py
python -B -X utf8 kit/checks/physics.py check runs/01/physics_actual.json
python -B -X utf8 kit/checks/switching.py check runs/01/switch_actual.json
python -B -X utf8 kit/checks/interfaces.py check runs/01/interfaces_actual.json
python -B -X utf8 test21.py
```

3. 两策略运行 A、B、C 年度，逐日与跨月恢复、包内年检、新组独立复算。下面沿用第一轮驱动另跑 B 固定策略。能力策略改用 capacity，C 组在两条 years21.py 和独立复算命令增加 --config data/C.json，年检去除 --fixture。每组使用自己的结果根目录。

```sh
python -B -X utf8 years21.py --data runs/01/qa_year --out trial/B --strategy fixed
python -B -X utf8 years21.py --data runs/01/qa_year --out trial/B --strategy fixed --restart
python -B -X utf8 kit/checks/year.py trial/B/fixed fixed --fixture
python -B -X utf8 independent21.py --data runs/01/qa_year --run trial/B/fixed --out trial/B/fixed_audit.json
```

4. 三季主步、细化、独立重算、敏感性、联合回放、边界检查、出图及填表的完整命令见 [第三轮](runs/03/logs/)。可从已重建的数字结果直接绘图，重排报告时读取根目录 figures 内已审查的图片。

```sh
python -B -X utf8 plots21.py --root runs/01 --out trial/charts
python -B -X utf8 make_report21.py trial/reprint.pdf
```

## 3　原始证据及解释

- [年度原始输入](runs/01/qa_year/)按合成小时保持。各批次下 A、B、C 各分 fixed 和 capacity，目录内 hourly.csv、quarter.csv、monthly.csv、summary.json、events.csv、switches.csv、segments.csv.gz、end_state.json 按实际时间对账。[B 固定](runs/01/B/fixed/)和 [C 能力](runs/01/C/capacity/)可作检查入口。年度对照的参数路径中 qa_year 相对该批次，data 和 history 相对修订根目录。
- [分钟轨迹](runs/01/switch_trace.csv.gz) · [事件时间及前后持续时长](runs/01/switch_events.csv) · [反向统计](runs/01/switch_report.json) · [逐步边界试验](runs/01/edges/) · [首次越带原表](runs/01/interface/) · [三季驱动](runs/01/seasons/drivers.csv) · [预冷、限额及细化](runs/01/refinement.csv) · [年度复算误差](runs/01/year_errors.csv)。
- [第一次开发记录](runs/01/logs/)保留失败及更正痕迹。最终源码与第三轮原始输出为审查依据。各次运行均为同一情景的重建，不累加为新的年度样本。上游差异记录只证明抽取范围。站点精度验证需独立实测输入。
