# Training Step6 扩展研究 2 · 网页审查导读

[30 页中文报告](reports/main.pdf) · [带证据链接的正文](reports/main.md) · [完整审查包](review/Training_step6_exp_2_review.zip) · [逐项验收](audit/acceptance.csv) · [审查包复验记录](review/verification.json)

**本轮可执行研究与程序检查已完成，整机功率仍缺独立实测验证。** 46 次训练作业中，没有能把同一台服务器的全部交流进线与全部实装 GPU 在同一有效时段对齐的合格记录。研究保留了可核的分项和附条件的容量判断。整机模型的独立评价样本数为 0，未批准新默认参数。

## 交给网页版 ChatGPT

可以先交给审查方[这份导读](GITHUB_REVIEW_GUIDE.md)和[研究报告](reports/main.md)。如需逐项查表、看图或运行核验程序，可[直接下载完整 ZIP](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Training/step6/exp_2/review/Training_step6_exp_2_review.zip)并作为附件上传。解压后从根目录的 [README](README.md) 开始，表格和图件保留报告使用的相对路径。

建议审查时为每项质疑列出对应的文件、行键或图号、复算结果及其对规划判断的影响。未能取得原始材料的项目请单列为待核实。

| 审查问题 | 对照材料 |
|---|---|
| T01　新增数据能否提供同机、同窗的整机证据？ | [检索记录](audit/search.md) · [来源与证据定位](audit/sources.csv) · [计量缺口](audit/gaps.md) |
| T02　哪些作业有效，能否从 GPU 和 CPU 代理反推出剩余功率？ | [先看时序](audit/observation.md) · [标签资格](results/labels.csv) · [作业明细](results/runs.csv) · [原流复核](tests/raw.json) |
| T03　电源损耗、部件及代理的归属有无重叠，9、10、11 台的判断受哪些条件影响？ | [部件归属](results/components.csv) · [可回填上限](results/allowance.csv) · [供电约束](results/intervals.csv) · [跨状态交集](results/stability.csv) · [试点汇总](results/grid_summary.csv) · [同时性](results/clock_summary.csv) |
| T04　四类模型各自满足哪些证据条件？ | [模型资格](results/models.csv) · [训推迁移](results/transfer.csv) · [待补证次序](results/priority.csv) |
| T05　程序能否正确区分分项、预算反求、显式情景和拒报？ | [接口](reports/interface.md) · [参数登记](results/registry.csv) · [请求与应答](examples/index.csv) · [旧版对照](results/plans_comparison.csv) |
| T06　复算、软件回归和实测验证有没有分别给出结论？ | [复算方法](tests/independent.md) · [14 项控制](results/recheck.csv) · [合成题](tests/gate.json) · [首次失败与修复](audit/failures.csv) · [版本差异](reproducibility/diff.json) |

## 容量数字怎样读

SD-01 的 **2711.19 W/台** 是冻结的 GPU 板功率与 CPU 代理之和。若将 30 kW 等分给十台且无预留，每台限额为 3000 W。以下分别扣除各口径下的已知分项，向下取整到 0.01 W，得到含损耗的剩余功率 Rp 可回填上限。

| 约束口径 | Rp 上限（W/台） |
|---|---:|
| 冻结均值 | 288.80 |
| 五次作业各前六小时的 120 个完整刻钟逐窗满足 | 203.67 |
| 全部 135 个完整刻钟逐窗满足 | 203.39 |

上限只说明预算还能容纳多少。这些时间窗来自历史作业，不能据此认定十台同时运行也满足限额。实装部件、各路电源负荷及同窗实测仍会影响部署判断。上轮 exp_1 的 T04 和 T05 仍待补证。

## 文件范围与复核方法

- [正式清单](reproducibility/files.csv)列出 467 件文件，加清单本身共 468 件。ZIP 仅包含这 468 件，解压根目录直接含 README、报告和各子目录。网页展开文件与 ZIP 内对应文件使用相同字节。
- Windows 版 Git 拒绝保留名 `aux.json`。仅在 GitHub 展开目录，`examples/requests/aux.json` 对应[请求 aux_case.json](examples/requests/aux_case.json)，`examples/responses/aux.json` 对应[应答 aux_case.json](examples/responses/aux_case.json)。表中的 `case_id=aux` 和路径沿用科研原件。ZIP 内这两件保留原名，全部 468 件均按原路径核验。
- 在已有 Python 3.12 的环境中，可在下载目录用 `python -B -m zipfile -e Training_step6_exp_2_review.zip exp2_review` 解压到新的空目录。部分 Windows 图形解压工具可能跳过保留名文件，请优先用 Python。进入解压根目录后运行 `python -B src/verify_delivery.py`。严格目录检查要求文件集合相同。GitHub 目录另有原先的 test.txt、本导读、ZIP 及复验记录，这四件不属于科研清单。
- [复现说明](reproducibility/README.md)区分离线复核与原始档重建。完整原流、第三方论文原件、原执行包不在科研交付集内。详见[资料使用说明](audit/rights.md)与[数据声明](audit/NOTICE.md)。
- 研究文件内关于尚未发布的表述记录结项时的状态。此后按授权上传审查副本，保留研究原文、参数和验收范围。科研结论仍待审查。
