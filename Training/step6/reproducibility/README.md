# 复现记录和数据字典

## 版本、依赖与执行过程

执行包 SHA-256 为 `8466af165c297cf68f26d0237d4d2082154d9521fe40b45aff2da895826c4aa6`。完整解压入口为本阶段 `.runtime/input/Training_step6`，字节相同的工具工作根见[入口](../README.md)。[起始快照](../audit/begin.json)记录工作树、原研究预案、执行包和受保护文件的摘要。[预检](preflight.json)记录实际命令和退出码。第一次本地入口比对返回 REVIEW，5 项实有变体和 1 项缺失，改用校验过的发布快照后逐字节通过。修改工作树来消除差异不属于本次操作。

工程 Python 3.12.14 使用 pandas 3.0.1、NumPy 2.3.4、Matplotlib 3.11.1、PyArrow 25.0.1、tzdata 2026.4。PDF 原表由第二套 Python 3.12.14 的 pypdfium2 5.14.0 和 pdfplumber 0.11.9 两条独立路径提取。复跑使用 `-B` 和单线程数值库环境。见[运行日志](run.json)、[原表摘要](../audit/paper_sources.json)、[附加依赖](extra.csv)、[执行包工具回执](acceptance.json)。

1. 所有研究程序位于 src。base.py start 在输出目录登记不可变输入，papers.py、evidence.py、additional.py 处理原表、历史清点和 MLPerf 固定树。examples.py、annual.py 分别调用真实接口和修补前后代码。首次执行只读步骤见 preflight.json。复跑时由 replay.py 启动新的子进程，无须重写正式目录。
2. sources.py 重读有摘要的本地材料，生成来源、作业和时间表。exposure.py 产生采样保持下的区间及窗口。figures.py 先出 F01～F08。原始初读在首次评分前保存，见[初读摘要](../audit/visual_lock.json)。dynamics.py、means.py、post.py 生成条件统计、论文留一、隔离与疑点。clock_test.py 检查时标。paper_verify.py、eagle_verify.py、event_verify.py、alt_verify.py 分别独立复核。timing_fig.py 追加时标图和同窗波动。adjudicate.py 核实零分母、拒答与对账，最后 base.py finish 和 compare.py。
3. 以 `replay01` 空目录起跑，在同一目录依次运行 `src/replay.py replay01 first` 和 `src/replay.py replay01 last`。默认单参数入口连续执行两部分。数据输入只读复用，所有新计算写到 `.runtime/新名称`。下载不在运行链中。NLR 301 首次流读并核验原 ZIP，重放允许重用已验摘要的按月读取缓存。不同运行系统或字体可能使图像字节不同。环境、已有工作树状态或历史对象变化须先复查，不应忽略报警。
4. 21 条子进程命令返回 0。复跑对照覆盖 152 个生成文件，81 张 CSV 先查字段长度和指定主键唯一性，再按完整字节比较，数值、顺序、空值与状态均一致。两个起止快照只去掉各自 UTC 生成时间再比较，其余 150 个文件逐字节一致。额外 2,116 个依赖文件复跑前后相同，含本次读取目录的伴随材料，不将其当作独立样本。原分析笔记、人工因素判定、验收文字、解释报告与源程序不伪称自动再生，均在 files.csv 另列。清单排除自身和私有运行区。
5. [年度子程序日志](../tests/annual/commands.json)保留预期失败及负例。原校验失败属于修补前复现。修后验收单列。结构检查不能替代独立复算。`src/release_check.py` 汇总正式版回执和文件摘要，正常复核使用入口的只读检查和空目录复跑即可。

## 键、单位和证据

- [复跑表](replay.csv)的 key 给出各自动生成表的组合键，多个字段用加号连接。源表缺失用空字段。论文域 `condition,host`，Vinnana 为单机，CML 与 CMA 为论文内各一台。results/means 的 regime 为同机或另一机，model 为均值或中位数，lock 只覆盖目标键、供体和估计值。正式 splits 不混入这些回顾条件。未评分的四张正式空表以字段、资格流失和禁用记录共同解释。
- Eagle 的 row_id 是从 1 开始的元数据行号。通过 audit/exposure_keys.csv 回连 run_id、experiment_id、job、host、block。刻钟和小时表 i 从 0 开始，左端为开始时间加 i 乘网格秒数。run 表 covered 指整个子段达到 95%，不表示它够一个刻钟。q900、q3600 中 phase 为 first、later、tail，尾段且 i=0 为短段。有效秒含微秒。原始与分钟级序列只留本地，公开型表只含关联键和派生量。测点证明和审阅边界见[时序报告](../reports/eagle.md)。
- results/diagnostic 全部为假设性积分。alternative 的 B_W_Z 只改变卡时间解释，change_W 为后者减前者。clock_dynamics 的小时需同一运行对齐、连续四个双满窗，span 为同一子段内最大均值减最小均值。variation 的分位按保持区间秒数，distribution 则按非缺失子段等权。negative 表只含覆盖达标的负差刻钟。plateau.start/end 为 UTC 纪元微秒。exclusions 只作分母敏感性，不能因结果表现选择标签。
- plans 为接口演示，真实受限查表只在 S01 两个请求中，其他数值为合成或单位偏差。完整节点功率与已知分项分别存放。tests 为合成、回归和验算材料。cpu_patch 只是年度 CPU 代理程序副本，参数不能用于 Eagle 或论文工况。
- 人工表以 factors 的 hypothesis、fields 的 field、additional 的 id、acceptance 的 task、unresolved 的 issue_id 为键。各来源及派生关系详见[材料台账](../audit/sources/files.csv)。报告原文及缓存不随成果分发。保留本项目仓库历史目录与发布只读副本，缺失时先根据摘要和授权恢复对应输入。
