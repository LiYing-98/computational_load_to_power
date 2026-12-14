"""Export fixed scientific review tables with Artifact Tool. Recheck saved workbook cells against fresh upstream tables."""
from pathlib import Path
import os, csv, math, hashlib, json, subprocess, zipfile, argparse
import xml.etree.ElementTree as ET
from functools import lru_cache
import pandas as pd
import pyarrow.parquet as pq
from PIL import Image, ImageOps

ROOT=Path(__file__).resolve().parents[1]
RUNTIME=Path(os.environ.get('CODEX_RUNTIME_ROOT',Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'))
TOOLS=(Path(os.environ['SPREADSHEET_TOOLS']) if 'SPREADSHEET_TOOLS' in os.environ else
       max((Path.home()/'.codex/plugins/cache/openai-primary-runtime/spreadsheets').glob('*/skills/spreadsheets/container_tools')))
TMP=ROOT/'.runtime'/'workbooks'
RECEIPT=ROOT/'reproducibility'/'workbook_checks.json'
FOLDERS=dict(zip('ABCDE',['01_data','02_state_power','03_mean_power_association','04_temporal_analysis','05_simplification']))
NAMES=dict(zip('ABCDE',['data_audit','state_power_results','mean_power_results','temporal_results','simplification_results']))
NS='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
MODE='rate 在线定时，finite 在线有限请求，offline 离线。每种模式仅一个会话。'
DUMMY='RAPL 顶层 0+1 为代理。空值为缺测、不适用或未通过资格审查。'
MARK={'lambda_config':'req/s','lambda_sent':'req/s','lambda_admitted':'req/s','Q_completed':'req/s','Q_tok_in':'tok/s','Q_tok_out':'tok/s',
      'slope_W_per_W':'W/W','level':'req/s 或 batch','demand':'req/s 或 batch','threshold':'见 metric','upstream_sum_diagnostic':'W',
      'cpu_per_100W':'W','cpu_per_1000W':'W','dt_median_s':'s','local_time':'日志时间','timestamp':'日志时间',
      'mean_ttft_ms':'ms','cpu_W_within':'W','gpu_W_within':'W','median_cpu_share':'比例','cpu_share':'比例',
      'cpu_gpu_ratio':'倍','mdape':'%','mape':'%','ape':'%','delta':'%','delta_mean':'%','delta_p95':'%'}
RATIOS={'delta_mean','delta_p95','delta','mdape','mape','ape','cv','cpu_cv','coverage','median_cpu_share','cpu_share','cpu0_share',
        'median_cpu0_share','relative','fraction','cv_p50','cv_p90','native_cv_p50','target_cv_p50','run_fraction','session_fraction'}
def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def store(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf8')

def letter(index):
    s=''
    while index:
        index,i=divmod(index-1,26)
        s=chr(65+i)+s
    return s

def read(path):
    if path.suffix=='.parquet':
        return pd.read_parquet(path)
    return pd.read_csv(path,float_precision='round_trip',keep_default_na=False,na_values=[''],low_memory=False,
                       dtype={'crc32':str,'original_id':str})

@lru_cache(None)
def record(path):
    if path.suffix=='.parquet':
        meta=pq.ParquetFile(path).metadata
        n,m=meta.num_rows,meta.num_columns
    elif path.suffix=='.csv':
        with path.open(encoding='utf-8-sig',newline='') as f:
            rows=csv.reader(f)
            m=len(next(rows))
            n=sum(1 for _ in rows)
    else:
        n,m=None,None
    return path.relative_to(ROOT).as_posix(),n,m,sha(path)

def spec(name,title,note,df,sources):
    assert len(df)>0 and df.columns.is_unique and len(df)<1048570 and len(df.columns)<16383,name
    forms=[]
    headers=[]
    for field,v in df.items():
        headers.append(field+(f' ({MARK[field]})' if field in MARK else ''))
        if not pd.api.types.is_numeric_dtype(v) or pd.api.types.is_bool_dtype(v): form=''
        elif pd.api.types.is_integer_dtype(v): form='#,##0'
        elif field in RATIOS or field.endswith('_fraction'): form='0.000%'
        elif field.endswith('_pct'): form='0.000"%"'
        elif field.startswith('abs_error_') and field.endswith('_J'): form='0.00E+00'
        elif field.startswith(('dt_','slope_')): form='0.000000'
        elif field.endswith('_uJ'): form='0'
        else: form='#,##0.0000'
        forms.append(form)
    rows=df.astype(object).where(df.notna(),None).values.tolist()
    assert not any(isinstance(x,str) and (x.startswith('=') or len(x)>32767) for line in rows for x in line),name
    return dict(name=name,title=title,note=note,source=sources,header=headers,fields=list(df),formats=forms,rows=rows)

def tables(key):
    root=ROOT/FOLDERS[key]
    pages=[]
    def put(file,name,title,note=DUMMY,cols='',first='',select=None):
        src=root/file
        d=read(src)
        if select is not None:d=d.loc[select(d)]
        c=cols.split() if cols else list(d)
        front=first.split()
        d=d[front+[k for k in c if k not in front]]
        pages.append(spec(name,title,note,d,[src.relative_to(ROOT).as_posix()]))
    if key=='A':
        put('coverage_sensitivity.csv','主窗口覆盖','全部可定位主窗口均可配对，缺失请求事件见排除明细',
            'eligible_pair 按 95% 门槛计数。90 与 100 表示变更覆盖门槛后的运行数。',
            select=lambda d:d.window_type.isin(['inference_active','steady_candidate']))
        put('exclusions.csv','排除明细','客户端结果缺失，无法定位执行主窗口','保留运行身份，不用外层均值替补。',first='run_id family reason')
        put('hardware_inventory.csv','硬件清单','会话、主机和硬件证据',MODE,first='family session_id host_id cpu')
        put('hardware_field_sources.csv','硬件证据','各项硬件信息的来源及证据强度','声明配置和实际观测分列。')
        put('domain_evidence_matrix.csv','计量边界','顶层区与核心子域的归属证据','禁止将核心子域叠加到顶层区。',first='family session_id channel_id domain decision reason')
        put('channel_dictionary.csv','通道释义','原始字段及其转换公式','CPU 取能量差，GPU 使用原始功率。',first='family channel_id raw_field w_field units')
        put('channel_quality.csv','通道质量','采样间隔和异常标志','时间单位为秒，异常通道保留有效区间计数。',first='session_id channel_id rows valid_intervals dt_p50_s dt_max_s')
        put('run_master.parquet','运行身份','逐次运行与主窗口资格',MODE,
            'run_id family session_id host_id job_id original_id window_id window_type primary_identified scan_group_id config_id dataset lambda_config batch_size max_output_tokens seed repeat client_status label_status eligible_B eligible_C eligible_D eligible_E reason official_file')
        put('window_power.parquet','窗口功率','全部可定位窗口的共同覆盖均值与能量','start_s 自会话起。cpu_W 为代理，gpu_W 为四卡合计。不同窗口可能重叠。',
            'window_id run_id is_primary eligible_pair cpu_W gpu_W coverage duration_s valid_s start_s end_s cpu_J gpu_J')
        put('coverage_sensitivity.csv','覆盖门槛','窗口覆盖门槛的敏感性','90%、95% 与 100% 按同一窗口统计。')
        put('upstream_reproduction.csv','官方复算','上游汇总的逐运行回放','上游四列合计仅用于复算，不作为 CPU 标签。',
            'run_id family step_s n_official n_rebuilt equal_length official_mean_W rebuilt_mean_W mae_W max_abs_W')
        raw_samples(pages,root)
        put('archive_inventory.csv','原始索引','原始归档成员与 CRC32','member 为归档内路径，文件大小单位为字节。',cols='member bytes compressed_bytes crc32 treatment')
    else:
        more(key,put,pages,root)
    index=[]
    for path in sorted(root.rglob('*')):
        if path.suffix not in ['.csv','.parquet','.json'] or any(part.startswith('.') for part in path.relative_to(root).parts):continue
        if path.name=='scientific_verdict.json':continue
        name,n,m,digest=record(path)
        matches=[s for s in pages if name in s['source']]
        if matches:
            for s in matches:index.append([s['name'],len(s['rows']),len(s['fields']),name,n,m,digest])
        else:index.append(['仅索引',None,None,name,n,m,digest])
    idx=pd.DataFrame(index,columns=['工作表','表内行数','表内列数','阶段相对路径','源行数','源列数','SHA256'])
    pages.append(spec('文件索引','原始记录与结果文件定位','表内行列数统计整张工作表。多源合并时按源逐行登记。源文件保留全部字段。',idx,[]))
    return pages

def raw_samples(pages,root):
    cases=read(ROOT/FOLDERS['D']/'representative_case_registry.csv')
    cases=cases[cases.case_type.eq('planned')&cases.rule.eq('middle')].sort_values('case_id').drop_duplicates('family')
    assert len(cases)==3
    for channel in ['cpu','gpu']:
        pieces=[]
        sources=[]
        for row in cases.itertuples():
            path=root/'timeseries'/f'{row.session_id}_{channel}.parquet'
            d=pd.read_parquet(path,filters=[('t0_s','>=',row.start_s),('t0_s','<',row.start_s+5)])
            d=d.drop(columns=['local_time'])
            d.insert(0,'session_id',row.session_id)
            d.insert(0,'run_id',row.run_id)
            pieces.append(d)
            sources.append(path.relative_to(ROOT).as_posix())
        pages.append(spec(channel.upper()+'样例','各模式中间工况起始五秒的通道读数',
                     '按任务 D 预选 middle 案例取起点后 5 s 内开始的区间。timestamp 保留日志原文。',pd.concat(pieces),sources))

def more(key,put,pages,root):
    if key=='B':
        put('hardware_session_summary.csv','会话结果','三种模式分别在不同主机观测，功率差包含主机差异',
            'n 为主窗口数。median_cpu_share 为代理在代理与四卡合计中的占比。',first='family n cpu_median_W cpu_sd_W median_gpu_W median_cpu_share host_id')
        put('state_coverage.csv','状态覆盖','状态证据和独立支持数',MODE,first='family state status n_runs n_sessions n_windows')
        put('state_anchor_registry.csv','参考资格','系统空闲、加载空闲和压力参考的可用性','缺乏同域独立参考时，仅列原因。')
        put('state_contrasts.csv','状态差值','活动窗口相对各状态的差值与待核实条件',
            'difference_W 取活动减参考。单次启动等待不能代表系统空闲。',first='family contrast n difference_W relative status')
        put('contribution_summary.csv','功率与占比','按状态和权重分列的功率、能量和占比',
            '分位数及离散程度的单位随 metric。代理两项合计不代表节点总功率。',first='family state metric weighting n p50 p10 p90')
        put('window_statistics.parquet','窗口统计','全部窗口的代理、四卡实测与共同覆盖',
            'window_id 与审计工作簿一致。cpu0 与 cpu1 为顶层区，W 表示瓦，J 表示焦耳。',
            'window_id run_id state is_primary cpu_W gpu_W cpu_share cpu0_W cpu1_W cpu_sd_W cpu_cv cpu_p5_W cpu_p95_W cpu_J gpu_J valid_s coverage socket_diff_W overlap_increment_W')
        put('window_sensitivity.csv','窗口差值','相同运行采用其他窗口时的代理均值偏移','替代窗口减主窗口。功率偏移及各分位数单位为 W，CV 无量纲。')
        put('training_boundary.csv','训练边界','训练任务只作边界对照','不能将训练任务视为独立压力参考。')
        put('historical_comparison.csv','历史对照','既往代理结果和本次口径差异','按不同计量边界分别列出，不合并拟合。')
    elif key=='C':
        put('within_between_association.csv','组内与组间','按组中心化后，各模式的关联强度仍有差异',
            '组间、组内和同条件重复分开估计。可辨识性不足时相关系数留空。',
            first='family scope n_runs n_groups pearson spearman cpu_per_100W status')
        put('global_and_grouped_association.csv','总体及分组','GPU 每增加 100 W 对应的代理变化',
            '斜率描述同窗统计关系。量程不足和其他不可辨识原因见 status。',
            first='family scan_group_id n_runs pearson spearman cpu_per_100W status')
        put('scan_group_manifest.csv','扫描组','固定条件与尚未核实的配置差异',MODE,
            first='scan_group_id family dataset n_attempts n_conditions demand_unit match_quality')
        put('demand_response_summary.csv','需求响应','计划速率或离线批大小变化时的功率差值',
            '按扫描组和区段统计。cpu_delta_W 是末点减首点，百分数以原表数值显示。',
            first='scan_group_id segment n_runs n_levels cpu_delta_W gpu_delta_W spread_status')
        put('scan_points.parquet','主窗口实测','执行窗口的同次配对值与组内偏差','计划速率为 req/s，离线需求为 batch。Q_completed 是执行后完成吞吐量。',
            'run_id scan_group_id demand demand_unit cpu_W gpu_W cpu_W_within gpu_W_within cpu_W_condition gpu_W_condition dataset seed repeat duration_s Q_completed')
        put('request_semantics_audit.csv','请求语义','计划投放、客户端完成和服务端快照',
            'lambda_sent 与 lambda_admitted 缺乏事件证据时留空，Q_completed 不代表到达率。',
            'run_id family dataset lambda_config batch_size lambda_sent lambda_admitted Q_completed mean_ttft_ms server_snapshots waiting_max max_observed_concurrency eligible_C reason completed queue_status q_scope')
        put('queue_summary.csv','排队观测','按数据集统计排队与完成吞吐量','min_Q 和 max_Q 的单位为 req/s。队列峰值记录来自快照。')
        put('level_summary.csv','工况统计','每个水平按重复运行汇总的功率',
            'n_seeds 和 n_repeat_ids 用于核对重复支持。水平变化时离线种子集合也可能变化。',
            'scan_group_id demand n_runs cpu_W_median gpu_W_median cpu_W_min cpu_W_max gpu_W_min gpu_W_max n_seeds n_repeat_ids demand_unit')
        put('repeat_session_sensitivity.csv','重复敏感性','重复策略或移除部分扫描组时的结果','不同加权、删组及聚合策略均使用原始主窗口。',
            first='family variant scope n_runs pearson cpu_per_100W status')
        put('variance_decomposition.csv','变异分解','扫描组、配置和重复之间的变化来源','单会话内分解只描述本次样本。')
        put('adjacent_differences.csv','相邻水平','相邻需求水平间的功率变化','差值为当前水平减上一水平。',first='scan_group_id demand previous_demand delta_cpu_W delta_gpu_W')
        put('condition_influence.csv','工况影响','剔除指定工况后的相关与斜率','按原表 scope 标记区分剔除条件。')
    elif key=='D':
        temporal(put,pages,root)
    elif key=='E':
        model(put)
    else:raise KeyError(key)

def temporal(put,pages,root):
    common='family window_type is_primary stream scale weighting n_candidates n_runs n_sessions n_bins'
    put('scale_summary_all.csv','主窗口波动','同一会话内，代理的秒级相对波动小于四卡功率',
        '主窗口 1 s 合规区间。按运行等权汇总，p50 为各次运行指标的中位数。',
        'family stream n_runs n_bins mean_W_p50 cv_p50 oracle_mean_mae_W_p50 p95_p5_W_p50 scale n_sessions window_type',
        select=lambda d:d.is_primary & d.scale.eq('1s') & d.weighting.eq('run'))
    put('scale_summary_all.csv','尺度统计','各尺度实际覆盖与波动幅度',
        '原始分辨率按通道分别统计。合规区间不足 5 个时不报告分布指标。',
        first=common+' n_endpoints_only n_zero mean_W_p50 cv_p50 oracle_mean_mae_W_p50')
    put('scale_summary_matched.csv','同区间对照','固定有效时段后比较原始与聚合波动',
        'change 按聚合减原始定义。每项分布先逐运行计算，再按 weighting 汇总。',
        first=common+' native_cv_p50 target_cv_p50 change_std_W_p50')
    put('association_summary.csv','时序关联','同一运行内 CPU 代理与四卡功率的同期关系',
        '先逐窗计算后汇总。n_identified 为通过尺度及跨度检查的运行数。',
        first=common+' n_identified pearson_p50 spearman_p50')
    put('lag_summary.csv','滞后汇总','同步与滞后相关的对照',
        '峰值为探索性结果，不用于校正仪表时钟或确定因果方向。',first=common+' r_zero_p50 r_peak_p50 lag_s_p50')
    put('shape_thresholds.csv','波动阈值','不同波动容差下的合规比例','阈值按 metric 原始单位给出。fraction 为所选权重下的占比。',
        first='family stream scale metric threshold n_runs n_pass fraction')
    registry='representative_case_registry.csv'
    put(registry,'案例编号','典型、边界和失效案例的筛选规则','同一案例可由多条规则选中。重复解释合并到相同 case_id。',
        first='case_id case_type rule run_id family demand')
    cases=read(root/registry)
    all_ids=cases.window_id.unique()
    mid_ids=cases.loc[cases.case_type.eq('planned')&cases.rule.eq('middle'),'window_id'].unique()
    sample='代表样本按案例编号表的 window_id 筛选，未抽取的窗口仍保留于源文件。'
    for file,name,title,cols in [
        ('scale_coverage.csv','案例覆盖','代表窗口内完整及合规区间数','window_id stream scale n_bins n_full_width n_at_90 n_at_95 n_at_100 used_s lost_s tail_s status'),
        ('energy_consistency.csv','能量守恒','代表窗口的原始及聚合能量核验','window_id stream scale channel observed_s used_s raw_all_J binned_all_J raw_used_J binned_used_J abs_error_all_J abs_error_used_J'),
        ('temporal_metrics.parquet','案例统计','代表窗口的波动和事后形态误差','window_id stream scale n_bins used_s status mean_W std_W cv p5_W p95_W p95_p5_W oracle_mean_mae_W oracle_mean_p95_abs_W'),
        ('ramp_metrics.csv','案例爬坡','连续合规区间之间的功率变化','window_id stream scale n_adjacent n_positive n_negative up_p95_W down_p95_W abs_p95_W abs_max_W abs_p95_Wps abs_max_Wps'),
        ('temporal_cpu_gpu_association.csv','案例相关','代表窗口的同期相关和两项误差贡献','window_id stream scale n_pairs reason pearson spearman paired_s per100_W per1000_W delta_mean delta_p95'),
        ('lag_diagnostics.csv','滞后诊断','代表窗口的各时差相关系数','window_id scale lag_s peak n_pairs reason pearson spearman')]:
        put(file,name,title,sample,cols,select=lambda d:d.window_id.isin(all_ids))
    put('multiscale_profiles/paired.parquet','配对曲线','中间工况完整区间序列，含无效区间和尾段',
        '取全部计划 middle 案例，包含所有配对尺度。t0_s 与 t1_s 自窗口起点计。',
        'window_id scale bin_id t0_s t1_s cpu_W gpu_W covered_s coverage valid eligible_distribution cpu_J gpu_J',
        select=lambda d:d.window_id.isin(mid_ids))

def model(put):
    put('evaluation_metrics.csv','主留出误差','各会话的训练常量可作基线，未验证跨主机外推',
        '整水平留出，运行等权。M0 用训练中位数，M3 使用同期 GPU 实测值。代理误差按估计减实测计算。',
        'family candidate n_scored mae_W rmse_W bias_W abs_p95_W max_abs_W mape delta_mean n_extrapolated',
        select=lambda d:d.evaluation.eq('condition')&d.support.eq('full')&d.weighting.eq('run')&d.candidate.isin(['M0','M3']))
    put('evaluation_metrics.csv','候选评价','按划分、支持域和权重比较全部方案','M2 只用事前计划速率。M3_adjusted 在组内计划速率基础上加入同期 GPU。',
        first='evaluation family candidate support weighting n_scored mae_W mape')
    put('paired_contrasts.csv','配对增量','同一运行上的绝对误差增量','delta_mae_W 取候选减基准，负值表示改善。主机数不足，无法独立验证。',
        first='evaluation family candidate baseline n_paired delta_mae_W support weighting')
    put('support_and_thresholds.csv','阈值覆盖','按运行和会话统计的容差覆盖',
        'absolute_W 单位为 W。relative 和 delta 以小数存储切点。δ 分母为代理与 GPU 的和。',
        first='evaluation family candidate scale metric threshold n_valid n_pass run_fraction')
    put('failure_cases.csv','失效案例','按准则标出的尾部与范围外运行','保留原始运行身份。一条预测可能同时满足多项准则。',
        first='run_id candidate criterion cpu_W prediction_W error_W ape delta')
    put('predictions.parquet','逐次预测','全部评价和候选的逐次留出结果',
        'condition 为主评价，forward 与 scan 仅在开发域内进行。unsupported 条目不补值。',
        'run_id evaluation candidate cpu_W prediction_W error_W ape delta support_status gpu_W level fit_id family scan_group_id')
    put('scale_evaluation.csv','时序留出','训练基载用于时间曲线的误差','oracle 直接使用该次真实均值，只用于事后形态诊断。',
        first='family candidate scale weighting n_runs mean_run_mae_W mean_oracle_mae_W')
    put('reference_power_registry.csv','物理参考','各归一化参考的可用条件','标称 TDP 与独立压力实测分开登记，未核实封装归属时不可相除。')
    put('normalization_summary.csv','归一化资格','各物理参考下能计算的正式系数数量','n_computed 为实际可算记录数，受限项保留原因。',first='family metric n_windows n_computed reason')
    put('splits/design_counts.csv','划分计数','主域与两个次级检验的成员数量',MODE)
    put('splits/assignment.csv','主域身份','每次运行在主评价中的分配','按整水平隔离，包括因事件缺失不能评价的运行。次级分配见文件索引。',
        'run_id role scan_group_id config_id level session_id host_id primary_identified',select=lambda d:d.evaluation.eq('condition'))
    put('per_scan_metrics.csv','逐扫描误差','同一扫描组的估计误差与支持','空值需结合 n_scored 与 status 判断。',first='evaluation family scan_group_id candidate n_scored mae_W')
    put('development_only.csv','开发描述','开发域各组的训练标签范围','各组统计只包含主评价训练成员。')
    put('metric_dictionary.csv','指标定义','评分字段、单位和计算口径','英文原始定义与机器可读字段一一对应。')

def verify(path,tabs):
    checked=blanks=0
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        book=ET.fromstring(z.read('xl/workbook.xml'))
        assert [k.get('name') for k in book.iter(NS+'sheet')]==[s['name'] for s in tabs]
        text=[''.join(x.itertext()) for x in ET.fromstring(z.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml' in z.namelist() else []
        for i,s in enumerate(tabs,1):
            table=ET.fromstring(z.read(f'xl/tables/table{i}.xml'))
            ref=f'B5:{letter(len(s["header"])+1)}{len(s["rows"])+5}'
            assert table.get('ref')==ref and table.find(NS+'autoFilter').get('ref')==ref
            got=0
            cols=[letter(k) for k in range(2,len(s['header'])+2)]
            pane=None
            with z.open(f'xl/worksheets/sheet{i}.xml') as f:
                for event,row in ET.iterparse(f,events=('end',)):
                    if row.tag==NS+'pane':pane=row.get('topLeftCell')
                    if row.tag!=NS+'row':continue
                    number=int(row.get('r'))
                    if number>=5:
                        actual={v.get('r'):v for v in row.findall(NS+'c')}
                        values=s['header'] if number==5 else s['rows'][number-6]
                        for col,want in zip(cols,values,strict=True):
                            addr=col+str(number)
                            cell=actual.get(addr)
                            v=None if cell is None else cell.findtext(NS+'v')
                            t=None if cell is None else cell.get('t')
                            assert t!='e' and (cell is None or cell.find(NS+'f') is None)
                            if t=='inlineStr':v=''.join(cell.find(NS+'is').itertext())
                            if t=='s':v=text[int(v)]
                            if t=='b':v=v=='1'
                            if want is None or want=='':
                                assert v in (None,''),(s['name'],addr,want,v)
                                blanks+=1
                            elif type(want) in (int,float):
                                assert t in ('n',None) and math.isclose(float(v),want,rel_tol=1e-12,abs_tol=1e-12),(s['name'],addr,want,v,t)
                                checked+=1
                            else:
                                assert want==v,(s['name'],addr,want,v)
                                checked+=1
                        got+=1
                    row.clear()
            assert pane=='C6' and got==len(s['rows'])+1,(s['name'],got,pane)
    return dict(file=path.relative_to(ROOT).as_posix(),sha256=sha(path),checked_values=checked,checked_blanks=blanks,
                frozen='C6',filters=True,style_check=True,formula_error_check=True,
                sheets={s['name']:dict(rows=len(s['rows']),fields=s['fields'],sources=s['source']) for s in tabs})

def check_tools(target,tabs,dir_,format_file):
    roles=['--middle']
    titles=[]
    for s in tabs:
        name=s['name']
        roles.extend(['--print-support',name])
        titles.extend(['--title',name+'!B2:'+letter(len(s['header'])+1)+'2','--gutter',name+'!A'])
    for tool,args in [('set_default_font',roles),('check_formulas',[]),('check_style',roles+titles)]:
        if tool=='set_default_font' and not format_file:continue
        command=[RUNTIME/'python/python.exe','-B','-X','utf8']
        if os.name=='nt' and tool=='set_default_font':
            # The formatter copies POSIX mode bits with fchmod, unavailable on Windows.
            command+=['-c',"import os,runpy,sys; sys.argv.pop(0); sys.path.insert(0,os.path.dirname(sys.argv[0])); os.fchmod=lambda fd,mode:None; runpy.run_path(sys.argv[0],run_name='__main__')"]
        run=subprocess.run([*command,TOOLS/(tool+'.py'),target,*args],capture_output=True,text=True,encoding='utf8')
        log=run.stdout+run.stderr
        (dir_/(tool+'.txt')).write_text(log,encoding='utf8')
        if run.returncode:print(log[-1500:],flush=True)
        run.check_returncode()

def setup():
    TMP.mkdir(parents=True,exist_ok=True)
    source=(RUNTIME/'node/node_modules').resolve()
    # Windows managed roots can deny junction creation. Use the same read-only
    # loader binding as CPU/step1, without importing repository dependencies.
    assert (source/'@oai/artifact-tool').is_dir()
    os.environ['ARTIFACT_TOOL_DOCS']=str(source/'@oai/artifact-tool/docs/spreadsheets')

def publish(key,mode):
    name=NAMES[key]
    tabs=tables(key)
    print(key,len(tabs),'sheets',sum(len(t['header'])*len(t['rows']) for t in tabs),'cells',flush=True)
    plan=TMP/(name+'.json')
    target=ROOT/FOLDERS[key]/(name+'.xlsx')
    sandbox=TMP/name
    sandbox.mkdir(parents=True,exist_ok=True)
    if mode!='check':
        store(plan,dict(output=str(sandbox/target.name),preview=str(sandbox),sheets=tabs))
        if mode=='prepare':return
        command=[RUNTIME/'node/bin/node.exe','--max-old-space-size=6200',ROOT/'scripts/workbooks.mjs',plan,RUNTIME]
        with (sandbox/'export.log').open('w',encoding='utf8') as f:
            result=subprocess.run(command,stdout=f,stderr=subprocess.STDOUT)
        if result.returncode and result.returncode!=3221226505:
            print((sandbox/'export.log').read_text(encoding='utf8')[-1200:])
            result.check_returncode()
        if result.returncode:verify(sandbox/target.name,tabs)
        pics=[ImageOps.contain(Image.open(sandbox/f'{i:02d}.png').convert('RGB'),(920,180)) for i in range(1,len(tabs)+1)]
        board=Image.new('RGB',(920,sum(im.height+10 for im in pics)),'#e1eaf1')
        y=0
        for im in pics:
            board.paste(im,(0,y))
            y+=im.height+10
        board.save(TMP/(name+'_review.png'))
    candidate=target if mode=='check' else sandbox/target.name
    check_tools(candidate,tabs,sandbox,mode!='check')
    receipt=verify(candidate,tabs)
    if mode!='check':os.replace(candidate,target)
    receipt['file']=target.relative_to(ROOT).as_posix()
    store(TMP/(key+'_check.json'),receipt)
    print('Verified',name,receipt['checked_values'],receipt['checked_blanks'],flush=True)

def collect():
    items=[]
    for key in FOLDERS:
        path=TMP/(key+'_check.json')
        if not path.exists():return
        data=json.loads(path.read_text(encoding='utf8'))
        assert sha(ROOT/data['file'])==data['sha256']
        items.append(data)
    store(RECEIPT,dict(status='passed',method='Artifact Tool export, rendered sheet ranges, saved OOXML cell checks against typed CSV and Parquet views, original headers with units, row count, filters, panes, style and formula scans. Static research views.',
                       n_workbooks=len(items),n_sheets=sum(len(w['sheets']) for w in items),
                       checked_values=sum(w['checked_values'] for w in items),
                       checked_blanks=sum(w['checked_blanks'] for w in items),
                       sample_selection={'A':'First planned middle case_id for each family. Intervals starting in the first 5 s. Raw timestamp and channel fields retained alongside reconstructed values.',
                                         'D':'All registered window IDs for diagnostic details. All planned middle windows at every paired scale for profiles.',
                                         'registry':'04_temporal_analysis/representative_case_registry.csv',
                                         'registry_sha256':sha(ROOT/FOLDERS['D']/'representative_case_registry.csv')},
                       scope='Static review copies. Source table values and headers checked including blanks. Data rows begin at 6. The final sheet of each workbook reports display dimensions, source dimensions and SHA256. High-frequency full tables remain external.',
                       workbooks=items))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['build','check','prepare','collect'])
    parser.add_argument('keys',nargs='*')
    args=parser.parse_args()
    if args.mode=='build':setup()
    if args.mode!='collect':
        for key in args.keys or FOLDERS:publish(key,args.mode)
    if args.mode in ('build','check','collect'):collect()
