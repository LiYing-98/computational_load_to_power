# Training_step6_exp_1 专项修订

**专项修订完成，整机独立验证仍受阻。** 本地科研审查稿，2026 年 12 月 27 日。适用范围为训练服务器输入侧的离线核算、历史分项诊断和条件容量分析。

## 阅读入口

1. [详细研究报告，离线网页版](reports/main.html) 内嵌七幅图并链接数据。也可读 [20 页打印版](reports/main.pdf) 或 [Markdown 正文](reports/main.md)。
2. [离线试算页](reports/decision.html) 可切换作业档、台数、交流预留、候选电源和时间。打开 HTML 即可使用。[接口与输入说明](reports/interface.md) 附 [32 组请求和原始响应](examples/index.csv)。
3. [R01 至 R06 验收](audit/acceptance.csv)、[49 个细项](audit/checklist.csv)、[29 项复算](results/recheck.csv) 和 [独立复核](tests/independent.json) 共同说明通过范围。[证据缺口](audit/gaps.csv) 单列历史 T04、T05。
4. [一键复跑与环境](reproducibility/README.md)、[输入清单](audit/inputs.csv)、[正式输出清单](reproducibility/files.csv)、[图件及点值](figures/index.csv)、[来源](audit/sources.csv)、[许可与署名](audit/NOTICE.md) 供复核。

## 审查时先分清三个数

- 单机四卡扩散的 2,711.19 W 仅含 GPU 与 CPU 代理。真实整机 N、完整差额和验证结果均未取得。不得把缺失填为零。
- 30 kW、十台、零预留的冻结分项算例中，含损耗差额的可执行上限为 288.80 W。用本批历史最高刻钟审查时降至 203.67 W。页面按完整作业回填，显示近似值不能替代执行值。
- 其他直流负载 U 未含电源损耗。假设 U 为 150 W、三只电源投入时，Delta 和 HPE 两种替代曲线分别容纳 9 台和 10 台。每台预留 40 W 后均为 9 台。曲线适配、低负载分担及实装仍待核实。

## 使用限制

按本轮用户要求交付在 Training/step6/exp_1/revision。包内建议同级目录，原因是旧验收器递归拒绝新增文件。原版清单和验收器均未修改。旧版已于写入正式成果前原位验证，并在仓库外由原版 260 件构成的独立副本再次通过。复跑程序会自动隔离。不要在已包含本修订的父目录中用旧递归验收器验收两代成果。

本轮没有改动历史研究文件或冻结参数。结项时原有工作树记录均保留，另一个研究目录 External/Cooling/step1 有 228 个新增未跟踪路径，故[全仓状态比较](audit/end.json)保留 REVIEW。该目录未参与本轮研究或验收。仅本地交付，等待科研审批。没有开始下一阶段。

## 快速核验

解压整个审查包后在本目录使用 Python 3.12。首行只核对送审材料，第二行运行无需历史资料的容量例子。

```powershell
python -B src/verify_delivery.py
python -B prototype/run.py examples/requests/capacity_10.json
```

离线网页及打印件不依赖 Python。调用真实历史分项需要六个冻结文件。完整复跑还需原执行包、260 件原版、72 件历史输入与配套环境。原始日志只供选做的原档核查，未随审查包再次分发。
