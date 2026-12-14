# CSV 与 Parquet 分析入口

**公开版说明**　运行表保留全部记录的资格判定，仅展示合格代理的 CPU 功率。S01 不提供 GPU 数据。原始字段、完整明细和原始读取程序保存在本地。文献表仅保留分析和证据定位所需字段。历史哈希指向本地原始输入。两张便于读取的小表见[网页指南](GITHUB_REVIEW_GUIDE.md)。

1. 先读[研究来源](01_sources/source_registry.csv)和[获取回执](01_sources/acquisition_receipt.json)。公开资料的 10 个来源并不提供 10 个独立可用的 CPU 型号。文件下载次数与观察数分别见 [正文清单](01_sources/source_manifest.csv) 和 [逐源审计](02_data_audit/source_audit_summary.csv)。原始记录数按实际审查粒度计数，S02 是汇总行，S06 是抽查的前缀，S07 是配置均值，S08 是配置索引。独立性未知保留空值。
2. [运行主表](02_data_audit/run_master.csv)的主键是 run_id。S05 为处理后行，用 observation_level 加以识别。CPU 全零或缺窗的 cpu_W 留空，原始 0 见各源审计。eligible_description 只表示可作代理描述。每行只对应一条来源记录，不按 GPU 数、候选、折或论文版本展开。S01 的原始哈希是归档内文件摘要，外层包哈希见文件审计。本地 S01 duration_s 是引擎时间，不能反推精确仪表时间。S03 使用稳定筛选；S09 只取交集有效时长，不混入子窗口。
3. [论文主表](02_data_audit/literature_summary_master.csv)按 summary_id 读取，v2 按条件计算，旧版单列。与运行表按来源导航，不纵向拼接为标签。Watt Counts 验证份额和 S10 文字量级等另见 [原文索引](01_sources/literature_evidence.csv)。不反推逐运行方差。
4. [准入判定](02_data_audit/eligibility_and_exclusions.csv)由 record_level、record_id 定位。证据维度为硬件等级、计量等级、观察层级及状态。P-H 为平台候选或覆盖未证，P-U 为未知，B 为阻塞，A 仅辅助，V-S 仅论文汇总，V-R 才是物理逐运行资格。host_cluster_id 是依赖簇。没有观测到主机 ID 的记录不计作独立主机。表中空值须结合 reason、measurement_grade 和 [字典](00_protocol/data_dictionary.csv)阅读。
5. [平台分布](03_amplitude_analysis/platform_summary.csv)按 group 选行。S01、S03、S09 为代理。S02 的 n 是配置数。跨会话统计先取会话均值再等权，不把主机混合平均写成默认参数。正式汇总尺度与[条件算术](03_amplitude_analysis/conditional_proxy_comparison.csv)严格分开。alpha_TDP 不是待机插值。所有 *_pct 以百分数保存，普通 ratio、cv、alpha 为小数。
6. [门槛](04_model_evaluation/support_diagnostics.csv)和[候选](04_model_evaluation/unsupported_candidates.csv)只表示可行性。split_manifest 只有列名，预测、误差、参数文件未生成。禁止把支持数 0 当作误差 0。Excel 仅作带筛选的查看副本，计算请读机器表。
