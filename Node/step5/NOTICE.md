# Node_step5 发布说明

本次公开目录保留研究交付文件及其原始字节校验表，另附网页导读、两张筛选表、发布清单及换行保护设置。研究快照中的 Git 现场摘要和未发布说明对应研究结束时。远端既有的 test.txt 与研究无关，保留原文件。未发布本地缓存、完整第三方原始归档、历史工作区状态明细或任务书原件。

[研究文件清单](reproducibility/files.csv) 对应原始研究快照。另有 [发布清单](reproducibility/public_manifest.csv)，涵盖研究清单本身及本次附加文件，排除发布清单自身和远端已有占位文件。核对字节应保留换行和 UTF-8 BOM。研究时的本地完整重放与可公开复核的范围分别见 [复现说明](reproducibility/README.md)。

## 数据署名与处理

- ORFEO 的 Isac Pasianotto、Stefano Cozzini、Niccolò Tosato 等公开了 [IPMI sensor](https://doi.org/10.5281/zenodo.19454147)、[IPMI power](https://doi.org/10.5281/zenodo.19453924)、[nvidia-smi](https://doi.org/10.5281/zenodo.19455902)、[turbostat](https://doi.org/10.5281/zenodo.19458325)。原数据按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 提供。本研究选取日期、主机和列块，按共同时间积分，计算差额及误差。原文推理表另列，未与同名主机单日记录直接配对。
- Diego Bruno、Ramon Aparicio Pardo、Anna Vandi 的 [压缩推理归档](https://doi.org/10.5281/zenodo.21476858) 使用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本研究核对索引、能量和计量覆盖，抽取重复实验分析波动。其他仓库的适用条件单列，未将归档许可推广到其他版本。
- NLR 生成式 AI 负载功率资料的本研究用途为复核冻结的历史对照，数据来自 Roberto Vercellino 等的 [Dataset of Generative AI Workload Power Profiles](https://doi.org/10.7799/3025227)。感谢 DOE/NLR/ALLIANCE。详见 [上游署名、完整许可与原声明](https://github.com/LiYing-98/computational_load_to_power/blob/7a64c16139b898626eb968389ebf6a15447ea98e/Node/step4/reproducibility/NLR_NOTICE.md)。
- Team37 试验台仅作学术计量方法对照。其他原报、代码及资料按 [来源表](evidence/sources.csv)、[检索记录](evidence/search.csv) 与各专题说明标注。第三方材料的权利与许可归各自权利人，作者和数据机构未对本研究结论作背书。
