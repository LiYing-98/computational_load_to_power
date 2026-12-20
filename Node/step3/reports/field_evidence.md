# 实装服务器空闲功率与分项同步复核

本专题新增核读记录 14 条，按所列配置键合并为 13 组。与既有样本合并时还要折叠同平台和来源族。这里的 12 条原报点包括 Sierra 等效节点、样本最小值与约数。另有 1 条双侧区间和 1 条组件估算。**未找到同时满足独立整机、同一空闲基准、同机全卡覆盖与同窗时间权重的新增 T1/T2 记录。** 三个同表差额只解释边界，不进入训练或独立验证。此处不另加总覆盖率。

可直接读取 [实装长表](../evidence/field/installed.csv)、[原件与支持文件](../evidence/field/references.csv)、[三个说明性差额](../evidence/field/differences.csv)、[单列的组件估算](../evidence/field/model_only.csv)。长表的 grade 指整机原报状态，B_grade 指差额适用性，B_use 约束用途。即使出现 B_b_W 数字，也须读取 B_use。空缺表示缺证。算术保留源表位数便于复核，精度受仪表和统计方法限制。

## H100 线索 L19–L22

|线索|核验材料|结果与处理|
|---|---|---|
|L19|[Kestrel 论文](https://arxiv.org/pdf/2604.07345) PDF p14–15、27、34–36，图 A.18|双 EPYC 9554、4 个 H100 SXM 80GB。空闲时 CPU 每插槽均值 64.1 W、标准差 4.8 W，GPU 每卡均值 72.5 W、标准差 0.1 W。按物理数量相加得到 128.2 + 290 = 418.2 W，只覆盖 CPU 与 GPU。论文仿真设 420 W，与分项算术量接近，文中没有给出由 418.2 舍入的确定规则或 AC 实测支撑。每插槽 338.6 W 来自压测。|
|L20|[OEDI 8651](https://data.openei.org/submissions/8651) 关联 [NLR 312](https://data.nlr.gov/submissions/312)。只读复查 CPU/step2 已存的同一发布包|README 明确指向 L19。原始目录共 615 个文件，包括 302 份 NVML、302 份 RAPL、7 份 JSON 与 4 份 vLLM 日志。前两类逐份查表头，功率列覆盖四卡、两插槽与嵌套 core 域，未见独立整机列。整包无名含 idle 的文件，这一点本身不能排除等待时段。模拟设施曲线不能回填单机实测。|
|L21|[Cooling Matters 原文](https://arxiv.org/html/2507.16781v1) §III、IV-A/B、V-A；[白皮书](https://dam-cdn.nvd.orangelogic.com/AssetLink/0212tck62726v73mqtf358x58j34h1ye.pdf) p3、6；[论文所链仓库](https://github.com/iscaas/HPC-Performance-Benchmarking/tree/0681def72ff3463525ae006973c05f71046c0e5e)|两台 HGX 8×H100，F01 液冷 1,780 W，F02 风冷 2,170 W。正文直接给均值。风扇 4/8 个，双路 EPYC 分别为 9474F/9534，故 390 W 差值不能只归给散热。论文写 RAM 1.5 TB，白皮书内存行误标风险较高，保留原单位。压测与训练时 IPMI 间隔 20 秒，空闲窗未详。公开仓库快照仅两份说明文件。|
|L22|[新论文](https://iopscience.iop.org/article/10.1088/2753-3751/ae2486)、[OSTI 全文](https://www.osti.gov/servlets/purl/3484620) PDF p6、10、14、21、28，[配套数据](https://doi.org/10.1184/R1/29067572.v1)|作者复用 BNL 的单机实测，再加入多机负载。正文讨论 1.8 kW，拟合基准 1.86 kW，回到 N05 原表一次计数。后文称 DGX，与 BNL 原文 HGX 有出入，不能补入 DGX H100 产品方向。|

[BNL 预印本](https://arxiv.org/pdf/2412.08602) p5、8、10 的表 1 列出 N05 空闲中位数 1,860 W，表述为 1 分钟采样。抽查 [IEEE 正式版](https://escholarship.org/content/qt6rm197hd/qt6rm197hd.pdf) PDF p4，确认 HGX 双路 EPYC 9354、六个 C13 输出口、208 V 三相 PDU，后门换热器由另一 PDU 供电。直接下载正式版失败，硬件文本经网页读取，数值按预印本表核算。不能由相同试验的另一版本增加硬件样本，也不能默认所有通道已经同窗对齐。

L22 三份配套文件逐个验证发布方 MD5。训练导出 116,644 行，其中 BNL 为 611 行，其他来自 SMC。测试导出 4,218 行，涉及 Dell 与 SMC。按运行标签汇总见 [L22_runs](../evidence/field/L22_runs.csv)。数据说明将 power 和 tot_power 分为不含、包含分摊互联的两种口径。两表均未给出独立的空闲运行标签或同窗全卡功率。低值或训练起止片段不能自动标为空闲。[数据包复核回执](../evidence/field/archive_checks.json) 保留文件校验结果、列名和仓库快照。

## 哪些数可以相减

|记录|原始口径与算术复核|局限|
|---|---|---|
|F03 Frontier|[OLCF 讲义](https://www.olcf.ornl.gov/wp-content/uploads/energy_consumption_2025.pdf) p6、9–11。主板 Cray PM 620 W，4 个 MI250X 模块约 90 W/个，差约 260 W。再扣 CPU 约 35 W 得 225 W，继续扣内存约 60 W 后约 165 W。|单模块内部双 GCD，不按 8 卡乘。PM 名义 10 Hz，示例只读取 accel2，图中的前后各 30 秒未给出全部卡序列。165 W 仍混有 NIC、控制器及其他贡献。|
|F04 Glinda|[Sandia 报告](https://www.craigulmer.com/data/2023/231004_glinda_standup.pdf) p17–19、37–39。系统开机空闲，IPMI 250 W，单张 A100 前转接板支路 12 V × 2.560 A = 30.72 W，说明性差 219.28 W。|系统通道粒度 25 W，规划只取约 220 W 的量级。作者用前转接板空载电流及卡内测量检查 GPU 支路。后转接板存在共享负载，不能再按 BlueField 支路直接扣除。报告 p17、18 主板编号不一致，保留服务器名及配置。|
|F14 Sierra|[LLNL 论文](https://kennyweiss.com/papers/Bertsch25.ijhpca.pdf) p3–6，表 1。POWER9 节点的 V100 共 4 张，GPU 合计 162 W，等效节点 500 W，差 338 W。|论文对照 360 节点分区电力仪表和 CSM 节点计量。大规模试验给出交换负荷及电源损耗经验值，空闲表的调整方式并不明确。仅限等效节点。|
|F10 Karolina|[PLUTO 论文](https://arxiv.org/pdf/2511.20337) p8–11，表 6。180 W CPU + 420 W GPU + 520 W 其他 = 1,120 W。扣卡得到 700 W。|其余组件由模型产生，T4 单列。原表同列每卡最低 55 W，8 卡应为 440 W，较 420 W 大 20 W。不能从合计与分项之间的代数关系证明估算正确。|

### 共享计量的两个实证

[Frontier 与 Portage 测点研究](https://arxiv.org/pdf/2604.06056) p13–14 揭示，即使都叫 Cray PM，接线也不同。Frontier 的 4 块 Cassini NIC 从基板取电，空闲网络时约 60 W 留在节点内，未进单 GPU 通道。Portage 有 4 个 MI300A，0、2 号 APU 与网卡共享支路，50 个节点上两条相关支路各比纯 APU 口径高约 30±2 W。误把两边定义混用会将 NIC 计重或遗漏。[柜级研究](https://dci.dci-gitlab.cines.fr/webextranet/_downloads/43fe8e60e798f54888f9024f651446ca/sharma_watt_2026_2.pdf) p7–8 表 2 的 937 和 1,801 是对齐后的 Frontier、Portage 空闲采样数，不能当成节点台数或空闲瓦数。多工况柜级回归不适合反推一个固定的节点损耗率。

[NVIDIA GB200 模组实测](https://github.com/NVIDIA/srt-slurm/blob/main/docs/cpu-power-telemetry.md) 在驱动 580.126.20、1 Hz、每工况 30–35 点下同时读取两卡自身功率、模块功率及 Grace 插槽。两卡均上报同一物理模块功率。[按原表复算](../evidence/field/gb200_module.csv) 得空闲时两卡 204 + 198 = 402 W，两个模块通道的均值为 (539 + 534) / 2 = 536.5 W，扣双卡和 Grace 96 W 后的算术余额 38.5 W。只加载 GPU0 时，GPU1 自身只升 4 W，其模块通道却升 191 W，印证模块共域。三个工况按表列圆整数复算余额为 38.5、38.0、37.5 W，与文中另报的约 38–42 W 应区分。该表只覆盖模块，未覆盖托盘、交换托盘、供电架或散热系统，不能填 GL06。

## 其他案例如何使用

- [Nef](https://sed-sam-blog.gitlabpages.inria.fr/goodpractices/poc/tools/2020/12/03/estimating-power-consumption-and-carbon-impact-of-deep-learning-on-nef.html) 报告 F05 和 F06 的 156 W、234 W 为样本最小值。与平均值并列时须标清统计量。[Perlmutter 抽查](https://conferences.computer.org/sc-wpub/pdfs/SC-W2024-6oZmigAQfgJ1GhPL0yE3pS/555400b489/555400b489.pdf) p2–3 对 16 个节点只给 410–510 W 范围，不能以中点代表观测。LDMS 原设 1 秒，丢点后研究有效间隔为 2 秒。
- [H100 评测](https://www.principledtechnologies.com/Dell/PowerEdge-XE9680-NVIDIA-H100-GPU-chatbot-TCO-science-0525.pdf) 和 [MI300X 评测](https://www.principledtechnologies.com/Dell/PowerEdge-XE9680-AMD-Instinct-MI300X-accelerators-chatbot-TCO-science-0525.pdf) 的表 1、8 与主报告 p6 支持原报 idle 数据。F08 4,802 W，F09 4,998 W，F13 4,802 W。F09 与 F13 实装均为 8 卡，后者任务使用 4 卡。两份测评有相同数字，未确认独立测量、仪表和引擎状态，不作裸空闲供体。测试配置的单个 NVMe 与成本假设中的 8 个须分开。
- [ASRock Rack](https://www.servethehome.com/asrock-rack-2u4g-rome-2t-review-amd-epyc-and-4x-gpu-server/5/) 的 440 W 为 208 V PDU 约数，[Tyan](https://www.servethehome.com/tyan-transport-hx-ft65t-b8030-amd-epyc-gpu-pedestal-server-review/4/) 的 520 W 仅确认供电电压。两者虽均为 4 张 A100 PCIe，无法排除机箱、散热与 PSU 配置干扰。ASRock 的单独截图有非零卡负载，拒绝拼成同步数据。
- [BUTTER-E](https://algoritmosverdes.gob.es/sites/default/files/2025-01/Measuring%20the%20Energy%20Consumption%20and%20Efficiency%20of%20Deep%20Neural%20Networks%20-%20An%20Empirical%20Analysis%20and%20Design%20Recommendations.pdf) p7、9 的 Eagle 组间比较可用来说明安装增量风险。双 Xeon Gold 6154、768 GiB、同存储条件下，双 V100 对无卡主机的组间差为 65 W 或 15 W。[分组对照](../evidence/field/quantile_contrast.csv) 使用九个月内各类节点的 2% 分位，不支持同一台主机加卡前后对比，不能倒推出单卡功率。
- [DGX B200 功率限制说明](https://docs.nvidia.com/dgx/dgxb200-user-guide/power-capping.html) 提醒，限制在 200 W 下的 GPU 仍可能报告超过设定值的闲时读数。这不能外推整机空闲上限，也不能消除既有不同策略的观测分支。[AMD MI300X 固件 24.11.03 说明](https://docs.amd.com/api/khub/documents/__vtUcYfNV2bGfTv5Ce3Cg/content) p5 将空闲期 Redfish 与带内读数可能相差约 100 W 列为修复项，不能将 100 W 视为当前版本固定修正量。

## 重放与局限

在 Node/step3 根目录执行 `python -B src/field3.py`，只依赖标准库，从人工复核录入的 curated.psv、decisions.psv、检索与原件日志重建实装及筛查表。[检索式](../evidence/field/search.csv) 包括 53 组共 56 条中英文查询，链接字段仅为检索时可解析的示例路径，命中数不代表独立研究数。[下载筛查](../evidence/field/screening.csv) 覆盖 84 次取件，68 次取得非空字节，包含重复、摘要、工具及无关命中。正文取数直接回到原表。查询为人工执行，搜索引擎排序不可保证重现。


[原件复核清单](../evidence/field/source_checks.csv)记录数值与术语定位结果。全文、原始数据与提取环境仅留本地。检索快照不代表新的独立样本。
