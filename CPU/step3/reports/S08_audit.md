# S08 采样间隔研究

**归入 A，只作测量方法参照。** [Dauner、Steinberg 与 Brunnert，HotCarbon 2026](https://hotcarbon.org/assets/2026/paper-46.pdf#page=2) 第 2–3 页图 1、2 及方法正文报告 NAS 并行基准测试。两台主要平台使用双路 Xeon Gold 6326 配两张 A100 80GB、Ryzen 9 5950X 配一张 RTX 4090。外部功率表分别为 Rittal PDU 和 Shelly。运行日志界定负载区间，前后各留 10 秒，间隔 3 分钟散热。RAPL package 和 DRAM 分别做回绕处理，NVML 按计数器窗口边界比较。重复读数可能源于计数器刷新节奏，不能直接解释成负载停止。参考[标称规格](../01_sources/references/S08/hardware_notes.csv)经 Intel 网页核对，本地 TLS 失败。

[固定仓库 README 第 38、54–66 行](https://github.com/hm-green-it-lab/hotc2026/blob/f3afadc52ab9b79a745bc17034f3f4393cc24176/README.md#L54) 的四平台配置报告主要平台各 252 次，另有 EPYC 9135 配 RTX PRO 6000、EPYC 7702 配 RTX 5060 Ti，各 42 次，用于 GPU 补充测试。共 588 次为作者报告数。CPU 补充平台无 RAPL 主域数据。README 署名匿名，出版信息按正式论文核对。公开目录未见总许可，原始材料不再分发。

API 限流后查公开目录并取 EXPERIMENT_AUTOMATION/cpu_runs.json，复核[去除主机地址的索引](../01_sources/references/S08/config_index.csv)共 336 键，为 2 种内核 × 4 档设置 × 14 个间隔 × 3 次重复。该文件只提供配置、输出路径等信息，不能当成 336 个实测控制组，也无法与 588 次论文实验一一对应。未下载全量曲线。无普通 GPU 文本推理或同机匹配的空闲/压力参考。
