# 原始资料、版本和许可

本轮按 2026-12-28 专项任务书使用指定输入。此前复审的疑点用于形成核查问题，未把其答案写入模型。执行包与原始遥测均未复制进交付包。

|来源|核查和使用方式|
|---|---|
|Training_step7_revision_专项修订执行包.zip|SHA-256 见[登记回执](protocol_lock.json)，内含的原执行包、复审包与检查工具按[入口清单](kit.sha256)核对。保留原协议与输入登记。|
|[Step7 基准](https://github.com/LiYing-98/computational_load_to_power/tree/ba7c2bb89321d3fa19677b863f71515d3445293b/Training/step7)|从审查 ZIP 取[272 件](base_index.csv)，核 [97 件上游输入](upstream_index.csv)。运行时 7 张参数表和版本记录不变。原报告与原回放只用于对照。|
|[Step1 窗口](https://github.com/LiYing-98/computational_load_to_power/blob/ba7c2bb89321d3fa19677b863f71515d3445293b/Training/step1/nlr/windows.csv)和[硬件字段](https://github.com/LiYing-98/computational_load_to_power/blob/ba7c2bb89321d3fa19677b863f71515d3445293b/Training/step1/data/hardware.csv)|windows.csv SHA-256 为 b64abc7e917dd732292b641f9bc7ddb0c1cf31ecbbf71815679f352b1793151f。按原始行号和全部索引列回查 1196 行。未从现场重采。|
|[厂商 H100 产品规格](https://www.nvidia.com/en-us/data-center/h100/)及[SMI 功率管理说明](https://docs.nvidia.com/deploy/nvidia-smi/)|2026-12-28 查阅。对照 SXM 规格和实际执行、请求、默认、采样的区别。在线资料会更新，未归档第三方页面。仅作板型参考和解释。|

## 数据与改编责任

- Vercellino, Roberto, Jared Willard, Gustavo Campos, Weslley da Silva Pereira, Olivia Hull, Matt Selensky, Juliane Mueller (2026). [Dataset of Generative AI Workload Power Profiles](https://doi.org/10.7799/3025227). NLR Data Catalog, National Laboratory of the Rockies. [许可](https://data.nlr.gov/node/312/license)。
- Clark, Struan, Matt Selensky, Kevin Menear (2025). [NLR HPC Kestrel Jobs Data](https://doi.org/10.7799/3023270). NLR Data Catalog, National Laboratory of the Rockies. [许可](https://data.nlr.gov/node/302/license)。

感谢 DOE、NLR、ALLIANCE 和原作者。保留[完整声明](NOTICE.md)、[NLR 许可原文](NLR_NOTICE.md)、[原版权利说明](rights.md)、[历史来源清单](sources.csv)及[原许可核对表](notice_check.csv)。上述五份文件保留原文日期和原项目范围。历史说明中所述的既有文献工作不计作本轮新增试验。再分发时须一并保留完整署名、许可和免责声明。

本轮对已归档作业统计、匿名主机与通道、同步时窗、预测事件和历史供体进行再次筛查、求交、重积分、分组、条件情景演算与重绘。图中功率和时间按各自图注，观测窗内没有新测得的瞬态曲线。新增假设、实现与研究判断由项目承担，不代表任何数据提供方认可。
