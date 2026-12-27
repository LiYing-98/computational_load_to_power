# Training Step6 扩展研究 1 · 网页版审查导读

**研究问题**　已知训练服务器配置与占用计划时，剩余功率可以简化到什么程度，误差会怎样影响用电量、峰值和可部署台数？

[中文主报告](reports/main.md) · [20 页打印版](reports/Training_step6_exp_1.pdf) · [六项验收](audit/acceptance.csv) · [完整审查包](Training_step6_exp_1_科研审查包.zip) · [复核指南](reproducibility/README.md)

T01、T02、T03、T06 通过。T04 和 T05 已完成可执行部分，独立整机验证受计量证据限制。研究状态为 `completed_with_blockers`，等待科研审查。全部 47 项参数均未获批。

## 按问题定位原始证据

| 审查问题 | 对照材料 |
|---|---|
| 30 kW 下部署 9、10、11 台的临界点和误差容限是否分清？ | [预算](results/budget.csv)、[临界两侧](results/critical.csv)、[手算](tests/hand.csv)、[能量影响](results/effects.csv) |
| G、C、C_proxy、B、R 与 R_proxy 的边界是否一致？ | [设备台账](results/boundary.csv)、[槽位](results/slots.csv)、[分路损耗](results/psu.csv)、[供电耦合](results/coupling.csv) |
| 规格、实验室条件、实装情况和论文表值如何区分？ | [来源登记](audit/sources.csv)、[配置](config/catalog.csv)、[认证筛查](results/epa_support.csv)、[参数分级](results/parameters.csv) |
| 46 个父作业已命中，为什么还不能计算真实整机差额？ | [逐作业调度](results/jobs.csv)、[月分区对照](audit/month_control.csv)、[计量清单](audit/measurement.csv)、[分母](results/support.csv)、[覆盖](results/coverage.csv) |
| 三种方案是否在相同支持下比较？长任务能否使用常值？ | [方案](results/models.csv)、[留出资格](audit/holdouts.csv)、[同源删格](results/paper_summary.csv)、[双时钟](results/eagle_shape.csv)、[长记录](results/eagle_long.csv) |
| 原型如何处理不完整日程、部署和计量？ | [接口](reports/interface.md)、[35 个计划](results/plans.csv)、[回归](tests/regression.csv)、[独立核算](tests/independent.csv)、[复跑](reproducibility/replay.json) |

30 kW 供十台独立单机四卡扩散作业时，每台 288.81 W 是无预留条件下的**容量上限**。假设整机 3,000 W、总容限 3%、分项上界 30 W 和 10 W 时，50 W 是**剩余项误差预算**。两者都不能当作运行剩余功率。正式整机时序和同区间电量缺证，论文工况与双时钟诊断不能代替独立实测验证。

## 下载与复核

仓库展开了本阶段正式交付的 260 个文件，含[文件清单](reproducibility/files.csv)本身。上述 ZIP 只包含这 260 个文件，保留原始目录结构。原有 `test.txt`、本导读与 ZIP 本身均在科研清单之外。清单核验要求目录内没有额外文件，建议在空目录中解压 ZIP，进入 `Training_step6_exp_1` 后运行以下命令。

```text
python -B src/verify_delivery.py
```

解压后可离线打开 `reports/main.html` 与 `reports/decision.html`。代码回放所需的冻结依赖、授权原档、运行缓存以及可单独核验的范围见[复现说明](reproducibility/README.md)。原档及运行缓存不随本次上传。使用数据时遵循[来源与许可](audit/NOTICE.md)。

审查包 SHA-256 为 `26be13d05c71aa9ebeff7497801f6ba4bac318b73426f73769242091941769e6`。
