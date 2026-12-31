# JointPower Step2 专项修订 · GitHub 复审入口

本目录保留原研究交付的目录结构，可直接查阅各轨数据、程序、参数和试验依据。研究状态为待科研复审，未冻结。研究结论限于所列合成规划情景。

## 建议阅读顺序

1. [中文报告](reports/report.md) · [PDF](reports/JointPower_step2_revision.pdf) · [两轮审查问题与专业交接](reports/issues.md)
2. [16 条计算轨迹](results/) · [汇总数据](reports/data.csv) · [分项差异](reports/changes.csv) · [参数登记表](audit/parameter_index.csv)
3. [验收矩阵](acceptance_matrix.csv) · [总回执](acceptance.json) · [逐项证据](audit/tests.json) · [修复与复测记录](audit/logbook.md)
4. [运行说明](README.md) · [接口说明](contracts/api.md) · [离线复验记录](review/offline_receipt.json) · [原归档回执](review/receipt.json)

## 完整目录离线核验

在当前 revision 目录用 CPython 3.12 标准库执行。此命令不依赖私有权重。下载时请保留二进制文件、原始换行和目录层级。

~~~text
python -I -S -B -X utf8 review/offline.py
~~~

先核对 [manifest.json](manifest.json) 中 1,711 个文件的长度和 SHA-256，再执行各轨及专项独立复算。原始业务大表、私有模型权重与阶段运行缓存不在交付范围内。重新生成预测需要 [README](README.md) 所列的完整本地工程和专业依赖。

## 还原原始复审 ZIP

已展开的成果可单独审查。若需完整 ZIP，请将 [还原工具](review/restore_zip)、[分卷清单](review/parts.json) 以及下面五个文件按原名放在同一 review 目录中。

- [JointPower_step2_revision_review.zip.001](review/JointPower_step2_revision_review.zip.001)
- [JointPower_step2_revision_review.zip.002](review/JointPower_step2_revision_review.zip.002)
- [JointPower_step2_revision_review.zip.003](review/JointPower_step2_revision_review.zip.003)
- [JointPower_step2_revision_review.zip.004](review/JointPower_step2_revision_review.zip.004)
- [JointPower_step2_revision_review.zip.005](review/JointPower_step2_revision_review.zip.005)

在 review 的上级目录执行下列命令。工具按顺序校验并合并各卷，核对 ZIP 和包内清单。目标已存在时只校验，避免覆盖。

~~~text
python -I -S -B -X utf8 review/restore_zip
~~~

归档文件为 `review/JointPower_step2_revision_review.zip`，共 391,521,141 字节。原始 [SHA256SUMS.txt](review/SHA256SUMS.txt) 同时列出 ZIP、归档回执及离线复验回执的校验值。

~~~text
80310161443a9b494ddd763ab33f7de7ecd75d6ac38dcf5f76f213889ec3aa3d
~~~

本说明、分卷及还原工具、分卷清单和局部换行保护设置仅用于 GitHub 传输，未改写研究档案。原有 test.txt 保留。建议独立审查引用固定提交，避免后续分支变动影响复核。
