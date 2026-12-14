# NLR 主机侧代理功率时序图册

[源表与图件指纹索引](figure_index.csv) · [案例选择与原始标识](../../04_temporal_analysis/representative_case_registry.csv) · [时序研究报告](../../reports/task_D_temporal_multiscale.md)

原始 CPU 两个顶层通道的和仅作代理，核心通道单列。GPU 功率取同一作业可见的四卡合计。时间轴在每次运行的实际窗口起点归零，尺度和分母见各页图注。

## 总体与会话

- [从原始间隔到 60 秒，代理功率的运行内波动](D_scale_distribution.png) · [SVG](D_scale_distribution.svg)
- [相邻连续分箱的跳变量与单位时间爬坡](D_ramps.png) · [SVG](D_ramps.svg)
- [固定运行及有效时间后，分箱平滑还能改变多少波动](D_matched.png) · [SVG](D_matched.svg)
- [同一运行内的时序关联与代理形态误差](D_synchronous.png) · [SVG](D_synchronous.svg)
- [同一采集时钟下的有界偏移诊断](D_lags.png) · [SVG](D_lags.svg)
- [在线有限请求    /    整次会话中的实测变化](session_finite.png) · [SVG](session_finite.svg)
- [离线推理    /    整次会话中的实测变化](session_offline.png) · [SVG](session_offline.svg)
- [在线固定时长    /    整次会话中的实测变化](session_rate.png) · [SVG](session_rate.svg)

## 按案例查阅

|编号|运行 ID|选择规则|完整与放大|各尺度|
|---|---|---|---|---|
|D01|finite_000077|低配置|[轨迹](D01_trace.png)|[分箱](D01_scales.png)|
|D02|finite_000086|中位配置、重复一|[轨迹](D02_trace.png)|[分箱](D02_scales.png)|
|D03|finite_000095|高配置|[轨迹](D03_trace.png)|[分箱](D03_scales.png)|
|D04|finite_000200|重复二|[轨迹](D04_trace.png)|[分箱](D04_scales.png)|
|D05|offline_000492|低配置|[轨迹](D05_trace.png)|[分箱](D05_scales.png)|
|D06|offline_000246|中位配置、重复一|[轨迹](D06_trace.png)|[分箱](D06_scales.png)|
|D07|offline_000150|高配置|[轨迹](D07_trace.png)|[分箱](D07_scales.png)|
|D08|offline_000247|重复二|[轨迹](D08_trace.png)|[分箱](D08_scales.png)|
|D09|rate_000001|低配置|[轨迹](D09_trace.png)|[分箱](D09_scales.png)|
|D10|rate_000050|中位配置|[轨迹](D10_trace.png)|[分箱](D10_scales.png)|
|D11|rate_000100|高配置|[轨迹](D11_trace.png)|[分箱](D11_scales.png)|
|D12|rate_000101|低配置|[轨迹](D12_trace.png)|[分箱](D12_scales.png)|
|D13|rate_000150|中位配置|[轨迹](D13_trace.png)|[分箱](D13_scales.png)|
|D14|rate_000200|高配置|[轨迹](D14_trace.png)|[分箱](D14_scales.png)|
|D15|startup_finite|启动|[轨迹](D15_trace.png)|[分箱](D15_scales.png)|
|D16|startup_rate|启动|[轨迹](D16_trace.png)|[分箱](D16_scales.png)|
|D17|finite_000059|事后CV 最高|[轨迹](D17_trace.png)|[分箱](D17_scales.png)|
|D18|finite_000875|事后CV 最低|[轨迹](D18_trace.png)|[分箱](D18_scales.png)|
|D19|finite_000038|事后最大爬坡|[轨迹](D19_trace.png)|[分箱](D19_scales.png)|
|D20|finite_000035|事后最大极差|[轨迹](D20_trace.png)|[分箱](D20_scales.png)|
|D21|offline_000076|事后CV 最高|[轨迹](D21_trace.png)|[分箱](D21_scales.png)|
|D22|offline_000132|事后CV 最低|[轨迹](D22_trace.png)|[分箱](D22_scales.png)|
|D23|offline_000739|事后最大爬坡、事后最大极差|[轨迹](D23_trace.png)|[分箱](D23_scales.png)|
|D24|rate_000012|事后CV 最高、事后最大爬坡、事后最大极差|[轨迹](D24_trace.png)|[分箱](D24_scales.png)|
|D25|rate_000107|事后CV 最低|[轨迹](D25_trace.png)|[分箱](D25_scales.png)|
