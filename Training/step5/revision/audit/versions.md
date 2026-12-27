# R0　来源、版本与只读保护

## 固定入口

研究执行包 `Training_step5_revision_专项修订执行包.zip` 的 SHA-256 为 `4834251d88824a3531460aa120f6463497fc676705231d66b3bd6d2623c62a24`。按入口要求解压到仓库外的项目运行目录 `.runtime/Training_step5_revision_input/Training_step5_revision`。先读 START_HERE.md、正式 Markdown 任务书、任务清单、操作说明及模板说明。Word 版为同正文审阅副本。包内 28 项清单检查通过，加上清单本身共 29 个文件。合成题自检与实算输出校验分离，程序未用期望表构造预测。

采用[审查提交 4ff520dc2678f5a2dce241a8a04adb097919bd44](https://github.com/LiYing-98/computational_load_to_power/tree/4ff520dc2678f5a2dce241a8a04adb097919bd44/Training/step5)。原 Step5 的 `.runtime/publish5/readback` 是此前发布后独立回读的仓库，HEAD 已在本轮复查。读其 `Training/step5` 子树，不切换当前分支。该目录中 PUBLIC_MANIFEST.csv 摘要为 `fc94a8bcd6b06682e19f02cb17dc4049c96f18454510dc3dd222eb929e0f6ab9`。本地原始交付的 reproducibility/files.csv 摘要为 `98eaa68b87f41c435c104535b41f88d1341d3227ea8a1f65320fd3094976ae22`。两个清单分别涵盖 241 与 228 个文件，另逐个核验清单本身。

现场研究仓库 HEAD 为 `fff442288570957431b7394fbb74d5a543d927fd`，分支 `codex/mlenergy-phase6-step8`。原有工作区 12,728 个删除标记、3 个修改标记、117,363 个未跟踪项，均未重置、暂存或提交。只读状态检查排除本轮新增的 Training/step5/revision 子树，使用不加可选锁的全体状态字节摘要。未跟踪项数量只描述工作区。状态摘要不能替代文件内容核验。逐文件摘要比对覆盖本地 Step5 正式清单、固定发布清单和执行包，未重新清点 GPU 原始缓存和全仓无关文件。

## 差异和处置

- [本地预检](preflight_local.json)返回 REVIEW，退出码 1。40 项中 37 项匹配，README.md 不同，缺 PUBLIC_MANIFEST.csv 和 web/quarters.csv。[审查版预检](preflight_fixed.json)退出码 0，40/40 均 MATCH。原报告、原验收表与未决清单以及实际复算全部采用指定提交。现场缺口无需覆盖恢复。
- 两份交付清单中有 223 个同名字节相同文件。6 个同名差异为 README.md 的入口说明、reproducibility/protected.csv 和 first_attempt.json 的公开路径处理、tests/brief_check.py 和 delivery.py 的公开版核验适配、reproducibility/files.csv 的对应更新。候选参数、锁定请求、掩码、原规划器和原分组实现相同。
- 审查版另有 13 个公开交付对象，包括 8 张 web 子表、两份公开清单、导读、核验程序和 .gitattributes。网页刻钟表仅含严格先结束历史，用于独立对照，不能代替主路径的掩码积分。除 40 项外用到的原预测表、作业计分、旧合成调用等也在核验过的发布清单内。[全量版本对照](versions.csv)按相对路径给出原摘要。
- [分析预案](protocol.md)先于本轮计算。[开始记录](start.json)、[结束核验](unchanged.json)和[逐项输入](inputs.csv)可核对前后内容与变化处置。两条程序路径分别指向审查副本和 revision，测试写入只在本轮目录。没有使用原始遥测、授权缓存或网络下载。
