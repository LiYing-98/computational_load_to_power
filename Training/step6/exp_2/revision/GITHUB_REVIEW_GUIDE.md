# Training Step6 · Exp 2 专项修订审查导读

[完整研究包 ZIP](https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/main/Training/step6/exp_2/revision/review/Training_step6_exp_2_revision_review.zip) · [主报告](reports/main.md) · [六项验收](audit/acceptance.csv) · [发布复验记录](review/verification.json) · [原版固定快照](https://github.com/LiYing-98/computational_load_to_power/tree/c4d79897f345847faf188aaa60c076229fe0d9c6/Training/step6/exp_2)

**本次审查要判断哪些结果可以保留、哪些参数仍需实测。** 原版 18 道新增题通过 4 道，修订后通过 18 道。原 32 道合成题和 145 条历史回复均通过各自核对。46 次目标作业没有满足同机、同窗、全进线要求的整机标签，程序测试不提供整机预测精度。12 项建议均待审批。

## 交给网页版 ChatGPT

可上传上面的 ZIP，并请审查方从 [README](README.md) 和 [主报告](reports/main.md) 开始。建议要求每项发现列出文件、行键或用例、独立复算值及对结论的影响，分别列明程序缺陷、证据缺口和可保留的条件结果。需要比较旧版时，以原版固定快照为准。

| 审查重点 | 复核入口 |
|---|---|
| T01　已知业务、总工作卡数与作业数能否同时约束候选？缺项和全取消警示是否保留？ | [前后对照](tests/cases.csv) · [选档改动](audit/plan.diff) · [接口条件](reports/interface.md) |
| T02　同一物理机跨日、缺项和乱序会不会漏判硬件冲突？M3 负差是否只告警、保留符号？ | [日程改动](audit/schedule.diff) · [改值判据](tests/extra.md) · [实际调用](tests/extra_calls.jsonl) |
| T03　同次作业异机与同档跨作业异机是否混用？按作业等权后结论是否成立？ | [主机分析](reports/hosts.md) · [统计图](figures/host_contrasts.png) · [7377 对明细](results/host_pairs.csv) · [独立复算](tests/hosts_independent.json) |
| T04　文献勘误改变了哪些数字或资格？两份 JSON 是否从输入重新生成？ | [勘误表](audit/errata.csv) · [文献复算](reports/literature.md) · [资格表](results/labels.csv) · [换行与哈希](reports/eol.md) |
| T05　单台已知功率、预算余量、条件电量和现场容量是否分开？ | [九档对照](tests/nine.csv) · [逐尺度额度](tests/budget.csv) · [既有试点](tests/grid.csv) · [回放](tests/after/replay145.csv) |
| T06　哪些结论可限定使用，哪些仍不能作为默认参数？ | [建议及限制](reports/freeze.md) · [逐项待审表](results/freeze.csv) · [候选登记](results/registry.csv) |

## 文件与复现边界

- 正式交付为 [清单](reproducibility/files.csv)所列 75 件加清单本身，共 76 件。ZIP 根目录直接含 README.md。全部原路径、文件名和字节均保留。
- GitHub 展开目录另有本导读、ZIP 和[复验记录](review/verification.json)。严格校验要求目录文件集合完全相同，请将 ZIP 单独解压到空目录后，在解压根目录运行 `python -B src/verify_revision.py`。直接使用带有发布附件的展开目录会触发额外文件提示。
- [复现说明](reproducibility/README.md)区分独立运行、固定输入复算和原包验收。原始传感器流、第三方论文全文及用户执行包均不随研究成果分发。上游两个 aux 路径的差异见[历史映射](reproducibility/path_aliases.csv)，本次修订包内没有改名。
- [数据声明](audit/NOTICE.md)和[资料说明](audit/rights.md)与研究成果一起保留。文中尚未发布的表述反映科研结项时的状态。此后按授权上传本次审查副本，未更改科研结论或审批状态。
