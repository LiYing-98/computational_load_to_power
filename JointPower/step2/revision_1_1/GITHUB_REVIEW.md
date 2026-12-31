# JointPower Step2 专项修订 1.1 独立复审入口

本版为规划合成情景的科研审查候选，尚未冻结。原 Step2 和首轮 revision 保持原状。所有结果均有独立的文件清单，实际状态以本版验收与解压复验回执为准。

## 阅读顺序

1. [中文科研报告](reports/report.md)与[问题闭环表](reports/issues.md)。
2. [参数审查](reports/parameter.md)、[断点恢复](reports/recovery.md)、[验收反例](reports/evidence.md)。
3. [94 项验收矩阵](acceptance_matrix.csv)、[总回执](acceptance.json)、[逐例观测](audit/observations.csv)、[16 轨汇总](reports/tracks.csv)。
4. [运行与复审说明](README.md)、[依赖](contracts/environment.md)与[原件交付说明](PUBLICATION.md)。

本次 3,419 条校验断言包含 1,470 条预期拒绝，其中部分断言会交叉复核同一条观测。以上统计用于验证程序和证据，不能据此推断现场预测精度。原始报告、计算结果及审查材料可直接浏览。每个场景按自身边界解读，连续与恢复轨不能重复计入年度电量。

## 获取目录并复验

使用新的本地副本，避免文本换行转换。下列命令从空闲目录开始，建议使用短路径。

```text
git -c core.autocrlf=false -c core.longpaths=true clone --filter=blob:none --no-checkout --depth=1 --branch main https://github.com/LiYing-98/computational_load_to_power.git jp11
cd jp11
git sparse-checkout init --no-cone
git sparse-checkout set --no-cone /JointPower/step2/revision_1_1/
git checkout
cd JointPower/step2/revision_1_1
python -I -S -B -X utf8 review/offline.py
```

Python 3.12 标准库可离线验算已有观测。实际调用完整专业模型重新预测还需项目授权依赖。GitHub 传输补充件不属于原归档清单。原始 manifest.json、报告与脚本保持发布前字节。

## 还原原始复审 ZIP

原 ZIP 按原始字节依次分为 10 卷，前 9 卷各 40 MiB。[分卷清单](review/parts.json)记载顺序、字节数及逐卷 SHA-256。所有卷和[还原工具](review/restore_zip)位于 review/。工具只依赖 Python 3.12 标准库，无扩展名。在本版目录执行以下命令。

```text
python -I -S -B -X utf8 review/restore_zip
```

工具会校验每一卷，合并为 review/JointPower_step2_revision_1_1_review.zip，并核对原 ZIP、清单和 3,044 个登记文件。已有同名文件时仅核对，不覆盖。原 ZIP 共 400,712,363 字节，SHA-256 为 `c2da190778a1a21d8931d701efb4c5be0cb32f85fe20bc4e5eddc16e345e6195`。

另见[压缩包及包外证据摘要](review/SHA256SUMS.txt)、[实读回执](review/receipt.json)与[40 个离线复验命令的回执](review/offline_receipt.json)。
