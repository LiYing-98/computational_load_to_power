# 训练服务器剩余功率与部署容量

**Training / step6 / exp_2　·　科研审查稿　·　2026-12-27**

## 先看结论

Kestrel 单机四卡扩散训练 SD-01 的冻结 GPU 和 CPU 代理合计 **2711.19 W/台**。46 次目标训练缺同机全部交流进线，非 GPU 合计 B、配代理的剩余功率 Rp 均未定。默认规划只报已知分项与预算约束。

30 kW 分给十台，零预留，冻结均值可留 Rp **288.80 W/台**。若每个满刻钟也要满足逐台限额，五次前六小时收紧为 **203.67 W/台**，全部 135 格为 **203.39 W/台**。这些是上限，不能填成实耗。两种电源路径各九个负荷试点中，九台的判断较稳定，十台只在部分条件下满足，十一台未通过。实际可部署台数仍需同域整机实测。

## 审查顺序

1. [中文研究报告 PDF](reports/main.pdf) 与 [带本地证据链接的 Markdown](reports/main.md) 共 30 页或章节。第 1 页回答四个规划问题，第 15–18 节查容量，第 19–23 节查模型，第 24–27 节查程序，第 28–29 节查验收和补测方案。
2. [T01–T06 验收](audit/acceptance.csv) · [仍受阻事项](audit/gaps.md) · [首次失败与修正](audit/failures.csv) · [历史版本差异](reproducibility/diff.json)。
3. [检索与排除](audit/search.md) · [来源总表](audit/sources.csv) · [计量与标签](results/labels.csv) · [部件](results/components.csv) · [模型](results/models.csv) · [优先补证](results/priority.csv)。
4. [十台等额门槛](results/allowance.csv) · [供电可行集](results/intervals.csv) · [跨状态交集](results/stability.csv) · [全部试点](results/grid_summary.csv) · [同时性补充](results/clock_summary.csv)。
5. [程序说明](reports/interface.md) · [运行入口](prototype/run.py) · [候选表](results/registry.csv) · [145 个请求与应答](examples/index.csv) · [旧版对照](results/plans_comparison.csv)。
6. [图件与数据索引](figures/index.csv) · [独立复算](tests/independent.md) · [复现与环境](reproducibility/README.md) · [全文件摘要](reproducibility/files.csv)。

本轮通过的是可执行研究与软件核验。无独立整机精度结果，无已批准的新参数。上轮 exp_1 的 T04、T05 仍受阻。提交科研审查后再决定是否做条件集成。本次没有启动 Step7、现场实验、推理重跑或远端发布。

原始数据归属和许可详见 [NOTICE](audit/NOTICE.md) 及[资料使用说明](audit/rights.md)。表格采用 UTF-8，空值表示未知或不适用。原流和第三方完整资料未随成果复制。
