# 数据表定位
[总览](README.md) · [计算表行数](audit/table_counts.csv) · [字段含义与事前边界](data/dictionary.csv)

文件采用 UTF-8，CSV 使用英文列名。时间为秒、功率为 W、能量为 kWh，其他单位见各自后缀。coverage 用 0–1，pct 用百分数。空白表示缺失、未核实或不适用，结合 reason、notes 及原分支解读。优先按 source_table 回查，附加列只在对应分支生效。GitHub 大表显示被截断时，先用下表的小表和分支摘要。所有图均有 [PNG、SVG、源表和脚本](figures/index.csv)。

|问题|入口和键|读数规则|
|---|---|---|
|来源版本和重复|[sources](sources/sources.csv) 按 seed_id、source_id、family_id、version、locator；[检索](audit/search.md)|S15 含多个版本。S03→S04 按轨迹回连，S13与BNL复引不增样。S02论文本、录用本、白皮书只计一次。S01原始与派生只计一次|
|工况与设备|[runs](data/runs.csv) 的 run_id 唯一，关联 [hardware](data/hardware.csv) 和 [windows](data/windows.csv) 的 window_id|原作业与调用用 family_id、original_job_id、attempt_id 组合。S15a 要连 [pause_links](boards/pause_links.csv)；host_id 与编号只在来源声明的范围内有效。S04 每个端口另表，卡数不等于实测卡数|
|计量和缺项|[覆盖](results/coverage.csv)、[排除](data/exclusions.csv)、[证据分级](results/readiness.csv)|按目标、证据和统计单位分别核对候选、纳入、排除、待定。无原始对象的来源见来源表。不同通道原生窗与跨通道交集分开，不能相加|
|作业与配置|[功率](results/power_stats.csv)、[对照](results/contrasts.csv)、[时间尺度](results/temporal.csv)|同一 stat_id 只有一套权重。逐对差均为右减左，分母非正或不可比时留空。分支有效段不得与全程等同。时间箱只表示已观察平均，不能还原尖峰|
|节点和论文|[汇总](data/literature.csv)、[S02](node/cooling_pairs.csv)、[S03](node/kilt.csv)、[S04](node/smc.csv)、[事件](node/events.csv)、[阶段](node/phase_nodes.csv)|论文摘要不展开。计时 AC、DC、管理读数、含分摊互连的 tot_power 分开。B、R 缺实测，故 [components](results/components.csv) 只有表头|
|补充来源|[MIT 分组](survey/mit_groups.csv)、[MIT 窗](survey/mit_power.csv)、[RRZE](survey/rrze_directory.csv)、[Acme](survey/acme.csv)、[阿里](survey/alibaba_training.csv)|MIT 的观测窗口与调度记录时钟独立。RRZE 论文是吞吐，调度源只描述工作负载，不补功率|

## 两个可直接追踪的实例

- [N10742766](nlr/jobs.csv) 去除 N 得作业编号，在 [nlr_map](sources/nlr_map.csv) 查到 8 对日志。路径中的主机名已替换为代号，按成员 SHA-256 可定位。时间以各流共同起点为 0，原日期时间为来源当地读数，未转 UTC。observed、inner80、inner60、strict 是同一记录的多套口径。mean_W 是四卡按节点均摊，G_group_W 和 G_kWh 对应全部参与卡，per_card_W 仅是均摊。[分箱](nlr/temporal.csv) 的 GPU4 和 CPUproxy 均按节点均摊，window_ref 指向相同掩码的整组记录，不能混读。原生 GPU0–3 及 top0、top1 和双路和在窗口表按 host_id 保留。[对照](nlr/between.csv)的组合数不增加独立性。
- [S15 单卡点表](boards/plot.csv) 选择 study=core 查看 W3、W4、W5；study=boards 查看固定 1500 个计量循环。通过 windows 字段定位各相邻窗，利用 [分组对比](boards/contrast_groups.csv) 回到 [逐对](boards/contrasts.csv)；S15-0507 至 S15-0515 为 W3 的跨型号比较。

部分原始文件按许可只存本地。本目录没有以原始主机名作为可分享样本键。未做数据再发布许可的全面法律判断。
