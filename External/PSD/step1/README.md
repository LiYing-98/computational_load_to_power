# External_PSD_step1　供配电功率计算 v1.0.0

[七页研究报告](External_PSD_step1_供配电功率建模研究报告.pdf) · [报告正文](report.md) · [复审索引](review/README.md) · [技术验收](review/acceptance.json) · [详细接口](docs/API.md)

**默认合成日的入口峰值为 1,224.724 kW，峰值窗内含 55.094 kW 供配电损耗。** 全天入口电量为 21,050.559 kWh，内含损耗 943.761 kWh。仅适用于本组合成输入和规划假设。技术验收通过，待科研审查。

## 直接调用

Python 3.10 及以上。在本目录或将本目录加入导入路径后运行。仅调用模型时单独复制 `psd.py` 即可。三项均为同站、同窗的设备端平均有功功率，单位 kW。以下使用人工输入。实测或外部预测接入时需记录站点、时间、单位和来源。若为 W 先除以 1000。

```python
import psd

p = psd.point(950, 180, 16)
print(p["center_kW"], p["supply_loss_kW"])  # 约 1200、54
p2 = psd.point(950, 180, 16, eta_IT=0.97, eta_nonIT=0.99)

rows = [
    dict(start="2026-01-01T14:00:00+08:00", duration_s=900,
         it_kW=950, cooling_kW=180, other_aux_kW=16),
    dict(start="2026-01-01T14:15:00+08:00", duration_s=300,
         it_kW=950, cooling_kW=180, other_aux_kW=None),
]
s = psd.series(rows)
print(s["summary"]["center_kWh"])            # None
print(s["summary"]["complete_center_kWh"])   # 300.0
```

- `it_kW` 是含机外共享设备的完整 IT 交流输入，默认经 UPS，`eta_IT=0.95`。`cooling_kW` 是制冷整机电输入，`other_aux_kW` 是独立辅助用电，两者默认不经 UPS，`eta_nonIT=0.98`。两项为可覆盖的整条路径效率。见[边界](docs/boundary.md)和[参数依据](docs/SOURCES.md)。
- `center_kW` 已含 `supply_loss_kW`。不再叠加变压器、UPS、线路损耗或 IT 加制冷小计。不得将热量、冷量或显热作为电功率。
- `None` 代表未知，显式 0 为真实零。缺项时只可读取已知小计及完整窗累计。若全零，综合效率为空。时间采用秒级 ISO 8601，带 ±HH:MM 或 Z，时长为正整数秒。非法批次直接抛出 ValueError 或 TypeError。

## 复现及依赖

模型、研究、测试、独立核对仅用标准库。建议使用验收环境 Python 3.12.14。直接在本目录运行以下命令。最后一条会校验交付清单及原包，在临时目录重新生成两批核心成果并核对，不覆盖归档。

```text
python -B -X utf8 example.py
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 verify.py
```

如需保存新批次，以下指令从本目录执行，使用从未用过的目录和编号。review 中的任务书、脚本、数据与原 ZIP 逐字节相同。可先运行无参自检，确认 kit_only 通过后再继续。

```text
python -B -X utf8 review/check_study.py
python -B -X utf8 anchors.py --out results/anchors_03.json
python -B -X utf8 study.py --data review/data --out results/run_03
python -B -X utf8 study.py --data review/data --out results/run_04
python -B -X utf8 review/accept.py --step . --out review/api_02.json
python -B -X utf8 review/check_study.py --run results/run_03 --repeat results/run_04 --out review/study_02.json
python -B -X utf8 audit.py --data review/data --run results/run_03 --out review/balance_03.json
python -B -X utf8 audit.py --data review/data --run results/run_04 --out review/balance_04.json
```

可选重绘依赖 Pillow。交付使用 Pillow 13.0.0 和 Windows 等线字体。其他系统可用 `--font` 与 `--bold` 指定支持中文的字体文件，输出目录须未使用。PDF 已附，阅读及核算不需要安装排版软件。

```text
python -B -X utf8 charts.py --run results/run_03 --balance review/balance_03.json --out figures_03
```

[运行记录](review/logs/)保存实际执行命令、退出码、版本与时长。路径中的 `<KIT>` 为原包独立解压目录，可用 `review/` 代替，`<STEP>` 为本目录。验收器仅用于验证，生产模块不加载文件、研究脚本或上游模型。PDF 与报告正文中的上游文档链接指向完整项目，复算包无需这些文件。
