# S06 进程归因与物理 package 的区别

**结论 A。** [Husom 等，arXiv 2407.16893v2](https://arxiv.org/pdf/2407.16893v2#page=3) 第 2–3 页说明 MELODI 监控 Ollama 进程的 CPU 归因能耗，另以 nvidia-smi 监控整张 GPU。GPU 专用是实验要求，逐行是否独占没有直接日志。进程归因既不覆盖全部 CPU 用电，也不能等同扣除实测空闲后的增量。没有匹配主机、计量域和窗口的 CPU package 标签。

## 原始资料与复算
[HF 数据版本](https://huggingface.co/datasets/ejhusom/llm-inference-energy-consumption/tree/eb9597d939e5ed3e4a775a8de104e64e28eef671/data) 由 Husom、Goknil、Sen、Shar 研究团队提供，CC BY-SA 4.0。数据卡记载 2024 年 6 月发布，本次固定 8 月 15 日版本，抽查行日期在 2024 年 5 月。2026 年 3 月论文 v2 第 5 页表 5 列 20 个配置，公开版本仅 [15 个 CSV 路径、14 个文件内容对象](../01_sources/references/S06/hf_file_scope.csv)，不能套用论文条数。与论文同源，文件名不足以证明实验身份。

选取四类平台及疑似重复对象，仅读 5 个文件前缀，server 取 4096 字节，其余各 8192 字节。按 逐文件 Range（完整底表仅在本地） 复取，完整语料不在研究范围。每个前缀取一条完整记录，保留模型和数值，省略请求及回复文本。该字段检查表按原许可署名、相同方式共享。两份 Laptop 1 文件（alpaca_gemma_2b 与 codefeedback_codellama_7b）LFS SHA-256 完全相同，首条均为 codellama:7b。去重后 4 条的 CPU 字段均为正，GPU 字段有 2 条为零。总能量与 CPU 加 GPU 一致，属于代数核对。其余记录未抽查，不据此估算整表有效率。

|论文表 4 平台|设备及首条证据|限制|
|---|---|---|
|Server|EPYC 7643、RTX A5000，Llama 3 70B 首条 GPU 能量为零|不能区分 CPU 路径、采样失败及其他原因|
|Workstation|Xeon W-2223、RTX A2000，Gemma 2B 首条 GPU 非零|论文写 8-core，[Intel ARK](https://www.intel.com/content/www/us/en/products/sku/198018/intel-xeon-w2223-processor-8-25m-cache-3-60-ghz/specifications.html) 列 4 核 8 线程，保留冲突|
|Laptop 1|11 代 i5、无 GPU，首条 GPU 为零|CPU-only，型号不全，另有文件重复|
|Laptop 2|10 代 i7、Quadro RTX 4000，Gemma 2B 首条 GPU 非零|型号不全，无法推断 offload 或实际部署比例|

所有平台实际物理颗数未确认。可查到的[名义规格](../01_sources/references/S06/hardware_notes.csv)只供核对。Intel 页本地 TLS 报错，后经网页工具读 ARK 产品页，未存网页副本。未对证据不全的平台填补分母。

## 字段、实现及可比性

- [MELODI LLMEC.py](https://github.com/ejhusom/MELODI/blob/d55dae917c7fe234b9788bd514f066a4e7efa299/src/LLMEC.py#L192-L194) 第 192–194、257–345、683–719 行按进程筛选，微瓦转瓦，按秒索引梯形积分，再除以 3600000 得 kWh。energy_consumption_llm_cpu、energy_consumption_llm_gpu 与 energy_consumption_llm_total 均为 kWh。监控起止和积分可使用缓冲，逐次实际缓冲未确认。
- [LLMAPIClient.py 第 76–83 行](https://github.com/ejhusom/MELODI/blob/d55dae917c7fe234b9788bd514f066a4e7efa299/src/LLMAPIClient.py#L76-L83) 分别把 total_duration、prompt_eval_duration、eval_duration 写为 total_duration、prompt_duration、response_duration，按 [Ollama 文档](https://docs.ollama.com/api/generate) 均为纳秒。clock_duration 是客户端时差。未证明能量支持与接口时长相同，不以此反推功率。
- [Scaphandre 参考实现](https://github.com/hubblo-org/scaphandre/blob/04cc6ec9a4926ec73f432b21c8378deee939e824/src/sensors/mod.rs#L724-L735) Cargo.toml 第 3 行标为 1.0.2。第 724–735、745–751、825–834 行将拓扑读数按进程 CPU 使用份额分配。两套实现均为公开源码核对，未找到 2024 采集环境实际版本绑定。
