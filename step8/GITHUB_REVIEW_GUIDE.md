# Step8 Canonical：网页版 ChatGPT 审查入口

本目录是2026-10-15新版任务书的canonical研究成果，不是已终止的step8_old。2026-10-19用户另行授权上传到main/step8供分析审查；此前报告中“不自动上传/未上传”是研究完成时的真实历史状态，本次显式授权不改写旧验收事实。

## 建议阅读顺序

1. `reports/completion_handoff.md`：A–F最终汇报，六层独立候选、Dev/Conf指标、样本覆盖、主要结论和限制。
2. `00_protocol/Codex_Step8_Canonical_Paper_Modeling_Taskbook.md`、`02_feature_engineering/feature_contract.json`：研究范围、执行前特征、单位、unknown/结构不适用、禁止泄漏字段。
3. `09_final_evaluation/final_research_report.md`、`10_paper_outputs/tables/`、`10_paper_outputs/source_data/`：论文证据；精确数值以canonical CSV/Parquet/JSON为准，XLSX只是可查看副本。
4. `05_development/development_results.xlsx`与各算法证据、逐行OOF和matched-support结果；`08_confirmatory/metrics/`、`matched_support/`、`evaluated_predictions/`：可独立重算指标与比较。
5. `notebooks/paper_pipeline_walkthrough.ipynb`：已执行的主研究导读；HTML须下载后在浏览器打开，GitHub通常不直接渲染HTML。Notebook包含输出，审查无需重新训练。
6. `11_supplementary/summary.md`及`sensitivity_summary.csv`、`stress_case_summary.csv`、`notebooks/supplementary_walkthrough.ipynb`：core PASS之后的五项敏感性与事后压力测试，不是主模型重选依据。
7. `reports/whole_task_completion_receipt.json`、`whole_task_final_integrity.json`、`whole_task_test_receipt.json`、`final_code_review.md`及`final_review_resolution.json`：当前全部13项完成、114项测试及独立审查证据。`12_reproducibility/verification_receipt.json`是core完成时的历史回执，当时Task13尚未启动，应与最新whole-task回执区分。

## 解读边界

- 全量565运行/27模型，永久Development449/21与固定Confirmatory116/6按具体model_id隔离。固定Conf历史已暴露，不是新盲测；L4的Conf仅34运行/2模型。
- 六层L0/L0A/L1/L2/L3/L4独立选择算法/目标，不预设Primary或全局冠军。不同层独立候选的MAE相减不是特征增益；增量必须看同算法、同目标、同D_AB/C_AB的锁定比较器。
- 功率只表示GPU侧stable高负载文本LLM稳态平均功率，不是CPU/DRAM/整机，也不是时序动态功率或任意负载率P(lambda)。执行后的token、吞吐、时间、能量等不能进入事前X。
- 五项补充敏感性分析的行加权及等模型区间均跨零；PASS指执行和验证通过，不代表更准确。压力测试90执行通过/9预声明不适用；固定超参数曾使用全Development标签选择，所以不是选择独立的OOD盲测。

## 上传边界与复现前提

本次上传当前canonical代码、合法数据快照/特征/划分、外层拟合参数与预处理记录、完整内层调参结果汇总、OOF/确认集预测、统计、XLSX、图表源数据、执行Notebook、测试和验收记录；不上传运行环境、浏览器profile、缓存、临时文件、受限GPQA原文、pickle/joblib/CatBoost/XGBoost模型二进制、`inner/`逐次拟合checkpoint和冗余大型审查diff。原始约1.28GB/8.6万文件压缩为约290MB/1.36万文件的审查快照（此处MB为未压缩文件总量，不是Git实际网络流量）。保留远程原有test.txt，不改其他阶段目录。

这是一份可审查、可重算统计的研究快照，不声称可直接按全文件inventory做零拟合resume，也不声称包含所有本地模型对象、内层checkpoint或受限复现依赖。某些历史receipt记录这些本地文件的hash；上传包缺少对象不代表本地验收时缺失。完整来源及环境前提见`12_reproducibility/README.md`。不要通过补造token、缺失专家数、重新解释结构性零或根据Conf调参来“修复”负结果。

上传文件及SHA-256清单见`reports/github_publish_manifest.json`；该清单不自包含自己的hash，也不冒充一次新的科学训练/验收。
