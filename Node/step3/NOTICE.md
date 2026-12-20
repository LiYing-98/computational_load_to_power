# 来源与公开范围

本目录公开 Node_step3 的研究结论、数值摘录、配置与证据索引、衍生分析、查询和复核代码。文献、工具、产品及数据的权利和署名归各自作者或发布方。请引用 [逐条来源](evidence/record_sources.csv) 与 [实装专题出处](evidence/field/references.csv)，保留测点、版本、原单位和条件限制。

前序卡侧参数和案例来自 [Node_step2 冻结快照](https://github.com/LiYing-98/computational_load_to_power/tree/0d63fb25020698fa397035dfc841279ff40273bf/Node/step2)。原研究使用的公开网页、第三方全文、数据包、未筛选索引、交互截图和精细混合时序仅在本地核查。检索日志保留关键词与计数，采信数据另有来源定位。工具估算不等同于厂商性能承诺。原始说明中出现的内部文件名只用于回查。

本目录的网页导读、合并速查、紧凑留出表和复核程序由发布时生成。两份 PDF 保留外部文献链接，已移除本地文件跳转。请使用 Markdown 版报告打开相关数据和代码。公开版保留研究结论与主要数表，不包含完整执行包、工作区信息或网络访问环境。


## 整机与选装加速卡

来源为美国 EPA [ENERGY STAR 企业服务器](https://data.energystar.gov/d/qifb-fcj2)，[JSON 接口](https://data.energystar.gov/resource/qifb-fcj2.json)。历史快照输入的本地 JSON 字节指纹为 1dfd8f1c519badf339cf52db8588316578bd7aabbd81c0a92c24f8ab9b796bda，认证日期范围 2023-05-25 至 2026-12-04，非实时清单。下载与保存方式可改变字节指纹。若重新取数按主键、字段值和版本逐项比较。EPA 不为本任务或推断背书。

- server_config.csv 中的 low、typical_or_single、high 对应上游分别以 low_end_performance_configuration、typical_or_single_configuration、high_end_performance_configuration 结尾的 SERT idle measurement 字段。仅展开有该字段的配置，保留四个零值供查错。处理器型号、已装颗数、内存条数、容量、固态和机械盘数量、电源数量与额定值取该配置对应字段。
- apa_accessory.csv 仅提取有 apa_j_reported_idle_power_watts_ 的选装项及其名称编号，j 为 1、2、3。选项次序不代表安装数量。表间按认证编号建立关联，不能用笛卡尔积增加观测数量。数据按文本读取，勿将厂商字段作为公式执行。
- 上述仅为研究字段子集，在线内容、修订日期及配置异常以原始记录为准。其他文献只给出处，未复制论文、受限制样本或原始审稿包。


## 实装节点文献摘录


perlmutter_table_II.csv 按 [Perlmutter 论文表 II](https://escholarship.org/content/qt67z0d2wn/qt67z0d2wn_noSplash_41a9ea10e63866d2f57ae393135fcbc1.pdf#page=9) 最后两行转录，单位为 W。只支持论文所列节点的分项功率算术，不能还原独立时序，未证明 S0 或 vLLM S1。执行者离线复算只能标为 secondary_transcription，亲自查验原表后可升为已核论文汇总，仍不等于原始采样。

