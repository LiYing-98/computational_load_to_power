# JointPower 年度接口联调包 v1.0

2026-12-29　适用于续6、续7和本地 Codex。建议解压后在本目录运行。仓库基准为 [9945bdfd](https://github.com/LiYing-98/computational_load_to_power/tree/9945bdfded764e3910944d83623a4272ef364c8f)。

## 按使用场景阅读

- 给续7转交《续6致续7_JointPower年度联算接口说明_v1.0.md》，并参考 `fixtures/mini_2h/business`。年度业务按实际执行量输出，保留原比例，不用为功率估算改写排队结果。
- 给本地 Codex 使用《JointPower_step1专项修订任务书与后续研究安排.md》。先修原基准，再增单日规划入口。两者分别验收。年度功能列入后续。包中脚本用于独立对照，不是已合并的 JointPower 新版。
- 两份样例分别位于 `fixtures/mini_2h` 和 `fixtures/continuous_72h`。`business` 为调度交付，`site` 为设施及功率参数，`expected` 为独立脚本生成的情景参考。`templates` 中的新部署特征是空模板。`SHA256SUMS.txt` 列出除自身外各文件的校验摘要。

## 仅检查交付结构

Python 3.12 标准库即可。第三条在临时目录生成全年两组、无训练作业的输入，另测九类错误。全年仅做结构验证。

~~~text
python -B -X utf8 checks/check_business.py fixtures/mini_2h/business
python -B -X utf8 checks/check_business.py fixtures/continuous_72h/business
python -B -X utf8 checks/test_business.py
~~~

可将目录换为自有业务文件夹。检查失败时修正所报输入或资源冲突后再试。结构检查覆盖时间、组、合计比例、主机状态和物理占用。模型域、实际特征、设备功率、气象和站点可用性在功率侧另行核验。

## 复算证据

下例假设从解压目录执行，仓库在同级目录 `../computational_load_to_power`。按实际位置替换，结果写入新路径。不要使用 Python 的优化选项关闭断言。

~~~text
python -I -B -X utf8 checks/recheck_frozen.py --root ../computational_load_to_power --out rerun_points
python -I -B -X utf8 checks/check_baseline.py --root ../computational_load_to_power --step ../computational_load_to_power/JointPower/step1 --out rerun_points/baseline.json
python -B -X utf8 checks/replay_examples.py --root ../computational_load_to_power/JointPower/step1/upstream --verified rerun_points --out rerun_examples
~~~

- 前两条需受信的完整项目文件、冻结参考预测、B3 权重和匹配环境。本次为 Python 3.12.16、scikit-learn 1.7.2，另需项目原有 numpy、pandas、pyarrow、joblib 等依赖。请以原项目清单为准。`--lib` 可选，用于指定匹配的本地依赖目录。原模型和第三方权重不随包分发。
- 第一条检查两个已知部署。`verification/frozen_points.csv` 为 24 个点的完整对照，`support_intervals.csv` 为 5 个有效区间，`frozen_run.json` 含源摘要及发布点检查状态。149 次底层请求包括求边界，不代表 149 个独立测试条件。缺原发布表时 `grid12_check` 为 false。第二条对比原 E1 推理池 96 窗，结果在 `baseline.json`。
- 仅有原日算例附带的 `upstream` 时，可省略第三条中的 `--verified rerun_points`，单独运行第三条并读取包内复算值。此脚本只适用于随包两例，调用训练、机外共享 IT、制冷、辅助和供配电模块，按既定事件重放，比较逐日传递热状态和一次连续运行。不得在规划主入口用样例 CSV 查表代替实调。
- 输出只用于对账。小样的训练平台、示例气象、250 W 差额、0.30 kW 整机空闲及示例制冷设备均为情景。不能把入口电量或 PUE 用作真实站点校准值。原程序的未分配库存提示由明确的关机、空闲记录核销，原提示保留。
- 核对数值时允许合理的跨环境浮点误差，键、方法和时间须一致。没有独立重跑新部署完整权重，也未测试完整年度制冷或同机训推混跑。
