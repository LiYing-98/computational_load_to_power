# External_Auxiliary_step1　辅助系统正常运行等效功率 v1.0.0

[8 页 PDF 报告](External_Auxiliary_step1_辅助系统功率建模研究报告.pdf) · [报告正文](report.md) · [复审索引](review/README.md) · [验收汇总](review/acceptance.json) · [接口原件](review/kit/docs/API.md)

**按同站、同投运范围的有效运行时长给定辅助末端固定均值。** 面积法需要显式提供经核对的密度，本次证据不支持通用默认系数。2.45 W/m² 和 296/24 kW 是特定人工试验输入。不能将任一数值设为默认值。

## 调用

核心只需 Python 3.10+ 标准库及 [auxiliary.py](auxiliary.py)。可将该文件单独复制到调用目录。示例采用人工输入，来源和范围见 [example.py](example.py)。

```python
import auxiliary as aux

known = aux.point(fixed_kW=4.9)
explicit = aux.point(area_m2=2000, q_W_m2=2.45)
zero = aux.point(fixed_kW=0, area_m2=2000, q_W_m2=2.45)
partial = aux.point(area_m2=2000)
windows = [{"start":"2026-01-01T00:00:00+08:00", "duration_s":900},
           {"start":"2026-01-01T00:15:00+08:00", "duration_s":300}]
s = aux.series(windows, fixed_kW=4.9)
print(s["rows"][0]["other_aux_kWh"])  # 1.225
```

- 正常工况末端平均有功功率以 kW 表示，面积为已投运主机房 m²，系数为 W/m²。固定值优先，0 与未知分开。无条件默认值为空。提供固定值时也须校验其余显式参数。
- 输出 mode 为 fixed、area 或 unknown，status 为 complete 或 partial。资料不足时 other_aux_kW 为空，missing_for_area 指出缺失项，也可直接给 fixed_kW。实际来源、授权范围和期间由调用层保留。
- 时窗严格提供 start 和 duration_s。时区用 Z 或 ±HH:MM，秒级起点，正整数秒，按绝对时刻连续。未知状态也检查时间轴。不填补断档，不改变输入。固定值在一批内恒定，分期投运需分段调用。
- 与 PSD 对接时只映射同站同窗的 start、duration_s、it_kW、cooling_kW、other_aux_kW。以新值覆盖原辅助列，已知零传 0，未知传 None。不得再叠加末端用电或损耗。辅助模块不接收即时 IT 负荷。

## 最简复核

在 step1 目录运行。研究、验收与独立复算均只用标准库，实际运行 Python 3.12.14。verify.py 核对交付清单及原包，在系统临时目录重新生成两批计算和工程情景，与归档逐项核对。四批结果对应字节一致，复跑脚本默认与首轮留档比较。

```text
python -B -X utf8 example.py
python -B -X utf8 verify.py
```

单独复审包不附上游代码。不传 --psd 时仅保留归档 PSD 回执，控制台明确说明未现场重跑；重新检查兼容性需传入[指定提交原版 psd.py](https://github.com/LiYing-98/computational_load_to_power/blob/463e5e2450dd4a1a503fd4b1826075ba4e56d3cd/External/PSD/step1/psd.py)。完整仓库中可用相对路径。

```text
python -B -X utf8 verify.py --psd "../../PSD/step1/psd.py"
```

## 逐步生成新批次

review/kit 是原始 ZIP 的逐字节展开，inputs 是三份标准输入的副本。交付正式复核用 run_03 与 run_04。以下示范使用新编号，若已有同名文件请换用未用编号。所有输出在 step1 内，勿写入原包或 PSD 目录。

```text
python -B -X utf8 review/kit/check_study.py --out review/kit_03.json
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 review/kit/accept_api.py --step . --out review/api_03.json
python -B -X utf8 review/kit/check_psd.py --step . --psd "../../PSD/step1/psd.py" --out review/psd_03.json
python -B -X utf8 study.py --data review/kit/data --out results/run_05
python -B -X utf8 study.py --data review/kit/data --out results/run_06
python -B -X utf8 review/kit/check_study.py --run results/run_05 --repeat results/run_06 --out review/study_03.json
python -B -X utf8 audit.py --data review/kit/data --run results/run_05 --out review/audit_05.json
python -B -X utf8 audit.py --data review/kit/data --run results/run_06 --out review/audit_06.json
python -B -X utf8 estimate.py --data data --out results/engineering_03.json
```

无 PSD 时仅跳过 check_psd.py，不能将此标为本机兼容验证通过。可选重绘需 Pillow，本次使用 13.0.0。默认用 Windows 等线，异机用 --font 和 --bold 指定中文字体路径。

```text
python -B -X utf8 charts.py --run results/run_05 --out figures_03
```

[证据表](data/evidence.csv)、[候选参数](data/parameters.csv)、[工程情景输入](data/engineering.json)与合成研究相互隔离。读表时按 UTF-8 和标准 CSV 引号规则解析，比例以小数保存。原始来源与适用限制见[取证记录](review/search.md)。未验证现场精度。
