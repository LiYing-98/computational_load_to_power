# 公开结果独立复核

使用 Python 3.12，在 Node/step3 目录运行。请保留文件原始字节与换行。首条命令只读取公开副本，校验清单、冻结分母、原报与假设分栏、T3 减法、平台等权 MAE 和 18 道查询的全部 26 个分支。

~~~shell
python -B -X utf8 reproducibility/review.py
~~~

公开文件见 [清单](public_manifest.csv)。清单自身与仓库原有 test.txt 不计入散列。两张 L3 紧凑表来自完整预测中 main 主池的 Huber 结果。误差先按近重复硬件键、再按平台等权汇总。留厂商也保持相同平台权重。表中证据类型和条件判断依赖人工原文核读，复核程序只检验已发布数据及计算。

## 专项回归

`review.py` 沿用[原验收程序](baseline/review.py.txt)的断言，另核查冻结目标、历史示例、修订前指纹、25 项硬件证据、22 条疑点、67 个接口行和 12 组分层指标。以逐条预测重新构造平台等权的 MAE 及有符号偏差。[公开清单](public_manifest.csv) 中的路径相对 Node/step3。复核时须保留原始字节和换行。[变更表](public_changes.csv) 对照原版列出新增、修改及保留的文件，清单和变更表不进行自身递归比较。

按下列顺序可复查专项内容。旧版回放使用临时目录并逐字节核对原始回执。其余生成型命令应在工作副本运行。只读复核可只执行 review.py。执行者若变更环境造成字节差异，应先核对版本和浮点输出，不可凭重写清单判为通过。

~~~shell
python -B -X utf8 reproducibility/replay_before.py
python -B -X utf8 tests/lookup_revision.py
python -B -X utf8 tests/b_revision.py
python -B -X utf8 tests/revision_checks.py
python -B -X utf8 src/hardware_revision.py
python -B -X utf8 src/host_revision.py
python -B -X utf8 src/analysis_revision.py
~~~

[旧清单](baseline/public_manifest.csv)锚定提交 3f402d2234c57507cd2950ad13029f95e24f3d85。baseline/original 中的旧程序仅供重放，业务查询使用目录顶层的 lookup.py。src/observations.py 的 materialize 支持内存测试，完整原始输入、原文 PDF、检索缓存与冻结历史仅在原研究环境核对，未纳入公开副本。PDF 的本地跳转在公开版移除，文件间导航使用 Markdown。本版供复核，研究结论待负责人审查。

## 可选模型复算与测试

主机比较从审计后的记录开始，使用 NumPy 2.3.4，在临时目录重新分折并计算预测，校验分折及全套误差表。主机程序与整机查询边界不同。核算与查询测试可在工作副本中运行，会重写对应测试回执。

~~~shell
python -B -X utf8 reproducibility/replay_host.py
python -B -X utf8 tests/account_checks.py
python -B -X utf8 tests/lookup_checks.py
~~~

参数表、模型代码和原始研究验证回执随附。src/coverage3.py、src/installed.py、src/scenarios.py 可在工作副本中分别重建覆盖、留出对照和估算。若需重绘图形，src/figures3.py 还需要 Matplotlib 及中文字体。[查询用法](../results/README.md) 单列。

## 两种核验范围

[工作区复算](replay.json)、[工作区命令摘要](run_log.json)、[原始判据](freeze.json) 和 [验证回执](../validation/integrity.json) 记录本地科研操作。部分命令依赖本地原始证据，不能直接在公开目录运行。发布副本提供独立验证入口，未将网络下载、全文提取或当时的搜索排序列为可公开重现的结果。
