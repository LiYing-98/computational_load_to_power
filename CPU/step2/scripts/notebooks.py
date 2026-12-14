"""Execute and validate CPU step 2 review notebooks from local analytical tables."""
from pathlib import Path
from io import BytesIO
import asyncio
import base64
import hashlib
import json
import os
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"notebooks"
CACHE=ROOT/".runtime"/"notebooks"
if sys.platform=="win32" and hasattr(asyncio,"WindowsSelectorEventLoopPolicy"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
for key in ["JUPYTER_RUNTIME_DIR","IPYTHONDIR","MPLCONFIGDIR","JUPYTER_CONFIG_DIR",
            "JUPYTER_DATA_DIR","TEMP","TMP"]:
    path=CACHE/key
    path.mkdir(exist_ok=True,parents=True)
    os.environ[key]=str(path)
os.environ.update(PYTHONDONTWRITEBYTECODE="1",PYTHONUTF8="1")
from PIL import Image
import nbformat as nb
from nbclient import NotebookClient
from nbconvert import HTMLExporter

md=nb.v4.new_markdown_cell
code=nb.v4.new_code_cell
init="""from pathlib import Path
import hashlib, json
import numpy as np
import pandas as pd
from IPython.display import display, Image

root = Path.cwd().resolve()
if not (root/'01_data').is_dir():
    root = root.parent
A, B = root/'01_data', root/'02_state_power'
C, D, E = root/'03_mean_power_association', root/'04_temporal_analysis', root/'05_simplification'
def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def table(folder, name):
    return pd.read_csv(folder/(name+'.csv'), float_precision='round_trip')
def show(fig):
    display(Image(filename=str(root/'figures'/(fig+'.png')), width=1050, embed=True))
gate = read(A/'measurement_gate.json')
assert digest(A/'window_power.parquet') == gate['sha256']['01_data/window_power.parquet']
windows = pd.read_parquet(A/'window_power.parquet')
active = windows.loc[windows.is_primary & windows.eligible_pair].copy()
assert active.run_id.is_unique and len(active) == gate['P'] and gate['V'] == 0
assert active.label_status.eq('proxy_only').all() and active.coverage.ge(.95).all()
pd.options.display.float_format = '{:,.4f}'.format
print('NLR 312 v2   ·   RAPL 0+1 proxy_only   ·   NVML 4 × H100')
print(len(active), '次合规主窗 /', active.session_id.nunique(), '个会话 /', active.host_id.nunique(), '台主机')"""

def plot(path,desc):
    return [md(desc),code(f"show('{path}')")]

def opening(title,headline,question):
    return [md(f"""# {title}

{headline}

## 科学问题与方法 · Question and method

{question}

### 样本边界 · Scope

三类任务各有一台主机、一次会话。固定时长在线 rate 取外层起点后 60 至 240 s，有限请求在线 finite 取客户端记录的执行时间，offline 取离线执行事件区间。各自状态、硬件与会话混杂。测量门仅允许以 RAPL 顶层两通道之和代表 CPU 代理 C，以同机四卡 NVML 合计代表 G。两项之和未覆盖整台节点。

### 载入本地证据 · Data

从 CPU/step2 或 notebooks 目录运行。依赖本地数据与图册，环境版本见 reproducibility 目录。按测量门指纹检查主表，全程离线。HTML 已嵌入图表。"""),code(init)]

def states():
    return [
      *opening("01　计量边界与状态功率",
        "**2,426 次推理中有 2,424 个可配对主窗，完整 CPU 封装功率仍未核实。** 三类任务的会话内代理均值约 230–249 W。两个启动等待段与主窗有差别，缺少匹配的空闲和压力实验。",
        "哪些通道可以相加，哪些状态可以相减？按真实重叠时间 T 计算 C = (E₀ + E₁) / T 和 G = ΣE卡 / T，能量单位 J，功率单位 W。分别考察 C/G 与 C/(C+G)。"),
      md("## 1　主机与测量通道 · Hardware and channels\n\n平台参考为双路 EPYC 9554，原始作业没有保留完整域名、插槽拓扑及实际功率限制。核心子域与顶层有重叠风险，单独展示。"),
      code("""inventory = table(A, 'hardware_inventory')
display(inventory[['family','host_id','cpu','socket_reference','verified_sockets','slurm_cpus','num_gpus','gpu']])
checks = table(A, 'channel_quality')
display(checks.groupby(['session_id','stream']).agg(
    通道数=('field','size'),采样间隔中位_s=('dt_p50_s','median'),
    最低覆盖率=('coverage','min'),负值或回绕记录合计=('negative_or_wrap','sum')))
assert not gate['verified_full_cpu']"""),
      *plot("measurement/A02_domains","CPU 顶层与核心字段须分别读取。不能用通道的数值大小推定物理封装边界。"),
      md("### 上游合计复核 · Upstream reconciliation\n\n复算只验证上游合计生成过程。其网格与通道选择保留为诊断，后续使用真实共同支持。"),
      code("""u = table(A, 'upstream_reproduction')
assert u.run_id.is_unique and u.equal_length.all()
assert len(u) == gate['P'] + gate['B'] and u.max_abs_W.max() < 1e-6
display(u.groupby('family').agg(重算次数=('run_id','size'),
    舍弃网格点=('discarded_grid_points','sum'),最大绝对差_W=('max_abs_W','max')))
print('最大绝对差', format(u.max_abs_W.max(), '.4g'), 'W')
np.testing.assert_allclose(active.cpu_W, active.cpu0_W + active.cpu1_W)
for domain in ['cpu', 'gpu']:
    np.testing.assert_allclose(active[domain+'_J']/active.valid_s, active[domain+'_W'])
display(active.groupby('family').head(1)[['run_id','window_type','valid_s','cpu0_W','cpu1_W','cpu_W','gpu_W']])"""),
      *plot("measurement/A03_clock","查看采样间隔和缺失。高频轮询不能保证 GPU 传感器具有相同的响应速度。"),
      md("## 2　跨运行的窗口均值 · Run means\n\n每行是一次主窗，以下标准差比较不同运行的均值，逐点波动在第三册单独分析。"),
      code("""np.testing.assert_allclose(active.cpu_W / active.gpu_W, active.cpu_gpu_ratio)
np.testing.assert_allclose(active.cpu_W / (active.cpu_W + active.gpu_W), active.cpu_share)
s = table(B, 'hardware_session_summary').set_index('family').sort_index()
np.testing.assert_allclose(active.groupby('family').cpu_W.mean(), s.cpu_mean_W)
display(s[['n','cpu_mean_W','cpu_sd_W','cpu_p10_W','cpu_p90_W','median_gpu_W',
           'median_cpu_gpu_ratio','median_cpu_share']])"""),
      *plot("states/B01_levels","不同主机和任务的绝对水平不同。三类主窗跨运行均值的标准差都小于 3 W。"),
      *plot("states/B02_shares","两项合计中代理所占份额的中位数约 8%–9%。分母变动会使比例随工况变化。"),
      md("## 3　对照状态 · Matched states\n\n列出明确标记的启动等待，并保留无法计算的差值。运行间空隙不自动归为 idle。"),
      code("""s0 = table(B, 'state_contrasts')
display(s0[['family','contrast','n_sessions','ref_W','active_mean_W','difference_W','status']])
valid = s0.dropna(subset=['difference_W'])
np.testing.assert_allclose(valid.active_mean_W-valid.ref_W, valid.difference_W)
assert len(valid)==2 and valid.contrast.str.contains('startup').all()"""),
      *plot("states/B04_history","### 历史对照\n\nML.ENERGY 与 NLR 的域编号和平台证据不同。可以比较各自会话内的观察现象，无法做绝对 W 的跨平台校准。"),
      md("## 判断 · Takeaways\n\n固定时长和有限请求执行主窗的代理均值相对启动等待分别高约 19 W 和 5 W，每个模式各有一次启动观测。无法直接估计由无负荷到执行的增量，也无法据这三组数据识别 CPU 型号效应。")
    ]

def association():
    return [
      *opening("02　配置需求与主窗平均功率",
        "**按同组同配置的运行中位数计算，全段 22 组的代理相对极差均不超过 5%，其中 20 组不超过 3%。** 固定时长两组随配置上升仍有小幅增加，配置、扫描顺序和时间混杂。",
        "固定部分部署条件后，需求升高是否伴随 CPU 代理均值增加？对同组需求水平 l 求中位数 Cₗ，比较 (max Cₗ − min Cₗ) / median Cₗ。组内关联对 C 与 G 分别减去组均值后计算。"),
      md("## 1　配置值和实际吞吐 · Demand and throughput\n\n固定时长和有限请求的横轴为计划 req/s。有限请求 Q_completed 为完成数除以完整执行时间，仅作事后信息。离线横轴为批量。"),
      code("""queue = table(C, 'queue_summary')
display(queue[['family','dataset','attempts','pairs','n_positive','min_positive_demand','peak_waiting','min_Q','max_Q']])
display(active.groupby('family').head(2)[['run_id','scan_group_id','demand','Q_completed','cpu_W','gpu_W']])
assert not active[['lambda_sent','lambda_admitted']].notna().any().any()"""),
      *plot("association/C_overview_rate","### 固定时长在线\n\n两个扫描组都出现等待队列。快照说明出现过服务端等待，无法单独确定 CPU 或 GPU 哪一侧受限。"),
      md("## 2　需求跨度 · Within each scan\n\n全段与预设高段分开汇总。先对同一配置的重复运行取中位数，再计算各扫描组相对极差。右侧增加直接使用全部运行的敏感性对照。"),
      code("""summary = table(C, 'demand_response_summary')
full = summary.query("segment == 'full'").set_index('scan_group_id').sort_index()
levels = active.groupby(['scan_group_id','demand']).cpu_W.median()
ranges = levels.groupby(level=0).agg(['min','max','median'])
pct = 100 * (ranges['max'] - ranges['min']) / ranges['median']
np.testing.assert_allclose(pct.loc[full.index], full.cpu_range_pct)
display(summary.groupby(['family','segment']).agg(
    组数=('scan_group_id','size'),最小极差_pct=('cpu_range_pct','min'),
    最大极差_pct=('cpu_range_pct','max'),通过3pct=('cpu_within_3pct','sum'),
    通过5pct=('cpu_within_5pct','sum'),全部运行通过3pct=('cpu_raw_within_3pct','sum')))
print('全段通过 3% / 5% 的组数', (pct<=3).sum(), '/', (pct<=5).sum())"""),
      *plot("association/C_overview_finite","### 有限请求在线\n\n固定请求总量的端到端执行窗包含尾部。不同种子、数据集和长度设置分组处理。"),
      *plot("association/C_overview_offline","### 离线推理\n\nGPU 平均功率有较大变化时，CPU 代理的端点差值仍较小。"),
      md("## 3　平均功率的共同变化 · Associations\n\n分别比较模式内全部点、扫描组之间、扫描组内及相同条件的重复运行。斜率 b = Cov(G,C) / Var(G)，单位 W/W。跨度或组数不足时保留缺测。"),
      code("""stats = table(C, 'within_between_association')
display(stats[['family','scope','n_runs','n_groups','pearson','spearman','slope_W_per_W','cpu_per_100W','status']])
cols = ['cpu_W','gpu_W']
for mode, block in active.groupby('family'):
    centered = block[cols] - block.groupby('scan_group_id')[cols].transform('mean')
    check = centered.corr().loc['cpu_W','gpu_W']
    result = stats[(stats.family==mode)&(stats.scope=='within')].iloc[0]
    np.testing.assert_allclose(check, result.pearson, atol=1e-9)"""),
      md("## 判断 · Takeaways\n\n有限请求的组内 Pearson 约 0.479，再固定配置与种子后约 −0.004。该差异与共同需求变化相容。固定时长没有足够的同条件重复。上述数字不证明资源饱和，也不能替代同一次运行内的时序关联或独立预测验证。")
    ]


def temporal():
    return [
      *opening("03　真实时序与多尺度波动",
        "**1 s 主窗的常量形态偏差通常较小，两次启动等待与少量突变工况例外。** 本窗均值已知时，2,424 次主窗中 16 次的时间加权 MAE 超过 5 W。三类主窗的 60 s 波动证据均不足。",
        "执行过程是否平稳，平滑和样本改变分别贡献多少？每个窗口以事件起点归零。合规分箱的 Pₖ = Eₖ / tₖ，其中 tₖ 为实测覆盖秒数。CV = 加权总体标准差 / 正均值。各窗以自身均值 b 为常量，形态 MAE = Σ tₖ abs(Pₖ−b) / Σ tₖ。"),
      md("## 1　从日志到案例 · Measured traces\n\n顶层通道相加，核心单列。两域分别计算 100 × (P/本域均值 − 1)。主图在预登记配置上选例，局部统一放大窗口中点的 10 s。"),
      code("""cases = table(D, 'representative_case_registry')
display(cases.loc[cases.rule.isin(['low','middle','high','startup','high_cv']),
                  ['case_id','run_id','scan_group_id','demand','case_type','rule']])
print(cases.case_id.nunique(), '个不同图例，详见 figures/temporal/README.md')"""),
      *plot("temporal/D10_trace","### 预选配置 · 固定时长 50 req/s\n\n灰色区在目标窗口外。红线标示被排除的区间，未插值。"),
      *plot("temporal/D16_trace","### 启动等待\n\n服务等待至就绪期间，两个顶层通道均有明显动态变化。此段不能替代空闲参考。"),
      *plot("temporal/D21_trace","### 事后极端案例 · 离线推理\n\n该运行按最高原始 CV 入选，不能代表总体。"),
      md("## 2　能量与有效覆盖 · Energy consistency\n\n完整宽度、实测覆盖至少 95% 的箱计入均值。至少 5 个这样的箱才报告波动。尾段保留实际积分，不跨运行拼接。"),
      code("""energy = table(D, 'energy_consistency')
for suffix in ['all_J','used_J']:
    np.testing.assert_allclose(energy['raw_'+suffix], energy['binned_'+suffix], atol=1e-6, rtol=1e-8)
print('积分对照行',len(energy),'  最大绝对差 J',energy[['abs_error_all_J','abs_error_used_J']].max().max())
bins = pd.read_parquet(D/'multiscale_profiles/cpu.parquet',
    filters=[('window_id','=','rate_000050__steady_candidate'),('scale','=','1s'),('valid','=',True)])
np.testing.assert_allclose(bins.cpu_W*bins.covered_s,bins.cpu_J)
display(bins[['bin_id','t0_s','t1_s','covered_s','cpu_J','cpu_W']].head())
b = np.average(bins.cpu_W, weights=bins.covered_s)
mae = np.average(abs(bins.cpu_W-b), weights=bins.covered_s)
metrics = pd.read_parquet(D/'temporal_metrics.parquet')
cpu = metrics.query("is_primary & (stream=='cpu')")
ref = cpu.query("run_id=='rate_000050' & scale=='1s'").iloc[0]
np.testing.assert_allclose([b,mae],[ref.mean_W,ref.oracle_mean_mae_W])
print(f'该窗 1 s 均值 {b:.3f} W，形态 MAE {mae:.3f} W')"""),
      *plot("temporal/D10_scales","180 s 最多三个分钟箱。2–4 箱只作均值和端点描述，一个箱只给均值。"),
      md("## 3　全样本与同支持比较 · Matched time support\n\n各次运行按有效秒加权，跨运行按次等权。下表的分位数列先在各次求指标，再取各次的经验下中位数。"),
      code("""s = table(D,'scale_summary_all').query("is_primary & stream=='cpu' & weighting=='run'").copy()
s['CV_pct'] = s.cv_p50*100
s['scale'] = pd.Categorical(s.scale, ['native','1s','5s','10s','30s','60s'], ordered=True)
display(s.sort_values(['family','scale'])[['family','scale','n_runs','n_bins','n_endpoints_only',
    'std_W_p50','CV_pct','p95_p5_W_p50','abs_p95_Wps_p50','oracle_mean_mae_W_p50']])
bad = cpu.query("scale=='1s' & oracle_mean_mae_W>5")
print('1 s 时 MAE 超过 5 W', bad.groupby('family').size().to_dict())
assert s.loc[s.scale=='60s','n_runs'].sum()==0 and len(bad)==16"""),
      *plot("temporal/D_matched","同一目标尺度先排除不合规时间，再把原始区间投影到相同支持。有限请求 10 s 只余 118 次，离线余 346 次，直接比较不同尺度的全样本会混入构成差异。"),
      *plot("temporal/D_ramps","绝对相邻差与爬坡分别用 W 和 W/s 表示。后者按区间中心时刻差折算，对异常长短间隔十分敏感。"),
      md("## 4　同步关联与形态代价 · Dynamics\n\n确认时间交集后才配对。δ = abs(C−本次配对均值)/(C+G)，分母须正。近常量时不估相关。NVML 的内部平滑与异步采样限制了亚秒时间解释。"),
      code("""pair = table(D,'association_summary').query("weighting=='run' & scale=='1s'")
display(pair[['family','window_type','n_runs','n_identified','pearson_p50','spearman_p50','per100_W_p50','delta_mean_p50']])
lag = table(D,'lag_summary').query("weighting=='run' & is_primary & scale in ['1s','5s']")
display(lag[['family','scale','n_runs','r_zero_p50','r_peak_p50','lag_s_p10','lag_s_p50','lag_s_p90']])"""),
      *plot("temporal/D_lags","corr(C(t),G(t+τ)) 只在连续全覆盖区间计算，每个偏移至少 30 对并保留同步有效箱数的 80%。正值 τ 表示先读到 CPU 变化。"),
      md("## 判断 · Takeaways\n\n1 s 同步相关中位数在三类主窗分别约为 0.098、0.273、−0.039。受阶段、近常量筛查与同步尺度影响，不能仅靠 GPU 重建代理动态。秒级常量可以作典型执行形态的起点，启动与脉冲须单列。分钟级结论需要状态明确且持续更长的重复实验。")
    ]

def models():
    return [
      *opening("04　简化模型与证据裁决",
        "**在同一会话内留出整档配置后，保留分模式的训练中位数 M0 作为条件基线。** 对 495 次留出运行，三类窗口平均功率 MAE 约 1.70、0.76、0.45 W。部分模型有小幅改善，缺乏同模式独立会话来检验迁移。",
        "能否以物理尺度或低复杂度模型代表主窗均值？按配置水平整体留出，以 e = 预测代理 W − 实测代理 W 计误差。MAE = mean(abs(e))，MAPE = mean(abs(e)/C)，δ = abs(e)/(C+G)。留出按运行等权。"),
      md("## 1　物理尺度资格 · Physical references\n\nα_TDP = C / 总 TDP，α_stress = C / 同域压力参考，β = (C−空闲参考)/(压力参考−空闲参考)。系统空闲与模型已加载后的空闲须分开。"),
      code("""norm = table(E, 'normalization_summary')
assert norm.n_computed.sum()==0
display(norm.groupby(['metric','reason']).agg(可用结果=('n_computed','sum'),检查窗口=('n_windows','sum')))"""),
      *plot("simplification/E01_physical","平台两颗 × 360 W 仅是名义参照。实测域和物理封装未逐一匹配，未用任务极值替代空闲或压力。"),
      md("## 2　训练与评分隔离 · Held-out demand levels\n\n每类需求坐标升序中第 3、8、13 等位置整档留出，重复实验和种子随同一档移动。下表核对训练成员与留出成员，核实预测文件冻结时没有 CPU 标签。"),
      code("""assignment = table(E,'splits/assignment').query("evaluation=='condition'")
defined = assignment[assignment.primary_identified]
assert defined.groupby(['family','level']).role.nunique().max()==1
assert ((defined.level_rank % 5 == 3) == defined.role.eq('holdout')).all()
display(assignment.groupby(['family','role']).size().unstack(fill_value=0))
receipt = read(E/'prediction_receipt.json')
frozen = E/'holdout_predictions_frozen.parquet'
for path in (frozen,E/'candidate_lock.json',E/'parameters/training_parameters.json'):
    assert digest(path)==receipt['sha256'][path.relative_to(root).as_posix()]
raw = pd.read_parquet(frozen)
assert not {'cpu_W','error_W','abs_error_W','delta'}.intersection(raw.columns)
p = pd.read_parquet(E/'predictions.parquet')
keys = ['evaluation','family','run_id','candidate']
np.testing.assert_allclose(raw.set_index(keys).sort_index().prediction_W,
                           p.set_index(keys).sort_index().prediction_W, equal_nan=True)
z = p.query("evaluation=='condition'").copy()
assert z.real_holdout.all() and not z.independent_session.any()"""),
      md("### 复算训练中位数 · Baseline\n\nM0 只用相应会话内训练窗口的代理值。偶数样本取较小中位数。按扫描组训练常量得到 B_group。M1 缺少可配对的状态集合。"),
      code("""dev = defined.query("role=='development'").merge(active[['run_id','cpu_W']], on='run_id', validate='1:1')
base = dev.groupby('family').cpu_W.quantile(.5, interpolation='lower')
test = z[z.candidate=='M0']
assert test.run_id.is_unique and len(test)==495
np.testing.assert_allclose(test.family.map(base),test.prediction_W)
display(base.rename('训练常量_W').to_frame())"""),
      md("## 3　主窗均值 · Mean power\n\nM2 使用在线计划请求率。M3 使用同窗实测 GPU，M3_group 在扫描组内拟合。M3_adjusted 在 M2 上再加同窗 GPU，属于事后条件估计。"),
      code("""err = z.prediction_W - z.cpu_W
np.testing.assert_allclose(err, z.error_W)
np.testing.assert_allclose(err.abs() / (z.cpu_W+z.gpu_W), z.delta)
z['absolute'] = err.abs()
z['relative'] = err.abs()/z.cpu_W
check = z.groupby(['family','candidate'])[['absolute','relative']].mean()
score = table(E,'evaluation_metrics').query("evaluation=='condition' & weighting=='run' & support=='full'")
score = score.set_index(['family','candidate']).sort_index()
np.testing.assert_allclose(check,score.loc[check.index,['mae_W','mape']])
display(score[['n_scored','n_extrapolated','mae_W','rmse_W','bias_W','abs_p95_W','max_abs_W','mape','delta_mean']])"""),
      *plot("simplification/E02_candidates","重点比较同一批运行下的增量。实测 GPU 输入需要部署后读取，不能归入纯事前预测。"),
      *plot("simplification/E03_rate_prediction","固定时长的真实留出。M2 计划速率在平均绝对误差上优于 M0，仍需乱序扫描并重复整次会话。"),
      md("### 配对差值与最大误差 · Paired comparisons\n\nΔMAE 取候选减基线。正值表示误差增大。"),
      code("""delta = table(E,'paired_contrasts').query("evaluation=='condition' & weighting=='run' & support=='full'")
display(delta[['family','candidate','baseline','n_paired','delta_mae_W','n_improved_scans','n_scans']])
display(test.nlargest(4,'abs_error_W')[['run_id','level','cpu_W','prediction_W','error_W','delta']])"""),
      *plot("simplification/E06_residuals","离线大误差工况 offline_000076 也在第三册最高 CV 的诊断案例中。单个异常不能据以锁定 CPU 有关机制。"),
      md("## 4　平均与形态分开 · Mean versus shape\n\n对每次留出运行按有效秒计算时序 MAE，再按运行等权。oracle 使用相同窗口真值中心，不能当作预测性能。"),
      code("""scales = table(E,'scale_evaluation').query("evaluation=='condition' & weighting=='run' & candidate=='M0'")
display(scales[['family','scale','n_runs','n_bins','mean_run_mae_W','mean_oracle_mae_W','mean_run_delta']])
assert (scales.scale!='60s').all()"""),
      md("## 裁决 · Takeaways\n\n**平均功率**　在已测单会话与已知模式下，M0 适合作简洁参照。固定时长可进一步验证计划负荷项。当前不具备跨平台或状态机泛化证据。\n\n**形态**　秒级执行段通常可先做常量近似，启动、强脉冲和异常间隔另行研究。主窗无充分分钟级样本。应先补采物理域映射、独立状态和跨会话重复，再判断是否需要更复杂的 CPU 模型。")
    ]


def execute(name,create):
    print("Executing",name,flush=True)
    cells=create()
    for i,c in enumerate(cells):
        c.id=f"review-{name[:2]}-{i:02d}"
    doc=nb.v4.new_notebook(cells=cells,metadata={'kernelspec':dict(name='python3',display_name='Python 3',language='python')})
    nb.validate(doc)
    NotebookClient(doc,kernel_name="python3",timeout=180,record_timing=False,
                   resources={"metadata":{"path":str(OUT)}}).execute()
    nb.validate(doc)
    path=OUT/(name+".ipynb")
    nb.write(doc,path)
    saved=nb.read(path,as_version=4)
    nb.validate(saved)
    exporter=HTMLExporter(template_name="lab",exclude_input_prompt=True,exclude_output_prompt=True)
    exporter.require_js_url=""
    exporter.mathjax_url=""
    text,_=exporter.from_notebook_node(saved)
    text=re.sub(r'<script\b[^>]*>.*?</script>', '',text,flags=re.I|re.S)
    text=re.sub(r'<link\b[^>]*href="https?://[^>]*>', '',text,flags=re.I)
    css="""<style>
    html,body {background:#fff;color:#143044}
    body {max-width:1160px;margin:auto;padding:2rem 4%}
    .jp-RenderedHTMLCommon p, .jp-RenderedHTMLCommon li {font-size:16px;line-height:1.8;color:#20374b}
    .jp-RenderedHTMLCommon h1, .jp-RenderedHTMLCommon h2, .jp-RenderedHTMLCommon h3 {color:#153e59;font-weight:600}
    .jp-RenderedHTMLCommon h2 {padding:1rem 0 .55rem;border-top:1px solid #c6dbe4}
    .jp-OutputArea-output img {max-width:100%;height:auto}
    .jp-OutputArea-output {overflow-x:auto}
    table {font-variant-numeric:tabular-nums} th,td {white-space:nowrap}
    </style>"""
    text=text.replace("</head>",css+"</head>")
    html=OUT/(name+".html")
    html.write_text(text,encoding="utf8")
    audit=html.read_text(encoding="utf8")
    outputs=[o for c in saved.cells if c.cell_type=="code" for o in c.outputs]
    assert all(o.output_type!="error" for o in outputs)
    codes=[c for c in saved.cells if c.cell_type=="code"]
    assert [c.execution_count for c in codes]==list(range(1,len(codes)+1))
    imgs=[o.data["image/png"] for o in outputs if "image/png" in o.get("data",{})]
    embed=re.findall('src="data:image/png;base64,([^"]+)"',audit)
    paths=[ROOT/"figures"/(c.source.split("'")[1]+".png") for c in codes if c.source.startswith("show('")]
    assert len(paths)==len(imgs)==len(embed)>0
    for source,a,b in zip(paths,imgs,embed):
        data=base64.b64decode(a)
        assert data==base64.b64decode(b)==source.read_bytes()
        Image.open(BytesIO(data)).verify()
    tables=sum("<table" in o.get("data",{}).get("text/html","") for o in outputs)
    assert tables>=2 and tables==audit.count("<table")
    assert audit.count("<h2")==sum(c.source.count("## ")-c.source.count("### ") for c in saved.cells if c.cell_type=="markdown")
    assert all(section in audit for section in ["方法","边界","Data","Takeaways"])
    assert not re.search(r'<(?:img|script|iframe|source)\b[^>]+src="(?!data:)|<script\b|<link\b[^>]+href="https?://',audit,re.I)
    assert not re.search(r'(?:url\(\s*|@import\s+)["\x27]?https?://',audit,re.I)
    return dict(name=name,executed_cells=len(codes),embedded_png=len(imgs),html_bytes=html.stat().st_size,
                tables=tables,h2=audit.count("<h2"),errors=0,offline=True,
                image_readback="byte equality against notebook output and source PNG, PIL verify",
                html_scope="nbconvert structural review of headings, tables, images and offline resources",
                png_files=[p.relative_to(ROOT).as_posix() for p in paths],
                ipynb_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                html_sha256=hashlib.sha256(html.read_bytes()).hexdigest())


if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    (ROOT/"reproducibility").mkdir(exist_ok=True)
    reports=[]
    for name,fn in [("01_data_measurement_and_states",states),("02_mean_power_association",association),
                    ("03_temporal_and_multiscale",temporal),("04_simplification_and_verdict",models)]:
        item=execute(name,fn)
        reports.append(item)
        print(name,item["executed_cells"],item["embedded_png"],item["tables"],flush=True)
    (ROOT/"reproducibility/notebook_checks.json").write_text(json.dumps(reports,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
