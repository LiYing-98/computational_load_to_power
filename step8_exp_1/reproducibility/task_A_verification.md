# 任务 A 验收记录

主判据在实测分类之前写入 `00_protocol/coverage_rules.json`，SHA-256 为 `6a3c7fd8d0cf0ac9922b514a4da60f462342fa830e9018f5a2e006945eabbf78`。重复 C 组执行冻结的未决规则，同时保留可计算的实测峰值与末端描述。补充的逐组合敏感性只用于这两组。

| 检查对象 | 实际结果 |
|---|---|
| 真实数据对齐 | 565 个冻结行 ID 与 565 个逐点标记一致。按行复核实测 P，并验证 67 个较长扫描中 41 个最大功率位于最大 C。 |
| 原模型 | 校验注册表角色与模型及输入哈希，直接调用 Candidate_L1 并恢复总 W。449 个训练内、116 个历史确认预测均与历史逐行结果在浮点精度内吻合。 |
| 工况判据 | 8 项单元与实际数据测试通过，涵盖平台、增长、下降、并列峰、未决、重复 C、逐点证据和相邻点公式。 |
| 图件 | 72 组扫描覆盖 565 个稳定点和 129 个排除点。目视核查 1×B200 GPT-OSS-120B 的六面板图，功率实测峰、L1 曲线、排除点和对数横轴能区分。覆盖图的三套分母与分组源表对应。 |
| 工作簿 | 10 个工作表、52,766 个单元与对应数据逐值复核。检查概览图后缩短中文标签并重导，已复看最终概览的类别、列头和分母。 |
| Notebook / HTML | 5 个代码单元在同一干净 IPython 会话按顺序实际执行。保存了表格和 3 张内嵌 PNG。以 headless Edge 离线打开导出的 HTML，检查页面开头、划分表及两组功率曲线，文字、轴标题和实际点可辨。 |

[工作簿检查与预览](workbook_previews/coverage_summary/verification.json) · [HTML 首页截图](visual_review/task_A_html_opening.png) · [HTML 代表曲线截图](visual_review/task_A_html_example.png)

从扩展目录运行以下命令，使用原 Step 4 虚拟环境和已登记的工作簿依赖。第一条命令依赖已经完成的共同数据准备。

```powershell
& '../step4/.venv/Scripts/python.exe' -B scripts/coverage.py
& '../step4/.venv/Scripts/python.exe' -B scripts/coverage_views.py
& '../step4/.venv/Scripts/python.exe' -B -m unittest discover -s tests -p test_coverage.py -v
```
