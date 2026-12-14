# CPU_step2 实测图册

[完整图索引](figure_index.csv)包含脚本、源表、SHA-256、运行及筛选条件、坐标、权重、样本和计量状态。[渲染检查](source/render_checks.csv)按 figure_id 保存实际像素数与 PNG、SVG 指纹。路径相对 CPU/step2。每张 PNG 均有同名 SVG。

|问题|优先查看|
|---|---|
|哪些运行合格|[观测覆盖](measurement/A01_coverage.png) · [通道重叠风险](measurement/A02_domains.png) · [间隔与缺测](measurement/A03_clock.png)|
|代理功率的典型量级|[均值与不均衡](states/B01_levels.png) · [两项份额](states/B02_shares.png) · [启动差值](states/B03_events.png) · [历史对照](states/B04_history.png)|
|需求响应与组内关系|[定时](association/C_overview_rate.png) · [有限请求](association/C_overview_finite.png) · [离线](association/C_overview_offline.png) · [逐组索引](association/figure_index.csv)|
|典型实测曲线|[按运行查阅](temporal/README.md) · [定时](temporal/D10_trace.png) · [六尺度](temporal/D10_scales.png) · [有限请求](temporal/D02_trace.png) · [启动](temporal/D16_trace.png)|
|短时异常与支持收缩|[离线突变](temporal/D21_trace.png) · [爬坡极值](temporal/D23_trace.png) · [各尺度](temporal/D_scale_distribution.png) · [共同支持](temporal/D_matched.png) · [滞后](temporal/D_lags.png)|
|简单模型能否保留|[物理锚点](simplification/E01_physical.png) · [候选比较](simplification/E02_candidates.png) · [离线留出](simplification/E05_offline_prediction.png) · [残差](simplification/E06_residuals.png) · [容差覆盖](simplification/E07_thresholds.png)|

主量为 RAPL 顶层双通道代理。两列 core 只作仪表诊断。NVML 按四卡合计。灰色边界和缺测不代表零功率。预选案例与事后极值分开，不能用图册抽样频率推断总体频率。
