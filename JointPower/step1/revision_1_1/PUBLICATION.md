# JointPower Step1 修订 1.1　独立复审说明

本目录在原有 Step1 及 revision 成果之外新增。请先看[中文研究报告](report.md)和[五项验收回执](evidence/acceptance.json)。本次发布供科研审查，未办理冻结。结论限于合成情景下的历史严格复算和单日规划。真实场站精度、批量迁移和跨日整站能力仍待核验。

## 复审方式

下载[复审压缩包](https://github.com/LiYing-98/computational_load_to_power/raw/refs/heads/main/JointPower/step1/revision_1_1/JointPower_step1_revision_1_1_review.zip)并解压到一个新目录。进入其中的 `JointPower/step1/revision_1_1/`，使用 Python 3.12 标准库即可进行下列检查。输出路径请选择尚不存在的目录。

~~~text
python -B -X utf8 check_files.py
python -B -X utf8 independent.py --out review/new_check
python -B -X utf8 independent.py --runs results/verification_01/results --cases results/verification_01/cases --out review/repeated
python -B -X utf8 tests/review_delivery.py --out review/comparison
~~~

这些命令直接读取已保存的输入、原始请求、响应和分项结果。独立复算不需要网络或模型权重。复审包没有重复分发上游权重、虚拟环境或开发试验缓存。若要实调模型，请使用带有完整受信依赖的项目环境。查看[复现说明](README.md)及[续7接口约定](handoff_to_workload.md)。

## 公开副本说明

- 按本地正式交付清单发布全部研究文件，保留报告、两批新版和旧版的单例与批量输出、严格历史及设施证据、两次独立验算、反例和复核脚本。GitHub 原有的 `test.txt` 原样保留，不计入研究清单。
- 仅在公开副本对工作区、解释器及用户路径作占位表示。保留文件名、相对目录、公式、输入精度、业务、气象、计算数值、运行状态和模型版本。变更见[逐件说明](public_changes.csv)，清单列出本地及公开件各自的 SHA-256。运行元数据和历史文件快照中的原始环境、代码及上游摘要是本地实调记录，不能改作公开文件的校验值。
- 实调验收和历史归档比较产生于原始研究环境。涉及发布文件的日志摘要、逐件对照和压缩包校验值随脱敏更新。公开说明增补后，历史验收回执中的文档字节数仍对应原版。发布切片和本机研发环境的目录布局及部分历史回读件不同。原机专用的 `legacy_checks.py --check` 会校验绝对路径及原归档。在完整环境重建历史实调时使用 `legacy_checks.py --out` 或 `verify.py --strict` 并指定新目录。
- 仓库[SHA256SUMS.txt](SHA256SUMS.txt)另含 ZIP 摘要，压缩包内清单核验其解压内容。可直接查看[满载恢复明细](evidence/probes/restored_22.csv)、[混合日结果](results/new_A/mixed/summary.json)、[各层覆盖](evidence/reconciliation/layer_coverage.csv)和[全场景变化](evidence/reconciliation/scenario_changes.csv)。
