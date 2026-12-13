"""T0–T1: rebuild each observation from frozen metadata, validate identities, then issue the measurement gate."""
import hashlib
import json
from datetime import datetime
import numpy as np
import pandas as pd
from history import ROOT, REPO, REP, REF, read, save, sha, git

DATA = ROOT / '01_data'
PROTOCOL = ROOT / '00_protocol'
UP = REPO / 'step8_exp_1/01_data'
SPLIT = REPO / 'step8/03_splits'
TOL = dict(rtol=1e-8, atol=1e-6)
REV = 'fea6cb99d037d11f86f9c45a6991b9e5764f4529'
BENCH = 'c1d6557fbf7c7c495749b0fcf649f71774eabde9'
PROCESS = 'aaf4d45b8289d96c56c0fb1ebf86dd4d57fac66c'
IDENTITY = 'task model_id gpu_model num_gpus max_num_seqs tensor_parallel expert_parallel data_parallel seed num_request_repeats'.split()
EXTRA = 'nickname architecture weight_precision total_params_billions activated_params_billions is_stable unstable_reason results_path'.split()
KEYS = 'run_id paper_row_id model_id split fold scan_group_id'.split()


def csv(df, name):
    df.to_csv(DATA / name, index=False, encoding='utf-8-sig')


def setup():
    versions = read(REPO/'step8_exp_1/00_protocol/source_versions.json')
    manifest = read(REPO/'step1/analysis/source_manifest.json')
    cpu_source = read(REPO/'step2/data/official_source/source_receipt.json')
    source = read(DATA/'source_manifest.json')['files']
    assert manifest['sha256'] == sha(REPO / manifest['local_file'])
    assert versions['revision'] == manifest['dataset_revision'] == REV
    assert versions['benchmark']['commit'] == cpu_source['benchmark_commit'] == BENCH
    assert git('-C','step3/data/benchmark-git','rev-parse','HEAD').decode().strip() == BENCH
    assert hashlib.sha256(git('-C','step3/data/benchmark-git','show',BENCH+':mlenergy/benchmark/llm/benchmark.py')).hexdigest() == cpu_source['benchmark_files']['benchmark.py']
    assert cpu_source['zeus_version'] == '0.13.1'
    for file, digest in cpu_source['zeus_files'].items():
        assert sha(REPO/'step2/data/zeus-0.13.1'/file) == digest
    rec = PROTOCOL/'runs.py.txt'
    assert PROCESS in versions['data_processing']['source']
    assert git('hash-object','--no-filters',str(rec)).decode().strip() == versions['data_processing']['git_blob']
    assert all(x['previous_hash_match'] is not False and x['snapshot_comparison'] != 'different' for x in source.values())
    for file, item in source.items():
        if item['source'] == 'local':
            assert sha(REPO/file) == item['sha256'], file
    versions.update(local_head=read(REP/'history_before.json')['head'], reference_commit=REF,
                    reference_comparison=pd.Series([x['snapshot_comparison'] for x in source.values()]).value_counts().to_dict(),
                    prior_overlap_verified=sum(x['previous_hash_match'] is True for x in source.values()),
                    host_runtime_zeus='unknown; lock file version 0.13.1', zeus_sha256=cpu_source['zeus_files'],
                    source_manifest='../01_data/source_manifest.json', research_task_sha256=sha(PROTOCOL/'Codex_CPU_step1_研究任务书.md'),
                    supplemental_read=dict(path='00_protocol/runs.py.txt',bytes=rec.stat().st_size,sha256=sha(rec),
                         url=f'https://raw.githubusercontent.com/ml-energy/data/{PROCESS}/mlenergy/data/records/runs.py',
                         reason='本机缺少对应源码对象。核对正式稳定筛选、功率、Q、Q_tok 和 Git blob。仅此单个文本源码，未导入外部样本。'))
    versions.pop('prior_study',None)
    versions.pop('raw_and_history_hashes',None)
    versions['metadata']='step2/analysis/result_metadata_manifest.json'
    versions['benchmark']['local_git']='step3/data/benchmark-git'
    save(PROTOCOL/'source_versions.json',versions)
    save(PROTOCOL/'measurement_contract.json',dict(
         branch='proxy_only only if local measurement, same ID, same window and visible device cardinality match',
         label='P_proxy_W = (steady_zone0_J + steady_zone2_J) / steady_duration_s',
         gpu='P_GPU_W = sum(steady_state_measurement.gpu_energy.values()) / steady_state_measurement.time',
         coordinate='P_GPU_W / num_gpus is an aggregate normalization only',
         proxy_to_gpu='P_proxy_W / P_GPU_W',proxy_share='P_proxy_W / (P_proxy_W + P_GPU_W)',
         independent_windows=['steady_state_measurement','entire_benchmark_measurement'],
         units={'energy':'J','duration':'s','power':'W','ratios':'fraction'}, tolerance_power_W=TOL,
         timestamps='timeline excluded at source. Absolute start/end unobserved; use separate Measurement.time.',
         failure_policy='fail closed on fingerprint/identity drift; keep absent channels null. Nonfinite/negative energy or nonpositive duration invalid. Zero is recorded, zero GPU denominator unsupported.',
         verified_criterion='host-linked topology, domain names, full coverage & no overlap; none in frozen evidence',
         restrictions=['no zone 1 in proxy','no addition of DRAM','no host total or idle estimates','no GPU predictions']))
    return manifest


