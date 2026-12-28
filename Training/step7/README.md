# Training Step7　训练业务节点级功率与时序规划

**提交科研审查**　[中文主报告](reports/main.md) · [七项验收](audit/acceptance.csv) · [科研决策](results/decisions.csv) · [接口](reports/interface.md) · [复现](reports/reproduce.md) · [图件](figures/index.csv)

**已验证**　S01 Kestrel 每台四卡独占在运。19 次完成作业、103 个完整相对刻钟可对同窗 G 与 CPU 代理 Cp 的合计 K 评分。单台刻钟 MAE 在 LoRA 从常值 264.50 降至启动分段 42.89 W，在扩散训练从 177.55 降至分块 134.97 W。小时和累计电量的排序不同。39 项接口、62 项兼容、23 项追加、21 个日程均符合预期。

**条件判断**　只知占用时默认 F+C1。可信起点才用启动段，SD 阶段预测另需代表。整机 N 需另给差额或供电条件，未覆盖库存保留未知。十台 30 kW 零预留最有利试点的余量随刻钟覆盖从 +0.363 变为 −2.564 W，不能承诺台数。

**科学假设**　记录起点近似训练入场、历史代表相位可迁移、同档各台同质及平移不改变作业曲线，均须结合实际部署验证。

**未解决**　有效训练量、质量、全组实际速率、全路交流输入及空闲功耗证据不足。未标定真实完成时间、整机精度或生产年负荷。既有成果保持原审批状态。

## 两条最小路线

- 已知 Q。档位、正工作量和单位、相容的全组端到端速率及依据。例如 [SD-02 6001 样本](examples/given8_alt.json) 按外给 6.25 样本/s 得 960.16 秒。续给[映射与时段](examples/given8_alt_series.json)得在运 K 1.41764 kWh，质量与速率未经实测验证。
- 未知 Q。给平台、库存、日期与固定时差、时域、档位、作业起止和每台独占四卡部署。[一台 SD-01 占用 900 秒](tests/blackbox/F05.in)得 K 2711.19 W、0.67780 kWh，N 和完工结论未知。卡数不足以决定编组。

在本目录下用 Python 3.12 执行，无需联网。年度输出须使用新目录。

```powershell
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Get-Content examples/given8_alt.json -Raw -Encoding UTF8 | python -B prototype/run.py -
Get-Content tests/blackbox/F05.in -Raw -Encoding UTF8 | python -B prototype/run.py -
```

[历史回放](reports/history.md) · [时长、单机与预算](reports/resources.md) · [错峰及年度](reports/calendar.md) · [原始归属](audit/NOTICE.md) · [改编与异常](audit/adaptation.md)。本地 review 目录另附无自嵌的相对路径审查 ZIP 及校验清单。
