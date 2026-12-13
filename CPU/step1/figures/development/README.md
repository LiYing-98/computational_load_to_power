# CPU_step1 图件

图中代理量为 zone 0 与 zone 2 在同一窗口内的功率之和（proxy_only），物理域身份未确认。测量诊断图单列各区。比例和映射误差贡献均不代表整机指标。

[图件索引](figure_index.csv) · [运行身份](source/run_identity.csv) · 图件源表以 run_id 对应主表。运行数按唯一 run_id 计，模型数按不同 model_id 计。模型数不代表独立硬件数或模型家族数。

在 CPU_step1 下使用 python -B scripts/figures.py --development 可从对应阶段机器表生成图件。阈值、相对贡献与 CV 在绘图时由小数转换成百分比。

| 图件 | 运行 / 模型 | 文件 | 数据 |
|---|---:|---|---|
| 03  稳态窗口内的代理功率与相对贡献 | 218 / 17 | [PNG](03_distribution.png) · [SVG](03_distribution.svg) | [运行](source/03_distribution.csv) |
| 04  按GPU 卡数观察代理功率与相对贡献 | 218 / 17 | [PNG](04_by_gpu.png) · [SVG](04_by_gpu.svg) | [运行](source/04_by_gpu.csv) |
| 09  实测 GPU 总功率与代理功率的关系 | 218 / 17 | [PNG](09_measured.png) · [SVG](09_measured.svg) | [运行](source/09_measured.csv) |
