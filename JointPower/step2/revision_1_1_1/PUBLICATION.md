# 版本、证据和交付约定

**本次交付供独立科研审查。** 无发布、打标签或冻结授权。正式判定限于指定模型、合成规划场景、同质分组和可信单写者的本地后端。不得据此声称已验证生产精度、全年调度合理性、故障安全性或并发写入行为。

## 锁定身份

- 对照版本为 [1.1 固定提交](https://github.com/LiYing-98/computational_load_to_power/tree/9282fc52f11964b6955548bb4627a0cd47eab30e/JointPower/step2/revision_1_1)。1.1 的 manifest.json 摘要为 `ebb00daebd29ebd8e1ff056b89b221b8f5b4bbfb1c70a96589d55fb47ac51e3e`，包括 3,044 项。确认旧包和 75 项依赖见 [fixed.json](audit/baseline111/fixed.json)。整仓 HEAD 另见 [首次保护记录](audit/protect/before.json)，不能用仓库当前 HEAD 代替上述基线。
- 任务 ZIP 摘要为 `851079c9e3847d1d3a59d32c67fb870f4c9535ea56766188f223d6c1ee42643d`。执行包、原任务及其独立检查程序均按原字节保留。1.1.1 预登记锁为 `021abb5825d6bcd1e7b824eacfa056c22ca9aa7a5f26525716d1a97f36b4b5b6`，另附 [宽度补充依据](audit/dep111/plan_width_addendum.json)及[进程身份补充依据](audit/plan_log111_identity.json)。旧版计划用于恢复判据，源程序与数据的实际采用情况由本次证据决定。
- 本轮源码指纹见 [启动实算](audit/initial111.json)与 [源码登记](audit/inventory/sources.json.gz)。求解输入及专业依赖由各轨 binding.json、input.json 和 seal.json 绑定，汇总见 [dependencies.json](contracts/dependencies.json)。外部训练数据、专业权重和原始 Workload 均不复制进复审包，特别是两份 model_pipeline.joblib。完整计算需具备这些原件。

## 内外两层

内层为 [manifest.json](manifest.json)，列出相对路径、长度和原始字节 SHA-256。清单自身、机器临时目录 local、解释器缓存和 review 下的外层结果不列入自身。原始审查反例、修正前诊断和已替代尝试专门留痕。研究模型使用的专业版本及软硬件口径见 [README](README.md) 和 [运行约定](contracts/environment.md)。

外层为 review/JointPower_step2_revision_1_1_1_review.zip 和同目录 receipt.json、offline_receipt.json、SHA256SUMS.txt。ZIP 是单卷，校验表列出 ZIP 和两份外层 JSON 的摘要，receipt.json 另列出清单与完整离线回执的摘要。ZIP 中不能再包含这些外层结果。预检归档的标识、摘要与命令仅用于内层 REG-05、CHK-04 等试验，对应 [preflight.json](audit/delivery/preflight.json)，不将它当作最终压缩包。

交付核验先在新的空目录展开并逐件对照，翻转 audit/core/user.json 最后一个字节，确认清单关卡拒绝，再恢复并验证。随后通过原项目真实入口查询四个场景并恢复独立保存的 450 秒断点，使用解压目录独立运行所有离线命令。最后重新核对解压件及外层回执。命令见 [复核说明](README.md)。报告中的内部通过条件只有与最终外层回执及实测结果一起核对才可用于提交复审。