def window(measurement, name, n_gpus):
    t = measurement['time']
    gpu = measurement['gpu_energy'] or {}
    cpu = measurement['cpu_energy'] or {}
    dram = measurement['dram_energy'] or {}
    valid_time = np.isfinite(t) and t > 0
    def power(energy):
        return energy/t if valid_time and np.isfinite(energy) and energy >= 0 else np.nan
    def valid(domain):
        return bool(domain) and all(np.isfinite(v) and v >= 0 for v in domain.values())
    gpu_ok = valid_time and set(gpu) == set(map(str,range(n_gpus))) and valid(gpu) and sum(gpu.values()) > 0
    pair_ok = gpu_ok and valid(cpu) and valid(dram) and set(cpu) == {'0','1','2'} and set(dram) == {'0','2'}
    raw = dict(duration_s=t, start_unix_s=np.nan, end_unix_s=np.nan,
               gpu_energy_by_index_J=json.dumps(gpu,separators=(',',':')), gpu_J=sum(gpu.values()) if gpu else np.nan,
               P_GPU_W=power(sum(gpu.values())) if gpu_ok else np.nan, gpu_valid=bool(gpu_ok),
               cpu_keys='|'.join(cpu) or None, dram_keys='|'.join(dram) or None,
               paired=bool(pair_ok), zero_energy_channels=','.join(f'{label}{k}' for label,domain in
               [('gpu',gpu),('zone',cpu),('dram',dram)] for k,v in domain.items() if v==0) or None)
    for base, domain, keys in [('zone',cpu,'012'),('dram',dram,'02')]:
        for key in keys:
            val = domain.get(key, np.nan)
            raw[f'{base}{key}_J'] = val
            raw[f'{base}{key}_W'] = power(val)
    for label, channel in [('three_zone_diag',cpu), ('dram_diag',dram)]:
        raw[label+'_J'] = sum(channel.values()) if valid(channel) else np.nan
        raw[label+'_W'] = power(raw[label+'_J'])
    raw['proxy_J'] = cpu['0']+cpu['2'] if pair_ok else np.nan
    raw['P_proxy_W'] = power(raw['proxy_J'])
    return {f'{name}_{k}':v for k,v in raw.items()}


def align(base, other, key, fields):
    assert base[key].is_unique and other[key].is_unique and set(base[key]) == set(other[key]), key
    target = other.set_index(key).loc[base[key]].reset_index()
    for f in fields:
        a,b = base[f].reset_index(drop=True),target[f]
        if pd.api.types.is_numeric_dtype(a):
            np.testing.assert_allclose(a,b,equal_nan=True,**TOL,err_msg=f)
        else:
            pd.testing.assert_series_equal(a,b,check_dtype=False,check_names=False)
    return target


