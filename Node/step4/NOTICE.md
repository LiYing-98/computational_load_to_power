# 版本、署名与使用范围

此次公开的是 Node_step4 专项修订成果，资料状态为提交审查。报告中“未推送”等表述记录的是研究完成时的状态。本次仅发布该成果的分析版。未改变已有阶段，也没有启动下一阶段研究。

- 原研究主表、逐窗数据、原报值、程序、图件、报告和验收记录保留本地交付内容。本轮保留两张可重建的精简表及修订核验结果。公开首页和文件属性另列，README_研究成果.md、revision/README.md 与本说明按网页使用场景调整。原任务书、执行包首页、执行包检查器与对应校验表、原始下载缓存、工作区原始路径日志和本地文件总清单未随同上传。原始实验资料请依照各来源许可自行获取。
- [公开清单](reproducibility/public_manifest.csv)按实际提交文件统计，排除清单自身和原仓库的 test.txt。公开复核以 [review.py](reproducibility/review.py) 为入口。[本地验收](reproducibility/acceptance.json)、[重放](reproducibility/replay.json)与[交付记录](reproducibility/delivery.json)保留原计算时的数据范围。run.py、tests/accept.py、tests/check_delivery.py 等完整流程依赖原执行包、本机缓存与冻结资料，不能仅使用本公开目录从原件完整复现。
- 数据按[来源表](evidence/sources.csv)逐项标注。原论文、软件、数据及受限制资料的权利归各自权利人。本项目不为第三方资料追加统一许可，不以来源机构名义背书。

## 署名与变换

- NLR 数据来自 Vercellino 等，Dataset of Generative AI Workload Power Profiles，DOI [10.7799/3025227](https://doi.org/10.7799/3025227)。感谢 DOE/NLR/ALLIANCE。详见[完整许可与原声明](reproducibility/NLR_NOTICE.md)。本研究对原始能量、负荷与服务事件进行窗口筛选、对齐和汇总。
- Brunnert 等的[论文](https://doi.org/10.1145/3696630.3728709)提供逐封装统计，本研究计算合计与差值。Abdul Gofran Emon 的 [RepairTax-530](https://doi.org/10.5281/zenodo.24347642)按生成时间重新汇总并换算单位。
- Isac Pasianotto、Stefano Cozzini、Niccolò Tosato 的 ORFEO 系列数据见 [turbostat](https://doi.org/10.5281/zenodo.19458325)、[NVIDIA](https://doi.org/10.5281/zenodo.19455902)、[API 元数据](https://doi.org/10.5281/zenodo.19462222)。按研究范围选取列块、对齐并汇总，API 只检查结构。上述标为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 的资料已在来源表或本说明中列明出处和处理方式。
- 其他来源的链接、版本、页表与取舍见 [evidence/sources.csv](evidence/sources.csv)、[输入恢复说明](reproducibility/README.md)。原始实验材料存在授权或可得性限制时，公开版只保留必要的研究派生结果与取证定位。
