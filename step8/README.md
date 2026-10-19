# Step8 Canonical Paper Modeling

这是2026-10-15新任务书对应的全新阶段，不是旧Step8续跑。

当前状态（2026-10-19）：**COMPLETE，Tasks1–13完成，core PASS**。565行/27模型，永久Development449/21与固定历史Confirmatory116/6。全部128个Development实验（96主+32matched）与14320次拟合已独立审计；六层候选及五transition比较器已锁定。10个独立最终模型/16绑定完成，全部16份label-free确认集预测先冻结后统一评价，没有根据确认集重选。论文7类主表、8类PNG/SVG图及source data、六RQ报告、23代码单元执行Notebook与HTML均已验收。14/14 core gates、core101项测试及唯一一次独立审查/四项Important修复通过；真实断点恢复验证0新增正式拟合。core PASS之后完成五项敏感性分析与99项压力案例（90 PASS、9预声明不适用），840次新增拟合均独立审计，未改变主研究任何锁或结果。交付时完整114/114测试通过；14,902个core文件、888个上游文件及83个core bootstrap文件保持原样。最新全任务交付回执见下；早期core回执保留其当时Task13尚未启动的历史状态，不静默覆盖。

- 任务书副本：[Canonical taskbook](00_protocol/Codex_Step8_Canonical_Paper_Modeling_Taskbook.md)
- 执行计划：[Implementation plan](docs/2026-10-15-step8-canonical-implementation-plan.md)
- 最新进度：[Progress](reports/progress.md)
- 论文报告：[研究报告](09_final_evaluation/final_research_report.md)
- 论文表图及逐图源数据：`10_paper_outputs/`
- 学习与审核：[已执行Notebook HTML](notebooks/paper_pipeline_walkthrough.html)
- 复现环境、来源前提与分阶段入口：[Reproduction](12_reproducibility/README.md)
- 机器验收事实：[Core gates](reports/core_gate_report.json)、[Tests](reports/final_test_receipt.json)
- 全任务交付：[最终汇报](reports/completion_handoff.md)、[最终回执](reports/whole_task_completion_receipt.json)
- 独立补充结果：[Supplementary findings](11_supplementary/summary.md)、[执行Notebook HTML](11_supplementary/notebooks/supplementary_walkthrough.html)
- 已批准本线程Native逐Task执行，最后一次fresh独立审查；不再等待重复审批。

新规则：六主层L0/L0A/L1/L2/L3/L4，不预设Primary；特征证据、单位及unknown/N/A在训练前裁决冻结；Development与固定历史暴露Confirmatory按model_id永久隔离；同support的Dev与预注册Conf增量比较；14 core gates后才core PASS，随后独立补充分析。

旧任务已由用户终止，step8_old不读取为本阶段输入，不覆盖、不修复、不重训。Step1–7只读；只使用允许来源及Step7方法协议，不用任何历史预测/结果/保存模型填新实验。

定时：当前线程 `step8-canonical` 已在全部任务完成后通过原生自动化工具设为 **PAUSED**，保存配置也已复核；原每2小时接续已停止，未创建重复任务。旧 `step8` 自动化此前已PAUSED。本地成果保留，不自动上传GitHub；详见 `reports/automation_pause_receipt.json`。
