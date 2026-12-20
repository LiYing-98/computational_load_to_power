"""Read-only upstream revision & channel checks. All outputs confined to Node/step5."""
from common5 import R,REPO,read,save,out,sha,pct,groups
from collections import Counter,defaultdict
from datetime import datetime
from itertools import pairwise
from statistics import mean,median
import csv,io,difflib,sys,hashlib,json,re,zipfile,tempfile,shutil,subprocess

S4=R.parent/'step4'
S3=R.parent/'step3'
S1=R.parent/'step1'
C3=REPO/'CPU/step3'
PUB=S4/'.runtime/upload_revision_review4'
LIVE=PUB/'readback/Node/step4'
RAW=S1/'01_sources/raw'
J4=S4/'.runtime/newpairs/greenlab-model-compression/experiments/llm_quantization_main_360_v3'
T=defaultdict(list)

def obj(path):
    return json.loads(path.read_bytes())

def idx(path,key):
    rows=read(path)
    d={r[key]:r for r in rows}
    assert len(rows)==len(d) and '' not in d
    return d

def pin(path):
    digest=sha(path)
    T['cache_inputs'].append(dict(path=path.relative_to(REPO).as_posix(),bytes=path.stat().st_size,sha256=digest))
    return digest

def versions():
    proof=obj(PUB/'uploaded.json')
    assert proof['status']=='PASS' and proof['commit']=='7a64c16139b898626eb968389ebf6a15447ea98e'
    published=LIVE/'reproducibility/public_manifest.csv'
    assert sha(published)==proof['manifest_sha256']
    public=idx(published,'path')
    base=idx(S4/'revision/baseline/files.csv','path')
    local=idx(S4/'reproducibility/public_manifest.csv','path')
    diffs=[]
    for name,item in public.items():
        p=LIVE/name
        assert p.resolve().is_relative_to(LIVE.resolve()) and sha(p)==item['sha256']
        if name not in local or sha(S4/name)!=item['sha256']:
            diffs.append(name)
    assert len(public)==proof['reviewed_manifest_files']
    check={r['path']:r for r in obj(R/'audit/check_inputs.json')['upstream']}
    files=idx('inputs/reference_inputs.csv','path')
    assert set(files)==set(check)
    mixed=R/'.runtime/mixed_public.md'
    text=lambda f:f.read_text('utf-8-sig').splitlines()
    revision=list(difflib.ndiff(text(mixed),text(S3/'reports/mixed.md')))
    removed=[s[2:]for s in revision if s.startswith('- ')]
    added=[s[2:]for s in revision if s.startswith('+ ')]
    assert len(removed)==len(added)==2
    assert removed[0].replace('原研究只读','只读')==added[0][added[0].index('只读'):]
    assert removed[1].replace('逐秒结果（仅留本地）','逐秒结果')==added[1].replace('[逐秒结果](../audit/mixed_seconds.csv)','逐秒结果')
    reasons={'reports/mixed.md':'仅复现说明、依赖及本地逐秒表链接差异，敏感性与数表哈希另核',
        'decision.md':'采用修订决策说明，专项复核后处理',
        'report.md':'采用修订报告，口径与调档数值依明细重算',
        'results/step5_interface.csv':'逐列投影回旧版，仅 J4 单位例外。参考行去重',
        'results/field_dictionary.csv':'逐列检查覆盖，采用 one_channel 等限定',
        'parameters/approved.csv':'复核审核范围，限 IJAVA_0 原机',
        'kestrel/joint_metrics.csv':'按唯一配对重算分位数'}
    for name,record in files.items():
        part=name.split('/',2)[-1]
        state=check[name]['status']
        expected=record['sha256']
        current=sha(REPO/name)
        assert proof['parent']==record['public_snapshot'] and expected==check[name]['expected']
        assert check[name]['observed']==current
        previous=now=''
        if name.startswith('Node/step4/'):
            previous=base[part]['public_sha256']
            now=public[part]['sha256']
            assert previous==expected and current==local[part]['sha256']==now
        elif state=='changed':
            assert part=='reports/mixed.md'
            previous=sha(mixed)
            assert previous==expected
        T['versions'].append(dict(path=name,status=state,reference_sha256=expected,
             reference_crosscheck_sha256=previous,local_sha256=current,uploaded_revision_sha256=now,
             decision=reasons[part] if state=='changed' else '按冻结本地文件',changed=expected!=current))
    assert sum(r['changed']for r in T['versions'])==len(reasons)==7
    def run(path,cwd):
        p=subprocess.run([sys.executable,'-B','-X','utf8',path],cwd=cwd,capture_output=True,encoding='utf8')
        if p.returncode:
            raise RuntimeError(p.stderr)
        return p.stdout.strip()
    result=json.loads(run('reproducibility/review.py',S4))
    assert result==proof['readback_verified']==obj(S4/'reproducibility/public_check.json')
    save('history/review4.json',result)
    # Only two writing tests are executed. Both use copies of the verified source under step5.
    needed=['lookup.py','tests/test_b1.py','tests/test_b2.py','src/common4.py','src/approval4.py',
            'src/ledger4.py','src/interface4.py','scope/targets_v1.csv','approval/reviews.csv',
            'idle/target_map.csv','parameters/coverage.csv','parameters/coverage_counts.csv',
            'evidence/search.csv','evidence/sources.csv','evidence/hosts.csv','evidence/windows.csv',
            'evidence/socket_readings.csv','evidence/pairs.csv']
    with tempfile.TemporaryDirectory(dir=R/'.runtime',prefix='isolated4_') as name:
        d=R/'.runtime'/name
        assert d.resolve().is_relative_to((R/'.runtime').resolve())
        for path in needed:
            assert sha(S4/path)==public[path]['sha256']
            (d/path).parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(S4/path,d/path)
        (d/'revision').mkdir()
        for test,output in [('test_b1','b1_regression'),('test_b2','b2_results')]:
            message=run('tests/'+test+'.py',d)
            ref='revision/'+output+'.csv'
            rows=read(d/ref)
            assert rows==read(S4/ref)
            for item in rows:
                assert item['passed']=='True' and json.loads(item['actual'])==json.loads(item['expected'])
                T['revision_replay'].append(dict(test=item.get('test',item.get('id')),expected=item['expected'],
                    actual=item['actual'],passed=True,script='Node/step4/tests/'+test+'.py',script_sha256=sha(d/('tests/'+test+'.py')),
                    matches_historical_output=True))
    result=dict(commit=proof['commit'],parent=proof['parent'],historical_upload_receipt=sha(PUB/'uploaded.json'),
        published_manifest_sha256=sha(published),readback_content_verified=len(public),local_public_variant_paths=diffs,
        exact_inputs=sum(not r['changed']for r in T['versions']),changed_inputs=sum(r['changed']for r in T['versions']),
        review4_recomputed=True,isolated_regressions=len(T['revision_replay']),
        local_scope='仅留存回读件。未请求远端当前状态。')
    save('history/receipt.json',result)
    print(result,flush=True)


