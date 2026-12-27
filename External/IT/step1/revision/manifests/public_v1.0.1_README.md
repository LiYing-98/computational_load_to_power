# 机外共享 IT 功率模型  ·  External_IT_step1

**v1.0.1　｜　2026-12-27　｜　站点级、单情景、离线运行**

给定服务器交流输入曲线，补算机外网络、独立存储和机柜共享 IT。百台演示情景的机外功率为 **11.43464 kW**，完整 IT 日电量为 **13,151.139919 kWh**。未选模板时不自动估算。所有结果均属规划情景，未获现场验证。

[研究小结](report.md)　·　[结果图](results/day.svg)　·　[七情景对照](results/scenarios.csv)　·　[核对依据](docs/参数核对.md)　·　[复审入口](review/复审指南.md)

**网页版复审**　先看 [研究小结](report.md) 和 [七情景对照](results/scenarios.csv)。在本目录运行 `python -B public_review.py` 即可离线复算。公开目录含正式成果、参数、程序、研究数据和验收回执。原始任务包及内嵌该包的本地复审 ZIP 单独保留，详见 [复审指南](review/复审指南.md)。

## v1.0.1 输入与缺项规则

本次[专项修订及前后验收](revision/回传提纲.md)沿用首版公式、参数和 `demo32`。上方研究小结、`results/`、`audit/` 及原复审指南均保留首版内容。本次核验在 `revision/run_01/`。

- 服务器有读数（含 0）时，若有 `status` 列，只接受 `scenario` 或历史值 `upstream`。若有 `server_status` 列，只接受 `scenario`。两列分别去除首尾空白、忽略大小写后校验，保留 CSV 原文。空白或未登记状态拒绝该窗。缺列仍可用。旧 `it_status` 不参与判定。功率缺失应留空，不能用零占位，无状态列时无法识别此类误填。
- 可选 `server_kWh` 缺列、CSV 空白或 null 时跳过对账。给值必须为非负有限数。与 `server_kW × duration_s / 3600` 相差超过 **0.000001 kWh** 时拒绝该窗。低精度来源须先取得原始精度数据或另行核定适配规则。无功率时不从电量或参考值反推。联合电量仍按功率积分。
- 自填网络组声明 `optics_excluded=true` 且数量为正时，`extra_optics_W` 漏填或 null 只计已知机身小计，网络、完整机外和完整 IT 留空。确认无需追加时明确填 0。已含模块或使用库内设备时禁止追加。单窗 `trace.items` 和 CSV `external_trace` 保存显式声明。未声明的历史行沿用整机代理，不能据此推断真实光模块边界。
- 输入冲突先于机外缺项处理。冲突窗保留在表中，服务器、机外、联合三方均不累计该窗。仅机外缺项时仍可统计有效服务器功率。任一范围缺窗时该范围整周期电量、均值、峰值及峰时均留空。

## 一条命令运行

在本目录打开 PowerShell，运行 `.\demo.cmd`。脚本明确选用 `demo32`，输出写入 `runs` 下的新 CSV 和同名 `.summary.json`。本机已用 Codex 缓存中的 Python 验证。其他机器可用 Python 3.9 及以上版本，仅需标准库。

```sh
python -B batch.py --profile demo32 --out my_run/demo.csv
```

默认服务器输入为 [96 窗站点表](data/server_day.csv)。文件名须未被使用。换成自己的数据时，用 `--input` 指定文件，第一行保留相同列名。未填功率留空，明确为零才写 0。模板使用服务范围内的装机台数，不随运行卡数变化。

## 选择输入方式

| 已掌握的信息 | 命令选项，替换上例中的 `--profile demo32` |
|---|---|
| 暂无机外数据 | 去掉该选项。原服务器字段保留，机外和完整 IT 留空 |
| 已有完整设备清单 | `--plan examples/inventory.json`。复制并编辑分组、数量和设备键 |
| 已知全部机外功率 | `--example site_assumption` 用 12 kW 试算。实际使用时将 `{"total_kW":8.75}` 等另存 JSON，通过 `--plan` 指定 |
| 仅知网络 12 kW | `--example network_only`。保留小计，其余项及完整 IT 未知 |
| 有部分数据，明确用模板补其余项 | `--example mixed`。替换整个类别，明确指定 null 的类别不补值 |
| 明确没有机外设备 | `--example zero`。按完整合计 0 kW 处理，不虚构分项 |

