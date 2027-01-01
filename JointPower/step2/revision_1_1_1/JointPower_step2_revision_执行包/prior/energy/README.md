# JointPower_step2 独立复核与补测

固定仓库为 LiYing-98/computational_load_to_power，提交为 0b2cb4ff163979c298953dc20aeaaf4a1bf87b3c。审查日期为 2026 年 12 月 31 日。只读复核，不改动研究仓库、不重新排程。报告另附 HTML。本包收录本次复算脚本、原始数值摘要及隔离反例，不重复打包仓库、权重和原始作业表。

## 先看结果

- data/verdicts.csv 对照 J01 至 J16。data/files.json 对应展开目录清单。未另取三份同内容的分卷及 test.txt。
- data/offline.json 为本次执行仓库 review/offline.py 的 16 条无权重命令结果。它和 16 类研究验收的统计口径不同。data/checker 为原执行包检查器对 A、B、C 全时段的输出。
- data/metrics.json 按刻钟重建分项、均值、峰时、月度指标、PUE 和方差分解。matched_hashes 按连续与重启两组数据的解压内容计算。data/changes.json 采用相邻刻钟差分补充波动分析。cov_share 与 cov_change 均为分项与总量协方差除以总量方差，不能作因果分摊或调节容量。
- data/power 对照作业、训练参数表、推理档案和原 B3 工件。L 的六套权重不在公开包内，A/B 只对照 L3 归档，C/D 未在该 L1 回放表匹配到 P0399，未独立重跑 L 权重。各 4 个非满载源扫描点仅为说明模型误差仍可能存在。
- data/facility 对照原设施链、气象重映射、热态、代表日策略、缺项。data/caps.json 固定 C、D 工期与占用，利用限功前功率均低于 1,000 W 的事实代入原设施函数，先复核原 750 W，再做 1,000 W 对照。不能当作吞吐、工期或节能收益预测。
- data/replay 包含断点核对及查询、验收反例。所有改动仅在内存和临时副本上。trace_guard 复用已生效的 C 绑定，抽取原查询函数直接调用。probe_missing 按原年度字段映射连接真实设施和窗口函数。两者是针对性测试，未通过完整专业权重入口运行。matrix_guard 针对汇总器单独改变回执，另设正向与拒绝对照。本次原始归档未发现对应篡改。

## 运行方法

使用 Python 3.12，不带 -O。以下命令从本包解压后的目录执行，将 REPO 替换为对应版本完整仓库根目录。输入文件依赖原相对布局和字节，先按项目说明复原 Workload 大表及目录。各脚本向标准输出写 JSON，可按需保存到新的目录。勿在研究原件内覆盖历史输出。

仅使用 Step2 目录的独立脚本可按以下方式运行。

~~~sh
python -B metrics.py REPO/JointPower/step2
python -B changes.py REPO/JointPower/step2
python -B checkpoint_audit.py REPO/JointPower/step2
python -B matrix_guard.py REPO/JointPower/step2
python -I -S -B -X utf8 REPO/JointPower/step2/review/offline.py
~~~

原任务书检查器以下以 A 为例。B 对应 B_leap_2040，C 对应 C_crossday。D 原定范围只有结构及三日实算。

~~~sh
python -I -S -B -X utf8 REPO/JointPower/step2/JointPower_step2_执行包/controls/check_results.py --case A --export REPO/JointPower/step2/results/A/base --audit REPO/Workload/step2/audit/A_baseline_2025
~~~

其余复核需完整原工程相应组件。independent_models.py 另需可信原 B3 工件与兼容环境，本次使用 scikit-learn 1.7.2、NumPy 2.3.5、pandas 2.2.3 和 pyarrow。完整重做年度预测仍需用户本地的 L 权重。不要加载来源不明的二进制模型。下列指令仅用于核对相应部件。

~~~sh
python -B independent_gpu.py REPO
python -B independent_models.py REPO
python -B replay_site.py REPO A
python -B replay_site.py REPO B
python -B replay_site.py REPO C
python -B replay_site.py REPO D
python -B weather_examples.py REPO
python -B cap_scenarios.py REPO
python -B probe_missing.py REPO
python -B trace_guard.py REPO
~~~

本次 A 设施计算按四个互斥余数分片后用 merge_site.py 合并，单次执行不加采样参数即核对完整 A。耗时、采样标识和文件位置可因环境不同而变化。数值、状态和断点是比较对象。SHA256SUMS 用于核对复核包其余文件。
