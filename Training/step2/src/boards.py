"""Rebuild S15a and S15b from local immutable telemetry. No network or harness imports."""
from pathlib import Path
from collections import defaultdict, Counter
import argparse, ast, csv, hashlib, io, itertools as it, json, math, re, statistics as st, tarfile
import numpy as np
import pyarrow.parquet as pq

BASE=Path(__file__).resolve().parents[1]
OLD=BASE.parent/'step1'
S=OLD/'boards'
CACHE=BASE/'.runtime/boards'
RAW=BASE.parents[1]/'Node/step2/evidence/raw'
KIT=BASE/'Training_step2_kit'
A,B='S15a','S15b'
db=defaultdict(list)
art={}
scope='participating GPU board'
HARD={
# official capacity GB, BW GB/s, dense Tensor FP16 TFLOPS, base reference power W, power kind, documentation
 'Tesla T4':('PCIe',16,320,65,70,'board design','t4.html','320+ GB/s lower bound. FP16/FP32 mixed.'),
 'NVIDIA L4':('PCIe',24,300,121,72,'max TDP','l4.html','242 with sparsity divided by 2 per footnote.'),
 'NVIDIA A10':('PCIe',24,600,125,150,'max TDP','a10.html','A10 only, exclude A10G.'),
 'NVIDIA A100-SXM4-40GB':('SXM4',40,1555,312,400,'max TDP','a100.pdf','NVIDIA June 2021 datasheet, SXM 40GB.'),
 'NVIDIA A100-SXM4-80GB':('SXM4',80,2039,312,400,'standard TDP','a100.html','Standard 400 W; custom cooling up to 500 W. Exact thermal option unverified.'),
 'NVIDIA H100 80GB HBM3':('SXM',80,3350,989,700,'configurable max TDP','h100.html|modal.html|nemo.html','Modal SXM mapping. NeMo dense FP16 reference.'),
 'NVIDIA H200':('SXM',141,4800,990,700,'configurable max TDP','h200.html|modal.html|hgx.html','Modal SXM. OEM LP1944, 990 rounded, NVIDIA 1979 sparse.'),
 'NVIDIA B200':('SXM reference',180,8000,2250,1000,'HGX configurable max per GPU','hgx.html|gcp.html|b200_modal.html','HGX proxy. Up to 8 TB/s. Google A4 dense table and OEM LP2226. No physical chassis assertion.'),
}
def require(cond,txt):
    if not cond:
        raise ValueError(txt)
def sha(data):
    return hashlib.sha256(data).hexdigest()
def records(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def group(rows,*keys):
    out=defaultdict(list)
    for r in rows:
        out[tuple(r[k] for k in keys)].append(r)
    return out
def output(out,table,data):
    headers=[]
    for p in (KIT/'templates').rglob(table+'.csv'):
        with p.open(encoding='utf-8-sig') as f:
            headers=next(csv.reader(f))
    names=list(dict.fromkeys(it.chain(headers,*(r.keys() for r in data))))
    with (out/(table+'.csv')).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=names,lineterminator='\n')
        w.writeheader()
        for r in data:
            w.writerow({k:format(v,'.15g') if isinstance(v,(float,np.floating)) else v for k,v in r.items()})
def get(p):
    d=p.read_bytes()
    key=p.relative_to(BASE.parents[1]).as_posix()
    h=sha(d)
    if key in art: require(art[key]==h,'input drift')
    art[key]=h
    return d
def old(name):
    p=S/(name+'.csv')
    get(p)
    return records(p)
