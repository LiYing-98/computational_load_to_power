# Training Step7 专项修订｜训练节点功率、预算与时间尺度

**版本 Step7/revision-1 · 参数 Step7/eb61b7c2 · 2026-12-28 · 待科研审查**

建议先读[中文科研报告](reports/main.md)，再按[六项验收表](audit/acceptance.csv)查看每项实物。原 Step7 保留，修订程序独立运行。没有批准新的冻结结论。

|审查问题|证据入口|
|---|---|
|部分机器缺少交流条件时怎样判限|[修订前后 17 题](tests/official/alert_diff.csv) · [逐窗反算](tests/official/alert_recheck.csv)|
|单卡参考怎么选，限功改变了哪些量|[接口和字段](reports/interface.md) · [卡统计](results/card_summary.csv) · [分段前后](results/cap_events.csv)|
|扩散训练计尾后为何换序，LoRA 对时钟有多敏感|[历史报告](reports/history.md) · [逐作业结果](results/hist_jobs.csv) · [30 项复算索引](audit/landmarks.csv)|
|事件、自然刻钟和连续 900 秒是否给出同一结论|[错峰图](figures/shift_detail.png) · [峰窗和电量](results/shift_peaks.csv)|
|重绘和年度检查能否复现|[九图核查](reports/redraw.md) · [年度独立对账](tests/official/cal_year_check.csv) · [复现指南](reports/reproduce.md)|

## 快速试用

在本目录执行，使用 Python 3.12 标准库。PowerShell 示例依次试算原始情景、只检查和显式限功。

```powershell
$env:PYTHONUTF8 = '1'
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
foreach ($c in 'joint_off','joint_check','joint_cap') {
    Get-Content -Raw -Encoding UTF8 "examples/$c.json" | python -B prototype/run.py -
}
```

两项约束均为 2800 W。首台采用值降低后，仍有另一台交流功率缺失，单机和整批判定从 false 变为 null，三次状态均为 partial。完整覆盖下的双机例见 [G01](examples/G01.json)、[check600](examples/check600.json) 和 [G06](examples/G06.json)。空工作目录和 CSV 导出方法见[接口说明](reports/interface.md)。

本版只涉及指定 Kestrel 四卡独占训练。K 表示 GPU 与 CPU 代理之和，整机交流输入 N 需要供电依据。所有限功均为固定日程的条件试算。不能据此认定实际设备合规、推算同等工作量下的节电率或填补未分配库存电量。

## 审查包

本地 review/ 下的 Training_step7_revision_review.zip 以本目录为根，旁附 files.csv 与 SHA256SUMS。包内排除 review/ 本身。独立运行不需旧工程。全量重建需用户提供的专项执行包、固定原版归档和对应 Step1 原表。数据声明见[许可与来源](audit/provenance.md)。