[七个方案](examples/plans.json)供 `--example` 按键选择。`--plan` 接受其中任意一个方案对象。三类键为 `network`、`storage` 和 `rack_it`。每类给合计 kW、非空设备列表或 null。按台输入时 `count` 必须是非负整数，`unit_W` 与 `device` 二选一，`id` 在全站唯一。空清单不能代替 0。

- 可编辑 [设备表](data/catalog.csv) 和 [来源表](data/sources.csv)。功率填单台或单柜 W。只有明确排除光模块的自填网络行，才可同时给 `"optics_excluded":true` 和每台设备全部额外模块的等效交流输入 `extra_optics_W`。
- 可把 [演示模板](data/profile.json) 复制为 `data/profiles/project.json`，更换唯一的 `id`、依据、每组台数、设备键和数量，用 `--profile 新ID` 指定。规则为按全站正台数向上取整一次。编辑与复审分开进行，保留原版。
- 启停与扩容按原窗起点切换整份方案。示例从中午起把独立存储从 4 柜改为 5 柜，增加 `--changes examples/storage_change.json`。如变更发生在窗内，先按实际变更时刻拆窗。

## 接入现有程序

单窗函数可直接导入 [external.py](external.py)，输入和输出均为字典。仅调用模型需要该文件及相邻 `data/catalog.csv`、`data/profile.json` 和自建模板。程序运行不读取检查器和答案。

```python
from external import estimate, read_json

example = read_json("examples/single.json")
item = estimate(example["window"], example["plan"])
print(item["status"], item["shared_kW"], item["it_kW"], item["trace"])
```

站点 CSV 可用 [batch.py](batch.py) 的 `run(source, output, plan, site=..., series=...)` 或命令行。以下使用 V0.2 的实际模型导出副本，最后一条命令需处于原仓库中。

```sh
python -B batch.py --input examples/v02_model.csv --site planning_site --series day --profile demo32 --out my_run/v02.csv
python -B batch.py --input ../../../cluster/step1/results/facility_input.csv --site planning_site --series day --profile demo32 --out my_run/cluster.csv
```

- V0.2 原表须有 `scope=服务器集群功率` 及 `boundary=AC_input`。在命令中明确站点与情景名。仅有任务或设备组明细不可作为站点表。cluster 交接表按 `scope_id` 识别站点，仅选 site 行，跳过 rack_group。
- 表内的 `slot` 为非负整数，`start` 为含 UTC 偏移的 ISO 时间。按实际区间比较，时长为正秒数。默认周期从首窗所在当地日的零点开始，共 86,400 秒。其他周期、首段缺失且偏移发生变化时，显式给 `--start 2026-01-01T00:00:00+08:00 --seconds 86400`。缺窗不插值。
- 输出保留上游原字段，补填原空白 `shared_kW`、`it_kW`，另列三类功率、已知机外小计、机外及 IT 电量、来源和状态。原表的 `status`、`it_status`、`missing_reason` 等仅反映上游。新增 `shared_status` 指机外完整性，`combined_it_status` 和 `external_status` 指本次联合结果。`external_trace` 含每组数量、参数和来源。原始文件不写回。
- `scenario` 表示声明范围闭合，`partial` 表示仅部分可算，`not_connected` 表示未给方案，`rejected` 表示冲突。单窗拒绝时全部模型数值为空。批量可定位的错误行保留原因并继续，退出码 1。文件结构冲突、已有机外或 IT 值、跨站混算、重复或重叠时段等整表拒绝，退出码 2。缺数据的有效情景可正常导出。
- 汇总分别列出服务器、机外与完整 IT 的 `valid_s`、`known_kWh` 及整周期统计。已知电量只累计对应范围完整的窗口。全无有效窗时仍留空。缺窗时 `period_kWh`、`mean_kW`、`peak_window_kW` 留空。平均功率按时长加权，峰值取窗平均功率最大值。
