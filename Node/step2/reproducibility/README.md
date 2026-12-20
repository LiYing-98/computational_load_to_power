# 公开结果的复核方法

本页说明 GitHub 版本可以独立完成的检查。原研究验收与公开版复核使用不同的文件清单。

## 只用公开文件

将本阶段目录完整保存为本地目录，以 Node/step2 为工作目录。以下命令使用 Python 3.10 或更高版本的标准库，无须 GPU、访问令牌或联网。为核对字节哈希，请在 Git 检出时保留原始换行，或直接使用 GitHub 下载的 ZIP。

~~~shell
python -B -X utf8 reproducibility/review.py
python -B -X utf8 tests/test_accounting.py
python -B -X utf8 query.py P01 pair --cards 4 --keyword tp4_baseline
python -B -X utf8 query.py P06 S1
python -B -X utf8 query.py P13 pair --analogy
python -B -X utf8 weights.py examples/illustrative_groups.csv
~~~

[公开校验程序](review.py)根据[公开文件清单](public_manifest.json)核对 SHA-256、文件大小与表格行数，随后从逐格明细、分卡窗口和留出输入重算主要结论。目标应为 172 格，按轮可估值数为 16、27、47。H100 四卡默认策略增加约 53.88 W/卡，七个持模目标的限额比例法 MAE 约 46.12 W/卡，混合算例为 349.8 kW。校验清单不含自身或原目录既有占位文件。

[查询程序](../query.py)默认屏蔽 C 级类比，显式使用 --analogy 后才显示。无值时返回原因。设备名对应多个形态时改用设备编号。离线 HTML 可单独保存。[权重示例](../examples/illustrative_groups.csv)为虚构清单，用于演示已知部署时如何按卡数、卡时计算覆盖。

## 原始研究的记录

- [原研究验收回执](acceptance.json)、[同一输入重放](replay.json)、[独立复算](../audit/independent_review.json)及[测试回执](../audit/test_receipt.json)对应本地研究交付。回执中的 manifest_sha256 指向原工作目录的清单。此处单独发布[11 张输入的哈希](input_hashes.csv)以便识别版本。
- [核算代码](../src/accounting.py)及[测试](../tests/test_accounting.py)可单独运行。其余 [分析模块](../src)和[独立研究检查代码](../tests/independent_review.py)供审查方法与假设。部分模块依赖原输入、原始下载、历史文件与其他软件包，公开版没有提供从原件开始的全流程环境。
- 公开版保留核心 CSV、研究者生成的汇总和审核表、图及绘图数据。网页原件、第三方论文及源代码副本、原始逐点日志、完整检索结果、原输入执行包与本机历史文件均未发布。表内文件名或行号可结合[来源登记](../source_register.csv)和[来源说明](../NOTICE.md)回查原出处。下载请求清单中的链接不保证此后仍可访问。

[返回研究首页](../README.md) · [网页分析导读](../GITHUB_REVIEW_GUIDE.md)
