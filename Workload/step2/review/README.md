# Workload Step2 网页复审指南

[主报告](../reports/final_research_report.md) · [验收表](../audit/validation_summary.csv) · [续6交接](../handoff_to_jointpower.md) · [分卷行号](parts.csv) · [发布差异](public_changes.csv)

## 审查顺序

1. 从 [原任务书](../source/Codex_Workload_step2_研究任务书.md)、[参照](../source/checks/acceptance_reference.json) 和 [修订说明](../docs/step1_errata.md) 确认口径。检查生成流程与验收参照是否隔离，区分网站结果、样本重抽和合成场景。
2. 对照 [A](../results/A_baseline_2025/summary.json) 与 [B](../results/B_leap_2040/summary.json) 的设备、目标、提交和执行分母。用 [A 峰值](../audit/A_baseline_2025/peak_hour.json) 和 [B 峰值](../audit/B_leap_2040/peak_hour.json) 回查空闲主机与队首等待并存的证据。按场景查看训练期初、期末、拒绝和年后启动记录。
3. 对照 [C 的跨日检查](../audit/C_crossday/daily_checks.csv)、[独立逐批复算](../audit/C_crossday/cohorts.csv)、[四卡算例](../results/custom_example/summary.json)。逐组核对实际完成、未服务、超期及结转。年度物理核验见各场景 audit 下的 physical_summary.json 和 physical_quarters.csv。
4. 区分业务验收、真实站点读取与功率验证。[新小样回执](../audit/C_crossday/jp_reader.json) 记录 site_id 不匹配。业务检查通过不表示年度功率联算通过，研究成果待独立审查。

## 大表与无损还原

超过 45 MiB 的四张 CSV 拆为原行序纯文本文件，每卷有同一表头，可按 [parts.csv](parts.csv) 中的起止行号选择读取。行号从 1 起，不含表头。分卷保留原字节、换行及编码。不要在拼接时重复加入表头。原始逻辑路径仍在结果索引中。所有分卷位于 review/parts，未使用 Git LFS。若只审查报告、明细片段、统计和接口，不需要运行程序。

在独立下载的仓库副本根目录运行，Python 3.11 以上，仅使用标准库。第一条检查发布清单并在内存中重算原始大表摘要。第二条按原相对路径补出完整大表，约需额外 1.1 GB 空间，已有同名且不同内容的文件会触发错误。第三条用原验收程序复核还原后的公开交付物。

~~~text
python -B -X utf8 Workload/step2/review/verify.py
python -B -X utf8 Workload/step2/review/verify.py --restore
python -B -X utf8 Workload/step2/checks/verify_delivery.py
~~~

[files.csv](files.csv) 核对仓库中的实体文件，排除清单自身。另存 [原始交付摘要](original_delivery.csv)，其中原始工作树记录仅列摘要。公开版 [逻辑清单](../audit/delivery.csv) 反映脱敏后的内容，分卷文件按还原后的原始摘要核验。所有 results 下的计算产物保持原始摘要。公开版根目录的 .gitattributes 限定在本阶段，防止自动转换换行破坏摘要。

## 资料边界

保留任务书、配置、研究程序、图表、全部业务结果、测试、开发失败日志和复核记录。仅对本机路径和无关工作树明细进行脱敏。原始工作树保护核对是一次性的本地记录，checks/protection.py 依赖原私有工作区，不能在公开副本中复现原工作区状态。上游 Step1 原始执行包、站点及权重未复制到本目录。业务重算依赖原样本，完整验收还需要原上下文和本地 JointPower 读取环境。原有命令见 [使用说明](../README.md)，使用前先恢复大表。