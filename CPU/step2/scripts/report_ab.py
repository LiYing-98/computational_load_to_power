from common import *
names=dict(rate='在线定时',finite='有限请求',offline='离线批量')
def emit(out,content):out.write_text(content.strip()+'\n',encoding='utf8')
def table(headers,rows):
    return '\n'.join(['| '+' | '.join(headers.split())+' |','|'+'---|'*len(headers.split())]+['| '+' | '.join(map(str,r))+' |' for r in rows])
def reports():
    ac=read(A/'acquisition_receipt.json');q=pd.read_csv(A/'channel_quality.csv')
    m=pd.read_parquet(A/'run_master.parquet');w=pd.read_parquet(A/'window_power.parquet');primary=w[w.is_primary]
    gate=read(A/'measurement_gate.json')
    up=pd.read_csv(A/'upstream_reproduction.csv')
    top=q[q.channel_id.isin(['cpu0','cpu1'])]
    core=q[q.channel_id.isin(['core0','core1'])]
    sen=pd.read_csv(B/'window_sensitivity.csv')
    h=pd.read_csv(B/'hardware_session_summary.csv').set_index('family')
    con=pd.read_csv(B/'state_contrasts.csv').dropna(subset=['ref_W']).set_index('family')
    ss=pd.read_csv(B/'contribution_summary.csv')
    his=pd.read_csv(B/'historical_comparison.csv')
    train=pd.read_csv(B/'training_boundary.csv')
    quality=q.drop_duplicates(['session_id','stream'])
    emit(OUT/'measurement_audit.md',f"""# A　原始记录可确认两个顶层通道，物理封装覆盖尚未证实

**主研究采用 P 分支。** 完整 CPU 已核实 V = {gate['V']}，顶层代理 P = {gate['P']:,}，主窗阻塞 B = {gate['B']}。B 类仅缺分析主窗，保留调用记录。三种推理任务均有独立的 RAPL 和 NVML 文本、配置、调用日志、汇总元数据与官方功率曲线。没有将单一合计曲线反解成分项。

[计量裁决](../01_data/measurement_gate.json) · [通道字典](../01_data/channel_dictionary.csv) · [证据矩阵](../01_data/domain_evidence_matrix.csv) · [逐字段来源](../01_data/hardware_field_sources.csv) · [硬件与实现复核](external_evidence.md)

## 1　版本和身份

[官方目录]({ac['catalog']}) 资源 v2，DOI {ac['doi']}。本地原包 {ac['total']:,} B，含 {ac['members']:,} 个成员。先读中央目录再补齐不重叠分段，CRC 全部通过。[来源表](../01_data/source_manifest.csv)记录 {ac['selected_sha256_count']:,} 个选用成员的 SHA-256。按可计量正文计 {ac['known_payload_bytes']:,} B，含参考实现、目录、许可与论文，未计浏览服务封装和 HTTP 头。参见[回执](../01_data/acquisition_receipt.json)、[署名和许可](../00_protocol/upstream_license_and_citation.md)。

{table('会话 作业 主机 调用数 通过主窗 开始时间（记录地）',[[s,g.job_id.iloc[0],g.host_id.iloc[0],len(g),int(g.eligible_pair.sum()),g.origin.iloc[0]] for s,g in m.groupby('session_id')])}

任务均为 Llama-3.1-70B-Instruct。Kestrel GPU 节点平台参考为两颗 AMD EPYC 9554，每颗 64 核，配 4 张 H100 SXM 80 GB。逐作业可证实 Slurm CPU 资源数 128、GPU 数 4，四个 NVML 序号均出现。CPU 资源数不提供 socket、SMT、NUMA 和进程绑核映射。实际 CPU 型号与颗数、频率策略、cTDP、PPT、内存容量、GPU 限功及后台负荷均未获逐节点确认。在线服务日志记录 vLLM 0.11.0、TP4、BF16，离线对应字段留空或 unknown。

每个模式仅一份作业。主机名与时间原点由两份传感器头和配置交叉核验，主机代码来自原名哈希。配置由 scan_group_id 和 demand 描述，config_id 合并相同需求的种子。在线按 family 加原始 id，离线按原始日志序号，repeat 只在对应配置内解释。按位置、开始时间和配置核对 1 对 1 元数据，不能用文件名末尾数字当在线 run_id。共享传感器日志只保存一遍。按 session_id、窗口的起止、channel_id 与时间映射到每次实测。

![覆盖](../figures/measurement/A01_coverage.png)

## 2　上游定义和本研究定义

历史 WattAMeter 的相关版本将 powercap 顶层 package-N 读作 cpu-N。core 字段可能源于嵌套子域，在 AMD 后端也可能只代表引导逻辑核。缺少实验时实际安装版本、原始 name 与父路径、拓扑和绑定关系，无法证明 core 与顶层互斥，也不能将两个序号直接命名为两颗已验证的整封装。主量只加顶层两路正向能量差分。两个 core 分别保留作诊断，DRAM 未观测。GPU 用同机四设备的 NVML 读数，设备内显存不另加。

官方三个 postprocess.py 和 utilities.py 与固定版本的 Git blob 逐一一致。按其元数据时间截取，取首尾交集，对日志 W 和转换后的 GPU W 作一阶插值，逐列大于 800 W 置空后后向填充。CPU 合计为顶层加两列 core，最终 power[W] 又加四卡。有限请求另复现上游 10 点平滑和起点截断。此过程只作[上游复算](../01_data/upstream_reproduction.csv)，独立于主分析窗口。

{table('任务 官方点距/s 曲线数 长度重合 最大逐点绝差/W core合计中位/W core合计最大/W',[[names[f],g.step_s.iloc[0],len(g),g.equal_length.sum(),f'{g.max_abs_W.max():.2e}',f'{g.rebuilt_core_W.median():.4f}',f'{g.rebuilt_core_W.max():.3f}'] for f,g in up.groupby('family')])}

{int((up.rebuilt_core_W>0).sum()):,} 份记录的四列口径均含正的 core 增量。这验证了求和公式，仍不能直接量化重复计量的物理误差。主表的 upstream_sum_diagnostic 基于本研究共同有效窗口内的日志值，其有效秒数可能不同于顶层日志值。要隔离同格点加 core 的增量，应查上表 rebuilt_core_W。官方毫秒网格由插值得到，不能用于推断毫秒波动。

![通道](../figures/measurement/A02_domains.png)

## 3　边界对照

训练只按元数据中每种任务最小作业号核对原日志。保留逐节点全记录范围，未定位独立训练步骤，不叠加多机功率。

{table('训练任务 作业 主机数 间隔中位/s 顶层代理均值范围/W',[[k,g.job_id.iloc[0],len(g),f'{g.dt_median_s.median():.4f}',f'{g.cpu_W.min():.2f}–{g.cpu_W.max():.2f}'] for k,g in train.groupby('task')])}

[训练边界记录](../02_state_power/training_boundary.csv)只说明约 0.2 s 的另一类采样存在，不能据此补足推理会话或状态。ML.ENERGY 的有界补证见[专门说明](mlenergy_followup_evidence.md)。
""")
    emit(OUT/'timebase_audit.md',f"""# A　时间基准和有效观测

**可比较的是同主机、同一运行窗口内的重叠时间。** 日志使用本地无时区戳，微秒位表示文本精度，不能证明微秒级仪表同步。两种传感器均基于同一作业跟踪起点，按原始时间落位，不用相关峰平移。reading-time[ns] 是读取耗时，乘 10⁻⁹ 得秒，不作相邻间隔。

{table('任务 流 行数 间隔P50/ms P99/ms 最大/ms 读耗时中位/μs 缺口数',[[names[r.family],r.stream,r.rows,f'{r.dt_p50_s*1000:.3f}',f'{r.dt_p99_s*1000:.3f}',f'{r.dt_max_s*1000:.3f}',f'{r.reading_median_ns/1000:.1f}',r.gaps] for r in quality.itertuples()])}

共 {int(quality.dt_duplicates.sum())} 个重复时间戳、{int(quality.reverse.sum())} 个回退。每路只用正间隔，超出各自间隔中位数三倍即断开。RAPL 以相邻能量差（μJ）乘 10⁻⁶ 再除以实际秒数，解释为前一时刻起的区间均值。顶层六通道相对日志 W 的逐通道绝差中位数最大 {top.aligned_abs_diff_p50_W.max():.6f} W，P99 最大 {top.aligned_abs_diff_p99_W.max():.6f} W，错后一拍的中位绝差最小 {top.reverse_lag_abs_diff_p50_W.min():.3f} W。顶层负差分共 {int(top.negative_or_wrap.sum())} 个通道区间，core 另有 {int(core.negative_or_wrap.sum())} 个。无实际计数上限和重置记录，不作回绕修补。原始日志 W 的顶层空值共 {int(top.logged_null_W.sum())} 个，能量仍可合法差分时保留。末行不向外延长。真实零值与缺测分开。

NVML mW 乘 10⁻³ 得 W，四设备同时可用才计入。{int(q[q.stream=='gpu'].upstream_over800.sum())} 个读数超过上游 800 W 规则，保留其原值并标记。采用前向保持，可能存在约 1 s 的内部平滑。线性积分仅作敏感性。子秒分布仅作单流描述，1 s、5 s 有界滞后仅探查共同变化，不解读因果。

![间隔与覆盖](../figures/measurement/A03_clock.png)

## 窗口语义和不确定性

- 在线定时取调用开始后 60 至 240 s，覆盖 180 s 的协议候选段。未逐请求证明持续供给、真实到达率或稳态饱和。
- 有限请求以 [vLLM 0.11.0 完成戳语义](https://github.com/vllm-project/vllm/blob/v0.11.0/vllm/benchmarks/serve.py#L1253-L1287)回推实测时长。若把 date 看作开始再加时长，有 {int(m.official_vllm_overflows.eq(True).sum())} 个结果越出调用。记录精确到整秒，写入滞后未知。平移 +1 s 的中位变化 {sen[sen.alternative=='finite_plus_1s'].p50.item():+.3f} W，不能排除更大的偏移。缺结果的两个 ID 见[排除表](../01_data/exclusions.csv)。
- 离线用执行起止，种子、批量和上限来自日志。服务启动只用等待到就绪两个标记，无法拆出 loaded idle、供给终止与排空。约 10 s 的服务快照只作队列诊断，HTTP 行计数不提供逐请求发送或接收速率。

对每一对有效区间取与半开窗口的交长。每段功率乘交长得到 J，除以覆盖秒得到条件均值，不补未知能量。两项比值只在相同时间支持上形成。备选外层、中部 80% 等窗彼此重叠，合计 {len(w):,} 行不代表独立运行数。下表最后两列分别为同一主窗改用日志顶层 W、改用线性 GPU 相对主算法的中位差。

{table('任务 主窗数 ≥90% ≥95% 完整 最低覆盖率 日志差/W 线性差/W',[[names[f],len(g),g.coverage_90.sum(),g.eligible_pair.sum(),g.coverage_100.sum(),f'{g.coverage.min():.3%}',f'{(g.cpu_logged_W-g.cpu_W).median():.2e}',f'{(g.gpu_linear_W-g.gpu_W).median():+.4f}'] for f,g in primary.groupby('family')])}

[逐窗覆盖](../01_data/window_quality.csv) · [逐通道证据](../01_data/channel_quality.csv) · [窗口敏感性](../02_state_power/window_sensitivity.csv) · [服务日志行号](../01_data/server_log_receipt.json)
""")
    emit(OUT/'task_B_state_power.md',f"""# B　主窗内的运行均值集中，启动与执行需要分开

{table('模式 窗数 P10/W 中位/W P90/W 均值/W 跨运行SD/W GPU中位/W CPU/GPU 两项中CPU占比',[[names[f],int(r.n),*[f'{v:.2f}' for v in [r.cpu_p10_W,r.cpu_median_W,r.cpu_p90_W,r.cpu_mean_W,r.cpu_sd_W,r.median_gpu_W]],f'{r.median_cpu_gpu_ratio:.2%}',f'{r.median_cpu_share:.2%}'] for f,r in h.loc[list(names)].iterrows()])}

每行只对应一个主机和会话。按有效交集计算每窗的 E/T、C/G 与 C/(C+G)，再在运行间等权汇总。C 是双顶层代理，G 为四卡 NVML，分母为正。比值的中位数由每窗比值计算，无法据此推断整机、设施或节点剩余功率。只在同模式内比较。会话等权与运行等权在单会话内一致，时长加权会偏向长任务。

![均值分布](../figures/states/B01_levels.png)

{table('模式 通道0均值/W 通道1均值/W 绝对差中位/W 通道0份额中位 时长加权均值/W',[[names[f],f'{r.cpu0_mean_W:.2f}',f'{r.cpu1_mean_W:.2f}',f'{r.median_abs_diff_W:.2f}',f'{r.median_cpu0_share:.2%}',f'{ss[(ss.family==f)&ss.primary&(ss.metric=="cpu_W")&(ss.weighting=="duration")]["mean"].item():.2f}'] for f,r in h.iterrows()])}

两通道随运行的差异会相互抵消，无法把总量均分成插槽实测值。逐窗时间分布按持续时间计算，窗内标准差采用总体分母，跨运行采用样本标准差。参见[逐窗统计](../02_state_power/window_statistics.parquet)、[全部权重与分位数](../02_state_power/contribution_summary.csv)和[贡献图](../figures/states/B02_shares.png)。

## 仅有两次可识别启动

{table('会话 等待/s 启动均值/W 执行均值/W 执行减启动/W 相对差 差值P10–P90/W',[[names[f],f'{w[(w.family==f)&(w.window_type=="startup")].duration_s.item():.3f}',f'{r.ref_W:.2f}',f'{r.active_mean_W:.2f}',f'{r.difference_W:+.2f}',f'{r.relative:+.2%}',f'{r.spread_p10_W:.2f}–{r.spread_p90_W:.2f}'] for f,r in con.iterrows()])}

启动是服务等待至就绪的混合过程，每种模式仅一次。差值范围只是同一启动参考下的运行离散度，不提供独立会话置信区间。离线没有启动边界。同主机系统空闲、加载后空闲和压力锚点均缺，无法估算加载增量或 active−idle。文献空闲及压力数字只登记为外部参考。见[状态覆盖](../02_state_power/state_coverage.csv)、[锚点登记](../02_state_power/state_anchor_registry.csv)、[事件图](../figures/states/B03_events.png)。

## 历史研究能得到什么支持

历史 ML.ENERGY V3 的 {his.iloc[0].n_runs} 条稳定代理样本以整数域 0+2 为标签，运行均值 CV 为 {his.iloc[0].run_cv:.2%}。NLR 的三个模式各自 CV 为 {'、'.join(f'{h.loc[f].cpu_sd_W/h.loc[f].cpu_mean_W:.2%}' for f in names)}。这给“给定条件下，运行均值变化相对较小”提供第二套代理观测。两套实验测量域、主机、配置多样性、窗口和扫描方式不同，不能换算瓦数，不能升级历史物理计量等级。启动等待的强变化也限制了把稳定段经验推广到全时序的做法。[独立分布对照](../figures/states/B04_history.png) · [机器表](../02_state_power/historical_comparison.csv)
""")
if __name__=='__main__':reports()
