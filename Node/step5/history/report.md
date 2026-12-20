# 冻结接口和历史来源复核

**Step4 专项修订已经进入本地工作副本和留存的公开回读件。** 历史接口只有一个已批准的原机 CPU 值 IJAVA_0，20.85 W，限定十分钟原机状态。旧接口中无可直接沿用的整机或剩余项批准记录。历史授权不决定本阶段新数据资格。

## 一、33 项输入为何有 7 项差异

[差异明细](versions.csv)逐项比较执行包指定的 b4a9213 摘要、当前文件和专项修订留存摘要。直接一致 26 项。Step4 决策、报告、接口、字段字典、批准表和联合指标 6 项均与旧版留存哈希和新版本回读件对应。Step3 的 reports/mixed.md 与旧版公开正文只有两处说明差别，即本地复算命令及依赖、逐秒表本地链接。敏感性表哈希与指定版本相同，逐秒重算见下。

[上传回执核验](receipt.json)比对历史提交 7a64c16 的公开清单及其列出的 340 个文件，连清单共 341 件。公开副本和本地交付目录有 5 个说明或打包条目差别，明列在回执。此处仅核留存回读，不据此判断远端当前状态。未推送。

- [旧版独立复核](review4.json)来自原目录只读执行 Node/step4/reproducibility/review.py，结果与回读及旧验收相同。对 [8,197 条接口键](interface_keys.csv)核对 93 个字段名。按旧字段顺序投影，仅在内存中暂时还原 15 个 J4 单位后，全部行排序哈希与原版完全一致。
- [67 条上游连接](reference_links.csv)与 Step3 的 non_gpu 和 step4_interface 两张表一一对应。核对物理配置、状态、原始 URL 和整机、GPU 来源列。8,197 = 67 条上游 + 4,375 条观测 + 3,755 个候选对。上游 4 条还连接 CPU 窗，合计覆盖 4,379 个不同原窗。不得另加 67 或另加 4 窗。候选对也不能当作新独立观测。
- A1 按首次重复时间戳隔离首个读数，用末点减第二点的 PACKAGE_ENERGY 焦耳数除有效秒数，重算 J4 [10 窗](J4_windows.csv)及[5 对](J4_changes.csv)。同块预试减基线为 +15.62 至 +16.67 W/通道。EnergiBridge 只见一列 PACKAGE_ENERGY，另有 GPU0、PP0、PP1 等，不能推断全部插槽。保留单通道诊断，不计全机 CPU 或节点。
- A2 从 2,470 个端点误差行恢复[1,235 个方法与配对组合](pair_errors.csv)，3 种模式下共 247 个唯一对，每个对有 5 种方法。[重算 15 组 P90](p90.csv)在 0.9×(n−1) 位置做线性插值。有限在线模式的五组有变化，例如 M0 为 1.729879 → 1.707283 W。其他两模式虽数值相同，仍按唯一对计算。CPU 代理误差不代表 B、R 误差。
- B1 与 B2 把已核哈希的 Step4 必要代码和证据复制到 Step5 临时目录，重跑准入 62 项、插槽 102 项，逐行对照[回归结果](revision_replay.csv)。新增原机、事前与增量权限、撤销、缓存失效均受证据约束。同插槽别名和未知映射遭拒，有证相异的相似名称按实物映射接受。合成变更留在隔离目录，未改历史授权。

## 二、逐源复查

[来源目录](directory.csv)按阶段加原编号定位，共 442 项。Node1 13、Node2 374、CPU3 10、Node4 45。前 397 个指定历史入口已逐行索引。Node2 的 282 个带哈希文件逐个比对，另有 48 个无所附哈希的定位和 44 个无文件项。[11 个代表案例](node2_links.csv)回连整机来源。清单 URL 仅作导航，省去查询参数和片段，精确地址以原表键为准。各阶段编号会复用。例如 Node1 的 N01 指 AcmeTrace，Node2 和 Step3 的 N01 指 Perlmutter。各条目包含重复来源、规格、缺件和二次分析，不能按项数报告独立主机。下列检查使用本机[原件和冻结派生件](cache_inputs.csv)，具体层级分别说明。