def build(manifest):
    raw = pd.read_parquet(REPO/manifest['local_file'])
    text = raw.loc[raw.task.isin(manifest['parquet_metadata']['scope_filter'])].copy()
    text['raw_row_index_0based'] = text.index
    exp = pd.read_parquet(UP/'run_master.parquet')
    assert exp.dataset_revision.eq(REV).all()
    master = exp[KEYS[1:2]+['run_key','split','scan_group_id','raw_row_index_0based']+IDENTITY+EXTRA+
        'diag_model_family comparison_quality quality_reason same_C_raw_records same_C_stable_records within_group_C_order Q Q_tok metadata_path metadata_sha256'.split()].copy()
    master.insert(0,'run_id',master.run_key.map(lambda s:hashlib.sha256(s.encode()).hexdigest()[:16]))
    assert master.run_id.is_unique and master.run_key.is_unique and master.metadata_path.is_unique
    base = align(master,text,'results_path',IDENTITY+['raw_row_index_0based','is_stable','architecture','weight_precision'])
    master['dataset_revision']=REV
    step2 = align(master,pd.read_parquet(REPO/'step2/analysis/cpu_dram_run_audit.parquet'),'results_path',
                  ['model_id','task','gpu_model','num_gpus','is_stable'])
    step3 = align(master,pd.read_parquet(REPO/'step3/analysis/master_feature_table.parquet').rename(
        columns={'diag_model_id':'model_id','prov_results_path':'results_path'}),'run_key',['model_id','results_path'])
    membership = pd.read_csv(UP/'run_group_membership.csv')
    align(master,membership,'run_key',['model_id','paper_row_id','scan_group_id','metadata_path','num_request_repeats','Q','Q_tok','split'])
    groups = pd.read_csv(UP/'scan_group_manifest.csv')
    groupkey = [k for k in IDENTITY if k not in ('max_num_seqs','num_request_repeats')]+['weight_precision']
    align(master[['scan_group_id']+groupkey].drop_duplicates(),groups,'scan_group_id',groupkey)
    assert groups.independent_config_differences.isna().all()
    cfg = pd.read_csv(UP/'within_group_config_audit.csv')
    varying = set(cfg.loc[cfg.distinct_nonmissing>1,'field'])
    assert varying <= {'avg_output_len','meta_num_prompts','num_request_repeats','steady_state_duration_seconds'}
    stable=master[master.is_stable]
    historical=align(stable,pd.read_parquet(REPO/'step8/01_data/02_master/paper_master_all_features.parquet').rename(
        columns={'diag_model_id':'model_id','prov_results_path':'results_path'}),'run_key',['model_id','paper_row_id','split','results_path'])
    stable_exp=align(stable,pd.read_parquet(UP/'stable_run_master.parquet'),'run_key',['paper_row_id','split','results_path'])
    align(stable,pd.read_csv(SPLIT/'development_confirmatory_split.csv').rename(columns={'diag_model_id':'model_id'}),
          'run_key',['model_id','paper_row_id','split'])
    split_map={model:n for n in ('development','confirmatory') for model in read(SPLIT/(n+'_models.json'))}
    assert len(split_map)==sum(len(read(SPLIT/(n+'_models.json'))) for n in ('development','confirmatory'))
    assert stable.model_id.map(split_map).eq(stable.split).all()
    master['model_partition'] = master.model_id.map(split_map)
    master['split'] = master.split.fillna('nonstable')
    dev=master[master.split=='development']
    folds = pd.read_csv(SPLIT/'outer_folds/D_e8e47a4514f6fc30.csv').rename(columns={'diag_model_id':'model_id'})
    align(dev,folds,'run_key',['model_id','paper_row_id'])
    assert folds.groupby('model_id').fold.nunique().max()==1
    master['fold']=master.run_key.map(folds.set_index('run_key').fold).astype('Int64')
    item=read(REPO/'step2/analysis/result_metadata_manifest.json')
    assert item['dataset_revision']==REV and not item['failures']
    headers=align(master,pd.DataFrame(item['records']).rename(columns={'local_path':'metadata_path'}),'run_key',
                  ['results_path','metadata_path','metadata_sha256'])
    observations=[]
    raw_fields=set()
    for row in master.itertuples(index=False):
        f=REPO/row.metadata_path
        assert sha(f)==row.metadata_sha256
        obj=read(f)
        raw_fields.update(obj)
        assert json.loads(row.run_key)=={k:getattr(row,k) for k in IDENTITY}
        for k in ('model_id','seed','num_gpus','gpu_model','max_num_seqs','num_request_repeats'):
            if k in obj:
                assert obj[k]==getattr(row,k), (row.run_id,k)
        rec={'date':obj['date'],'request_rate':str(obj['request_rate']),'num_prompts':obj['num_prompts']}
        for w,field in [('steady','steady_state_measurement'),('entire','entire_benchmark_measurement')]:
            rec.update(window(obj[field],w,row.num_gpus))
        assert rec['steady_gpu_valid'] and rec['entire_gpu_valid']
        assert rec['steady_duration_s']==obj['steady_state_duration'] and rec['steady_gpu_J']==obj['steady_state_energy']
        assert rec['entire_duration_s']>=rec['steady_duration_s']
        qt=obj['steady_state_energy']/obj['steady_state_energy_per_token']/obj['steady_state_duration']
        q=qt/(obj['total_output_tokens']/obj['completed'])
        rec['Q_error']=abs(row.Q-q)
        rec['Q_tok_error']=abs(row.Q_tok-qt)
        observations.append(rec)
    master = pd.concat([master.reset_index(drop=True),pd.DataFrame(observations)],axis=1)
    assert master.date.eq(step2.date).all()
    for name in ['date_day','experiment_batch','collection_session']:
        master[name]=step2[name].values
    for window_name in ['steady','entire']:
        for field,old in [('duration_s','duration_s'),('three_zone_diag_J','cpu_energy_j'),
                          ('dram_diag_J','dram_energy_j'),('proxy_J','cpu_energy_with_dram_zone_j'),('zone1_J','cpu_energy_without_dram_zone_j')]:
            np.testing.assert_allclose(master[f'{window_name}_{field}'],step2[f'{window_name}_{old}'], **TOL, equal_nan=True)
    master.rename(columns={'steady_P_GPU_W':'P_GPU_W','steady_P_proxy_W':'P_proxy_W'},inplace=True)
    master['frozen_P_step8_W']=master.run_key.map(historical.set_index('run_key').P_total)
    master['frozen_P_exp_W']=exp.P.to_numpy()
    power=master.P_GPU_W
    refs=[base.avg_power_watts,base.steady_state_energy_joules/base.steady_state_duration_seconds,
          exp.P,exp.avg_power_watts,step3.y_gpu_avg_power_watts,master.frozen_P_step8_W.fillna(power),
          master.run_key.map(stable_exp.set_index('run_key').P).fillna(power)]
    master['max_gpu_diff_W']=np.max(np.abs(np.array(refs)-power.to_numpy()),axis=0)
    master['gpu_agreement']=np.all(np.isclose(np.array(refs),power.to_numpy(),**TOL),axis=0)
    assert master[['Q_error','Q_tok_error']].max().max()<1e-8
    assert master.frozen_P_step8_W.notna().equals(master.is_stable)
    master['P_per_GPU_W']=power/master.num_gpus
    master['proxy_to_gpu']=master.P_proxy_W/power
    master['proxy_share']=master.P_proxy_W/(power+master.P_proxy_W)
    paired=master.steady_paired & master.gpu_agreement & master.gpu_model.eq('H100')
    master['eligible_proxy']=paired & master.is_stable
    master['supplemental_proxy']=paired & ~master.is_stable
    master['eligible_verified']=False
    master['label_status']=np.where(paired,'proxy_only','missing_or_invalid')
    master['zone1_status']=np.where(master.steady_zone1_J.notna(),'unresolved','missing_or_invalid')
    master['dram_status']=np.where(master.steady_dram0_J.notna(),'recorded_scope_unresolved','missing_or_invalid')
    master['exclusion_reason']=np.select([~master.gpu_agreement,master.steady_cpu_keys.isna(),~paired,~master.is_stable],
        ['GPU_mismatch','missing_cpu_dram','measurement_invalid','nonstable:'+master.quality_reason],default='included_proxy_only')
    master['host_evidence']='benchmark_local_visible_devices'
    master['timestamp_status']='not_in_lightweight_header'
    for key in ['host_id','cpu_model','socket_count','numa_topology','chassis','runtime_zeus_version']:
        master[key]='unknown'
    master['evidence_ids']=np.where(paired,'E01 E02 E03 E04 E05 E06 E07 E08 E09 E10 E11','E01 E02 E03 E07 E10 E11')
    save(DATA/'metadata_schema_check.json',dict(raw_rows=len(raw),text_rows=len(text),n_independent_metadata=len(headers),
        header_field_union=sorted(raw_fields),comparison_fields_checked=sorted(cfg.field.unique()),
        fields_varying_in_any_group=sorted(varying),source_coverage='frozen lightweight headers only',
        start_end_timeline_retained=False,identity_source='10-field run_key, results_path, metadata_sha256, stable paper_row_id'))
    return master


