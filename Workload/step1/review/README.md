# Workload Step1 独立科研审查说明

## 两种复核深度

1. **直接审查交付成果。** 下载本目录中的 `Workload_step1_review.zip`，与仓库内同名的 `.zip.sha256` 文件核对 SHA-256。解压后从 `Workload/step1/` 打开 [总报告](../reports/final_research_report.md)。`python -B -X utf8 review/verify.py` 在本机只读核对 [文件清单](files.csv)、历史整秒与卡秒、三段提交记录及来源、六种情景的逐时守恒与执行分布，以及七组原验收计数。无需原包、上游模块或网络。该工具只辅助查验已有成果，未计入 Step1 的 607 项通过数。
2. **从输入重算研究。** 在仓库的独立副本中使用 [运行说明](../README.md) 的完整命令并提供原研究执行包。对应压缩件 SHA-256 为 `ed5fe1bc6834e683f7e9690aca661a50bc39ef6294be13f19218db74ffea99e8`。解压后应包含 preflight.py、experiment.json、inputs、checking、context、case_50mw 和 SHA256SUMS.txt 等。原程序先校验包内文件，再对照上游版本。重跑会写入本阶段的同名输出，建议留存下载的审查副本作比较。

原业务生成实验设置见 [experiment.json](../configs/experiment.json)。研究原点见 [初始记录](../audit/initial_state.json)，其 head 指本地建模仓库的历史版本。上游只读依赖以 [接口版本](../audit/interface/versions.csv) 和 [训练模板摘要](../results/training/history/quality.json) 为准。本次发布基于远端 main 的 `98e1ea3494bef8c8dfaef8a8c0e210835a135fbd`，已核对相应版本。原目录中的 `test.txt` 保留，未纳入本次交付。

## 审查顺序

| 研究问题 | 建议核查 |
|---|---|
| 原始样本是否完整保留 | 从 [历史台账](../results/training/history/jobs.csv) 按 library_index 回查。按 gpu_num、state、runtime_s 分组，按 gpu_s 另算权重，比较单项容量与模板匹配 |
| 独立回抽保留了什么 | [100 批逐次记录](../results/training/sampling/bootstrap_trace.csv) 用 trial 和 draw_no 追溯，donor_draw_no 只用于打乱时长的诊断。核对 [周统计](../results/training/sampling/bootstrap_weeks.csv) |
| 训练网站与本项目如何区分 | 对照 [网站小时核账](../results/training/reference_hours.csv) 和 [自生成提交](../results/training/sampling/period_decisions.csv)。无网站原始训练逐作业及检查点清单 |
| 在线缩放是否先于裁剪 | [完整周映射](../results/proposed/week_draws.csv) 与 [逐时追溯](../results/proposed/trace.csv) 通过 block 连接。复核每条源周计数和完整峰值 |
| 批量积压是否正确 | 按 [压力例批次账](../results/proposed/weekly_b90_n1/batch_ledger.csv) 的 arrival_hour、event_hour、event 对照 [逐时结果](../results/proposed/weekly_b90_n1/hourly.csv)。年末 carry 不计入服务量 |
| 是否达到任务书精度 | [逐项验收](../audit/acceptance.csv) 使用绝对误差。逐时服务为网站图表精度，积压为离线重放列。年度对照使用全精度汇总。证据不足项独立列示 |

## 公开范围与数据出处

- 公开本阶段生成的全部研究结果表、图、研究报告、程序、测试、实验设置和相关验收资料。原始执行包及其内部网站来源文档、全仓工作树状态清单和本机绝对路径留在本地。项目交接文档位于本阶段目录之外。原始文件路径和内容摘要可查 [输入清单](../audit/input_inventory.csv)。清单中的名称是原包内相对路径，不代表文件均已上传。
- 训练记录由 [AcmeTrace Seren](https://huggingface.co/datasets/Qinghao/AcmeTrace/blob/a484f7763a7812fc72eb49b8ba865b12fe7638e1/data/job_trace/trace_seren.csv) 的筛后预训练作业派生，见 [项目说明](https://github.com/InternLM/AcmeTrace)。用户标识为数据集匿名码。研究表加入时间、规模、卡时、容量与模板适用标记。未附未筛选原库。
- 在线需求由 [HPMLL 的 BurstGPT](https://github.com/HPMLL/BurstGPT) 会话提交数据派生，随包来源说明注明 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。采用七个历史周的小时汇总，复核其完整性后重抽、裁剪、归一化并构造批量对照。原始会话未公开打包。上游数据的许可不延伸为整个仓库的授权。
- [发布调整记录](public_changes.csv) 列出公开副本与本地交付的差别。审查包包含 [文件清单](files.csv) 中的文件及清单自身。压缩包和外置摘要不递归纳入。原运行记录、输入指纹和原有的交付检查结果描述研究完成时点。当前发布副本以 review/files.csv 为准。