def junction():
    before=idx(S3/'results/step4_interface.csv','reference_id')
    supporting=idx(S3/'parameters/non_gpu.csv','reference_id')
    assert len(before)==67 and before.keys()==supporting.keys()
    for key,row in supporting.items():
        assert all(before[key][k]==v for k,v in row.items())
    assert 'reference_id' in (S3/'results/README.md').read_text('utf8')
    state=idx(S4/'evidence/windows.csv','window_id')
    pairs=idx(S4/'evidence/pairs.csv','pair_id')
    now=idx(S4/'results/step5_interface.csv','row_id')
    fields=idx(S4/'results/field_dictionary.csv','field')
    assert set(next(iter(now.values())))==fields.keys()
    baseline=obj(S4/'revision/baseline/interface.json')
    projected=[[('W/台' if row['source_id']=='J4' and k=='unit' else row[k])for k in baseline['fields']]for row in now.values()]
    assert hashlib.sha256(json.dumps(sorted(projected),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()==baseline['sorted_rows_sha256']
    seen=set()
    for name,r in now.items():
        typ=r['row_type']
        ref=r['reference_id']
        wid=r['cpu_record_id']
        pid=r['pair_id']
        if typ=='upstream':
            assert name=='U_'+ref and not pid
            x=before[ref]
            for k,v in [('physical_config','physical_config'),('upstream_N_W','N_b_W'),('upstream_G_W','G_b_W'),
                        ('to_state','state'),('source_url','url')]:
                assert r[k]==x[v]
            T['reference_links'].append(dict(reference_id=ref,interface_id=name,linked_window=wid,
                prior_source=x['source_id'],scope=x['scope'],state=x['state'],physical_config=x['physical_config'],
                N_original_W=x['N_b_W'],G_original_W=x['G_b_W'],same_prior_fields=True,
                add_count=0,rule='Step3 字段已在接口内，按 reference_id 只计一次'))
        elif typ=='candidate_pair':
            x=pairs[pid]
            assert name=='P_'+pid and wid==x['to_window_id'] and x['from_window_id'] in state
            assert r['window_ids'].split()==[x['from_window_id'],x['to_window_id']]
        else:
            assert typ=='observation' and name=='W_'+wid and not pid
        if wid:
            assert wid in state and state[wid]['source_id']==r['source_id']
            if not pid:
                assert wid not in seen
                seen.add(wid)
        T['interface_keys'].append(dict(row_id=name,row_type=typ,source_id=r['source_id'],reference_id=ref,
            window_id=wid,pair_id=pid,from_window=pairs[pid]['from_window_id'] if pid else '',
            historical_unit=r['unit'],historical_cpu=r['eligible_cpu'],historical_node=r['eligible_node'],
            historical_residual=r['eligible_residual']))
    assert len(now)==8197 and seen==state.keys() and len(pairs)==3755
    assert {r['reference_id'] for r in T['reference_links']}==before.keys()
    grants=[r for r in now.values() if r['eligible_cpu']=='True']
    assert len(grants)==1 and grants[0]['cpu_record_id']=='IJAVA_0'
    assert not any(r[k]=='True' for r in now.values() for k in ('eligible_node','eligible_residual'))


def counters():
    hist=idx(S4/'results/step5_interface.csv','row_id')
    legacy={r['row_id']:r for r in read(S4/'revision/baseline/j4.csv') if r['path']=='results/step5_interface.csv'}
    assert len(legacy)==15
    for suffix,area in enumerate(['idle_baseline','dry_runs']):
        paths=sorted((J4/area).rglob('energibridge.csv'))
        assert len(paths)==5
        for j,f in enumerate(paths,1):
            digest=pin(f)
            rows=read(f)
            times=[float(r['Time'])/1000 for r in rows]
            energy=[float(r['PACKAGE_ENERGY (J)']) for r in rows]
            assert times[0]==times[1] and all(a<b for a,b in pairwise(times[1:]))
            assert all(a<=b for a,b in pairwise(energy))
            key=f'J4r{j}{suffix}'
            w=hist['W_'+key]
            s=times[-1]-times[1]
            value=(energy[-1]-energy[1])/s
            assert abs(value-float(w['proxy_W']))<1e-6
            T['J4_windows'].append(dict(window_id=key,input_sha256=digest,points=len(rows),skipped_J=energy[1]-energy[0],
                kept_J=energy[-1]-energy[1],effective_s=s,proxy_W=value,historical_W=w['proxy_W'],
                scope='单通道，实装未知',unit=w['unit'],source_path=f.relative_to(J4).as_posix()))
    for key,old in legacy.items():
        r=hist[key]
        assert old['unit']=='W/台' and r['unit']==r['to_unit']=='W/通道' and r['meter_scope_key']=='one_channel'
        assert all(r[k]=='False' for k in ('eligible_cpu','eligible_node','eligible_residual'))
        if r['pair_id']:
            a,b=r['window_ids'].split()
            change=float(hist['W_'+b]['proxy_W'])-float(hist['W_'+a]['proxy_W'])
            assert abs(change-float(r['proxy_delta_W']))<1e-6 and r['from_unit']=='W/通道'
            T['J4_changes'].append(dict(pair_id=r['pair_id'],before=a,after=b,signed_W=change,
                   historical_W=r['proxy_delta_W'],unit=r['unit'],eligible_B=False,eligible_R=False))


def percentiles():
    baseline={(r['mode'],r['method']):r for r in read(S4/'revision/baseline/joint_metrics.csv')}
    current={(r['mode'],r['method']):r for r in read(S4/'kestrel/joint_metrics.csv')}
    obs=idx(S4/'kestrel/windows.csv','window_id')
    models=groups(read(S4/'kestrel/joint_errors.csv'),'mode','model_id')
    assert models.keys()==baseline.keys()==current.keys()
    for key,rows in models.items():
        errs=[]
        seen=set()
        for (pid,),endpoints in groups(rows,'pair').items():
            i,j=pid.split('__')
            assert len(endpoints)==2 and {i,j}=={r['window_id'] for r in endpoints}
            assert not seen.intersection((i,j)) and i!=j
            seen.update([i,j])
            truth=float(obs[j]['cpu_proxy_W'])-float(obs[i]['cpu_proxy_W'])
            assert all(obs[k]['assignment']=='holdout' for k in (i,j))
            pred=float(endpoints[0]['dC22_pred_W'])
            error=pred-truth
            assert all(abs(abs(error)-float(r['dC22_abs_err_W']))<1e-6 for r in endpoints)
            errs.append(abs(error))
            T['pair_errors'].append(dict(mode=key[0],model=key[1],pair=pid,truth_proxy_W=truth,
                                          prediction_W=pred,error_W=error,abs_error_W=abs(error)))
        duplicated=pct([float(r['dC22_abs_err_W'])for r in rows])
        distinct=pct(errs)
        old=float(baseline[key]['dC22_P90_W'])
        revised=float(current[key]['dC22_P90_W'])
        assert abs(duplicated-old)<1e-6 and abs(distinct-revised)<1e-6
        T['p90'].append(dict(mode=key[0],model=key[1],rows=len(rows),pairs=len(errs),
            legacy_P90_W=old,duplicated_P90_W=duplicated,unique_P90_W=distinct,revised_P90_W=revised,
            changed=abs(old-revised)>1e-6,MAE_W=mean(errs)))



def directories():
    from urllib.parse import urlsplit,urlunsplit
    def clean(link):
        if not link.startswith(('https://','http://')):
            return ''
        z=urlsplit(link)
        return urlunsplit((z.scheme,z.hostname,z.path,'',''))
    prior={r['source_id']:r['decision'] for r in read(S1/'01_sources/supplement/prior_recheck.csv')}
    bases={k[0]:' '.join(r['case_id'] for r in v) for k,v in groups(read(R.parent/'step2/analysis_server_bases.csv'),'source_id').items()}
    catalogue=[('Node1',S1/'01_sources/source_registry.csv'),('Node2',R.parent/'step2/source_register.csv'),
               ('CPU3',C3/'01_sources/source_registry.csv'),('Node4',S4/'evidence/sources.csv')]
    for stage,file in catalogue:
        digest=pin(file)
        for key,r in idx(file,'source_id').items():
            actual=''
            if stage=='Node1':
                family=r['name']
                scope=r['scope']
                decision=r['limitation']
            elif stage=='Node2':
                family=r['source_family']
                scope=r['role']
                if r['sha256']:
                    f=R.parent/'step2'/r['file']
                    assert f.resolve().is_relative_to(REPO.resolve()) and sha(f)==r['sha256']
                    actual=r['sha256']
                if key in bases:
                    decision='已有整机核验。Node2 案例 '+bases[key]+'。沿用原适用范围，不重复计入'
                elif scope=='缺件':
                    decision='历史目录缺件。未取得独立三路证据'
                else:
                    decision='硬件、空闲或辅助来源。目录未确认与同机推理同步，不作新增样本'
            elif stage=='CPU3':
                family=r['short_name']
                scope=r['measurement']
                decision=prior.get(key,r['next_evidence'])
            else:
                family=r['family_id']
                scope=r['evidence_type']
                decision=r['notes'] or '按 Step4 主机、原始记录与本期专门复核表判断'
            T['directory'].append(dict(stage=stage,source_id=key,label=family,scope=scope,
                version=r.get('version',''),safe_base_url=clean(r.get('url','')),
                historical_locator=(r.get('locator') or '')[:320],directory=file.relative_to(REPO).as_posix(),
                directory_sha256=digest,asset_hash_checked=actual,decision=decision,duplicate_scope='仅索引，来源数不可当主机数'))


def mlenergy():
    import pyarrow.parquet as pq
    data=REPO/'step1/data/runs/llm.parquet'
    info=obj(REPO/'step1/analysis/source_manifest.json')
    assert pin(data)==info['sha256']
    raw=pq.read_table(data)
    runs={r['results_path']:r for r in raw.to_pylist() if r['task'] in info['parquet_metadata']['scope_filter']}
    m=obj(REPO/'step2/analysis/result_metadata_manifest.json')
    assert not m['raw_timeline_retained'] and not m['prometheus_downloaded']
    assert raw.num_rows==1138 and raw.num_columns==37 and len(runs)==len(m['records'])==694
    assert not [field for field in raw.column_names if re.search('ipmi|rack|pdu|psu|bmc|node_power',field,re.I)]
    for a in m['records']:
        ref=runs.pop(a['results_path'])
        f=REPO/a['local_path']
        assert f.resolve().is_relative_to(REPO.resolve()) and sha(f)==a['metadata_sha256']
        x=obj(f)
        measure=x['steady_state_measurement']
        assert set(measure)=={'time','gpu_energy','cpu_energy','dram_energy','soc_energy'}
        assert x['model_id']==ref['model_id'] and x['gpu_model']==ref['gpu_model']
        c=measure['cpu_energy'] or {}
        d=measure['dram_energy'] or {}
        if x['gpu_model']=='H100':
            assert set(c)=={'0','1','2'} and set(d)=={'0','2'}
        else:
            assert not c and not d
        T['mlenergy'].append(dict(input_hash=a['metadata_sha256'],task=ref['task'],gpu_model=x['gpu_model'],
             stable=ref['is_stable'],cpu_indices='|'.join(sorted(c)),dram_indices='|'.join(sorted(d)),
             zone0_plus2_proxy_W=(c['0']+c['2'])/measure['time'] if c else None,
             zone1_quarantined_J=c.get('1'),independent_node_found=False,eligible_B=False,eligible_R=False))
    assert not runs
    now=sorted(r['zone0_plus2_proxy_W']for r in T['mlenergy'] if r['stable'] and r['cpu_indices'])
    check=sorted(float(r['P_W'])for r in read(S4/'audit/mlenergy.csv'))
    assert len(now)==len(check)==274 and max(abs(a-b)for a,b in zip(now,check))<1e-6


def tp_measurement():
    import fitz
    area=C3/'01_sources/raw/S01'
    for file,page,required in [('hotcarbon.pdf',3,('two NVIDIA H100','6426Y','503GB')),
                               ('aaai.pdf',5,('4 NVIDIA H100','6426Y','512 GB'))]:
        f=area/file
        pin(f)
        with fitz.open(f)as doc:
            text=doc[page-1].get_text()
            assert all(token in text for token in required)
            if file=='hotcarbon.pdf':
                labels=doc[3].get_text().splitlines()
                assert all(v in labels for v in ('0.444','0.091','0.062'))
    first=area/'first_results.zip'
    pin(first)
    with zipfile.ZipFile(first)as z:
        files={n.split('/',1)[-1]:n for n in z.namelist()}
        for name in ('power_monitor','llm_benchmark'):
            raw=z.read(files[f'SingleNode/{name}.py'])
            assert raw==(area/f'legacy_{name}.py.txt').read_bytes()
        code=z.read(files['SingleNode/power_monitor.py']).decode('utf8')
        assert all(v in code for v in ['Instantaneous power reading','nvmlDeviceGetCount','total_power_readings',
                      'total_avg_power = float(np.mean','filter_readings_by_time','total_energy_joules > 0'])
        return {k:z.read(full) for k,full in files.items() if k.startswith('results/') and k.endswith('.json')}


def tp_contrast(record,old,locator):
    """Two independent algebraic reconstructions of a *conditional* difference."""
    gid=old['id']
    p0,p1=[record[f'gpu{j}_power_watts'] for j in (0,1)]
    assert min(p0,p1)>0 and abs(record['gpu_avg_power']-p0-p1)<1e-6
    assert not any(key in record for key in ('gpu_uuid','physical_gpu_ids','power_samples','system_samples','host_id'))
    q0,q1=[record[f'package-{j}_power_watts'] for j in (0,1)]
    assert abs(record['cpu_avg_power']-q0-q1)<1e-6
    n=record['total_avg_power']
    sec=record['duration']
    g=p0+p1
    proxy=q0+q1
    delta=n-g
    energy_difference=(record['total_energy']-record['gpu_energy'])/sec
    assert abs(delta-energy_difference)<1e-6
    token_j=record['total_energy']/record['total_output_tokens']
    paper={'S01_001':.444,'S01_179':.091,'S01_184':.062}.get(gid)
    limit=int(re.search(r'_(\d+)_[0-9]{8}_[0-9]{6}\.json',locator)[1])
    assert bool(paper)==(record['batch_size']==256 and limit==500)
    T['tpb_conditional_X'].append(dict(run_id=gid,engine=old['engine'],model=old['model'],batch=old['batch'],
        file_cap=limit,duration_s=sec,ipmi_candidate_W=n,visible0_W=p0,visible1_W=p1,package0_W=q0,package1_W=q1,
        signed_X_W=delta,energy_difference_over_duration_W=energy_difference,
        X_minus_package_proxy_W=delta-proxy,DRAM_reported_W=record['dram_avg_power'],
        total_energy_J=record['total_energy'],gpu_energy_J=record['gpu_energy'],output_tokens=record['total_output_tokens'],
        J_per_token=token_j,paper_Fig1_J_per_token=paper,match_if_3dp=(round(token_j,3)==paper) if paper else None,
        same_result_first_release=True,measurement='条件 X，IPMI 兼容，原始时钟和实装均未证',
        eligibility='diagnostic_only',eligible_B=False,eligible_R=False))


def tpb():
    archive=C3/'01_sources/raw/S01/snapshot.zip'
    pin(archive)
    legacy=C3/'01_sources/raw/S01/legacy_power_monitor.py.txt'
    pin(legacy)
    assert 'else (gpu_energy_joules + cpu_energy_joules)' in legacy.read_text('utf8')
    audit=idx(S4/'audit/tokenpowerbench.csv','locator')
    first=tp_measurement()
    with zipfile.ZipFile(archive) as z:
        for r in read('inputs/tp_files.csv'):
            artifact=R/'.runtime/raw/tp'/r['git_blob']
            assert pin(artifact)==r['sha256'] and artifact.read_bytes()==z.read('TokenPowerBench-'+r['commit']+'/'+r['path'])
        source=next(q for q in z.namelist() if q.endswith('/energy/full_node_monitor.py'))
        assert 'ipmi' in z.read(source).decode('utf8').lower()
        names=[n for n in z.namelist() if '/results/' in n and n.endswith('.json')]
        assert len(names)==182
        for name in sorted(names):
            assert first.pop(name.split('/',1)[-1])==z.read(name)
            for model,observations in json.loads(z.read(name)).items():
                for i,r in enumerate(observations):
                    locator=f'{name}#/{model}/{i}'
                    ref=audit.pop(locator)
                    n=r['total_avg_power']
                    energy=r['total_energy']
                    proxy=r['cpu_avg_power']
                    if n>0:
                        tp_contrast(r,ref,locator)
                        assert abs(energy/r['duration']-n)<1e-6
                        assert abs(float(ref['cpu_proxy_W'])-proxy)<1e-6
                    else:
                        assert n==proxy==r['dram_avg_power']==0
                        assert abs(energy-r['gpu_energy']-r['cpu_energy'])<1e-6
                    T['tpb'].append(dict(run_id=ref['id'],locator=locator,visible_gpu_count=sum(
                        bool(re.fullmatch('gpu[0-9]+_power_watts',k)) for k in r),
                        seconds=r['duration'],GPU_W=r['gpu_avg_power'],candidate_cpu_W=proxy if n else None,
                        total_avg_power_raw_W=n,total_energy_J=energy,
                        interpretation='IPMI-compatible, port and support unverified' if n else 'zero field, additive fallback',
                        eligible_B=False,eligible_R=False))
    assert not first and not audit and len(T['tpb'])==185 and sum(r['total_avg_power_raw_W']>0 for r in T['tpb'])==9


def kestrel():
    archive=REPO/'CPU/step2/01_data/raw/dataset.zip'
    assert pin(archive)==read(S4/'kestrel/sources.csv')[0]['hash']
    with zipfile.ZipFile(archive)as z:
        names=[n for n in z.namelist() if n.startswith('00_raw_datasets/inference') and not n.endswith('/')]
        assert len(names)==17 and not any(re.search('ipmi|rack|pdu|psu|bmc|node_power',n,re.I) for n in names)
        for n in names:
            if '_wattameter' not in n:
                continue
            with z.open(n) as h:
                for _ in range(3):
                    head=h.readline().decode('utf8').strip()
            unit='mW' if 'nvml_' in n else 'uJ'
            assert all(f'gpu-{j}[mW]' in head for j in range(4)) if unit=='mW' else all(f'cpu-{j}[uJ]' in head for j in range(2))
            T['kestrel_channels'].append(dict(mode=n.split('inference_')[-1].split('_llama')[0],channel='nvml' if unit=='mW' else 'rapl',
                crc32=f'{z.getinfo(n).CRC:08x}',header=head,unit=unit,independent_N_confirmed=False,
                statement='仅推理原目录下的监控文件与表头。整包核哈希。'))
    q=read(S4/'kestrel/quiet_pairs.csv')
    windows=read(S4/'kestrel/windows.csv')
    for (k,),g in groups(windows,'mode').items():
        s=[r for r in q if r['mode']==k and r['ref_post']]
        own=sum(r['post_overlap_this_call']=='True'for r in s)
        other=sum(r['post_overlap_other_call']=='True'for r in s)
        T['kestrel_support'].append(dict(mode=k,hosts=len({r['host_id']for r in g}),
            S2=sum(r['state']=='S2' for r in g),quiet_candidate=sum(r['state']=='quiet_candidate' for r in g),
            post_links=len(s),unique_post=len({r['ref_post'] for r in s}),overlap_this=own,overlap_other=other,
            overlap_any=sum('True' in [r['post_overlap_this_call'],r['post_overlap_other_call']] for r in s),
            eligible_S1=False,eligible_B=False,eligible_R=False))
    assert sum(r['post_links']for r in T['kestrel_support'])==1213


def urban():
    """Do not retain literal addresses. AcmeTrace headers are only lexical hypotheses."""
    root=RAW/'acme'
    def body(f):
        pin(root/f)
        b=(root/f).read_bytes()
        return io.StringIO(b[:b.rindex(b'\n')+1].decode('utf-8-sig'))
    expected={(r['file'],r['device_id']):r for r in read(S1/'01_sources/acme/synchronization_check.csv')}
    hosts={}
    for name,tag in [('sample_GPU_AB_Power.csv','AB01'),('sample_GPU_C_Power.csv','C01')]:
        rows=list(csv.DictReader(body(name)))
        assert len({r['node']for r in rows})==1
        times=[datetime.fromisoformat(r['Time']) for r in rows]
        feeds=[k for k in rows[0] if re.fullmatch('PSU[0-9]+_pin',k,re.I)]
        assert feeds and all(abs(sum(float(r[k]) for k in feeds)-float(r['PSU_IN_SUM']))<1e-6 for r in rows)
        hosts[tag]=('.'.join(re.findall(r'\d+',rows[0]['node'])[-4:]),times)
        T['acme_ports'].append(dict(id=tag,source=name,samples=len(rows),feeds=len(feeds),median_poll_s=median(
            (b-a).total_seconds() for a,b in pairwise(times)),fields='|'.join(k for k in rows[0] if k!='node'),
            summed_PSU_matches=True,max_abs_difference_sys_vs_PSU_W=max(abs(float(r['Sys_Total_Power'])-float(r['PSU_IN_SUM']))for r in rows)))
    for name in ('sample_POWER_USAGE.csv','power_audit.csv'):
        rows=csv.reader(body(name))
        header=next(rows)
        by=defaultdict(list)
        for i,k in enumerate(header[1:],1):
            by[k.rsplit('-',1)[0]].append(i)
        assert len(by)==249 and all(len(v)==8 for v in by.values())
        stamps=[]
        positive=Counter()
        for r in rows:
            assert len(r)==len(header)
            stamps.append(datetime.fromisoformat(r[0]))
            for tag,(token,times) in hosts.items():
                positive[tag]+=all(float(r[j] or 0)>0 for j in by[token])
        for tag,(token,times) in hosts.items():
            subset={t for t in times if stamps[0]<=t<=stamps[-1]}
            shared=len(subset.intersection(stamps))
            result=dict(total_rows=len(stamps),eight_positive=positive[tag],ipmi_inside_span=len(subset),same_time=shared)
            assert all(v==int(expected[name,tag][k]) for k,v in result.items())
            T['acme_alignment'].append(dict(id=tag,gpu_input=name,candidate_channels=len(by[token]),
                median_poll_s=median((b-a).total_seconds()for a,b in pairwise(stamps)),**result,
                verified_mapping=False,eligible_B=False,eligible_R=False))


def mlperf():
    root=RAW/'supplement/N02'
    select=[r for r in obj(root/'summary_results.json') if r['has_power'] and 'llama' in r['Model']]
    assert len(select)==8
    clock=lambda t:datetime.strptime(t,'%m-%d-%Y %H:%M:%S.%f')
    seen={}
    for j,r in enumerate(select,1):
        k=f'N02_{j:02}'
        meta=obj(root/(k+'_server.json'))
        board=obj(root/(r['Platform']+'.json'))
        assert meta['timezone']==0 and board['accelerators_per_node']==8 and board['number_of_nodes']==1
        assert any(m['cmd']=='Identify' and m['reply'].startswith('YokogawaWT500_multichannel,') for m in meta['ptd_messages'])
        detail=(root/(k+'_detail.txt')).read_text('utf8')
        start,end=map(clock,re.findall(r'"key": "power_(?:begin|end)", "value": "([^"]+)"',detail))
        assert 'Result is : VALID' in (root/(k+'_mlperf_log_summary.txt')).read_text('utf8')
        f=root/(k+'_spl.txt')
        uid=(pin(f),start,end)
        points=[]
        with f.open(encoding='utf8')as stream:
            for row in csv.reader(stream):
                if not row:
                    continue
                assert row[12::9]==['Ch1','Ch2','Ch3'] and row[13::9]==['Watts']*3
                signal=sum(map(float,row[14::9]))
                assert abs(signal-float(row[3]))<1e-6
                if start<=clock(row[1])<end:
                    points.append(signal)
        assert abs(mean(points)-r['Power_Result'])<1e-6
        T['lenovo'].append(dict(submission=k,platform=r['Platform'],model=r['Model'],scenario=r['Scenario'],
            native_begin=start,native_end=end,points=len(points),wall_W=mean(points),reported_W=r['Power_Result'],
            trace_sha256=uid[0],duplicate_of=seen.get(uid,''),eligible_B=False,eligible_R=False,
            reason='三通道交流输入，缺逐卡与封装同步日志'))
        seen.setdefault(uid,k)
    assert len(seen)==7



def auxiliary():
    # HPC: confirm byte pointers and independently re-aggregate already aligned seconds.
    paths=sorted((RAW/'supplement/S08').glob('*.lfs'))
    assert len(paths)==18
    for p in paths:
        raw_pointer=p.with_suffix('').read_text('utf8')
        assert pin(p) in raw_pointer and 'size '+str(p.stat().st_size) in raw_pointer
    prev={(r['run_id'],r['scenario']):r for r in read(S3/'audit/mixed_sensitivity.csv')}
    for (uid,),seq in groups(read(S3/'audit/mixed_seconds.csv'),'run_id').items():
        v={int(x['offset_s']):x for x in seq if x['valid']=='1'}
        all_gpu={int(x['offset_s']):float(x['visible_GPU_W']) for x in seq if x['visible_GPU_W']}
        complete=sorted(t for t in v if t-1 in all_gpu and t+1 in all_gpu)
        shifts={'full':list(v),**{f'compare_GPU_t{j:+d}s':complete for j in (-1,0,1)}}
        for scenario,valid in shifts.items():
            j=int(scenario[-3:-1]) if scenario!='full' else 0
            diff=[float(v[t]['AC_W'])-all_gpu[t+j] for t in valid]
            old=prev[uid,scenario]
            assert len(diff)==float(old['valid_s']) and sum(x<0 for x in diff)==float(old['negative_s'])
            assert abs(mean(diff)-float(old['diagnostic_only_W']))<1e-6
            T['S08_check'].append(dict(run_id=uid,scenario=scenario,valid_s=len(diff),negative_s=sum(x<0 for x in diff),
                                       signed_proxy_W=mean(diff),minimum_W=min(diff),scope='HPC 混合段，不能校时或转作节点基准'))
    # Desktop: identify raw channels; rescore the published same-session matched diagnostics.
    d=S4/'.runtime/newpairs/energytrackerlocal/data'
    for run in ('full_run','rerun_7b'):
        for file,column in [('gpu','gpu_w'),('cpu','cpu_pkg_w'),('meter_decoded','wall_w'),('windows','kind')]:
            f=d/run/(file+'.csv')
            rows=read(f)
            assert column in rows[0]
            T['desktop_channels'].append(dict(study='J3',run=run,table=file,samples=len(rows),quantity=column,sha256=pin(f)))
    source=read(S4/'newpairs/desktop_windows.csv')
    base={(r['subset'],r['method']):r for r in read(S4/'newpairs/wall_comparison.csv')}
    for key,r in base.items():
        name,k=key
        rows=[q for q in source if q['used']=='True' and q['wall_change_W']]
        if name!='all':
            rows=[q for q in rows if q['within300']=='True']
        if name=='within300_95':
            rows=[q for q in rows if min(float(q[x])for x in ('valid_frames_fraction','idle_valid_frames_fraction'))>=.95]
        err=[float(q[k])-float(q['wall_change_W'])for q in rows]
        assert len(err)==int(r['n']) and abs(mean(map(abs,err))-float(r['MAE']))<1e-6
        T['desktop_audit'].append(dict(subset=name,diagnostic=k,n=len(err),MAE_W=mean(map(abs,err)),
            bias_W=mean(err),P90_abs_W=pct(list(map(abs,err))),usage='桌面同窗实测对比，不作服务器端到端预测'))
    for r in read(S4/'audit/vinnana.csv'):
        assert abs(float(r['CPU_W'])-float(r['idle_reported_W'])-float(r['vs_idle_W']))<1e-6
        T['training'].append(dict(row=r['id'],additional_load=r['added_processes'],reported_CPU_W=r['CPU_W'],
            reference_W=r['idle_reported_W'],change_W=r['vs_idle_W'],node_reported_W=r['node_W'],
            usage='训练或进程混部，原报差值，不作推理状态变化'))
    for r in read(R.parent/'step2/analysis_server_bases.csv'):
        T['node2_links'].append(dict(step2_case=r['case_id'],source=r['source_id'],
            deployment=r['configuration'],scope=r['scope'],port=r['port'],eligible_confirmed_S0=r['installed_S0_confirmed'],
            ambiguity=r['constraint'],limit=r['prohibited']))


def review():
    def table(k):
        return read('history/'+k+'.csv')
    matches=table('versions')
    assert len(matches)==33 and sum(r['reference_sha256']!=r['local_sha256']for r in matches)==7
    for x in matches:
        if x['uploaded_revision_sha256']:
            assert x['reference_crosscheck_sha256']==x['reference_sha256']
            assert x['uploaded_revision_sha256']==x['local_sha256']
    applied=table('interface_keys')
    assert len({r['row_id']for r in applied})==len(applied)==8197
    assert {r['reference_id'] for r in table('reference_links')}=={x['reference_id'] for x in applied if x['reference_id']}
    assert not any(x[k]=='True' for x in applied for k in ('historical_node','historical_residual'))
    assert [x['window_id']for x in applied if x['historical_cpu']=='True']==['IJAVA_0']
    assert len({r['window_id']for r in applied if r['window_id'] and not r['pair_id']})==4379
    tests=table('revision_replay')
    assert len(tests)==164 and all(json.loads(r['actual'])==json.loads(r['expected'])for r in tests)
    channels={r['window_id']:float(r['kept_J'])/float(r['effective_s'])for r in table('J4_windows')}
    assert len(channels)==10
    for r in table('J4_changes'):
        assert abs(channels[r['after']]-channels[r['before']]-float(r['historical_W']))<1e-6
    errors=groups(table('pair_errors'),'mode','model')
    assert len(errors)==15 and sum(len(v)for v in errors.values())==1235
    for r in table('p90'):
        a=errors[r['mode'],r['model']]
        assert len({v['pair']for v in a})==len(a)
        xx=[abs(float(v['truth_proxy_W'])-float(v['prediction_W']))for v in a]
        assert abs(pct(xx)-float(r['revised_P90_W']))<1e-6
        assert abs(pct(xx*2)-float(r['legacy_P90_W']))<1e-6
    assert sum(not r['duplicate_of']for r in table('lenovo'))==7
    assert all(abs(float(r['reported_W'])-float(r['wall_W']))<1e-6 for r in table('lenovo'))
    assert sum(float(r['total_avg_power_raw_W'])>0 for r in table('tpb'))==9
    tpb=table('tpb_conditional_X')
    assert len(tpb)==9 and len({tuple(r[k]for k in ('engine','model','batch','file_cap'))for r in tpb})==9
    for r in tpb:
        x=float(r['ipmi_candidate_W'])-float(r['visible0_W'])-float(r['visible1_W'])
        assert abs(x-float(r['signed_X_W']))<1e-6
        assert abs(x-(float(r['total_energy_J'])-float(r['gpu_energy_J']))/float(r['duration_s']))<1e-6
        assert r['eligible_B']==r['eligible_R']=='False'
    assert sum(bool(r['cpu_indices'])and r['stable']=='True'for r in table('mlenergy'))==274
    assert sum(int(r['overlap_any'])for r in table('kestrel_support'))==1213
    assert sum(int(r['negative_s'])for r in table('S08_check')if r['scenario']=='full')==15
    assert len(table('directory'))==442 and sum(int(r['same_time'])for r in table('acme_alignment'))==0
    print('history OK: 8197 interface rows, 67 linked upstream, 164 rerun checks, 15 pair score groups, 442 source entries.')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    if '--check' not in sys.argv:
        for f in (versions,junction,counters,percentiles,directories,mlenergy,tpb,kestrel,urban,mlperf,auxiliary):
            f()
        for name,rows in T.items():
            out('history/'+name+'.csv',rows)
    review()
