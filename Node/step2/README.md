# Node_step2　GPU 与其他加速器的空闲功率

**在 43 个设备方向的 172 个状态目标中，47 个有条件估值，37 个有直接或近似依据，15 个有同条件直接实测。** 只有 H100 SXM 和 A100 SXM4 80GB 在本次收集的证据中支持受控同卡比较。规划时应先区分设备状态，再核对部署和功率端口。

[网页版分析导读](GITHUB_REVIEW_GUIDE.md) · [43 项功率速查](POWER_TABLE.md) · [一页摘要](reports/decision_brief.md) · [中文研究报告](reports/final_research_report.md) · [18 页 PDF](reports/final_research_report.pdf) · [公开版复核](reproducibility/README.md)

## 哪些状态能给出参考功率

| 状态 | A 同条件直接值 | B 条件近似 | C 未验证类比 | D 缺证 | 有值占比 |
|---|---:|---:|---:|---:|---:|
| 裸空闲 S0 | 5 | 14 | 3 | 21 | 22/43，51.16% |
| 推理服务清醒待机 S1 | 3 | 4 | 2 | 34 | 9/43，20.93% |
| 任务后持模 M-post | 7 | 0 | 2 | 34 | 9/43，20.93% |
| 离线引擎静置 M-engine | 0 | 4 | 3 | 36 | 7/43，16.28% |
| 合计 | 15 | 22 | 10 | 125 | 47/172，27.33% |

本次检索范围含 36 个 GPU、7 个其他加速器和 2 个整柜方向。四态分母只含前两类，按设备方向等权。新增发现、整柜与整机案例单列。初始输入能支持 16 格，检索后新增 31 格，另有 1 格从 B 升为 A。没有目标项目的装机清单或卡时，覆盖率不代表市场份额或项目能耗占比。

## 一个能计算的增量，一个应当留空的增量

- **H100 SXM**　Qwen2.5-7B、vLLM、TP4 默认策略的四卡组，从裸空闲 286.83 W 增至待机 502.34 W，约增加 53.88 W/卡。若 250 组同时复现，卡侧约增加 53.88 kW。[配对记录](analysis_pairs.csv) · [原始实验](https://github.com/Neutrino-Engine/gpu-parking-tax/blob/d807bee319bea802df3decb43a1375e624fa6ca6/data/raw/multi_gpu.jsonl)
- **B200**　一个受控实验的裸空闲约 185 W，另一研究在不同条件下约 138 W。另一组任务后持模约 246 W。缺少匹配的在线清醒无请求证据，S1 和对应待机增量留空。[状态与出处](reports/final_research_report.md) · [条件参数](analysis_parameters.csv)

## 直接读取结果

| 文件 | 分析单位与用途 |
|---|---|
| [planning_lookup.csv](planning_lookup.csv) | 43 个设备方向，四态及同组增量示例 |
| [planning_values.csv](planning_values.csv) | 172 个固定目标，含等级、适用条件、来源及缺口原因 |
| [coverage_matrix.csv](coverage_matrix.csv) | 366 行。按 denominator 区分主目标、诊断、整柜与整机 |
| [analysis_parameters.csv](analysis_parameters.csv) | 199 条部署和状态变体，按 parameter_id 查询。不同部署不能直接平均 |
| [source_register.csv](source_register.csv) | 来源族、原始网址、版本、定位和核验状态 |
| [analysis_holdout_summary.csv](analysis_holdout_summary.csv) | 按状态和留出方式比较相近设备回推误差 |
| [analysis_server_bases.csv](analysis_server_bases.csv) | 10 个代表配置及 1 个扩展案例。原状态有值 6/10，严格全卡裸空闲 0/10 |
| [analysis_scenarios.csv](analysis_scenarios.csv) | 功率核算、基准切换和误差情景，逐行保留单位与假设 |

![43 个设备方向的功率与证据等级](figures/01_coverage.png)

[全部图表与绘图数据](figures/README.md) · [研究范围](protocol/plan.md) · [复核导读](reports/review_guide.md) · [来源归属](NOTICE.md) · [本地研究验收记录](reproducibility/acceptance.json)

本目录是广覆盖版 v1.1 的公开研究结果，数据截点为 2026-12-20（北京时间）。[离线查询工具](planning_lookup.html)可下载后在本机浏览器打开。网页直接阅读请使用 [Markdown 速查表](POWER_TABLE.md)。第三方原件、输入执行包、完整搜索缓存、历史研究快照和本地运行环境未随附。[公开校验程序](reproducibility/review.py)仅使用 Python 标准库。