def evidence():
    zeus='step2/data/zeus-0.13.1/zeus/'
    bench='step2/data/official_source/benchmark.py'
    rows=[
        ('E01','GPU/CPU/DRAM','all',bench,'820,864–865,910–929,1000–1006',BENCH,
         '同一 ZeusMonitor，steady_state 与 entire_benchmark 各自 asdict，绝对时间在 timeline。','verified','仅同一逻辑窗口，sync_execution=False。'),
        ('E02','GPU/host','all',bench,'1176–1190,1234–1260,1273–1287',BENCH,
         '按 CUDA_VISIBLE_DEVICES 核对数量、传同一列表启动本机 vLLM，使用回环地址。','verified','按程序和逐行可见设备核对，缺少设备序列号、主机身份与独占证据。'),
        ('E03','CPU/GPU indices','all',zeus+'monitor/energy.py','189–219,285–310,367–389,425–430','0.13.1',
         '默认 range(len(...))；读数逐域进行，mJ 除 1000 后求差，Measurement.time 为秒。','verified','权限不足或初始化失败可为空，逐运行实际版本未知。'),
        ('E04','zone 0','H100',zeus+'device/cpu/rapl.py','186–189,241–260,353–376','0.13.1',
         '排序顶层路径后建立对象列表；zone 0 对应的测量也有 dram 子区记录。','proxy_only','无该主机顶层 name、目录快照和 socket 对照。'),
        ('E05','zone 2','H100',zeus+'device/cpu/rapl.py','186–189,241–260,353–376','0.13.1',
         '索引 2 的顶层读数独立有值，DRAM 同索引可见。程序按子区名 dram 识别。','proxy_only','同索引存在子区无法证明顶层物理覆盖或与 0 非重叠。'),
        ('E06','zone 1','H100','step3/reports/rapl_zone_identity_check.md','1–21','Step 3',
         '无直接 RAPL 域名证据。当前逐行复查仍无索引 1 的 DRAM 值。','unresolved','量级异常仅作诊断，不能命名为 psys 或交流输入。'),
        ('E07','CPU/DRAM devices','all','step2/analysis/result_metadata_manifest.json','records[*].local_path → JSON line 1',REV,
         '核实两个 Measurement 的键集、单位来源、数值、文件哈希与设备数；B200 两域为空。','verified','采集日与 GPU 型号混杂，无法确定缺失原因。'),
        ('E08','DRAM 0/2','H100',zeus+'device/cpu/rapl.py','241–260,309–329','0.13.1',
         'dram 读取或 zeusd 对应字段，在账本单独保存。','unresolved','物理覆盖与 package 重叠关系未知，不另加。'),
        ('E09','energy counters','H100',zeus+'device/cpu/rapl.py','109–126,206–222,310–329','0.13.1',
         '直接路径轮询计数器回绕并补偿，µJ 转 mJ；守护进程路径另取 µJ。','verified','实际后端、漏计与回绕日志不可见。'),
        ('E10','P_GPU/Q','all','00_protocol/runs.py.txt','308–402,458–490,555–560',PROCESS,
         '重算 GPU 聚合能量/秒和估计请求速率，按公布稳定资格分组。','verified','Q 的输出长度是全程平均，未测外部到达率。'),
        ('E11','host/runtime','all','step2/data/official_source/uv.lock','4082–4083','benchmark lock',
         '锁文件给出 Zeus 0.13.1。原始轻量头无 hostname、拓扑、RAPL name、逐次版本或独立节点功率。','unresolved','需采集时的主机和进程清单。')]
    return pd.DataFrame(rows,columns=['evidence_id','domain','scope','source','lines','version','evidence','decision','limit'])


