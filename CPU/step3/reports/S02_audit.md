# S02　同一项 Blackwell 研究，两版连续服务结果不同

**当前可用证据是 1 台服务器、1 个 CPU 型号、10 行公开汇总，可信逐运行数据为 0。** 旧版另有 5 行，仅保留以解释前期调查。两版合并仍只算一个研究来源，不推断更换内存前后主机身份相同或不同。

## 可复核数字

逐行转录与版本（完整底表仅在本地）保留每行的 GPU、CPU、DRAM、其他、系统 W、输出 TPS 和系统 mJ/token。[证据定位](../01_sources/references/S02/evidence.csv)和[版本档案](../01_sources/references/S02/notes.json)列出物理对象和出处。表中顺序均为计划到达率 1、2、4、8、16 请求/秒。平均值按这五个设置等权，基于已显示的整数 W。

|原文表及模型|CPU 合计 / W|五设置均值 / W|均值 ÷ 660 W|
|---|---|---:|---:|
|[v1 第 7 页表 2](https://arxiv.org/pdf/2609.29707v1#page=7) Qwen3.8-27B|342、340、341、340、340|340.6|51.61% 旧版条件值|
|[v2 第 5 页表 III](https://arxiv.org/pdf/2609.29707v2#page=5) Qwen3.8-27B|356、357、357、357、350|355.4|53.85% 汇总|
|同表 gpt-oss-20b|311、315、295、323、324|313.6|47.52% 汇总|

[版本记录](https://arxiv.org/abs/2609.29707)显示 v1 发布于 2026-08-31，v2 修订于 2026-12-06。旧版仅报告连续批处理的到达率和汇总功率，未找到足够信息确定时长、预热和重复数，故归 P-H 已归档汇总。v2 表 III 每行是三个 300 秒窗的平均，所列各分项在同一配置窗口层级。数据发布精度为 1 W，未给出具体舍入规则，分项和与系统相差 1 W 的行原样保留。不能反推单窗误差、运行数或传感器同步精度。v2 的十行归 V-S，依据为同一文献中单机、双路、CPU package 计数、双插槽合计、独立 DRAM 与服务时间窗均有直接描述。可作论文层比较，不能代替主机逐窗实测。

## 计量与可比性

- [v2 第 2–3 页 §II-A、B、D 和 §III-A](https://arxiv.org/pdf/2609.29707v2#page=2)说明整机为两颗 Intel Xeon Platinum 8558，未加 P 或 U 后缀。单颗 48 核，2.10 GHz，名义 TDP 330 W。[Intel ARK 型号 237255](https://www.intel.com/content/www/us/en/products/sku/237255/intel-xeon-platinum-8558-processor-260m-cache-2-10-ghz/specifications.html)核对 96 线程、2S、第五代 Emerald Rapids、2023 年第四季度及 SST 核心功率、睿频和基频功能。实机 BIOS、频率设定、PL1/PL2 未给。公开网页可读，下载器无法完整保存单型号页面，另存 [Intel 产品系列页](https://www.intel.cn/content/www/cn/zh/ark/products/codename/130707/products-formerly-emerald-rapids.html)核对具体 SKU 与核心数。
- CPU 采用 RAPL package 计数，DRAM 分列，GPU 采用 NVML，均 10 Hz。v2 的 BMC/IPMI 间隔约 1.5 秒，过去 2 秒的均值约延迟 2.3 秒到达，作者按 3.3 秒回移用于阶段归属。CPU 读数跨负载相差 0.1%–0.3%。v1 第 4 页 §3.2 的 IPMI 为 1 Hz，对照 CPU 供电轨差异为 0.1%–0.6%。两者不足以证明供电端损耗边界等同或给出单行误差校正。系统值未用外部功率计复核。未用其他分量倒算 CPU。
- 双卡均为 RTX PRO 6000 Blackwell Server Edition 96 GB，v2 每卡限制 600 W。v1 为 256 GB DDR5、vLLM 0.19.1。v2 为 512 GB、vLLM 0.30.0，明确关闭 CPU 深度空闲状态，旧版未确证此项。v2 在 ShareGPT 上设泊松到达，Qwen 用两卡 TP、BF16、关闭思考，gpt-oss 用一张卡、MXFP4、默认中等推理强度，另一卡留在机器并空闲。到达率不等于实测完成率。[第 6 页 §III-E](https://arxiv.org/pdf/2609.29707v2#page=6)指出单机运行期间偶有其他用户并行负载，未给每个时间窗的独占证据。不能由 41.8 W 的五设置均值差分离模型、GPU 分配、后台、架构或精度的作用。
- 编程代理 SWE-bench Verified、Terminal-Bench，数学推理 AIME、MATH-500 分属第 III-A 至 III-C 节和表 I、II，保留在工作负载边界。§III-A 所述已加载空闲前后 300 秒仅给系统层相对量，不能作为同域 CPU 独立参考。未混入表 III 结果。

## 获取范围

2026-12-14 查询原题、作者、Blackwell、RAPL、artifact、Zenodo、GitHub 和 Hugging Face。查阅[项目页](https://rocky-lq.github.io/agent-energy-blackwell/)、[仓库快照](https://github.com/rocky-lq/agent-energy-blackwell/tree/efa4663ca5902583b379f887a583685b39c018b6)、[发布页](https://github.com/rocky-lq/agent-energy-blackwell/releases)和[公开问题](https://github.com/rocky-lq/agent-energy-blackwell/issues)。匿名 REST 限速后以公开 HTML 清单核对根和 static 的全部六个子目录。海报第 1 页的 256 GB 和 vLLM 0.19.1 对应旧条件。公开站点、6 张图、海报和 9 页幻灯中未定位原始表格文件，公开发布页、打开与关闭的问题列表均无命中。保留 英文请求草稿（草稿仅本地保存），未发送。未观察到明确仓库级再分发许可，arXiv 非独占分发授权，PDF 和网页仅保存在本地缓存。
