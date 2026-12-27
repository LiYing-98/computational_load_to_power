# 补充检索和边界

[补查登记](../audit/additional.csv)按原始团队归并到[主台账](../audit/sources.csv)。二次托管、论文引用和重新整理不能提供额外独立运行。入口级阴性仅指没有取得所需字段。

对 [MLCommons 6.0](https://github.com/mlcommons/training_results_v6.0) 和 [6.1](https://github.com/mlcommons/training_results_v6.1) 在线核对提交头，再用已有对象按固定哈希读树。[树清单](../audit/mlperf_tree.csv)中 7,919、13,703 项分别有 2,273、2,250 个结果路径。对功率、遥测及常用仪表词检索有 0、10 个命中。6.1 TTA 的 10 份 node_0 和 10 份对应日志均重验 Git 对象和内容摘要。[文件级核查](../audit/mlperf_logs.csv)共 695,614 个 power_reading，缺少可定位的同轮全卡功率。pynvml 模块提示不能证明采集了读数。此核查不覆盖全部文件正文，不据此断言仓库之外没有原流。

[H100 论文](https://escholarship.org/content/qt39f7p4vn/qt39f7p4vn.pdf)的数据声明回到 [CMU 汇编](https://doi.org/10.1184/R1/29067572.v1)。[板卡日志](https://zenodo.org/records/23585227)、[LLM-PowerTrace](https://arxiv.org/abs/2610.38315)、[GPU 重建](https://zenodo.org/records/21058153)与 [PM100](https://zenodo.org/records/8129258)仅作线索，未验证训练中的整机与全部卡交集。对 [Vinnana](https://comsis.org/pdf.php?id=17544) 和 [Latif](https://arxiv.org/abs/2507.16781v1) 使用本地原文表列，未用网络摘要替代。所有外部线索只核公开入口及本地合法留存，未联系作者或提交数据申请。
