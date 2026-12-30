# JointPower_step1_revision_1_3_2 本地执行包

先读 [专项修订任务书](Codex_JointPower_step1_revision_1_3_2_专项修订任务书.md)。本包交给已有算电协同项目及冻结权重的本地 Codex。保持本包只读，解压在仓库外即可，勿复制到旧模型目录。任务书是实施依据，脚本是固定验收子集。

## 给本地 Codex 的一句话

请在算电协同项目的联合功率建模会话中，完整阅读本执行包的专项修订任务书，先运行基线核验，再直接完成 JointPower_step1_revision_1_3_2 的代码修改、真实模型调用、独立验收、复跑及复审包交付。严格落实取消用户分摊权重、逐卡限功不回填、集群分项独立汇总、精度冲突校验和已开工作业承诺保护。旧成果和专业模型保持只读，完成后停在冻结候选复审，不自行冻结、提交、推送或进入 Step2。

## 文件与使用

| 文件 | 用途 |
|---|---|
| run_checks.py | 统一启动入口。执行包完整性、旧版诊断、新版验收三个阶段的命令见任务书第九节 |
| checks/scan_baseline.py | 只读旧版 98 例，以实际卡位和采纳分项重建集群服务器功率，核定原例预期变化范围 |
| checks/check_precision.py | 通过真实 gpu.resolve 执行 22 项精度与最小补录检查 |
| checks/check_checkpoint.py | 从 D02 原始作业行构造 19 项继续运行及拒绝试验 |
| checks/check_cluster.py | reference 只算期望。live 要求 1.3.2 真实模型、逐卡函数和全链入口都已就绪 |
| checks/compare_98.py | 以原版为参照，检查 98 例诊断导出。自检不会证明新版已经实现 |
| fixtures/card_vectors.json | 10 组逐卡算例，单位 W。缺限值时整组值为空 |
| reference/ | 已实跑的旧版基线、输入定位摘要、独立算术期望及比较器自测，均不代表新版成绩 |
| acceptance_template.csv | 复制到新成果目录再填写。预期拒绝是通过项的子集 |
| SHA256SUMS.txt | 包内文件清单，不包含清单自身 |

运行真实验收时使用项目现有的 Python 3.12 解释器。运行输出须指向新的目录。执行包校验可单独执行 python -I -S -B -X utf8 run_checks.py --phase verify。脚本仅供独立验收，生产代码禁止读取参考结果或导入这些脚本。若基线摘要不符，先核对本地版本，禁止为通过测试回退用户工作。