### Kestrel 和 ML.ENERGY

[NLR 数据集](https://doi.org/10.7799/3025227) 依照上游 CPU/step2 许可与 Node/step4/reproducibility/NLR_NOTICE.md 使用。比对完整 ZIP 哈希，核 17 个推理原始目录文件名和 [6 个监控表头](kestrel_channels.csv)。每类各有 NVML 4 个索引的 mW 及温度，RAPL 两顶层及两个 core 子域的 µJ 和 W，未见独立全路整机监控文件。卡索引未映射 UUID，CPU 不加 core。[模式汇总](kestrel_support.csv)重读 2,424 个 S2 窗和 1,214 个候选间隙，1,213 个后置连接至少与本次或别次客户端外层调用时间范围之一交叠。外层调用覆盖不必然代表服务内部仍有请求。无完整清队列、就绪和后台证明，这些间隙无法确认为 S1。三类运行各对应一台主机，机器与模式混杂。

[ML.ENERGY V3](https://huggingface.co/datasets/ml-energy/benchmark-v3) 复核原 1,138 行 Parquet 及 [694 份文本元数据](mlenergy.csv)。稳态摘要仅列时间、GPU、CPU、DRAM、SoC 能量字段。373 条 H100 的 CPU 索引为 0、1、2，DRAM 为 0、2。321 条 B200 缺 CPU 和 DRAM。有 CPU 的稳定子集 274 条，0+2 一致性通过旧审计，1 继续隔离。标签保留代理。没有在缓存元数据中取得独立整机输入，原审计未保留完整 timeline，也未下载 Prometheus，不能断言整个远端档案都无其他通道。

### TokenPowerBench 的独立性问题

[早期监控器](https://github.com/chenxuniu/TokenPowerBench/blob/f96bd1e7d34b38704ec055822caacad4ef306a36/SingleNode/power_monitor.py)第 204–218、364–375、447–461 行通过单独线程从 IPMI DCMI 取瞬时功率。第 231–236、326–335、377–401 行枚举 NVML 可见设备，按样本数各自去掉约两端 10%，分别求均值。IPMI 还可能经 3 倍标准差过滤。第 486 行允许 total_energy 回退为 GPU 与 CPU 之和。可见设备数不能证明实装数。[新适配器](https://github.com/chenxuniu/TokenPowerBench/blob/9a50272213885bd9bba8427e34ebdf345c2204fe/SingleNode/power_monitor.py)与 CPU3 当前缓存逐字节一致，系统路径接入 tokenpowerbench.energy，当前版的计时机制不能追认旧实验。首版两份 SingleNode 脚本已与旧工程缓存核对。检查仅作文本和数据解析，不运行来源代码。

首版和新快照 182 份结果 JSON 对应字节完全相同。[185 条批次](tpb.csv)中 176 条 total_avg_power 为零、total_energy 精确回退为分项相加。另 9 条同一记录均能回连 GPU 0 与 1、两列 package，total_avg_power 为 1,003.57–1,357.66 W。该值符合独立 DCMI 路径，未保留逐次执行版本、实际读数事件、计量端口或共同掩码。[条件复算](tpb_conditional_X.csv)按系统候选均值减两可见卡算术均值之和，结果 462.56–589.92 W，均值 526.14 W，中位数 516.46 W。再减 package 代理仅为第二种条件差。以能量差除原报时长复算相同，由于原能量由均值乘时长生成，只能核对算术。模型、引擎、批量、输出上限的组合均不重复，无法估计同档波动。

重新读取 [HotCarbon 第 3–4 页](https://hotcarbon.org/assets/2025/paper-11.pdf#page=3)及 [AAAI 论文第 5 页](https://ojs.aaai.org/index.php/AAAI/article/view/40535)原文。前者双 Xeon Gold 6426Y、2 张 94 GB H100、503 GB 主存，后者每节点 4 张 H100、512 GB。仅前者卡数与 9 条记录的可见卡数相同。按旧核验的 Fig.1 对应关系复算 3 条 batch 256、名义输出 500 的 J/token，只有 S01_001 在三位小数下相同，其他 6 条均为 batch 512。没有逐运行设备表和重复映射，不能据数值指定主机或迁移参数。

### 有整机信号的候选

- [AcmeTrace](https://huggingface.co/datasets/Qinghao/AcmeTrace/tree/a484f7763a7812fc72eb49b8ba865b12fe7638e1) 使用 CC BY 4.0 数据前缀。按完整行核对[两组端口](acme_ports.csv)，系统采样中位 300 秒，卡侧 15 秒。PSU 输入求和能重现 PSU_IN_SUM，不能据此替换 Sys_Total_Power。两列最大绝对差分别 3,090、3,167 W。32 MiB 卡侧前缀有 3,100 行，按编号字符串对应的两组候选各有 8 列，分别有 3,100 和 3,090 行全正。[时间对照](acme_alignment.csv)显示两机各有 155 条系统记录处于卡侧跨度内，严格同一时间戳均为 0。不同采样间隔本身不否定可对齐性，缺卡号归属、时钟响应与判定业务的日志才是阻断原因。短前缀为同源重叠样本，没有另加计数。
- [MLCommons 与 Lenovo 的 MLPerf Inference v5.1 提交](https://github.com/mlcommons/inference_results_v5.1/tree/5ea4f62ef62536e6bf4d78a9b440fb9035ddfb4a/closed/Lenovo/results)按原测量起止标记，左闭右开，重读每行 Yokogawa WT500 三通道，逐点求和并复算[8 个功率均值](lenovo.csv)。与原报误差均小于 0.000001 W。N02_03 和 N02_01 的曲线哈希与起止完全相同，剩 7 段交流实测，范围 9,011.07–10,442.26 W，涉及两种单机八卡 B200 配置。无对应逐板和 CPU 通道。不得从其他主机补扣 GPU。复算用于计量审计，不作新的官方成绩。
- [S08](S08_check.csv) 对 18 个 LFS 实体核指针、长度、哈希。独立重汇 Step3 秒表，9 段共 1,699 有效秒、15 个负差秒。保留相同内部 1,681 秒的 AC 支持，GPU 取前、同、后 1 秒时负差分别 2、15、24 秒。AC 缺失秒不代表相应 GPU 也缺失。该实验为 HPC 混合轨迹，不能用负差最少的偏移宣称物理校时。
- J3 桌面[原始文件](desktop_channels.csv)核 CPU 包、GPU、墙表解码和运行表头，再用 Step4 的逐窗派生值[复算变化](desktop_audit.csv)。300 秒内匹配且墙表可读的 64 条中，卡变化对墙表变化的 MAE 为 26.72 W，加 CPU 后为 19.67 W。两端有效帧均达 95% 时剩 47 条，分别 27.28 和 20.45 W。使用了实测卡和 CPU，只能诊断同窗变化。[vinnana](training.csv)复算训练与加进程的原报 CPU 差，均不进入推理主表。

## 重放

在 Node/step5 运行 `python -B -X utf8 src/history5.py`。本地复算需要上游原件、回读目录、Step5 的 mixed_public.md 缓存、TokenPowerBench 两个 Git 对象及 PyArrow、PyMuPDF。只使用交付派生表时运行 `python -B -X utf8 src/history5.py --check`，以标准库重新检查版本对应、授权、J4、唯一配对 P90、九条条件差和主要支持数。后者不执行旧测试，不证明原始仪表准确或时钟同步。
