# CPU_step3　未知服务器的推理 CPU 功率能否事前预测

**网页版分析入口**　[先读研究结果和证据边界](GITHUB_REVIEW_GUIDE.md) · [9 组统计](03_amplitude_analysis/platform_summary.csv) · [2,707 条代理](analysis_runs.csv) · [10 条文献汇总](analysis_literature.csv)

**当前仅支持 D0 分层描述。** 核实了一个双路 CPU 型号的 10 个新版论文汇总点，新增 9 条双域代理，可信逐运行标签为 0。没有适合发布的跨硬件参数。建议先取得主机映射和独立标定，再决定是否重启幅值研究。

[结论摘要](reports/executive_summary.md) · [研究报告](reports/final_research_report.md) · [补证计划](reports/data_request_plan.md) · [研究裁决](04_model_evaluation/scientific_verdict.json) · [验收](reproducibility/acceptance_receipt.json)

|主题|报告与机器表|Excel 视图|离线 Notebook|
|---|---|---|---|
|公开资料与计量|[A](reports/task_A_source_audit.md) · [B](reports/task_B_measurement_and_hardware.md) · [运行](02_data_audit/run_master.csv) · [文献](02_data_audit/literature_summary_master.csv)|[准入与排除 CSV](02_data_audit/eligibility_and_exclusions.csv)|[证据](notebooks/01_sources_hardware_and_measurement.ipynb)|
|幅值和归一化|[C](reports/task_C_amplitude_and_normalization.md) · [统计](03_amplitude_analysis/platform_summary.csv) · [情景](03_amplitude_analysis/error_budget_scenarios.csv)|[分析表](03_amplitude_analysis/amplitude_analysis.xlsx)|[分析](notebooks/02_amplitude_and_normalization.ipynb)|
|可行性与补证|[D](reports/task_D_model_feasibility.md) · [接口](05_reference/parameter_interface.md) · [参考](05_reference/cpu_amplitude_reference.csv)|[可行性表](04_model_evaluation/model_evaluation.xlsx)|[裁决](notebooks/03_model_feasibility_and_verdict.ipynb)|

[查看 12 张图](figures/README.md) · [读表指南](CSV_GUIDE.md) · [离线复算](reproducibility/README.md) · [许可与署名](00_protocol/upstream_license_and_citation.md)

公开版保留结果、裁列审计表和离线复核工具。验收回执对应本地完整研究，公开文件的独立校验方法见[复核说明](reproducibility/README.md)。
