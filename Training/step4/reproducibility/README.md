# 复算与验收凭据

[返回总入口](../README.md) · [任务验收](../audit/acceptance.csv) · [独立核算](../audit/rechecks.csv)

## 基线和只读范围

研究包解压到项目根目录下、工程仓库外的 `.runtime/Training_step4_kit_dcf8db9f`。正式任务书 v1.0 的 ZIP 摘要、Python、操作系统、库版本、初始空目录和 Git 状态见[起点记录](../audit/start.json)。工作树为 codex/mlenergy-phase6-step8，本地 HEAD 为 fff442288570957431b7394fbb74d5a543d927fd。原仓库 README 说明的是推理基线，本轮训练不继承其数值。没有切换分支。保留 12,728 个既有删除状态、3 个修改状态及 104,408 个未跟踪条目。只取本阶段以外的有序 Git 状态摘要作前后对比。

|版本|独立回读提交前缀|核对文件数|
|---|---|---:|
|Step1|09b2bb1a|2|
|Step2|97873418|1|
|Step2 修订|fb6d49e4|1|
|Step3|4ddc29ff|15|
|Step3 修订|32cd8f49|19|

[独立副本目录和完整提交](../audit/copies.json)与[发布版预检](../audit/preflight_public.json)对应，38/38 逐项匹配，含 16 个核心与 22 个可选入口。[本地预检](../audit/preflight_local.json)36 项一致，Step3 修订 reports/scale.md、reports/stage.md 为已登记的链接调整前版本，计算表不受影响。集群 decision.md 与最后发布树的文件对象一致。使用有效秒、实际分支和补正后的上轮修订，不借用历史评分充当新验证。[保护清单](inputs.csv)覆盖三个历史阶段的正式文件及修订、598 个 NLR 通道缓存、工程说明、集群边界和包内文件。`project_path` 相对于仓库的父目录。[结束记录](../audit/end.json)与清单及 Git 状态前后一致，核对范围不延伸到未使用的历史临时文件。

在原环境可选用 `python -B src/baseline.py verify` 只读检查原工作树状态。若日后 Git 已有其他变更，用 `python -B run.py verify-local --repo ../..` 核对本轮实际输入和交付物，不要求原工作树状态不变。仅核对正式交付物可使用 `python -B run.py verify`。[输出清单](outputs.csv)不含清单自身与 .runtime。

## 复现路径

在 [README](../README.md) 给出的同一解释器和工作目录运行。完整流程以 `python -B run.py rebuild --repo ../.. --out .runtime/new_trial` 启动。脚本仅接受本次目录下新建的 .runtime 子目录，不覆盖正式输出。历史 Step3 修订 raw.py 作为同一版本的计量依赖，重建 168 份原始时间网格时只写本次复现目录。X04 使用原导出，不做秒级还原。主程序验证当前分组并按锁定协议计算，不重新做人工目视、重定阈值、下载或运行实际工作负载。

- [最终空目录运行记录](runlog.json)按先后给出 15 条命令、退出码、时间及输出尾部。所有退出码为 0。规划图形提示缺少 semibold 字重，使用同字体 700，已核查图件。复算固定单线程数值库、UTF-8、无 Python 字节码缓存。相位使用 PCG64 与 2412–2475，未用观测择种。其他选择为确定性。
- [重建比对](compare.json)包括 results、plans、registry、figures 计算文件和生成的审计表，164/164 逐字节一致。[逐文件复现记录](rebuild.csv)含两侧摘要。人工报告、锁定协议、基线证明及入口文档另归入交付清单。字体、系统、依赖或换行改变可能使字节不同，应先查数值与分母，不能自动宣告通过。
- 另一路独立算法由 [fit](../tests/fit.py)、[shape](../tests/shape.py)、[plan_check](../tests/plan_check.py) 和 [recheck4](../tests/recheck4.py) 实施，分别 29、151、169、56 条。包括真实作业、相位未知和多组接续。检查表给出期望、实算、差、单位及容差，不使用工程误差作为浮点容差。预案后补的对照与修正见[补检说明](../audit/supplement.md)。
- [入口示例复算](demo.json)与[独立合成评分](demo_scores.csv)供缺历史原件时验证生成和评价接口。合成题设只在 [plans.json](../plans/plans.json) 和测试中使用，不写入正式参数库。
- 若缺授权缓存、历史目录或字体，保留原件和错误输出。原测量缺失时不得以空值或压缩图填充。可直接核对结果清单、查逐作业窗及运行规划接口。重跑失败后应改用新的子目录。如仅在同一输入和未变的前序结果上定位问题，`--start` 是从 0 起的步骤索引，读取已有 runlog；最终复现采用全新空目录全程运行。

## 正式执行包工具

由包目录运行 `python -B tools/check.py`、`python -B inputs/preflight.py --repo <R>`、`python -B examples/check_examples.py`。独立副本预检另给五个 --step 参数，对应 [copies](../audit/copies.json) 中的路径。[包核验](../audit/package.json)、[原题输出](../audit/examples.log)与本次独立验算分开。最后以 `python -B tools/check.py --handoff <S>` 校验交付结构。R 为工程仓库，S 为 Training/step4 的绝对路径。[结构回执](../audit/handoff.json)不替代科研判断。

在前次计算和统计都已接触的内部数据上，重复运行、同作业内的谷对、同一供体的不同目标、随机相位试次都不增加独立硬件证据。工作保留在本地待审。

独立附加接口示例 `python -B tests/whole_window.py` 核实只有亏电时的适用条件。其[记录](whole_window.json)及快速生成评价示例单列，未并入 164 件主流程重建或 405 项主复核。所有附加文件同样纳入正式输出清单。
