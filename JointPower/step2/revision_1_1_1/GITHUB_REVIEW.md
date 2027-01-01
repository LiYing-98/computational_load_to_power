# JointPower Step2 专项修订 1.1.1 独立复审入口

本目录为规划合成情景的复审候选，尚未冻结。专业模型、业务和功率计量边界沿用原有研究。[1.1 基线](../revision_1_1/README.md)固定在提交 `9282fc52f11964b6955548bb4627a0cd47eab30e`。历史版本和本目录原有的 test.txt 均保留。

## 建议阅读顺序

1. [中文科研报告](reports/report.md)、[上轮问题逐项答复及失败履历](reports/issues.md)、[实算和复核顺序](reports/procedure.md)。
2. [参数来源和实选特征](reports/dep111.md)、[命令与拒绝原因](reports/cmd111.md)、[回执序列化](contracts/serialization111.md)、[完成与恢复](reports/log111.md)。
3. [本轮合并判定](acceptance111.json)、[117 项验收矩阵](acceptance_matrix111.csv)、[逐例计划](audit/case_plan111.csv)及[实际观测](audit/observations111.csv)。原 94 项的 acceptance.json 只覆盖继承层。合并判定共 3,792 条断言，已含 1,651 条预期拒绝。
4. [16 轨实算](reports/tracks.csv)、[进程记录](reports/processes.csv)、[恢复对照](audit/restart.json)、[事件积分与五类表](audit/physical111/check.json)。连续和恢复情景不能相加作为年度电量。回归结果不代表现场预测精度。

## 直接复算

使用 Python 3.12 标准库即可从封存材料离线核验。不需要先拼接 ZIP。以下命令在新目录中操作。若只需查看报告，可以直接使用上方链接。

```text
git -c core.autocrlf=false -c core.longpaths=true clone --filter=blob:none --no-checkout --depth=1 --branch main https://github.com/LiYing-98/computational_load_to_power.git jp111
cd jp111
git sparse-checkout init --no-cone
git sparse-checkout set --no-cone /JointPower/step2/revision_1_1_1/
git checkout
cd JointPower/step2/revision_1_1_1
python -I -S -B -X utf8 review/offline.py
```

完整专业模型重算还需原项目权重、业务数据和相应环境，详见[使用说明](README.md)及[依赖与运行边界](contracts/environment.md)。本目录发布的是完整研究交付件，未附本机临时计算缓存或项目外部依赖。

## 还原原始复审压缩包

原始压缩包按字节拆为 10 卷，前 9 卷各 40 MiB，末卷按原长度保存。[分卷清单](review/parts.json)列出顺序、长度、每卷和完整 ZIP 的 SHA-256。下载全部分卷并保持文件名不变，在本版目录执行以下命令。

```text
python -I -S -B -X utf8 review/restore_zip
python -I -S -B -X utf8 review/check_package.py
```

[还原程序](review/restore_zip)在 review 目录生成 JointPower_step2_revision_1_1_1_review.zip，已有同名文件时只核对，不覆盖。原包 403,961,670 字节，SHA-256 为 `408948a011e977a822d912a78ff83576bf4ee11833c4681d3fdf8f49a3a9918b`。

[文件清单](manifest.json)列出 3,215 个原件，另保留清单本身和[外层摘要](review/SHA256SUMS.txt)、[解压复核回执](review/receipt.json)、[49 条离线命令回执](review/offline_receipt.json)。GitHub 传输说明、分卷、还原工具和原有占位文件在原始清单之外，未改动原始科研交付内容。
