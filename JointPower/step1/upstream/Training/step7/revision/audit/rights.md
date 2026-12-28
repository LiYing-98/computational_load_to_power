# 本轮资料使用说明

本目录用于课题研究与本地复核。完整的上游 NLR 署名、许可正文及历史来源声明保留在 [NOTICE.md](NOTICE.md)，请与派生数据一起保留。它含历史目录日期。下列两份目录核查于 2026-12-27，日期差异不改写原声明。

- Vercellino, Roberto, Jared Willard, Gustavo Campos, Weslley da Silva Pereira, Olivia Hull, Matt Selensky, Juliane Mueller (2026). *Dataset of Generative AI Workload Power Profiles*. NLR Data Catalog, National Laboratory of the Rockies. [DOI 10.7799/3025227](https://doi.org/10.7799/3025227)，目录更新 2026-12-14，[许可](https://data.nlr.gov/node/312/license)。
- Clark, Struan, Matt Selensky, Kevin Menear (2025). *NLR HPC Kestrel Jobs Data*. NLR Data Catalog, National Laboratory of the Rockies. [DOI 10.7799/3023270](https://doi.org/10.7799/3023270)，目录更新 2026-04-22，[许可](https://data.nlr.gov/node/302/license)。

感谢 DOE / NLR / ALLIANCE 提供数据。本项目完成筛选、匿名代码对应、作业与节点有效段积分、配置统计和情景计算。研究中的假设、解释与结论由本项目负责。两页许可的七个正文段逐项与执行包内完整声明核对，忽略大小写及符号空格排版的结果见 [notice_check.csv](notice_check.csv)。按完整原文使用，不以本说明替代许可。

## 表内数据与改编计算

- Jiyoon Kim, Siyeon Kang, Woorim Shin, Kyungwoon Cho, Hyokyung Bahn (2026). *Energy Behavior of AI Workloads Under Resource Partitioning in Multi-Tenant Systems*. Applied Sciences, 16(7), 3129. [原文](https://doi.org/10.3390/app16073129)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。摘取表 1 与表 3 的工况和数值，重算未分配量与跨度。
- Lucía Bouza, Aurélie Bugeau, Loïc Lannelongue (2023). *How to estimate carbon footprint when training deep learning models? A guide and review*. Environmental Research Communications 5, 115014. [原文](https://doi.org/10.1088/2515-7620/acf81b)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。摘取表 9–11、14–15 的电表与工具值，统一为焦耳并另算表内差额。
- Miro Hodak, Masha Gorkovenko, Ajay Dholakia (2019). *Towards Power Efficiency in Deep Learning on Data Center Hardware*. IEEE Big Data. [原文](https://doi.org/10.1109/BigData47090.2019.9005632)。仅保留核算所需的事实数值、定位、工况去重和本项目派生量，未附作者图、版面或全文。

其他论文、厂商资料、认证试验和代码入口逐项见 [sources.csv](sources.csv)。网页重排或镜像不是独立试验。授权不明的资料只给索引、必要的事实值、适用限制和独立复算，不转存受限原件。本轮未上传网站、公开发布或对外传递。原始传感器文件、调度档案、第三方完整论文、用户执行包和完整工作树状态均未纳入本目录。