def dictionary(df):
    notes={'run_id':'SHA-256(run_key) 前16位，已核无碰撞','run_key':'上游十字段组合身份，含请求重复次数',
           'fold':'原全域开发外折投影，其他留空','split':'历史归属，非稳定单列','model_partition':'具体模型历史分区，含非稳定记录',
           'proxy_share':'代理/(代理+GPU)，无整机分母','proxy_to_gpu':'代理/GPU，可大于 1',
           'Q':'稳态输出 token/s 除全程平均输出长度，估计 req/s','Q_tok':'稳态输出 token/s',
           'P_proxy_W':'同窗顶层区 (0+2) 能量除时长，仅 proxy_only','P_GPU_W':'可见 GPU 稳态能量合计除时长',
           'P_per_GPU_W':'GPU 聚合平均功率/配置卡数','eligible_proxy':'稳定且区 0+2 同窗合规',
           'supplemental_proxy':'仅非稳定补充描述','eligible_verified':'完整 CPU package 身份无直接证据',
           'comparison_quality':'仅已记录字段可比，运行时生效设置不完整','raw_row_index_0based':'原始 1138 行表中的零基位置，仅供追溯',
           'max_num_seqs':'并发上限 C','num_request_repeats':'基准请求集重复次数','max_gpu_diff_W':'逐运行各 GPU 冻结来源最大绝对差',
           'date':'运行元数据日期原值，非测量窗口时间戳','Q_error':'Q 复算绝对差','Q_tok_error':'Q_tok 复算绝对差'}
    rows=[]
    for col in df:
        unit=next((u for u in ['J','W','s'] if col.endswith('_'+u)), '')
        unit={'proxy_to_gpu':'fraction','proxy_share':'fraction','Q':'req/s','Q_tok':'token/s'}.get(col,unit)
        note=notes.get(col,col.replace('_',' '))
        if col.startswith(('steady_','entire_')):
            note=('稳态' if col.startswith('steady_') else '全程')+'窗口 · '+col.split('_',1)[1]
            if 'unix' in col:
                note+=' 轻量头未保留，缺失'
            if 'zone' in col or 'dram' in col:
                note+=' 仅原域诊断'
        origin='derived / audit.py'
        if col in IDENTITY+EXTRA:
            origin='step1/data/runs/llm.parquet'
        elif col.startswith(('steady_','entire_')) or col in ['date','num_prompts','P_GPU_W','P_proxy_W']:
            origin='step2/data/result_metadata/<sha>.json → Measurement'
        elif col in ['split','fold','paper_row_id','model_partition']:
            origin='step8/03_splits'
        elif col in ['scan_group_id','comparison_quality','Q','Q_tok','run_key','metadata_path','metadata_sha256']:
            origin='step8_exp_1/01_data/run_master.parquet'
        rows.append((col,str(df[col].dtype),unit,df[col].notna().sum(),origin,note))
    return pd.DataFrame(rows,columns=['field','dtype','unit','n_observed','source','definition'])


