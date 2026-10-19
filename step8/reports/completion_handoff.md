# Canonical Step8 最终交付汇报

## A. Core status

Core PASS，14/14正式验收门通过。core验收时101/101测试、一次独立全分支审查及四项Important修复通过。完成补充分析后的最新完整测试及全任务状态以 `whole_task_completion_receipt.json` 为准；不改写core历史回执。主研究128个Development实验、14320次nested拟合审计、10个最终独立模型/16角色绑定均完成，真实缓存复现新增正式拟合为0。7类论文主表、8类图及源数据、已执行主Notebook和HTML均完成实际视觉验收。

## B–C. Canonical dataset and per-level locked candidates

全量565条运行/27个具体模型；Development449/21，固定Confirmatory116/6。模型ID永久隔离。G=先预测单GPU功率再恢复总功率；T=直接预测总GPU功率。下表MAE单位W，MdAPE单位%；功率为GPU侧稳态区间平均总功率，不是整机/CPU功率。

|层|算法/目标|Dev运行/模型|Conf运行/模型|Dev MAE / MdAPE|Conf MAE / MdAPE|
|---|---|---|---|---|---|
|L0|XGBoost/G|449/21|116/6|320.359 / 12.525|296.412 / 14.980|
|L0A|CatBoost/G|449/21|116/6|304.097 / 12.268|288.603 / 11.489|
|L1|CatBoost/G|449/21|116/6|213.862 / 8.966|221.672 / 10.343|
|L2|RandomForest/G|341/15|107/5|234.128 / 10.652|147.146 / 10.702|
|L3|RandomForest/T|341/15|107/5|224.905 / 10.990|127.584 / 6.551|
|L4|XGBoost/G|271/12|34/2|246.849 / 11.134|160.470 / 6.343|

上述不同层的独立候选、适用样本、算法可能不同，不能相减当作特征增益。精确数值与比较器证据在 `../10_paper_outputs/tables/table7_engineering_tradeoff.csv`，不是在此手工维护第二套canonical结果。

## D. Main scientific findings

最一致的同support增量证据来自L0A→L1：锁定同算法/同目标比较器的Development MAE差−90.236 W，95%模型聚类区间[−167.306,−34.376]；固定历史Conf差−66.931 W，区间[−180.146,−5.012]。这是预测误差差，不是因果节能量。

详细静态L1→L2没有得到稳定改善：Dev +8.973 W [−1.256,21.659]，Conf +6.024 W [−3.775,13.295]。L2→L3工作量特征在Dev改善−51.390 W [−112.324,−4.694]，但Conf −13.985 W [−46.585,21.077]仍跨零。L3→L4的Dev区间跨零，Conf虽为负，但仅2个模型，只能描述性解释。不能按Conf最低MAE宣布L3或其他层为全局工程冠军。

G-perGPU不是先验必胜：六层中五层Development锁定G，L3锁定T；每个算法/目标独立选参，G按恢复总W误差选择。各层样本及多GPU分布不一，不能把上述比例当因果规模效应。完整同support目标比较及GPU-count切片见table6系列。

补充分析在core PASS之后单独执行：effective workload、tokenizer-free、task label、extended static、old physics五项均完成，五项行加权和等模型MAE差区间都跨零；未得到明确改进证据。90个事后压力测试成功执行，9个在评分前因训练模型不足声明不适用，0失败。这里PASS表示执行/核验通过，不代表误差小。超参数曾基于全部Development选择，这些诊断不是新盲测或选择独立OOD验证，也没有反馈重选主模型。

## E. Artifacts

- Master workbook：[paper_master_all_features.xlsx](../01_data/02_master/paper_master_all_features.xlsx)
- 训练前特征合同：[feature_contract.json](../02_feature_engineering/feature_contract.json)，及同目录查看版XLSX
- Development查看版：[development_results.xlsx](../05_development/development_results.xlsx)；`../05_development/reports/`内各算法证据工作簿
- Confirmatory查看版：[confirmatory_results.xlsx](../08_confirmatory/confirmatory_results.xlsx)
- 主研究报告：[final_research_report.md](../09_final_evaluation/final_research_report.md)
- 论文主表与图：[10_paper_outputs](../10_paper_outputs/)，每图都有source data
- 主执行Notebook：[HTML](../notebooks/paper_pipeline_walkthrough.html)、[IPYNB](../notebooks/paper_pipeline_walkthrough.ipynb)
- 补充分析：[结果汇报](../11_supplementary/summary.md)、[执行HTML](../11_supplementary/notebooks/supplementary_walkthrough.html)、[独立验证](../11_supplementary/verification_receipt.json)
- 全任务当前验收：[whole_task_completion_receipt.json](whole_task_completion_receipt.json)；core历史验收：[verification_receipt.json](../12_reproducibility/verification_receipt.json)
- 方法裁决、成本和修正：[execution_ledger.md](execution_ledger.md)；任务执行历史：[progress.md](progress.md)

## F. Limitations / unresolved issues

固定Conf已被历史研究查看，不能称为新盲测；L4只有2个Conf模型。全量只有27个具体模型且有谱系关系、3类固定请求分布，样本行不等于独立模型；硬件/任务/配置存在混杂，缺失并非随机。聚类区间以固定预测及选择为条件，未覆盖全部模型搜索不确定性。effective长度依赖固定服务模板假设，不是实际服务器token测量；unknown不等于结构不存在。不能外推到CPU/node、训练、图像生成、任意负载率功率曲线或动态时序。没有遗留已证实的Critical/Important core缺陷；负结果不是错误。

已披露的小项不影响canonical数值：整数查看格式尾随小数点、极长元数据在预览中缩写/裁切、少数原始宽表需滚动；Notebook正常执行后的kernel父进程退出警告保留，未称无警告。主表/源数据完整可查。数据质量技能要求的来源、单位、unknown及执行前合法性检查贯穿特征审计；Notebook技能要求保存执行结果并实际查看HTML，而非仅生成文件。

所有实施裁决及“若错误的成本”完整保存在execution_ledger，便于复核，不在简洁聊天中逐条重复。用户要求本地完成且不自动上传：保留 `codex/mlenergy-phase6-step8` 分支及当前工作区，不合并、不推送、不建PR、不清理用户旧材料。