def inventory():
    for f in sorted(CACHE.glob('*.json')):
        if not f.name.endswith(('.py.json','.html.json','.txt.json','.yaml.json','.md.json','.pdf.json','.json.json','license.json')):
            continue
        row=json.loads(get(f))
        name=row['name']
        loc=CACHE/name
        if loc.exists():
            payload=get(loc)
            require(sha(payload)==row['sha256'],'source drift')
        if name.startswith('lenovo') or name=='amp.html':
            row['observation']='local response is HTML access page, not used for numeric extraction'
        elif not loc.exists():
            row['observation']='not retrieved, see alternative sources'
        else:
            row['observation']='retrieved, stored for static validation only'
        db['sources'].append(row)
    asrun={p:h for h,p in [k.split() for k in (CACHE/'a_asrun.txt').read_text(encoding='utf8').splitlines()]}
    def strip(code):
        tree=ast.parse(code)
        for node in ast.walk(tree):
            if isinstance(node,(ast.Module,ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and ast.get_docstring(node) is not None:
                node.body.pop(0)
        return ast.dump(tree)
    for base,key in [('harness/workloads/training.py','training.py'),('harness/modal_app.py','modal.py'),('harness/runner.py','runner.py'),('harness/measure.py','measure.py'),('harness/plans.py','plan.py'),('config/gpus.yaml','gpus.yaml'),('config/workloads.yaml','weights.yaml')]:
        reviewed=(CACHE/('a_'+key)).read_bytes()
        prev=reviewed if key=='training.py' else (CACHE/('a_parent_'+key)).read_bytes()
        require(sha(prev)==asrun[base],'as-run mismatch')
        if key.endswith('.py'):
            check=strip(prev)==strip(reviewed)
        else:
            plain=lambda b:[s.split('#')[0].rstrip() for s in b.decode().splitlines() if s.split('#')[0].strip()]
            check=plain(prev)==plain(reviewed)
        require(check,'protocol changed '+key)
        db['protocol_check'].append(dict(file=base,as_run_hash=asrun[base],retrieved_hash=sha(prev),reviewed_hash=sha(reviewed),
              identical=prev==reviewed,equivalent_without_comments_or_docstrings=check,per_invocation_binding='unknown'))
    get(CACHE/'protocol.txt')
    for row in old('cache'):
        require(sha(get(OLD/row['path']))==row['sha256'],'old seed mismatch')
    for row in records(OLD/'audit/before_boards.csv'):
        if row['path'].endswith(('.json','.jsonl','.tar.gz','measure_gpu_energy.py')):
            p=BASE.parents[1]/row['path']
            require(sha(get(p))==row['sha256'],'A4 file mismatch')
    require(sha(get(CACHE/'b_measure.py'))==sha(get(RAW/'A4_scripts_measure_gpu_energy.py')),'B harness drift')

def hierarchy():
    before=old('runs')
    ids={r['hardware_id']:r['family_id'] for r in before}
    for r in old('hardware'):
        bid=r['hardware_id']
        sku=r['sku']
        form,mem,bw,fp,limit,kind,doc,note=HARD[sku]
        observed=float(r['observed_cap_W'])
        if sku.endswith('80GB') and observed==500:
            limit=None
            kind='standard=400, CTS up to 500 W; exact option unknown'
        db['hardware'].append(dict(hardware_id=bid,source_version_id=ids[bid],physical_id_status='pseudonymous NVML UUID',
            device_type='GPU',model=sku,sku=sku,form_factor=form,memory_GB=mem,memory_bandwidth_GB_s=bw,
            dense_compute_TFLOP_s=fp,precision='FP16 Tensor Core' if sku!='Tesla T4' else 'FP16/FP32 mixed',
            spec_power_kind=kind,spec_power_W=limit,default_limit_W=r['default_limit_W'],observed_cap_W=observed,
            known_at='SKU after allocation; specs lookup; measured limit post-only',evidence_path='boards/sources.csv',
            missing_reason='no preconfigured cap evidence. '+note,spec_refs=doc,nvml_decimal_GB=r['memory_GB'],
            spec_boundary='reference only' if sku=='NVIDIA B200' else 'model lookup',
            driver=r['driver_version'],sku_reference_W=HARD[sku][4]))
    return before

def build_a(oldrows):
    tgt={r['attempt_id']:r for r in oldrows if r['family_id']==A}
    archive=RAW/'A4_telemetry.tar.gz'
    byid={}
    with tarfile.open(archive,'r|gz') as tf:
        for f in tf:
            if not f.isfile(): continue
            key=Path(f.name).parent.name
            name=Path(f.name).name
            if key in tgt:
                byid.setdefault(key,{})[name]=tf.extractfile(f).read()
            elif name=='runs_manifest.csv':
                manifest={r['run_id']:r for r in csv.DictReader(io.StringIO(tf.extractfile(f).read().decode()))}
    require(set(tgt)==set(byid)=={k for k,v in manifest.items() if v['workload'] in ('W3','W4','W5')},'A count')
    labels=dict(setup_start='pre_setup',warmup_start='setup',train_start='setup',window_start='warmup',window_end='core',
                steady_start='warmup',save_start='steady',save_end='save',idle_end='idle',load_end='load',resume_end='resume')
    for key,r in tgt.items():
        f=byid.pop(key)
        m=json.loads(f['meta.json'])
        require(all(sha(b)==manifest[key][fn.replace('.','_')+'_sha256'] for fn,b in f.items()),'member hash')
        require(m['gpu_uuid']==manifest[key]['gpu_uuid'] and m['END'] and m['workload']==r['workload'],'archive metadata')
        info=m['workload_info']
        require(info['batch_size']==int(r['batch_size']) and (str(info.get('seq_len',''))==r['seq_len']),'geometry')
        if r['workload']=='W3':
            require(m['model_revision']==r['model_revision'] and info['trainable_params']==4358144,'adapter')
        anchor=m['marks'][0]['t_epoch_s']
        unit=np.loadtxt(io.BytesIO(f['units.csv']),delimiter=',',skiprows=1,ndmin=2)
        unit[:,0]-=anchor
        require((np.diff(unit[:,0])>0).all() and (unit[:,1]==(128 if r['workload']=='W4' else 1)).all(),'work log')
        table=pq.read_table(io.BytesIO(f['samples_nvml.parquet']),columns=['t_epoch_s','power_w','energy_mj'],use_threads=False)
        t,p,e=(x.to_numpy() for x in table.columns)
        t=t-anchor
        marks=[]
        for i,(l,h) in enumerate(zip(m['marks'],m['marks'][1:])):
            phase=labels[h['name']]
            a,b=l['t_epoch_s']-anchor,h['t_epoch_s']-anchor
            require(not np.any((unit[:,0]==a)|(unit[:,0]==b)),'unit on boundary')
            select=(unit[:,0]>=a)&(unit[:,0]<b)
            marks.append(dict(phase=phase,a=a,b=b,J=(h['e_mj']-l['e_mj'])/1000,units=int(unit[select,1].sum()),
                     main=phase in ('core','steady','resume'),wid=r['run_id']+'-'+phase,delay=l['read_s']+h['read_s'],
                     label=l['name']+'→'+h['name'],locator=r['attempt_id']+'/meta.json#marks:'+str(i),trace=(t,p,e)))
        if r['study']=='core':
            require(m['warmup_s']==120 and m['window_target_s']==180 and m['warmup_units']==marks[-2]['units'],'warmup plan')
        ck=m.get('checkpoint_path_on_volume') or m.get('checkpoint_path','').removeprefix('/vol/')
        require(m['visible_compute_processes_end']==1,'unexpected process count')
        yield r,marks,m['gpu_uuid'],m['container_id'],ck,anchor,m['gpu_name'],m['enforced_power_limit_w']

def build_b(oldrows):
    byid={r['run_id']:r for r in old('inventory') if r['run_id'] and r['family_id']==B}
    resolve=lambda name:(OLD/name if name.startswith('.runtime/') else RAW/name)
    plans={sha(get(p)):json.loads(get(p)) for p in RAW.glob('A4*plan.json')}
    provenance={x['manifest_sha256'] for f in RAW.glob('A4*summary.provenance.json') for x in json.loads(get(f))['runs_used']}
    for r in oldrows:
        if r['family_id']!=B: continue
        record=byid[r['run_id']]
        body=get(resolve(record['manifest']))
        trials=get(resolve(record['trials']))
        m=json.loads(body)
        require(sha(body)==record['meta_sha256'] and sha(body) in provenance and sha(trials)==m['trials_sha256']==record['trial_sha256'],'B hash')
        plan=plans[m['plan_sha256']]
        require(plan['seed']==int(r['seed']) and plan['workloads']['resnet50_train']['steps']==150 and
                plan['workloads']['resnet50_train']['warmup_steps']==10 and m['harness_sha256']['measure_gpu_energy.py']==sha(get(CACHE/'b_measure.py')),'plan')
        marks=[]
        for ln,q in enumerate(trials.splitlines(),1):
            if b'resnet50' not in q:continue
            tr=json.loads(q)
            k=tr['trial']
            require(tr['status']=='ok' and tr['warmup']==(k==0) and tr['device']['uuid']==m['device']['uuid'] and 'b256' in tr['config_id'],'trial')
            t,p=np.array(tr['samples']).T
            for typ in ('idle','train'):
                z=tr['phases'][typ]
                require(z['state_start']['compute_processes']==z['state_end']['compute_processes']==1,'unknown sharing')
                phase=('warmup_' if tr['warmup'] else '')+typ
                marks.append(dict(phase=phase,a=z['t0'],b=z['t1'],J=(z['energy_mj_end']-z['energy_mj_start'])/1000,
                      units=z.get('units',0),main=phase=='train',wid=r['run_id']+f'-{k:02}-'+phase,delay=None,
                      label=typ,locator=record['trials']+':'+str(ln),trace=(t,p/1000,None)))
        require(len(marks)==22 and sum(x['units'] for x in marks if x['main'])==1500,'count')
        yield r,marks,m['device']['uuid'],m['environment']['modal_task_id'],'',None,m['device']['name'],m['device']['enforced_power_limit_mw']/1000

def integral(trace,points,factor=3):
    t,p,e=trace
    dt=np.diff(t)
    require((dt>0).all() and (p>0).all() and np.isfinite(p).all() and (e is None or (np.diff(e)>=0).all()),'sensor order')
    valid=dt<=np.median(dt)*factor
    x=np.clip(points,t[0],t[-1])
    ix=(np.searchsorted(t,x,'right')-1).clip(0,len(dt)-1)
    f=(x-t[ix])/dt[ix]
    def cdf(v):
        y=v*valid
        return np.r_[0,np.cumsum(y)][ix]+y[ix]*f
    left=dt*p[:-1]
    trap=cdf(left+dt*np.diff(p)/2)+valid[ix]*dt[ix]*np.diff(p)[ix]*.5*f*(f-1)
    return np.array([cdf(dt),trap if e is None else cdf(np.diff(e)*.001),trap,cdf(left)])

def dist(x,w):
    order=np.argsort(x)
    cum=np.cumsum(w[order])
    return x[order[np.searchsorted(cum,np.array([.05,.25,.5,.75,.95])*cum[-1])]]

def usable(d,cut):
    return d>=cut-1e-8

def sensor_window(r,m):
    # Whole seconds at each event's origin, final incomplete tail stays separate.
    a,b=m['a'],m['b']
    span=b-a
    n=int(span)
    edge=np.r_[a+np.arange(n+1),b]
    t,p,e=m['trace']
    dt=np.diff(t)
    ctx=dict(run_id=r['run_id'],window_id=m['wid'],source_version_id=r['family_id'],hardware_id=r['hardware_id'],
             gpu=r['gpu_sku'],phase=m['phase'],workload=r['workload'],event_span_s=span,
             method='adjacent mJ' if e is not None else 'linear mW',median_sample_s=np.median(dt))
    rec=None
    for factor in (3,2):
        sec,en,trap,left=np.diff(integral(m['trace'],edge,factor),axis=1)
        for cut in (.95,.99):
            ok=usable(sec[:n],cut)
            v=sec[:n][ok]
            watts=en[:n][ok]/v
            avg=np.average(watts,weights=v) if len(v) else None
            q=dist(watts,v) if len(v) else [None]*5
            row=dict(**ctx,rule_id=f'{factor}x/{cut}',valid_s=sec.sum(),eligible=bool(usable(sec.sum(),span*cut)),
                 retained_time_s=v.sum(),kept_1s=len(v),bins_1s=n,tail_s=span-n,tail_valid_s=sec[-1],
                 kept_to_span=v.sum()/span,kept_to_valid=v.sum()/sec.sum() if sec.sum()>0 else None,
                 mean_W=avg,p05_W=q[0],p25_W=q[1],p50_W=q[2],p75_W=q[3],p95_W=q[4],
                 bin_sd_W=np.sqrt(np.average((watts-avg)**2,weights=v)) if len(v) else None,
                 peak_bin_W=max(watts) if len(v) else None,first_W=watts[0] if len(v) else None,last_W=watts[-1] if len(v) else None,
                 trace_mean_W=en.sum()/sec.sum() if sec.sum()>0 else None,
                 trapezoid_W=trap.sum()/sec.sum() if sec.sum()>0 else None,left_W=left.sum()/sec.sum() if sec.sum()>0 else None,
                 counter_W=m['J']/span,delta_covered_vs_mark_J=en.sum()-m['J'])
            db['sensitivity'].append(row)
            if factor==3 and cut==.95:
                rec=row
                if m['main'] or m['phase']=='idle':
                    for k in range(n):
                        db['seconds'].append(dict(window_id=m['wid'],offset_s=k,valid_s=sec[k],kept=ok[k],W=en[k]/sec[k] if ok[k] else None))
    return rec

def event_tables(r,marks,clock):
    rid=r['run_id']
    ch=rid+'-GPU'
    a=r['family_id']==A
    wc=r['workload']
    main=[x for x in marks if x['main']]
    bench=math.fsum(x['b']-x['a'] for x in main)
    observed=math.fsum(x['b']-x['a'] for x in marks)
    work=sum(x['units'] for x in main)
    J=sum(x['J'] for x in main)
    evidence='protocol conditional' if a else 'hashed measurement script + phase counters'
    origin='NVML ready; relative seconds' if a else 'meter relative perf_counter'
    batch=int(r['batch_size'])
    seq=int(r.get('seq_len') or 0)
    common=dict(run_id=rid,source_version_id=r['family_id'],hardware_id=r['hardware_id'])
    fields=dict(**common,original_job_id=r['original_job_id'],attempt_id=r['attempt_id'],session_id=r['session_id'],
         restart_chain=r['original_job_id'] if r['study']=='E10' else '',config_id=r['config_id'],input_kind='synthetic resident',
         objective='timed complete iterations' if a else 'fixed synthetic loops',model=r['model_id'],training_method=r['training_method'],
         precision='AMP FP16',sequence_length=seq or None,microbatch=batch,accumulation=1,data_parallel=1,global_batch=batch,
         other_parallel='none in harness',offload='none in harness',checkpoint_rule='save after steady, separate resume' if r['study']=='E10' else '',
         node_count=1,gpu_allocated=1,gpu_participating=1,gpu_measured=1,gpu_installed=None,clock_basis=origin,benchmark_s=bench,
         observed_s=observed,span_s=marks[-1]['b']-marks[0]['a'],gpu_count_basis=evidence,
         evidence_path='boards/protocol_check.csv',workload=wc,study=r['study'],plan=r['study'],gpu_sku=r['gpu_sku'],
         phase=main[0]['phase'],seed=r['seed'],driver=hardware[r['hardware_id']]['driver'],cap_W=r['observed_cap_W'],
         torch=r['torch_version'],transformers=r['transformers_version'],optimizer='AdamW' if seq else 'SGD',
         trainable_or_model_params=r['trainable_params'] or r['params'],batch_pool=8 if seq else (2 if a else 1),
         missing='no installation inventory, release event, skip logs or proof of host exclusivity')
    db['runs'].append(fields)
    db['channels'].append(dict(channel_id=ch,run_id=rid,source_version_id=r['family_id'],hardware_ids=r['hardware_id'],
          port='NVML index 0',scope=scope,device_set_ref=r['hardware_id'],gpu_measured=1,topology_verified='instrumented card only',
          sharing='one visible process at recorded end, exclusivity unknown',role='single trainer',measure_type='counter and auxiliary power',
          unit='mJ; '+('W' if a else 'mW'),time_reference=origin,resolution_s=.1 if a else .05,synchronization_note=evidence,
          evidence_path='boards/protocol_check.csv',counter_probe_ms=r['counter_probe_ms'],power_probe_ms=r['power_probe_ms']))
    point=dict(**{k:fields[k] for k in ('run_id','hardware_id','session_id','source_version_id','workload','phase','study','cap_W','gpu_sku',
                 'seed','config_id','original_job_id','driver','torch')},windows=len(main),work_units=work,valid_s=bench,mean_W=J/bench,
                 energy_kWh=J/3600000,unit=r['unit'],seconds_per_unit=bench/work,J_per_unit=J/work)
    db['points'].append(point)
    for i,m in enumerate(marks):
        wid=m['wid']
        t0,t1=m['a'],m['b']
        d=t1-t0
        if i:require(t0>=marks[i-1]['b'],'overlap')
        require(d>0 and m['J']>0,'bad mark')
        wc_ref=wc+'-'+m['phase']
        eid='E-'+wid
        db['events'].append(dict(event_id=eid,run_id=rid,channel_id=ch,event_type=m['phase'],start_s=t0,end_s=t1,
            uncertainty_s=m['delay'],overlaps='exclusive marked windows',original_ref=m['label'],clock_basis=origin,
            evidence_level='event; delay is sum of reads, not total error',evidence_path='boards/inventory.csv',
            locator=m['locator'],window_id=wid))
        db['windows'].append(dict(**common,window_id=wid,channel_id=ch,window_kind=m['phase'],origin_s=0,start_s=t0,end_s=t1,
             span_s=d,valid_s=d,coverage=1,missing_s=0,gap_rule='valid counter endpoints',integration_rule='NVML delta mJ',
             left_cut=False,right_cut=False,mask_id=wid+'-counter',eligible=True,exclusion_reason='',evidence_path='boards/events.csv',
             mean_W=m['J']/d,valid_kWh=m['J']/3600000,primary=m['main']))
        count=m['units']
        loops=count//128 if wc=='W4' else count
        unit=r['unit'] if count else ''
        workid='W-'+wid if count else ''
        if count:
            db['work'].append(dict(work_id=workid,run_id=rid,window_id=wid,work_unit=unit,
                planned=150 if not a else None,completed=count,processed_positions=count*batch*seq if seq else None,
                nonpadding_tokens=count*batch*seq if seq else None,loss_tokens=count*batch*(seq-1) if seq else None,
                confirmed_updates=None,log_iterations=loops,count_basis='completion events' if a else 'measured loops, GradScaler calls',
                evidence_level=evidence,evidence_path='boards/events.csv',missing_reason='no scaler skip decisions, no verified successful updates',
                sample_positions=loops*batch,baseline_note='local increments; not cumulative; checkpoint step_index unobserved',
                attempt_loops=loops,planned_s={'warmup':120,'steady':60,'core':180,'resume':60}.get(m['phase']),
                token_basis='protocol-derived synthetic input and shifted targets; no task-token claims' if seq else 'not text'))
        db['time_energy'].append(dict(run_id=rid,window_id=wid,work_id=workid,objective=fields['objective'],scope=scope,
            observed_s=d,valid_s=d,mean_W=m['J']/d,valid_kWh=m['J']/3600000,work_unit=unit,work_done=count or None,
            seconds_per_unit=d/count if count else None,joules_per_unit=m['J']/count if count else None,
            boundary_note='counter phase only, no full job',evidence_path='boards/events.csv',phase=m['phase'],primary=m['main']))
        rec=sensor_window(r,m)
        if a and m['main']:
            for col in ('p05_W','p25_W','p50_W','p75_W','p95_W','kept_1s','bin_sd_W'):
                point[col]=rec[col]
        if not a:
            db['scale_unavailable'].append(dict(window_id=wid,scope='individual trial phase',valid_counter_s=d,
                    unsupported='60s|900s',reason='short phase, trials non-contiguous'))
    return point

def pieces(trace,l,h,events):
    # Work on one-second cells, split at gaps and event edges. No zero-filled samples.
    t,p,e=trace
    dt=np.diff(t)
    sel=(dt>np.median(dt)*3)
    edges=np.unique(np.r_[np.arange(l,h,1),l,h,t[0],t[-1],[x['a'] for x in events],t[:-1][sel],t[1:][sel]])
    edges=edges[(edges>=l)&(edges<=h)]
    sec,J=np.diff(integral(trace,edges),axis=1)[:2]
    use=sec>1e-7
    require(np.max(abs(np.diff(edges)[use]-sec[use]))<1e-7,'partial support without cut')
    left,right=edges[:-1][use],edges[1:][use]
    index=np.searchsorted([x['b'] for x in events],left,side='right')
    phases=np.array([m['phase'] for m in events])[index]
    return left,right,sec[use],J[use]/sec[use],phases

def layers(window,arr,tag,rule,labels,low):
    a,b,t,y,ph=arr
    starts=np.r_[True,(labels[:-1]!=labels[1:])|(b[:-1]!=a[1:])]
    refs=np.flatnonzero(starts)
    ids=np.cumsum(starts)-1
    sec=np.add.reduceat(t,refs)
    J=np.add.reduceat(y*t,refs)
    right=b[np.r_[refs[1:]-1,len(t)-1]]
    left=a[refs]
    prefix=window['window_id']
    labels1=labels[refs]
    prior=None
    for k,i in enumerate(refs):
        g=labels1[k]
        censL=not k or left[k]!=right[k-1]
        censR=k==len(refs)-1 or right[k]!=left[k+1]
        role=Counter()
        for j in range(i,refs[k+1] if k+1<len(refs) else len(t)):
            role[ph[j]]+=t[j]
        overlap='|'.join(f'{z}:{v:.7g}' for z,v in role.items())
        iid=f'{prefix}-{rule}-{k}'
        db['intervals'].append(dict(interval_id=iid,window_id=prefix,layer=tag,rule_id=rule,label=g,start_s=left[k],end_s=right[k],
            valid_s=sec[k],energy_kWh=J[k]/3600000,mean_W=J[k]/sec[k],event_refs=overlap,left_censored=censL,right_censored=censR,
            evidence_level='sample mask, measured seconds',evidence_path='boards/events.csv'))
        if g=='deep':
            gap=prior is None or np.any(left[prior+1:k+1]!=right[prior:k])
            db['dips'].append(dict(dip_id=iid,window_id=prefix,rule_id=rule,threshold_W=low,start_s=left[k],end_s=right[k],
                 duration_s=sec[k],relative_start=(left[k]-window['start_s'])/window['span_s'],position='|'.join(role),
                 phase_overlap_s=overlap,depth_W=low-J[k]/sec[k],mean_W=J[k]/sec[k],energy_kWh=J[k]/3600000,
                 start_gap_s=None if gap else left[k]-left[prior],gap_after_previous_s=None if gap else left[k]-right[prior],
                 censored=censL or censR,gap_censored=gap,evidence_path='boards/intervals.csv'))
            prior=k
    items=[]
    states=sorted(set(labels1)) if tag=='events' else ['deep','mid','high']
    for g in states:
        m=labels==g
        h=labels1==g
        w=t[m].sum()
        en=np.sum(y[m]*t[m])
        q=dist(y[m],t[m]) if w>0 else [None]*5
        active=np.flatnonzero(h)
        gaps=[left[v]-left[u] for u,v in zip(active,active[1:]) if np.all(right[u:v]==left[u+1:v+1])]
        rec=dict(window_id=prefix,run_id=window['run_id'],layer=tag,rule_id=rule,label=g,count=int(h.sum()),valid_s=w,
                 time_share=w/t.sum(),mean_W=en/w if w else None,p05_W=q[0],p50_W=q[2],p95_W=q[4],energy_kWh=en/3600000,
                 energy_share=en/np.dot(y,t),longest_s=max(sec[h]) if w else None,median_duration_s=st.median(sec[h]) if w else None,
                 median_start_gap_s=st.median(gaps) if gaps else None,mean_contribution_W=en/t.sum(),evidence_path='boards/intervals.csv')
        db['states'].append(rec)
        items.append(rec)
    require(abs(sum(x['valid_s'] for x in items)-sum(t))<1e-5 and abs(sum(x['energy_kWh'] for x in items)*3600000-np.dot(y,t))<1e-6,'state closure')
    return ids,sec[ids],J[ids]/sec[ids]

def reconstruct(window,trace,arr,marks,deep,ids,phase_pred,epoch):
    a,b,d,p,ph=arr
    lo,hi=window['start_s'],window['end_s']
    wid=window['window_id']
    edges=np.unique(np.r_[a,b])
    point=np.searchsorted(a,edges[:-1],side='right')-1
    dt=np.diff(edges)
    ok=b[point]>=edges[1:]
    # Stage means and long-dip means are held over their support only.
    variants={'constant':np.full(len(a),np.average(p,weights=d)),'event':phase_pred}
    if deep.any() and not deep.all():
        val=np.where(deep,ids+1,0)
        for j in np.unique(val):
            mask=val==j
            val=val.astype(float)
            if j==0: simplified=np.zeros_like(p)
            simplified[mask]=np.average(p[mask],weights=d[mask])
        variants['long_dips']=simplified
    elif deep.all():
        variants['long_dips']=np.full(len(a),np.average(p,weights=d))
    for alignment,offset in [('start',0),('plus30',30),('UTC',(-(epoch+lo))%60)]:
        for size in (60,900):
            if size==900 and alignment!='start':continue
            if lo+offset>=hi:continue
            e=np.unique(np.r_[lo,np.arange(lo+offset,hi,size),hi])
            valid,actual=np.diff(integral(trace,e),axis=1)[:2]
            full=np.abs(np.diff(e)-size)<1e-6
            keep=full&usable(valid,.95*size)
            for name,r in variants.items():
                energy=np.diff(np.interp(e,edges,np.r_[0,np.cumsum(dt*ok*r[point])]))
                nu=keep.sum()
                sec=valid[keep].sum()
                delta=energy[keep]/valid[keep]-actual[keep]/valid[keep]
                peak_worst=int(np.flatnonzero(keep)[np.abs(delta).argmax()]) if nu else None
                common=dict(window_id=wid,mask_id=window['mask_id'],representation=name,rule_id='3x/0.95',scale_s=size,
                     origin_s=lo+offset,alignment=alignment)
                for i in range(len(valid)):
                    good=valid[i]>1e-7
                    db['bins'].append(dict(**common,bin_start_s=e[i],bin_end_s=e[i+1],valid_s=valid[i],is_tail=not full[i],
                        kept=keep[i],actual_W=actual[i]/valid[i] if good else None,reconstructed_W=energy[i]/valid[i] if good else None,
                        delta_W=(energy[i]-actual[i])/valid[i] if good else None,actual_kWh=actual[i]/3.6e6 if good else None,
                        reconstructed_kWh=energy[i]/3.6e6 if good else None,reason='' if keep[i] else ('partial' if not full[i] else 'coverage')))
                db['simplification'].append(dict(**common,bins_kept=nu,valid_s=sec,retained_share=sec/(hi-lo),
                    retained_to_valid=sec/window['valid_s'],tail_s=np.diff(e)[~full].sum(),tail_valid_s=valid[~full].sum(),
                    tail_kWh=actual[~full].sum()/3.6e6,segment_count=1+int(((r[:-1]!=r[1:])|(a[1:]!=b[:-1])).sum()),
                    weighted_mae_W=np.average(abs(delta),weights=valid[keep]) if nu else None,
                    max_abs_error_W=max(abs(delta)) if nu else None,
                    peak_bias_W=max(energy[keep]/valid[keep])-max(actual[keep]/valid[keep]) if nu else None,
                    sum_abs_error_kWh=np.dot(abs(delta),valid[keep])/3.6e6 if nu else None,
                    worst_bin_ref=e[peak_worst] if nu else None,
                    original_peak_s=e[:-1][keep][(actual[keep]/valid[keep]).argmax()] if nu else None,
                    reconstructed_peak_s=e[:-1][keep][(energy[keep]/valid[keep]).argmax()] if nu else None,
                    extra_information='post-hoc, observed mask and state timing',
                    limitation='shorter than a bin' if not full.any() else ('at most one valid bin' if nu<=1 else 'no independent timing forecast'),
                    whole_mask_error_J=np.dot(r-p,d)))
def portions(r,marks,epoch):
    main=[x for x in marks if x['main']]
    baseline=pieces(main[0]['trace'],main[0]['a'],main[0]['b'],main)
    median=dist(baseline[3],baseline[2])[2]
    for role,events in [('main',main),('all',marks)]:
        a,b=events[0]['a'],events[-1]['b']
        trace=events[0]['trace']
        arr=baseline if role=='main' else pieces(trace,a,b,marks)
        x,v,d,p,ph=arr
        dur=d.sum()
        wid=r['run_id']+'-sample-'+role
        window=dict(window_id=wid,run_id=r['run_id'],hardware_id=r['hardware_id'],source_version_id=A,
            channel_id=r['run_id']+'-GPU',window_kind='sample_'+role,origin_s=0,start_s=a,end_s=b,
            span_s=b-a,valid_s=dur,coverage=min(1,dur/(b-a)),missing_s=max(0,b-a-dur),gap_rule='3x median',integration_rule='adjacent NVML energy',
            left_cut=x[0]>a,right_cut=v[-1]<b,mask_id=wid,eligible=dur>=(b-a)*.95,evidence_path='boards/intervals.csv',
            mean_W=np.average(p,weights=d),valid_kWh=np.dot(p,d)/3600000,primary=False)
        db['windows'].append(window)
        for l,h in zip(np.r_[a,v],np.r_[x,b]):
            if h-l>1e-7:db['missing'].append(dict(mask_id=wid,start_s=l,end_s=h,missing_s=h-l))
        eids,esec,epred=layers(window,arr,'events','markup',ph,None)
        for state in sorted(set(ph)):
            use=ph==state
            epred[use]=np.average(p[use],weights=d[use])
        for rule,low,high in [('relative',.5*median,.9*median),('cap',.5*float(r['observed_cap_W']),.8*float(r['observed_cap_W']))]:
            y=np.where(p<low,'deep',np.where(p<high,'mid','high'))
            ids,sec,pred=layers(window,arr,'power',rule,y,low)
            if rule=='relative':
                reconstruct(window,trace,arr,marks,(y=='deep')&(sec>=5-1e-7),ids,epred,epoch)
            db['thresholds'].append(dict(window_id=wid,rule_id=rule,deep_below_W=low,high_at_W=high,median_main_W=median))

def decompose():
    # Compare marked regimes and workload mixes on identical valid support.
    groups=group(db['states'],'window_id','rule_id')
    members=group([r for r in db['points'] if r['phase']=='core'],'gpu_sku','workload')
    for gpu in sorted({k[0] for k in members}):
        for w0,w1 in it.combinations(['W3','W4','W5'],2):
            a,b=members[gpu,w0],members[gpu,w1]
            for role,rule,weight in it.product(('main','all'),('markup','relative','cap'),('equal','valid_s')):
                def side(rows):
                    f=defaultdict(float); fp=defaultdict(float)
                    denominator=0
                    for p in rows:
                        subset=groups[p['run_id']+'-sample-'+role,rule]
                        ww=1 if weight=='equal' else sum(r['valid_s'] for r in subset)
                        denominator+=ww
                        for r in subset:
                            f[r['label']]+=ww*r['time_share']
                            fp[r['label']]+=ww*r['mean_contribution_W']
                    return {k:(f[k]/denominator,fp[k]/denominator) for k in f}
                left,right=side(a),side(b)
                name=f'{gpu}-{w0}-{w1}-{role}-{rule}-{weight}'
                kw=dict(contrast_id=name,layer='events' if rule=='markup' else 'power',rule_id=rule,
                        scope=role,weighting=weight,evidence_path='boards/states.csv')
                act=sum(v[1] for v in right.values())-sum(v[1] for v in left.values())
                power=time=other=0
                for state in sorted(set(left)|set(right)):
                    f0,c0=left.get(state,(0,0));f1,c1=right.get(state,(0,0))
                    p0=c0/f0 if f0 else None;p1=c1/f1 if f1 else None
                    M=N=U=0
                    if f0*f1:
                        M=.5*(f1+f0)*(p1-p0)
                        N=.5*(p1+p0)*(f1-f0)
                    else:U=c1-c0
                    power+=M;time+=N;other+=U
                    db['decomposition'].append(dict(**kw,state=state,f0=f0,f1=f1,fP0_W=c0,fP1_W=c1,P0_W=p0,P1_W=p1,
                        power_effect_W=M,time_effect_W=N,undivided_W=U,net_W=c1-c0,reason='no support on at least one side' if not f0*f1 else ''))
                rem=act-power-time-other
                require(abs(rem)<1e-8,'closure')
                db['closure'].append(dict(**kw,delta_W=act,sum_power_effect_W=power,sum_time_effect_W=time,
                    sum_undivided_W=other,residual_W=rem,tolerance_W=1e-8))

def calculate():
    inventory()
    oldrows=hierarchy()
    global hardware
    hardware={p['hardware_id']:p for p in db['hardware']}
    oldwindows={p['window_id']:p for p in old('windows')}
    byuuid={}
    bysession={}
    ckpts=defaultdict(list)
    for r,marks,uuid,session,ck,epoch,sku,cap in it.chain(build_a(oldrows),build_b(oldrows)):
        bid=r['hardware_id']
        require(byuuid.setdefault(uuid,bid)==bid and bysession.setdefault(session,r['session_id'])==r['session_id'],'identity drift')
        require(sku==hardware[bid]['sku'] and cap==float(r['observed_cap_W']),'SKU drift')
        if ck:ckpts[ck].append((r,marks,epoch))
        for m in marks:
            oldw=oldwindows.pop(m['wid'])
            require(abs(float(oldw['mean_W'])-m['J']/(m['b']-m['a']))<1e-7 and oldw['run_id']==r['run_id'],'prior mismatch')
        event_tables(r,marks,epoch)
        if r['family_id']==A:portions(r,marks,epoch)
    require(not oldwindows and len(byuuid)==len(hardware)==len(set(byuuid.values())),'identity count')
    for k,pair in ckpts.items():
        (a,m,x),(b,n,y)=sorted(pair,key=lambda rec:rec[2])
        require(a['leg']=='save' and b['leg']=='resume' and a['original_job_id']==b['original_job_id'],'checkpoint')
        db['chains'].append(dict(original_job_id=a['original_job_id'],save_run=a['run_id'],resume_run=b['run_id'],
              gap_s=y-x-m[-1]['b'],same_board=a['hardware_id']==b['hardware_id'],before_logged=sum(t['units'] for t in m),
              resumed_logged=sum(t['units'] for t in n),combined_marked_J=sum(t['J'] for t in m+n),
              basis='matched checkpoint path; additive local counts; no replay or success log'))
    decompose()

def avg(rows,k):
    return st.fmean(float(r[k]) for r in rows)
def summary():
    pts=db['points']
    cfgs=group(pts,'config_id')
    for (config,),rr in cfgs.items():
        a=rr[0]
        rec=dict(config_id=config,source_version_id=a['source_version_id'],study=a['study'],phase=a['phase'],
                 gpu_sku=a['gpu_sku'],workload=a['workload'],calls=len(rr),boards=len({x['hardware_id'] for x in rr}),
                 sessions=len({x['session_id'] for x in rr}),jobs=len({x['original_job_id'] for x in rr}),
                 board_ids='|'.join(sorted(set(x['hardware_id'] for x in rr))),members='|'.join(x['run_id'] for x in rr),
                 units=sum(x['work_units'] for x in rr),windows=sum(x['windows'] for x in rr),
                 unit=a['unit'],valid_s=sum(x['valid_s'] for x in rr),
                 duration_weighted_W=sum(x['energy_kWh']*3600000 for x in rr)/sum(x['valid_s'] for x in rr))
        for var in ('mean_W','valid_s','energy_kWh','seconds_per_unit','J_per_unit'):
            v=np.array([x[var] for x in rr])
            rec.update({var+'_'+key:value for key,value in zip(['avg','min','p25','p50','p75','max','range','sd'],
                        [np.mean(v),min(v),*np.quantile(v,[.25,.5,.75]),max(v),np.ptp(v),np.std(v)])})
        if a['source_version_id']==A:
            rec.update(min_p05_W=min(x['p05_W'] for x in rr),max_p95_W=max(x['p95_W'] for x in rr))
        db['groups'].append(rec)
    def paired(left,right,kind,pairing=None):
        pairs=list(pairing) if pairing is not None else list(it.product(left,right))
        x,y=left[0],right[0]
        name=x['config_id']+'__'+y['config_id']
        matching='all combinations for two conditions; not independent' if pairing is None else 'paired identity'
        req=['mean_W']
        if kind!='task':
            req+=['seconds_per_unit','J_per_unit']
            if x['source_version_id']==B:
                req+=['valid_s','energy_kWh']
        for l,r in pairs:
            pair=dict(contrast_id=name,left=l['run_id'],right=r['run_id'],left_source_ids=l['source_version_id'],
                    right_source_ids=r['source_version_id'],same_board=l['hardware_id']==r['hardware_id'],
                    same_driver=l['driver']==r['driver'],same_cap=l['cap_W']==r['cap_W'],
                    same_torch=l['torch']==r['torch'],comparison=kind)
            for key in req:
                pair['change_'+key+'_pct']=100*(r[key]/l[key]-1)
            db['pairs'].append(pair)
        for metric in req:
            diff=[r[metric]-l[metric] for l,r in pairs]
            pct=[100*(r[metric]/l[metric]-1) for l,r in pairs]
            lval=avg(left,metric);rval=avg(right,metric)
            val=dict(contrast_id=name+'__'+metric,question_id='Q1' if kind=='task' else 'Q4',
                 left_group_ref=x['config_id'],right_group_ref=y['config_id'],
                 left_source_ids=x['source_version_id'],right_source_ids=y['source_version_id'],scope=scope,match_rule=matching,
                 controlled='single board, precision, study protocol' if kind=='task' else 'same task, batch, precision',
                 changed=kind,unknown='host, initial thermal state, skip decisions',independent_units='descriptive calls',
                 hardware_reuse=sum(l['hardware_id']==r['hardware_id'] for l,r in pairs),work_unit=x['unit'] if kind!='task' else '',
                 window_kind=x['phase']+'→'+y['phase'],weighting='equal invocation',metric=metric,
                 unit={'mean_W':'W','seconds_per_unit':'s/unit','J_per_unit':'J/unit','valid_s':'s','energy_kWh':'kWh'}[metric],
                 value0=lval,value1=rval,delta=rval-lval,dispersion_ref='boards/groups.csv',limitation=matching,
                 evidence_path='boards/pairs.csv',ratio_of_means_pct=(rval/lval-1)*100,mean_pair_pct=st.fmean(pct),
                 pair_pct_min=min(pct),pair_pct_max=max(pct),positive_pairs=sum(d>0 for d in diff),pairs=len(diff),
                 n0=len(left),n1=len(right),boards0=len({l['hardware_id'] for l in left}),boards1=len({r['hardware_id'] for r in right}))
            if kind=='task':
                val['larger_repeat_range_W']=max(np.ptp([q[metric] for q in g]) for g in (left,right))
                val['mean_diff_beats_range']=abs(rval-lval)>val['larger_repeat_range_W']
                val['separated_p05_p95']=(max(r['p95_W'] for r in left)<min(r['p05_W'] for r in right) or
                                      max(r['p95_W'] for r in right)<min(r['p05_W'] for r in left))
            db['contrasts'].append(val)
    core=group([r for r in pts if r['phase']=='core'],'gpu_sku','workload')
    for gpu in sorted({k[0] for k in core}):
        for a,b in it.combinations(['W3','W4','W5'],2):
            paired(core[gpu,a],core[gpu,b],'task')
    for k,v in group(pts,'study','phase','workload').items():
        grouped=group(v,'gpu_sku')
        for left,right in it.combinations(sorted(grouped),2):
            paired(grouped[left],grouped[right],'platform')
    for gpu in ['A100-80GB','H100','H200']:
        left,right=([r for r in pts if r['study']==s and r['gpu_sku']==gpu] for s in ('seed2193','seed2198'))
        matched=[(l,r) for l,r in it.product(left,right) if l['session_id']==r['session_id'] and l['hardware_id']==r['hardware_id']]
        require(len(matched)==4,'same board seed count')
        paired(left,right,'seed and order',matched)
    for k,rr in group([p for p in pts if p['study']=='E10'],'gpu_sku','workload').items():
        x,y=([r for r in rr if r['phase']==s] for s in ('steady','resume'))
        paired(x,y,'resume and board',[(a,b) for a,b in it.product(x,y) if a['original_job_id']==b['original_job_id']])
    for (family,rule,phase),rr in group(db['sensitivity'],'source_version_id','rule_id','phase').items():
        keep=[r for r in rr if r['bin_sd_W'] is not None]
        db['retention'].append(dict(source_version_id=family,rule_id=rule,phase=phase,method=rr[0]['method'],
               windows=len(rr),eligible_windows=sum(int(r['eligible']) for r in rr),
               calls=len(set(r['run_id'] for r in rr)),boards=len(set(r['hardware_id'] for r in rr)),
               median_span_s=st.median(r['event_span_s'] for r in rr),kept_seconds=sum(r['kept_1s'] for r in rr),
               optional_bins=sum(r['bins_1s'] for r in rr),valid_s=sum(r['valid_s'] for r in rr),
               tail_s=sum(r['tail_s'] for r in rr),traces_with_bins=len(keep),
               median_kept_time_s=st.median(r['retained_time_s'] for r in rr),
               median_sd_W=st.median(r['bin_sd_W'] for r in keep) if keep else None,
               median_first_W=st.median(r['first_W'] for r in keep) if keep else None,
               median_last_W=st.median(r['last_W'] for r in keep) if keep else None))
    pointmap={r['run_id']:r for r in pts}
    for x in db['simplification']:
        r=pointmap[x['window_id'][:8]]
        x.update(kind=x['window_id'].split('-')[-1],phase=r['phase'],workload=r['workload'])
    for k,rr in group(db['simplification'],'phase','kind','scale_s','alignment','representation').items():
        eligible=[r for r in rr if r['bins_kept']]
        if not eligible:continue
        q=[x['weighted_mae_W'] for x in eligible]
        db['mae_groups'].append(dict(phase=k[0],kind=k[1],scale_s=k[2],alignment=k[3],representation=k[4],
            attempts=len(rr),kept=len(q),kept_bins=sum(r['bins_kept'] for r in eligible),one_bin=sum(r['bins_kept']==1 for r in eligible),
            mean_mae_W=st.mean(q),median_mae_W=st.median(q),range_max_W=max(q),worst=eligible[np.argmax(q)]['window_id'],
            duration_weighted_mae_W=np.average(q,weights=[r['valid_s'] for r in eligible]),
            median_retain=st.median(x['retained_share'] for x in eligible)))
    for (family,),rr in group(pts,'source_version_id').items():
        for target in ['native unit','GPU board','900s','CPU/N/B/R','successful optimizer updates','full job']:
            valid=target in ['GPU board','native unit']
            db['coverage'].append(dict(question_id='Q4',source_version_id=family,target=target,scope=scope,
                  eligible_jobs=len(set(x['original_job_id'] for x in rr)) if valid else 0,
                  eligible_attempts=len(rr) if valid else 0,eligible_boards=len(set(x['hardware_id'] for x in rr)) if valid else 0,
                  eligible_windows=sum(x['windows'] for x in rr) if valid else 0,usable_s=sum(x['valid_s'] for x in rr) if valid else 0,
                  omitted_count=0 if valid else len(rr),limitation='marked task windows only' if valid else 'no compatible measurements or complete boundaries',
                  evidence_path='boards/points.csv'))
    for r in old('inventory'):
        if r['status']=='training':
            db['inventory'].append(r)
    for r in old('hardware'):
        key=r['hardware_id']
        h=hardware[key]
        db['corrections'].append(dict(check_id='R03',topic='specs',upstream_ref='boards/hardware.csv',original_key=key,
          corrected_key=key,before='no bandwidth, dense TFLOPS or spec W',after=f"{h['memory_bandwidth_GB_s']}|{h['dense_compute_TFLOP_s']}|{h['spec_power_W']}",
          basis=h['spec_refs'],affected_rows=1,affected_findings='no changes to measured labels',unresolved=h['missing_reason'],
          correction_path='boards/hardware.csv',evidence_path='boards/sources.csv'))
    for code,topic,before,after,n,path in [('R04','W3 logs','main window only in headline','main, before saving and after recovery',18,'groups'),
           ('R05','idle bins','mixed families','separate measurement methods and durations',490,'retention')]:
        db['corrections'].append(dict(check_id=code,topic=topic,upstream_ref='boards/*.csv',original_key='S15',corrected_key='S15a|S15b',
           before=before,after=after,basis='original logs',affected_rows=n,affected_findings='conditional rankings and variability',
           unresolved='no successful updates or full job',correction_path=f'boards/{path}.csv',evidence_path='boards/report.md'))
    for r in db['runs']:
        require(r['hardware_id'] in hardware,'unknown board')
    for name,items in db.items():
        if name in ('sources','protocol_check'):continue
        for row in items:
            rid=row.get('run_id') or row.get('window_id') or row.get('mask_id')
            key=(rid[:9] if rid.startswith(B) else rid[:8]) if rid else ''
            if key in pointmap:
                row.setdefault('source_version_id',pointmap[key]['source_version_id'])
            row.setdefault('source_id','S15')

REPORT = """# S15 单卡训练证据复核

## 范围、来源与身份

观测只到训练时参与的 GPU 板。板额定值、上限、空闲、任务均值及节点输入分别处理。S15a 的 123 次调用来自 93 条作业链、67 个容器、66 块板。core 含 7 型号各一块板，每块板在同一会话内做 3 任务各 3 次。E10 含 30 条保存再恢复链，恢复时全部换板。S15b 的 46 次调用涉及 34 个容器、34 块板，其中 12 块各测两种种子。合计 169 次、139 个逻辑作业、100 块去重板。没有可核实的整机卡数、CPU、其他设备或输入总表，也没有相同配置下参与卡数变化的实验。

- [定时循环与启动器](https://github.com/prawalpokharel/mlsysim-serverless-gpu-energy-raw/tree/0e712768876ddcc2505d0690c537e0ed3628898b/collection)中 a_modal.py 第 94–117、232–237、277–294 行申请单 GPU，a_runner.py 第 90、104–128、291–322、361–418 行记录 NVML 0 和单 CUDA 工作负载。protocol_check.csv 给出 7 项发布执行版本哈希核对，利用相邻版本补齐源文件，忽略说明文字后语法树或配置一致。逐次调用没有绑定该哈希，故工作量推导仍以公开实现与日志一致为条件。
- [定量循环与计量](https://github.com/harvard-edge/cs249r_book/tree/b50b788ba87a2174233c394bf052b8ff214a83cb/mlsysim/paper)按 manifest、计划、执行脚本哈希与逐条日志还原，每个试验起止处均记录一个计算进程。无法证明整个观测期宿主机独占。
- sources.csv 记录官方来源、版本、失败项与替代入口，inventory.csv 保留归档定位与任务索引。S15a 仓库标注 Apache-2.0，S15b 数据再分发授权未单独确认。本目录仅提供衍生研究表。未执行外部脚本。fingerprints.csv 为本分支使用的文件校验，原始材料沿用 Step1 受控路径。

## 规格与工作量复核

R03 对 100 块板按 SKU 核规格，查到容量、带宽、稠密 FP16 或注明的混合精度参考值。99 条有功率规格参照。BRD068 默认和观测限制均为 500 W，[A100 SXM 80 GB](https://www.nvidia.com/en-us/data-center/a100/)标准值 400 W，定制散热最高 500 W，未确定具体配置，故 spec_power_W 留空。H100、H200 按 [Modal](https://modal.com/docs/guide/gpu) 对应 SXM，H200 采用[厂商 LP1944](https://lenovopress.lenovo.com/lp1944-nvidia-h200-141gb-gpu)约 990 TFLOP/s 稠密值。B200 的 13 块按 [HGX](https://docs.nvidia.com/reference-architectures/hgx-ai-factory-h100-h200-b200/components)和[厂商 LP2226](https://lenovopress.lenovo.com/lp2226-thinksystem-nvidia-b200-180gb-1000w-gpu)给系列参考，180 GB、最高 8 TB/s、最高 1 kW，计算参考 2250 TFLOP/s。具体整机型号未核实。联想本地 HTML 响应为访问提示，在线规格与其他厂商页交叉参照。L4 的稀疏 242 依脚注折半，T4 的 320 GB/s 仅为下界。上限观测值不可当作事前配置。

S15a 使用合成驻留数据和 AMP，单循环无梯度累积。W3 为 Qwen2.5-1.5B-Instruct 的 LoRA，秩 16、alpha 32，q/k/v/o 投影，训练参数 4,358,144，批 2、长度 512。W5 为 GPT-2 小型结构，124,439,808 参数，批 4、长度 1024。两者 AdamW、各 8 批循环使用，按输入作为标签及移位损失实现，每次记录循环分别有 1024、4096 个合成位置和 1022、4092 个理论标签。不能换算为去重语料或真实业务有效词元。W4 为 ResNet，SGD，批 128、224×224，两批轮换，日志按图像数计。work.csv 的已完成口径为局部记录增量，无法从 GradScaler 调用确认成功更新或跳步，无法识别检查点重放。E10 跨调用间隔中位 132.11 s（7.57–4070.44 s），不跨板补电量。

## 同板任务差异与阶段对照

以下均为观测描述。points.csv 每调用一行，groups.csv 按配置列支持数、等权及时间加权汇总。pairs.csv 的叉乘重复使用同一记录，不能作为独立样本。contrasts.csv 保留相近及方向相反的情形。

1. H100 同板 BRD063 上 W3、W4、W5 核心期平均 234.89、504.87、506.96 W，各自重复极差 8.38、11.54、10.16 W。W3 三次中最高的秒功率 P95 为 246.64 W，仍低于 W5 三次中最低的 P05 496.76 W。W5 与 W4 仅差 2.08 W。A10 同板分别 149.45、149.41、149.51 W。21 个同板任务对中 15 个均值绝对差超过两侧较大重复极差，11 个跨重复 P05–P95 包络不重叠。任务、批量、计算结构与数据形状一起变化，无法单独归因。
2. R04 的 W3 从 H100 到 H200，core 平均 180.052→180.121 s，各 3 次合计 3795→3076 次循环，234.89→205.31 W，33.43→36.07 J/循环。保存前 steady 为 60.095→60.064 s，927→1015 次，199.63→202.74 W，39.84→36.01 J/循环。恢复后 resume 为 60.090→60.105 s，1043→844 次，209.49→190.32 W，36.21→40.97 J/循环。依次取 9 个两两组合的相对差均值，瓦数变动约 −12.57%、+2.24%、−9.10%，单位能耗约 +7.91%、−8.17%、+13.14%。这是逐对比值均值，与组均值之比有别。保存前仅 6/9 对同时升功率降单耗。core 每型号仅一块，E10 每侧每阶段 3 块，板、环境和时间变化使型号排名缺乏稳定依据。
3. S15b 的 boards 计划每型号 4 块，ResNet50 合成训练批 256、SGD、混合精度，每次调用 10 段各 150 次正式循环。A100-80GB、H100、H200 分别为 382.66、594.21、657.20 W，148.75、79.85、66.36 s，15.81、13.18、12.11 Wh。总时长为十段有效时间之和，排除预热试验、段外准备、每段预热及 idle，不能当成连续作业耗时或完整作业电量。

## 计量、状态与简化

events.csv、time_energy.csv 共 1504 个计数器端点阶段，S15a 492 个，S15b 1012 个，含预热。按两端 mJ 差除 1000 得 J，再除有效秒得 W。windows.csv 另有 246 个取样视图，main 为主任务、all 为单次调用内全部有标记阶段，二者重合且均与端点表重合，禁止相加。work.csv 的 722 行含预热。主分析不跨间隙积分，间隔大于本序列中位数三倍即断开。取样与端点差含未覆盖时间、刷新与时钟误差，非独立电表校准。sensitivity.csv 保留 2/3 倍和 95%/99% 覆盖交叉组合、左保持及梯形对照。

R05 单独对待两种 idle。S15a 保存后等待 30 段，中位 60.005 s，用相邻 mJ 差按时间分配，保留 1795/1800 个整秒。各段有效秒箱按时长加权标准差的中位数为 0.797 W，首末保留箱功率中位 120.96→119.16 W。S15b 正式试验内 idle 460 段，中位 5.006 s，mW 轮询线性插值后裁边积分，保留 2300/2300 秒，标准差中位 102.594 W，首末 385.35→124.01 W。短段含明显回落，且读数路径不同。提高到 99% 整段覆盖时前者仍合格 28/30，后者 460/460。不能合并为稳态空闲基线。见 retention.csv、seconds.csv。

S15a 的 events 与按功率划分的状态分层核算。秒网格在事件边、有效观测首尾及缺口处断开。以主任务时间加权中位的 50%、90% 分低中高，替代阈值取执行上限的 50%、80%。主任务相对低谷共 7 段，最长 2 s，未达 5 s。H100 W5 减 W3 的主期取样净差 272.065 W，按相对阈值落入共同状态内的功率水平差，按统一上限阈值全部落入非共同状态。全阶段按事件标记分解，水平项 270.994 W，时长占比项 0.709 W，合计 271.703 W。共同状态按两组平均权重乘功率差与平均功率乘权重差对称分摊，非共同项只保留净贡献。分解依赖定义，不代表因果。见 thresholds、intervals、states、dips、decomposition、closure 各表。

G 的逐箱数据见 bins.csv，保留与尾段见 simplification.csv。先在每个调用内按有效秒对 60 s 箱的绝对误差加权，再对调用等权。E10 保存侧全阶段含预热、保存与等待，起点对齐 30 次、120 箱，整段常数和按事件分段均值的误差为 64.264、1.431 W。按有效时长跨调用加权为 64.272、1.431 W。常数法最差为 S15a-041 的 164.56 W。仅在长低谷可分的 20 次、80 箱共同支持上，常数、事件、保留至少 5 s 深谷的表示为 81.879、1.829、5.205 W。另外 10 次无可分长低谷。推迟 30 s 后常数与事件为 43.811、1.503 W，UTC 对齐 60.664、1.309 W，支持箱数分别降至 92 和 103。core 主期 63 次、189 箱常数误差 1.023 W，单一事件与常数重合。E10 主期只有一箱，近零误差主要来自同窗平均。S15b 单段不足 60 s，两来源均无连续 900 s，拒绝拼段。所有均值和边界来自事后资料，只衡量已观测曲线信息损失。

## 适用条件与核验

最少应保留计划任务、训练方法、工作单位、模型形状、批量、长度、硬件及参与卡数，另收集预热、存取与恢复计划。缺工作量或时段安排时无法从单次功率推出整次能耗。功率上限实际读数、测得时长、任务完成量、运行时状态与等待均只作标签或诊断。后续验证需整条作业链、同板及会话隔离，并补多卡和节点输入实测。此处未拟合模型。

在 Training/step2 下运行 python -B src/boards.py --out . 可离线重建，python -B tests/boards_review.py --out . 可单独复核。独立程序从归档和试验原件另行核算端点、秒箱波动、逐对差与起点对齐常数及事件分钟积分。复核中发现首末采样边界需显式切分，已修正后复算。verification.json 给出计数、绝对误差及范围。状态分摊仅核闭合，未独立复作全部分段和替代对齐。
"""

def run(out):
    out=(Path(out)/'boards').resolve()
    require(out.is_relative_to(BASE),'output must remain inside Training/step2')
    db.clear()
    art.clear()
    calculate()
    summary()
    for p,h in art.items():
        require(sha((BASE.parents[1]/p).read_bytes())==h,'input changed')
        db['fingerprints'].append(dict(path=p,before=h,after=h))
    out.mkdir(parents=True,exist_ok=True)
    for name,data in db.items():
        output(out,name,data)
    import runpy
    review=runpy.run_path(str(BASE/'tests/boards_review.py'))['run'](out)
    (out/'verification.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf8')
    (out/'report.md').write_text(REPORT,encoding='utf8')
    print({k:len(v) for k,v in db.items()})
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',default='.')
    run(parser.parse_args().out)
