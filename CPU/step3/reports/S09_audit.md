# S09 · NLR Kestrel 的增量取证

[官方目录](https://data.nlr.gov/submissions/312)列出的最新 dataset.zip 是 v2（catalog.html 287、323–332 行），修订说明指向 README，DOI 10.7799/3025227。没有新的逐主机拓扑或配套空闲日志。[论文](https://arxiv.org/pdf/2604.07345v1#page=14)仍为 v1。直接读取 step2 已冻结的运行主账、窗口均值及计量裁决，未重复下载归档或拟合。三个作业的 Slurm 资源均为 128 CPU、4 GPU。运行映射保留匿名主机码。2,426 次调用中，finite_000687 和 finite_000709 缺执行窗，维持 B。

[Kestrel 说明](https://natlabrockies.github.io/HPC/Documentation/Systems/Kestrel/Running/#gpu-nodes)及论文为双路 Genoa，论文第 14–15 页指明 EPYC 9554。每颗 64 个物理核、[默认 TDP 360 W，可设 320–400 W](https://www.amd.com/en/products/processors/server/epyc/4th-generation-9004-and-8004-series/amd-epyc-9554.html)，正文与附录的范围不一致时采用厂商名义规格。插槽安装、域映射、PPT、频率、共享负载没有逐台证明。[Linux powercap 文档](https://docs.kernel.org/power/powercap/powercap.html)说明顶层和子域可能嵌套，不能把 core 加进父域。按 step2 的历史 WattAMeter 实现核查，实际安装版本仍未知，保留双顶层 0+1 正向能量增量在有效共同时间内的代理 W，P-H。

[论文附录 A](https://arxiv.org/pdf/2604.07345v1#page=34)给出跨节点每颗系统空闲 64.1 W 与压力 338.6 W。两者和标称 TDP 物理含义有别，均无匹配到当前三台主机及限制配置的证据。加载后空闲也缺失。此前讨论的 0.1724 或 0.2 属于外部基准假设下的算术示例，本阶段不使用它们校准或预测。
