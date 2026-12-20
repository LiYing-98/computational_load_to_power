# 公开结果独立复核

使用 Python 3.12，在 Node/step3 目录运行。请保留文件原始字节与换行。首条命令只读取公开副本，校验清单、冻结分母、原报与假设分栏、T3 减法、平台等权 MAE 和 18 道查询的全部 26 个分支。

~~~shell
python -B -X utf8 reproducibility/review.py
~~~

公开文件见 [清单](public_manifest.csv)。清单自身与仓库原有 test.txt 不计入散列。两张 L3 紧凑表来自完整预测中 main 主池的 Huber 结果。误差先按近重复硬件键、再按平台等权汇总。留厂商也保持相同平台权重。表中证据类型和条件判断依赖人工原文核读，复核程序只检验已发布数据及计算。

## 可选模型复算与测试

主机比较从审计后的记录开始，使用 NumPy 2.3.4，在临时目录重新分折并计算预测，校验分折及全套误差表。主机程序与整机查询边界不同。核算与查询测试可在工作副本中运行，会重写对应测试回执。

~~~shell
python -B -X utf8 reproducibility/replay_host.py
python -B -X utf8 tests/account_checks.py
python -B -X utf8 tests/lookup_checks.py
~~~

参数表、模型代码和原始研究验证回执随附。src/coverage3.py、src/installed.py、src/scenarios.py 可在工作副本中分别重建覆盖、留出对照和估算。若需重绘图形，src/figures3.py 还需要 Matplotlib 及中文字体。[查询用法](../results/README.md) 单列。

## 两种核验范围

[原研究复算](replay.json)、[原研究命令摘要](run_log.json)、[原始判据](freeze.json) 和 [验证回执](../validation/integrity.json) 记录本地科研操作。部分命令依赖本地原始证据，不能直接在公开目录运行。发布副本提供独立验证入口，未将网络下载、全文提取或当时的搜索排序列为可公开重现的结果。
