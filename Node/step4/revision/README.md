# Node_step4 专项修订与复算入口

[五页专项报告](report.pdf) · [网页版](report.html) · [详细复算](supplement.html) · [研究成果导读](../README_研究成果.md) · [两页摘要](../decision.pdf) · [完整报告](../report.pdf)

以下命令均在 Node/step4 目录内执行。使用 Python 3.12，不启用优化。本目录的完整重放说明适用于保有输入包及原件的研究环境。只有 GitHub 文件时，直接使用下文公开复核步骤。

## 一条命令重建研究成果

~~~text
python -B -X utf8 run.py --replay
~~~

本机需要[研究环境](../reproducibility/environment.json)、原始缓存、[上游资料](../reproducibility/input_manifest.csv)、起始指纹和字体。第一轮按原始日志重建，第二轮由 Kestrel 派生窗口与空闲提取值重放，其他来源仍离线解析。新流程接入源表修订、审核、根目录汇总、补算、图 09 与 10、回归、变更表与验收。比较 200 个文件，含少量锁定输入，差异为 0。原版仅 166 个，两版回执分开保存。工作区状态、外部严格核验和独立测试回执由流程外的检查生成，不计入两轮研究产物。本轮沿用已有实测记录，未新增实验。

- [原版指纹](baseline/version.json) · [工作区与公开对象对照](baseline/files.csv) · [原验收](baseline/acceptance.json) · [原重放](baseline/replay_files.csv) · [修订前独立运行](baseline/test_run.json)
- [本轮完整运行](../reproducibility/full_run.csv) · [派生运行](../reproducibility/fast_run.csv) · [重放指纹](../reproducibility/replay_files.csv) · [本轮验收](../reproducibility/acceptance.json) · [专项验收](acceptance.json)
- [变更表](changes.csv) · [原始受影响行](baseline/j4.csv) · [接口旧列指纹](baseline/interface.json) · [原联合指标](baseline/joint_metrics.csv) · [原图表底表](baseline/05_models.csv)
- [定稿前补测](baseline/aux_precheck.csv) · [A1/A2](a_regression.csv) · [B1 旧行为](b1_before.csv) · [B1 新测试](b1_regression.csv) · [真实审核](b1_outcomes.csv) · [B2 旧行为](b2_baseline.csv) · [B2 新测试](b2_results.csv) · [别名判断](b2_notes.md)

## 仅使用公开文件

只读复核执行最后的 review.py 即可。若要重新生成两张根目录汇总及四组复算，依次执行前两行。第三行在两个全新临时目录内从公开输入重建 19 个文件，逐一与交付内容比较。临时目录内不复制原始日志、外部核验脚本或补算答案。第四行检查发布范围内的校验和，并从明细独立复核结论。均只用标准库。

~~~text
python -B -X utf8 src/analysis4.py
python -B -X utf8 src/supplement4.py
python -B -X utf8 reproducibility/rebuild_public.py
python -B -X utf8 reproducibility/review.py
~~~

[配对汇总](../analysis_pairs.csv)按来源、比较类型、数值列和单位分组。[模型汇总](../analysis_models.csv)采用本轮未舍入联合指标，另从公开逐端点误差和独立评分表复核全部 15 组。公开端点表已有小数位截断，同源功率容差为 0.000001 W。C1–C4 直接读取派生窗口与两篇论文的转录表，同时检查划分、配对和历史误差。外部核验结果不参与计算。

[公开子集两轮记录](../reproducibility/public_replay.csv) · [公开校验清单](../reproducibility/public_manifest.csv) · [独立复核回执](../reproducibility/public_check.json)。GitHub 清单含 338 份研究文件及公开首页、文件属性两项，网页导读和许可说明按发布范围更新。它不含根目录原任务包说明、工作区原始路径清单、原始缓存、清单自身和本机总清单。原阶段工作区检查只保留行数与指纹摘要。单独的本地文件清单由 delivery4.py 写出。本地另在 revision/worktree.json 保存本轮工作区比对摘要。

## 独立执行及交付顺序

除两轮流程内的测试外，以下各项在工作副本单独执行。用 `python -B -X utf8 src/standalone4.py --kit "<外部解压目录>"` 可批量复跑前八项及后述严格核验、重新生成独立回执。上游指纹另核。[单独执行记录](standalone.csv)中的脚本摘要可与当前程序对照。审核测试以临时合成记录验证生产逻辑，不新增真实授权。

~~~text
python -B -X utf8 tests/test_ledger.py
python -B -X utf8 tests/test_lookup.py
python -B -X utf8 kestrel/check.py
python -B -X utf8 measurement_plan/design.py
python -B -X utf8 tests/test_a_revision.py
python -B -X utf8 tests/test_b1.py
python -B -X utf8 tests/test_b2.py
python -B -X utf8 src/revision4.py
python -B -X utf8 src/frozen4.py
~~~

执行包保留在仓库外。以下用实际解压目录替换占位符。开始前在独立副本运行不带 --strict 的 verify_step4.py，保留[原诊断](baseline/kit_check.json)。本轮包装程序先核对原脚本指纹，再切换到外部解压目录执行带 --strict 的命令，保留[严格回执](kit_strict.json)和[221 个对照结果](crosscheck.csv)。没有执行包时可运行独立公开复核，不能声称已在新环境重跑外部脚本。

~~~text
python -B -X utf8 src/checkkit4.py --kit "<外部解压目录>"
~~~

图表按源表生成。主报告、决策摘要和专项报告由研究判断撰写。定稿后按下列顺序导出和验收，使用本机 Edge、Playwright 和微软雅黑。公开清单在内容检查后生成。--preview 在独立临时目录内只放清单指定文件，重跑原四个检查、公开表重建与复核，产出本机 portable_check.json。最后一次 delivery4.py 用于刷新本地文件指纹，review.py 核对最终校验清单和回执。完整重放会刷新计时等本地文件；重新定稿需按顺序复检。

~~~text
python -B -X utf8 src/delivery4.py
node src/print4.cjs
python -B -X utf8 reproducibility/rebuild_public.py
python -B -X utf8 src/public4.py
python -B -X utf8 tests/check_delivery.py
python -B -X utf8 src/public4.py --preview
python -B -X utf8 src/delivery4.py
python -B -X utf8 reproducibility/review.py
~~~

[交付检查](../reproducibility/delivery.json)覆盖三份报告的 Markdown、HTML 与 PDF 对照、链接、页面与图片、接口字段和上游输入。核验只适用于当前对象，不代表取得新实验或获得跨机迁移、节点核算与调节承诺的资格。