def publish(m):
    ev=evidence()
    csv(ev,'zone_evidence_matrix.csv')
    csv(dictionary(m),'field_dictionary.csv')
    m.to_parquet(DATA/'paired_run_master.parquet',index=False)
    audit=m[KEYS+['run_key','results_path','metadata_path','metadata_sha256','gpu_agreement','max_gpu_diff_W','Q_error','Q_tok_error',
                  'steady_gpu_valid','entire_gpu_valid','steady_paired','entire_paired','exclusion_reason']].copy()
    audit['identity_1to1']=True
    audit['source_sha256_match']=True
    csv(audit,'run_identity_audit.csv')
    csv(m[KEYS+['max_num_seqs','num_request_repeats','same_C_raw_records','same_C_stable_records','comparison_quality','is_stable','eligible_proxy']],'scan_group_membership.csv')
    csv(m.loc[~m.eligible_proxy,KEYS+['gpu_model','is_stable','quality_reason','exclusion_reason','supplemental_proxy']],'exclusions.csv')
    coverage=[]
    cohorts={'all':m,'recorded':m[m.steady_cpu_keys.notna()],'stable':m[m.is_stable],'nonstable':m[~m.is_stable],
             'proxy_only_stable':m[m.eligible_proxy],'proxy_only_nonstable':m[m.supplemental_proxy],
             'missing_or_invalid':m[m.label_status.eq('missing_or_invalid')]}
    for cohort,sample in cohorts.items():
        if cohort.startswith(('proxy_only','missing')):
            sample.to_parquet(DATA/'analysis_cohorts'/f'{cohort}.parquet',index=False)
        for key in ['all','gpu_model','split','task','num_gpus','quality_reason','date_day','model_id']:
            for value,g in ([('all',sample)] if key=='all' else sample.groupby(key)):
                coverage.append([cohort,key,value,len(g),g.model_id.nunique(),g.scan_group_id.nunique(),g.num_gpus.nunique(),
                    g.task.nunique(),g.steady_cpu_keys.notna().sum(),g.steady_dram_keys.notna().sum(),
                    g.eligible_proxy.sum(),g.supplemental_proxy.sum(),g.eligible_verified.sum(),g.host_id.ne('unknown').sum()])
    cov=pd.DataFrame(coverage,columns='cohort dimension category n_runs n_models n_scan_groups n_GPU_counts n_tasks n_cpu n_dram n_main_proxy n_supplemental n_verified n_known_hosts'.split())
    csv(cov,'coverage_summary.csv')
    sample=cohorts['proxy_only_stable']
    assert sample.gpu_agreement.all() and sample.run_id.is_unique
    assert set(m.query("gpu_model=='H100'").date_day).isdisjoint(m.query("gpu_model=='B200'").date_day)
    gate=dict(verified_cpu_status='unresolved',proxy_status='proxy_only',branch='P',n_verified=0,
        identity='local top-level RAPL observations at indices 0 and 2; package scope unknown',
        eligible_run_ids=sample.run_id.tolist(),excluded_run_ids=m.loc[~m.eligible_proxy,'run_id'].tolist(),
        supplemental_run_ids=m.loc[m.supplemental_proxy,'run_id'].tolist(),verified_run_ids=[],
        evidence_ids=ev.evidence_id.tolist(),allowed_claims=['same-window local observed proxy','conditional exploration on stable H100'],
        forbidden_claims=['physical CPU package','zone 1 = psys','node total or residual','external arrival rate','ex ante performance','causal inference'],
        data_sha256=sha(DATA/'paired_run_master.parquet'),evidence_sha256=sha(DATA/'zone_evidence_matrix.csv'))
    gate_file=DATA/'measurement_gate.json'
    if gate_file.exists():
        assert read(gate_file)==gate, 'Frozen gate differs from recomputation'
    else:
        save(gate_file,gate)
    save(DATA/'analysis_cohorts/verified_status.json',dict(status='not_applicable',n=0,reason='unresolved domain identity'))
    print(cov.query("dimension=='all' or (dimension=='split' and cohort=='proxy_only_stable')").to_string(index=False))
    print('Max discrepancy W',m.max_gpu_diff_W.max())


if __name__=='__main__':
    publish(build(setup()))
