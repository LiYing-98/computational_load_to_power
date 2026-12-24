"""S15. Offline board-energy audit. Reads data only, never imports the upstream harness."""
import argparse
import csv
import hashlib
import io
import itertools as it
import json
import math
import statistics as st
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
RAW = ROOT / "Node/step2/evidence/raw"
KIT = HERE / "Training_step1_kit/templates"
URL_A = 'https://github.com/prawalpokharel/mlsysim-serverless-gpu-energy-raw/releases/tag/v1'
URL_B = 'https://github.com/harvard-edge/cs249r_book/tree/b50b788ba87a2174233c394bf052b8ff214a83cb/mlsysim/paper/data'
A, B = 'S15a', 'S15b'
PREFIX = 'serverless-gpu-energy-raw-v1/'
STUDIES = ['A4_gpu-energy', 'A4_gpu-energy-boards', 'A4_gpu-energy-workloads', 'A4seed2193', 'A4seed2198']
PLANS = ['original','boards','workloads','seed2193','seed2198']
PHASE = {'setup_start':'pre_setup', 'warmup_start':'setup','train_start':'setup','window_start':'warmup',
         'window_end':'core', 'steady_start':'warmup','save_start':'steady','save_end':'save',
         'idle_end':'idle','load_end':'load','resume_end':'resume'}
UNIT = dict(W3='LoRA logged iteration',W4='image',W5='GPT2 logged iteration',R50='ResNet loop')
METHOD = dict(W3='LoRA r16 alpha32 q/k/v/o',W4='random-init vision training',W5='random-init GPT2-shaped training',R50='random-init vision SGD')
SCOPE = 'single_active_GPU_board'
EVID = 'NVML board counter'
REF = 'boards/'
def digest(b):
    return hashlib.sha256(b).hexdigest()

def readcsv(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def groups(rs, key):
    result=defaultdict(list)
    for row in rs:
        result[key(row)].append(row)
    return result

def check(x, msg):
    if not x:
        raise ValueError(msg)

def read(raw):
    return json.loads((RAW/raw).read_bytes())

def exclude(db, ref, lvl, target, why, status='excluded'):
    db['exclusions'].append(dict(record_id=ref,record_level=lvl,source_id='S15',target=target,decision=status,
                                primary_reason=why,evidence_path=REF+'inventory.csv'))

def save_csv(out,name,rows):
    cols=[]
    for path in KIT.rglob(name+'.csv'):
        with path.open(encoding='utf-8-sig') as f:
            cols.extend(next(csv.reader(f)))
    cols=list(dict.fromkeys(it.chain(cols,*(row.keys() for row in rows))))
    with (out/(name+'.csv')).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols,lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k:format(v,'.15g') if isinstance(v,(float,np.floating)) else v for k,v in row.items()})

def quantiles(x,weights):
    order=np.argsort(x)
    p=np.cumsum(weights[order])
    return x[order[np.searchsorted(p,p[-1]*np.array([.05,.25,.5,.75,.95]))]]

def sample_integral(t,p,energy,dt,limit,query):
    """Return cumulative valid seconds, J (counter if available), trapezoid J, left-hold J."""
    inside=(dt<=limit)&(dt>0)&np.isfinite(p[:-1])&np.isfinite(p[1:])&(p[1:]>=0)&(p[:-1]>=0)
    if energy is not None:
        inside &= np.diff(energy)>=0
    query=np.clip(query,t[0],t[-1])
    i=np.clip(np.searchsorted(t,query,side='right')-1,0,len(t)-2)
    frac=(query-t[i])/dt[i]
    def integral(y, slope=0.):
        return np.r_[0,np.cumsum(inside*y)][i]+inside[i]*(frac*y[i]+(frac**2-frac)*np.asarray(slope)[i] if not np.isscalar(slope) else frac*y[i])
    left=dt*p[:-1]
    correction=dt*np.diff(p)*.5
    trap=integral(left+correction,correction)
    return (integral(dt),integral(np.diff(energy)/1000) if energy is not None else trap,trap,integral(left))

def trace_stats(db,r,win,t,p,energy,primary):
    dt=np.diff(t)
    check((dt>0).all() and (p>=0).all() and np.isfinite(p).all(), 'bad trace '+r['run_id'])
    if energy is not None:
        check((np.diff(energy)>=0).all(), 'energy counter reset')
    a,b=win['t0_s'],win['t1_s']
    duration=b-a
    median=np.median(dt)
    chan='NVML sampled energy' if energy is not None else 'NVML polled power'
    span=(t[:-1]<b)&(t[1:]>a)
    lengths=np.maximum(0,np.minimum(t[1:],b)-np.maximum(t[:-1],a))
    valid=span&(dt<=3*median)
    w=lengths[valid]
    if energy is None:
        left=np.maximum(t[:-1],a)
        right=np.minimum(t[1:],b)
        mid=((left-t[:-1])+(right-t[:-1]))/(2*dt)
        values=(p[:-1]+mid*np.diff(p))[valid]
    else:
        values=(np.diff(energy)/1000/dt)[valid]
    basis=dict(window_ref=win['window_id'],run_id=r['run_id'],phase=win['phase'],channel_id=chan,
               scope=SCOPE,bin_origin=a,family_id=r['family_id'],workload=r['workload'],gpu_sku=r['gpu_sku'])
    rec=dict(**basis,median_period_s=median,n_samples=int(((t>=a)&(t<b)).sum()),elapsed_s=duration,
             max_interval_s=dt[span].max() if span.any() else None,gaps_3x=int((span&(dt>3*median)).sum()),
             gaps_2x=int((span&(dt>2*median)).sum()),counter_mean_W=win['mean_W'],
             counter_kWh=win['energy_kWh'],counter_plateaus_n=int((values==0).sum()))
    if len(w):
        m=np.average(values,weights=w)
        v=np.sqrt(np.average((values-m)**2,weights=w))
        rec.update(time_mean_W=m,time_sd_W=v,time_cv_pct=100*v/m if m>0 else None)
        rec.update(dict(zip(['p05_W','p25_W','p50_W','p75_W','p95_W'],quantiles(values,w))))
    for multiple,cov in ((3,.95),(2,.99)):
        sec,j,trap,left=(np.diff(x)[0] for x in sample_integral(t,p,energy,dt,multiple*median,np.array([a,b])))
        rec[f'coverage_{multiple}x']=min(1,max(0,sec/duration))
        rec[f'usable_{multiple}x']=bool(sec>=cov*duration)
        if sec>0:
            rec[f'sampled_W_{multiple}x']=j/sec
            rec[f'trapezoid_W_{multiple}x']=trap/sec
            rec[f'hold_W_{multiple}x']=left/sec
            if win['mean_W']>0:
                rec[f'trap_vs_counter_pct_{multiple}x']=100*(trap/sec/win['mean_W']-1)
        for size in (1,60,900):
            n=int(duration//size)
            if not n and (multiple!=3 or not primary):
                continue
            edges=np.arange(n+1)*size+a
            secs,J=(np.diff(x) for x in sample_integral(t,p,energy,dt,multiple*median,edges)[:2])
            good=(secs>=cov*size)
            power=J[good]/secs[good]
            row=dict(**basis,trace_id=f"{win['window_id']}-{size}s-{multiple}x",scale=f'{size}s',
                     start_s=a,end_s=edges[-1],n_bins=n,valid_bins=len(power),tail_s=b-edges[-1],
                     coverage=min(1,secs.sum()/(size*n)) if n else None,valid_s=secs[good].sum(),
                     peak_resolution_s=size,rule=f'{multiple}x/{cov}',status='usable' if len(power) else 'unavailable',
                     reason='' if len(power) else ('shorter than bin' if not n else 'coverage'))
            if len(power):
                avg=J[good].sum()/secs[good].sum()
                row.update(mean_W=avg,peak_bin_W=max(power),energy_kWh=J[good].sum()/3600000,
                           bin_sd_W=np.sqrt(np.average((power-avg)**2,weights=secs[good])),min_bin_W=min(power),
                           peak_mean_ratio=max(power)/avg if avg else None)
                if len(power)>=4:
                    quarter=len(power)//4
                    row['late_minus_early_W']=power[-quarter:].mean()-power[:quarter].mean()
            db['temporal'].append(row)
            if multiple==3 and size==1 and energy is not None:
                for k in range(n):
                    db['bins_1s'].append(dict(run_id=r['run_id'],window_ref=win['window_id'],phase=win['phase'],
                         elapsed_s=edges[k],coverage=min(1,secs[k]),W=J[k]/secs[k] if good[k] else None))
    db['trace_checks'].append(rec)

def add_win(db,r,phase,t0,t1,e0,e1,loc,interval,work=None,index='',primary=False,**extra):
    check(t1>t0 and e1>=e0,'invalid mark')
    key=r['run_id']+'-'+index+phase
    J=(e1-e0)/1000
    dur=t1-t0
    row=dict(window_id=key,run_id=r['run_id'],hardware_id=r['hardware_id'],channel_id='NVML cumulative mJ',
             device_set=r['hardware_id'],scope=SCOPE,phase=phase,phase_basis='source marks',
             timebase='relative s from NVML ready' if r['family_id']==A else 'meter perf_counter s',
             t0_s=t0,t1_s=t1,valid_s=dur,coverage=1,mask_id=key,sample_interval_s=interval,
             measure_kind='counter delta',evidence_type=EVID,mean_W=J/dur,energy_kWh=J/3600000,
             energy_basis='(end_mJ-start_mJ)/3.6e9',eligible_target='phase GPU only',raw_locator=loc,
             start_mJ=e0,end_mJ=e1,work_units=work,unit=UNIT[r['workload']] if work else None,
             main=int(primary),family_id=r['family_id'],**extra)
    db['windows'].append(row)
    return row

def point(db,r,wins):
    d=math.fsum(x['valid_s'] for x in wins)
    e=sum(x['end_mJ']-x['start_mJ'] for x in wins)/1000
    units=sum(x['work_units'] for x in wins)
    row={k:r[k] for k in ['run_id','family_id','original_job_id','config_id','workload','gpu_sku','hardware_id',
                           'session_id','seed','batch_size','study','repeat','torch_version','model_id','training_method']}
    row.update(phase=wins[0]['phase'],valid_s=d,energy_kWh=e/3600000,mean_W=e/d,work_units=units,
               unit=wins[0]['unit'],seconds_per_unit=d/units,J_per_unit=e/units,windows_n=len(wins),
               windows='|'.join(w['window_id'] for w in wins))
    db['plot'].append(row)

def add_hardware(db,identity,run,name,mem,watts,driver,tag,default):
    id_=identity.setdefault(name,f'BRD{len(identity)+1:03d}')
    db['board_map'].append(dict(run_id=run['run_id'],hardware_id=id_,source='NVML uuid exact match; ID withheld',
                                session_id=run['session_id']))
    if not any(r['hardware_id']==id_ for r in db['hardware']):
        db['hardware'].append(dict(hardware_id=id_,source_id='S15',device_id=id_,device_role='participating board',
            sku=tag,memory_GB=mem,precision='FP16 autocast',observed_cap_W=watts,source_ref=run['origin_ref'],
            evidence_type='NVML identity',notes='Memory total in decimal GB. Physical host and unobserved cards unknown.',
            driver_version=driver,default_limit_W=default))
    run.update(hardware_id=id_,cluster_id=id_,observed_cap_W=watts)
    return id_

def serverless(db,ids):
    archive=RAW/'A4_telemetry.tar.gz'
    sha=digest(archive.read_bytes())
    check(sha=='cfb040e9dcc13c536e5eb54b5f964f585595a4fe65b1750777e3d003b050f363','archive mismatch')
    manifest=RAW/'A4_serverless-gpu-energy_runs_manifest.csv'
    source=readcsv(manifest)
    idx={r['run_id']:r for r in source}
    check(len(idx)==len(source),'duplicate archive keys')
    pending=defaultdict(dict)
    sessions={}
    jobs={}
    counts=Counter()
    pairs=defaultdict(dict)
    with tarfile.open(archive,'r|gz') as tf:
        for m in tf:
            if not m.isfile():
                continue
            if m.name==PREFIX+'runs_manifest.csv':
                check(tf.extractfile(m).read()==manifest.read_bytes(),'manifest mismatch')
            if not m.name.startswith(PREFIX+'raw/'):
                continue
            _,_,key,fname=m.name.split('/')
            line=idx[key]
            h=line[fname.replace('.','_')+'_sha256']
            body=tf.extractfile(m).read()
            check(h==digest(body),'archive file hash mismatch')
            counts[key]+=1
            if line['workload'] in ('W3','W4','W5'):
                check(fname not in pending[key],'duplicate file')
                pending[key][fname]=body
    for n,line in enumerate(source,2):
        key=line['run_id']
        include=key in pending
        summary=dict(family_id=A,source_locator=f'{manifest.name}:{n}',archive_key=key,files_checked=counts[key],
                     meta_sha256=line['meta_json_sha256'],description=line['workload'],original_use=line['used_in'],
                     status='training' if include else 'non-training',run_id='')
        db['inventory'].append(summary)
        if not include:
            exclude(db,key,'archive record','training branch','non-training workload')
            continue
        files=pending.pop(key)
        m=json.loads(files['meta.json'])
        s=json.loads(files['summary.json'])
        phase=m.get('e10_phase') or 'core'
        w=m['workload']
        gpu=m['gpu_sku']
        check(m['run_id']==key and m['END'] and line['gpu_uuid']==m['gpu_uuid'] and w==line['workload'] and
              m['counter_available'] and m['gpu_name']==line['gpu_name'] and int(line['repeat'])==m['repeat_index'],'meta mismatch')
        check(phase in ('core','resume','save'),'unknown leg')
        loc=f'{archive.name}!{PREFIX}raw/{key}/'
        ck=m['checkpoint_path'].removeprefix('/vol/') if phase=='resume' else m.get('checkpoint_path_on_volume',key)
        if phase!='core':
            check(Path(ck).stem==m['run_key'].replace('E10resume','E10save'),'checkpoint identity')
        session=sessions.setdefault(m['container_id'],f'S15a-C{len(sessions)+1:03}')
        job=jobs.setdefault(ck,f'S15a-J{len(jobs)+1:03}')
        rid=f'S15a-{n-1:03}'
        summary['run_id']=rid
        info=m['workload_info']
        marks=m['marks']
        epoch=marks[0]['t_epoch_s']
        batch=info['batch_size']
        seq=info.get('seq_len')
        run=dict(run_id=rid,source_id='S15',family_id=A,original_job_id=job,attempt_id=key,
                 config_id=f'S15a-{phase}-{gpu}-{w}',session_id=session,run_state='record complete',
                 workload=w,training_method=METHOD[w],model_id=m['model_id'],precision=m['precision'],
                 num_nodes=1,gpus_active=1,gpu_sku=gpu,seq_len=seq,batch_size=batch,origin_ref=loc+'meta.json',
                 study=m['experiment'],repeat=m['repeat_index'],seed=m['seed'],torch_version=m['torch_version'],
                 model_revision=m['model_revision'],transformers_version=m['transformers_version'],
                 trainable_params=info.get('trainable_params'),params=info.get('params'),leg=phase,
                 marker_epoch_s=epoch,marked_start_utc=m['start_utc'],marked_end_utc=m['end_utc'],
                 raw_flags='|'.join(m['flags']),notes='Batch reported. No update-success, masks, accumulation or full wall clock.')
        db['runs'].append(run)
        bid=add_hardware(db,ids,run,m['gpu_uuid'],m['memory_total_gb'],m['enforced_power_limit_w'],
                         m['driver_version'],m['gpu_name'],m['default_power_limit_w'])
        samples=pq.read_table(io.BytesIO(files['samples_nvml.parquet']),columns=['t_epoch_s','power_w','energy_mj'],
                                use_threads=False)
        t,p,c=(arr.to_numpy() for arr in samples.columns)
        t=t-epoch
        u=np.loadtxt(io.BytesIO(files['units.csv']),delimiter=',',skiprows=1,ndmin=2)
        u[:,0]-=epoch
        check((np.diff(u[:,0])>0).all() and (u[:,1]==(128 if w=='W4' else 1)).all(),'unexpected work units')
        starts=marks[:-1]
        check(len(starts)==len(s['segments']),'phase count mismatch')
        primary=[]
        for i,(l,h,seg) in enumerate(zip(starts,marks[1:],s['segments'])):
            start=l['t_epoch_s']-epoch
            end=h['t_epoch_s']-epoch
            step=PHASE[h['name']]
            main=(step in ('core','steady','resume'))
            select=(u[:,0]>start)&(u[:,0]<=end)
            units=int(u[select,1].sum())
            row=add_win(db,run,step,start,end,l['e_mj'],h['e_mj'],loc+f'meta.json#marks[{i}:{i+2}]',
                        float(line['nvml_period_s']),units or None,primary=main,mark_pair=seg['segment'],
                        boundary_read_s=l['read_s']+h['read_s'],unit_events=int(select.sum()) or None,
                        scheduled_positions=units*batch*seq if units and seq else None)
            check(seg['segment']==l['name']+'->'+h['name'],'wrong mark labels')
            row.update(source_duration_error_s=abs(row['valid_s']-seg['duration_s']),
                       source_counter_error_J=abs((h['e_mj']-l['e_mj'])/1000-seg['energy_counter_j']))
            check(row['source_counter_error_J']<=1e-7 and row['source_duration_error_s']<=1e-8,'source delta mismatch')
            if units:
                gaps=np.diff(np.r_[start,u[select,0]])
                row.update(event_gap_median_s=np.median(gaps),event_gap_max_s=max(gaps),tail_s=end-u[select][-1,0])
            if main:
                check((l['t_epoch_s'],h['t_epoch_s'],l['e_mj'],h['e_mj'])==
                      (m['t0_epoch_s'],m['t1_epoch_s'],m['e0_mj'],m['e1_mj']),'main boundary mismatch')
                check(units==s['work_units'] and units>0,'unit mismatch')
                row['source_power_error_W']=abs(row['mean_W']-s['mean_power_w'])
                check(row['source_power_error_W']<=1e-7,'mean power mismatch')
                primary.append(row)
                run.update(observed_units=units,unit=UNIT[w],unit_events=row['unit_events'],
                           nominal_positions=row['scheduled_positions'])
            trace_stats(db,run,row,t,p,c,main)
        check(len(primary)==1,'primary window count')
        point(db,run,primary)
        if phase!='core':
            check(phase not in pairs[ck],'duplicate leg')
            pairs[ck][phase]=(run,db['plot'][-1],marks[0]['t_epoch_s'],marks[-1]['t_epoch_s'])
    for legs in pairs.values():
        a,x,_,last=legs['save']
        b,y,first,_=legs['resume']
        for k in ('workload','gpu_sku','repeat','seed','batch_size','original_job_id','model_id','model_revision'):
            check(a[k]==b[k],'incompatible legs')
        check(first>=last,'resume precedes save')
        db['pause_links'].append(dict(job=a['original_job_id'],save_leg=a['run_id'],resume_leg=b['run_id'],
            key_match='checkpoint path, workload, GPU SKU, seed, repeat, model revision',same_board=a['hardware_id']==b['hardware_id'],
            steady_units=x['work_units'],resume_units=y['work_units'],gap_s=first-last,
            steady_W=x['mean_W'],resume_W=y['mean_W'],steady_J_unit=x['J_per_unit'],resume_J_unit=y['J_per_unit'],
            note='Independent containers. Unmeasured gap excluded. No interpolation across sessions.'))
    db['sources'].append(dict(source_id='S15',seed_id='S15',source_name='MLSys·im serverless raw',
        history_path='Node/step2/evidence/raw/'+archive.name,url=URL_A,family_id=A,version='v1',accessed_at='2026-12-24',
        license='Apache-2.0 archive LICENSE',access_status='verified local cache',locator=PREFIX+'runs_manifest.csv',
        sha256=sha,task_scope='W3 W4 W5',channels='NVML mJ / power W, units, phase marks, auxiliary SMI',
        evidence_type=EVID,allowed_use='phase, per logged unit, GPU only',outcome=f'{len(source)} records, {len(jobs)} training chains',
        reason='No CPU or node feed',evidence_path=REF+'inventory.csv'))

def fixed_trials(db,ids):
    byhash={digest(path.read_bytes()):path for path in sorted(RAW.glob('A4r*_manifest.json'))}
    bytrial={digest(path.read_bytes()):path for path in sorted(RAW.glob('A4*trials.jsonl'))}
    for path in sorted((HERE/'.runtime/boards').glob('seed-*/*/*.json*')):
        if path.name not in ('manifest.json','trials.jsonl'):
            continue
        h=digest(path.read_bytes())
        catalog=byhash if path.name=='manifest.json' else bytrial
        check(h not in catalog,'duplicate cache file')
        catalog[h]=path
        url=URL_B.replace('github.com/harvard-edge/cs249r_book/tree','raw.githubusercontent.com/harvard-edge/cs249r_book')
        db['cache'].append(dict(path=path.relative_to(HERE).as_posix(),sha256=h,bytes=path.stat().st_size,
                            source_url=url+f'/gpu-energy-seeds/{path.parents[1].name}/runs/{path.parent.name}/{path.name}'))
    check(len(byhash)==len(bytrial)==60,'missing or duplicate manifests/trials')
    def short(path):
        return path.name if path.parent==RAW else path.relative_to(HERE).as_posix()
    containers={}
    treated=set()
    for g,prefix in enumerate(STUDIES):
        name=PLANS[g]
        source=read(prefix+'_summary.provenance.json')
        plan=read(prefix+'_plan.json')
        planhash=digest((RAW/(prefix+'_plan.json')).read_bytes())
        table=RAW/(prefix+'_summary.csv')
        check(source['summary_sha256']==digest(table.read_bytes()) and planhash==source['plan_sha256'],'publication fingerprint')
        plans={item['id']:item for item in plan['configs']}
        db['sources'].append(dict(source_id='S15',seed_id='S15',source_name='MLSys·im '+name,
            history_path='Node/step2/evidence/raw/'+prefix+'_summary.provenance.json',url=URL_B,family_id=B,
            version='plan '+name+' seed '+str(plan['seed']),accessed_at='2026-12-24',
            license='No specific data license in local plan files. Derived analysis only.',
            access_status='local verified manifests and trials' if g<3 else 'official archive downloaded and SHA verified',
            locator=prefix+'_summary.csv',sha256=source['summary_sha256'],task_scope='ResNet-50 synthetic',
            channels='NVML mJ + power mW',
            evidence_type=EVID,allowed_use='150 scheduled iterations per trial, GPU only',
            outcome='see inventory',reason='single board. No skipped-update log.',evidence_path=REF+'summary_check.csv'))
        for r in source['runs_excluded']:
            db['inventory'].append(dict(family_id=B,source_locator=prefix+'_summary.provenance.json',archive_key=r['run'],
                original_use='excluded by author',status='excluded',description=' | '.join(r['problems'])))
            exclude(db,name+'-'+r['run'],'publication reference','candidate board trial',' | '.join(r['problems']))
        for n,entry in enumerate(source['runs_used']):
            manifest=byhash.get(entry['manifest_sha256'])
            inv=dict(family_id=B,source_locator=prefix+'_summary.provenance.json',archive_key=entry['run'],
                     meta_sha256=entry['manifest_sha256'],original_use=name,status='summary only')
            db['inventory'].append(inv)
            check(manifest is not None,'missing manifest')
            m=json.loads(manifest.read_bytes())
            trials=bytrial[m['trials_sha256']]
            check(trials not in treated,'repeated trials')
            treated.add(trials)
            serial=m['device']['uuid']
            gpu=m['device_key']
            check(m['plan_sha256']==planhash and serial==entry['gpu_uuid'] and
                  m['device']['name']==plan['devices'][gpu]['expected_name'],'manifest identity mismatch')
            check(m['harness_sha256']['measure_gpu_energy.py']==digest((RAW/'A4_scripts_measure_gpu_energy.py').read_bytes()) and
                  m['harness_sha256']['gpu_energy_protocol.py']==digest((RAW/'A4plus_protocol.py').read_bytes()),'measurement code discrepancy')
            inv.update(manifest=short(manifest),trials=short(trials),trial_sha256=m['trials_sha256'],files_checked=2)
            actual=[]
            with trials.open(encoding='utf-8') as f:
                for l,line in enumerate(f,1):
                    if 'resnet50' in line:
                        item=json.loads(line)
                        if plans[item['config_id']]['workload']=='resnet50_train':
                            actual.append((l,item))
            if not actual:
                inv['status']='non-training'
                exclude(db,name+'-'+entry['run'],'archive record','training branch','no ResNet training trial')
                continue
            rid=f'S15b-{g}-{n:02d}'
            inv.update(run_id=rid,status='training',description='ResNet50')
            spec=plan['workloads']['resnet50_train']
            d=m['device']
            env=m['environment']
            check(d['enforced_power_limit_mw']/1000==entry['power_limit_w'],'cap mismatch')
            cfg=plans[actual[0][1]['config_id']]
            check(cfg['batch']==256 and cfg['device']==gpu,'misaligned training configuration')
            label='A100-80GB' if gpu=='A100' else gpu
            session=containers.setdefault(env['modal_task_id'],f'S15b-C{len(containers)+1:03}')
            run=dict(run_id=rid,source_id='S15',family_id=B,original_job_id=name+'-'+entry['run'],
                     attempt_id=entry['run'],config_id=f'S15b-{name}-{label}-R50',session_id=session,record_start_utc=m['started_utc'],run_state='training segment recorded',
                     workload='R50',training_method=METHOD['R50'],model_id='torchvision/resnet50',precision='FP16 autocast',
                     dataset_id='device-resident repeated synthetic 3x224x224',num_nodes=1,gpus_active=1,gpu_sku=label,
                     microbatch=cfg['batch'],batch_size=cfg['batch'],global_batch=cfg['batch'],grad_accum=1,dp=1,tp=1,pp=1,
                     optimizer='SGD 0.1 momentum 0.9 + GradScaler',offload='none in harness',data_pipeline='same resident tensor',
                     origin_ref=short(manifest),study=name,repeat=n,seed=plan['seed'],torch_version=env['torch_version'],
                     torchvision_version=env['packages']['torchvision'],leg='train',counter_probe_ms=entry['counter_refresh_ms'],
                     power_probe_ms=entry['power_refresh_ms'],planned_loops=plan['trials']*spec['steps'],
                     notes='10 warmup loops per trial excluded. One warmup trial excluded. Unknown scaler skips. No full training wall clock.')
            db['runs'].append(run)
            add_hardware(db,ids,run,serial,d['memory_total_bytes']/1e9,d['enforced_power_limit_mw']/1000,
                         d['driver_version'],d['name'],d['default_power_limit_mw']/1000)
            recorded=[]
            check(len(actual)==plan['trials']+plan['warmup_trials'],'trial count')
            for k,(line,row) in enumerate(actual):
                check(row['status']=='ok' and row['device']['uuid']==serial and row['trial']==k and
                      row['warmup']==(k<plan['warmup_trials']) and row['config_id']==cfg['id'],'bad trial')
                t,p=np.array(row['samples']).T
                loc=short(trials)+':'+str(line)
                for phase in ['idle','train']:
                    mark=row['phases'][phase]
                    primary=phase=='train' and not row['warmup']
                    win=add_win(db,run,('warmup_' if row['warmup'] else '')+phase,mark['t0'],mark['t1'],
                        mark['energy_mj_start'],mark['energy_mj_end'],loc+'#phases.'+phase,plan['sample_interval_s'],
                        mark.get('units'),f'{k:02d}-',primary,trial=k,
                        temp_start_C=mark['state_start']['temperature_c'],temp_end_C=mark['state_end']['temperature_c'],
                        start_processes=mark['state_start']['compute_processes'],end_processes=mark['state_end']['compute_processes'])
                    trace_stats(db,run,win,t,p/1000,None,primary)
                    if primary:
                        check(mark['units']==spec['steps'],'training loop count')
                        recorded.append(win)
                    elif phase=='train':
                        exclude(db,win['window_id'],'trial','official loops','designated warmup trial')
            point(db,run,recorded)
            run.update(observed_units=sum(r['work_units'] for r in recorded),unit=UNIT['R50'])
        for line,r in enumerate(readcsv(table),2):
            if r['phase']!='train':
                continue
            gpu=r['device']
            selected={run['run_id'] for run in db['runs'] if run['study']==name and run['gpu_sku'].split('-')[0]==gpu}
            windows=[win for win in db['windows'] if win['run_id'] in selected and win['main']]
            out=dict(study=name,gpu=gpu,published_runs=r['runs'],published_trials=r['trials_used'],
                     actual_trials=len(windows),origin=table.name+':'+str(line),status='local summary only')
            for field,key,fac in [('measured_power_w','mean_W',1),('measured_j_per_unit','energy_kWh',3600000/150),
                                  ('measured_s_per_unit','valid_s',1/150)]:
                orig=float(r[field])
                out[field]=orig
                if windows:
                    check(len(windows)==int(r['trials_used']) and len(selected)==int(r['runs']),'trial mismatch')
                    val=st.fmean(win[key] for win in windows)*fac
                    out['abs_error_'+field]=abs(orig-val)
                    check(float(format(val,'.6g'))==orig,'published 6 digit mismatch '+str((field,val,orig)))
                    out['status']='verified 6 significant digits'
                else:
                    raise ValueError('unresolved published group')
            db['summary_check'].append(out)
    check(len(treated)==len(bytrial),'unmatched trial files')

def analyses(db):
    points=db['plot']
    byjob=groups(points,lambda x:x['original_job_id'])
    for fam in (A,B):
        section=[x for x in points if x['family_id']==fam]
        jobs=len({x['original_job_id'] for x in section})
        for target,reason in [('phase_board',''),('per_native_unit',''),('confirmed_optimizer_updates','no skipped-update flags'),
                            ('whole_job','missing full boundaries'),('B or R','no node input, all-card scope or CPU')]:
            db['coverage'].append(dict(source_id='S15',family_id=fam,target=target,evidence_type=EVID,unit_of_count='invocation',
                candidates_n=len(section),included_n=0 if reason else len(section),excluded_n=len(section) if reason else 0,pending_n=0,
                jobs_n=jobs,gpu_skus_n=len({r['gpu_sku'] for r in section}),unknowns='physical host count',
                reason=reason,origin_ref=REF+'runs.csv',boards_n=len({r['hardware_id'] for r in section}),
                sessions_n=len({r['session_id'] for r in section}),configs_n=len({r['config_id'] for r in section})))
            if reason:
                for r in section:
                    exclude(db,r['run_id'],'invocation',target,reason)
    configs=groups(points,lambda x:x['config_id'])
    for key,grp in configs.items():
        powers=np.array([p['mean_W'] for p in grp])
        secs=np.array([p['valid_s'] for p in grp])
        for weighting in ('equal job','valid time'):
            weights=np.ones_like(secs) if weighting=='equal job' else secs
            avg=np.average(powers,weights=weights)
            sd=np.sqrt(np.average((powers-avg)**2,weights=weights))
            q=np.quantile(powers,[.25,.50,.75]) if weighting=='equal job' else quantiles(powers,weights)[1:-1]
            r=grp[0]
            db['power_stats'].append(dict(stat_id=key+('-eq' if weighting=='equal job' else '-time'),
                target='GPU',group_key=key,scope=SCOPE,evidence_type=EVID,weighting=weighting,runs_n=len(grp),
                jobs_n=len({p['original_job_id'] for p in grp}),configs_n=1,valid_s=secs.sum(),mean_W=avg,
                sd_W=sd,cv_pct=sd/avg*100 if len(grp)>=3 and avg>0 else None,min_W=min(powers),
                p25_W=q[0],p50_W=q[1],p75_W=q[2],max_W=max(powers),uncertainty='descriptive',
                support_ref='|'.join(p['run_id'] for p in grp),limitation='hosts unknown; board reuse possible',
                gpu_sku=r['gpu_sku'],workload=r['workload'],phase=r['phase'],study=r['study'],
                boards_n=len({p['hardware_id'] for p in grp}),sessions_n=len({p['session_id'] for p in grp}),
                mean_s_per_unit=np.average([p['seconds_per_unit'] for p in grp],weights=weights),
                mean_J_per_unit=np.average([p['J_per_unit'] for p in grp],weights=weights),
                native_unit=r['unit']))
    def contrast(a,b,kind,mode,controls,changed):
        power=a['mean_W'],b['mean_W']
        eq=mode=='equal'
        detail='S15-'+str(1+len(db['contrasts'])).zfill(4)
        out=dict(contrast_id=detail,target='GPU',left_ref=a['run_id'],right_ref=b['run_id'],direction='right minus left',
            changed=changed,controls=controls,unknowns='host, actual skipped steps, thermal history',
            work_definition='1500 ResNet loops of 256' if eq else ('1 '+a['unit'] if mode=='unit' else 'different tasks'),
            comparability=dict(equal='equal attempted loops',unit='native unit only',mixed='joint changes')[mode],scope=SCOPE,
            p0_W=power[0],p1_W=power[1],delta_W=power[1]-power[0],rel_P_pct=(power[1]/power[0]-1)*100,
            counts='1 vs 1',evidence_path=REF+'plot.csv',limitation='Shared runs across contrasts. Descriptive only.',
            comparison=kind,config0=a['config_id'],config1=b['config_id'],same_board=a['hardware_id']==b['hardware_id'],
            software0=a['torch_version'],software1=b['torch_version'])
        if mode!='mixed':
            for var,main,unit,suffix in [('t','valid_s','seconds_per_unit','s'),('e','energy_kWh','J_per_unit','kWh')]:
                x,y=(p[main] if eq else p[unit]/(3600000 if var=='e' else 1) for p in (a,b))
                out.update({var+'0_'+suffix:x,var+'1_'+suffix:y,'delta_'+suffix:y-x,'rel_'+var.upper()+'_pct':(y/x-1)*100})
            out['ratio_error']=abs(out['e1_kWh']/out['e0_kWh']-power[1]/power[0]*out['t1_s']/out['t0_s'])
            out['sign_case']='lower W, higher E' if out['delta_W']<0<out['delta_kWh'] else (
                'higher W, lower E' if out['delta_W']>0>out['delta_kWh'] else 'same direction')
        db['contrasts'].append(out)
    for grp in configs.values():
        for a,b in it.combinations(grp,2):
            contrast(a,b,'repeat','equal' if a['family_id']==B else 'unit','plan, SKU, task','session or board')
    core=[p for p in points if p['phase']=='core']
    for gpu,rs in groups(core,lambda p:p['gpu_sku']).items():
        for a,b in it.combinations(sorted(rs,key=lambda x:x['workload']),2):
            if a['workload']!=b['workload']:
                contrast(a,b,'task_power','mixed','SKU, nominal cap, core, stack','task, batch, session and board may differ')
    def compare_by_device(rs,mode):
        data=groups(rs,lambda p:p['gpu_sku'])
        for left,right in it.combinations(sorted(data),2):
            for a,b in it.product(data[left],data[right]):
                contrast(a,b,'platform',mode,'study, workload, seed, batch, precision','GPU, board, limits, environment and possibly stack')
    for rs in groups(core,lambda x:x['workload']).values():
        compare_by_device(rs,'unit')
    vision=[p for p in points if p['family_id']==B]
    for rs in groups(vision,lambda x:x['study']).values():
        compare_by_device(rs,'equal')
    for rs in groups(vision,lambda x:x['hardware_id']).values():
        if len(rs)==2 and {x['study'] for x in rs}=={'seed2193','seed2198'}:
            lo,hi=sorted(rs,key=lambda x:x['seed'])
            contrast(lo,hi,'seed','equal','same board and plan except seed','seed, order, thermal history')
    for ps in byjob.values():
        if len(ps)==2:
            x,y=sorted(ps,key=lambda x:x['phase'],reverse=True)
            check((x['phase'],y['phase'])==('steady','resume'),'unexpected pairing')
            contrast(x,y,'resume','unit','saved workload key, GPU SKU','container, phase, possible board change')
    for (kind,c0,c1),rows in groups(db['contrasts'],lambda x:(x['comparison'],x['config0'],x['config1'])).items():
        z=dict(comparison=kind,config0=c0,config1=c1,n0=len(configs[c0]),n1=len(configs[c1]),pairs=len(rows),
               first_ref=rows[0]['contrast_id'],last_ref=rows[-1]['contrast_id'],same_board_n=sum(r['same_board'] for r in rows))
        for field in ('delta_W','delta_s','delta_kWh','rel_P_pct','rel_T_pct','rel_E_pct'):
            if field in rows[0]:
                values=[r[field] for r in rows]
                for k,f in [('mean',st.fmean),('median',st.median),('min',min),('max',max)]:
                    z[field+'_'+k]=f(values)
        if 'sign_case' in rows[0]:
            z['lower_W_higher_E_n']=sum(r['sign_case']=='lower W, higher E' for r in rows)
            z['higher_W_lower_E_n']=sum(r['sign_case']=='higher W, lower E' for r in rows)
        if kind=='task_power':
            spans=[np.ptp([p['mean_W'] for p in configs[key]]) for key in (c0,c1)]
            z.update(repeat_range0_W=spans[0],repeat_range1_W=spans[1],
                     task_abs_mean_difference_gt_larger_range=abs(z['delta_W_mean'])>max(spans))
        db['contrast_groups'].append(z)
    for rid,rows in groups(db['windows'],lambda w:w['run_id']).items():
        wall=sum(w['valid_s'] for w in rows)
        e=sum(w['energy_kWh'] for w in rows)
        for name,seg in groups(rows,lambda w:w['phase']).items():
            sec=sum(w['valid_s'] for w in seg)
            joules=sum(w['energy_kWh'] for w in seg)*3600000
            db['phase_shares'].append(dict(run_id=rid,phase=name,valid_s=sec,energy_J=joules,mean_W=joules/sec,
                  time_share_pct=100*sec/wall,energy_share_pct=100*joules/(3600000*e),
                  support='marked intervals only' if rows[0]['family_id']==A else 'disjoint marked intervals only, unmetered gaps excluded'))

def detail_checks(db):
    h={p['hardware_id']:p for p in db['hardware']}
    core={r['run_id']:r for r in db['plot']}
    for p in db['plot']:
        spec=h[p['hardware_id']]
        p.update(driver=spec['driver_version'],cap_W=spec['observed_cap_W'])
    for row in db['contrasts']:
        a,b=core[row['left_ref']],core[row['right_ref']]
        row.update(cap0_W=a['cap_W'],cap1_W=b['cap_W'],driver0=a['driver'],driver1=b['driver'],
                   same_session=a['session_id']==b['session_id'])
        if row['comparison']=='repeat':
            if row['cap0_W']!=row['cap1_W']:
                row.update(comparison='cap_and_board',changed='enforced limit and board; not within-board intervention')
            elif row['driver0']!=row['driver1']:
                row.update(comparison='driver_and_board',changed='driver and board')
            else:
                row.update(changed='run, possible board change')
    for r in db['contrast_groups']:
        if r['comparison']=='repeat':
            r['comparison']='within nominal configuration'
            records=[c for c in db['contrasts'] if c['config0']==r['config0'] and c['config1']==r['config1']]
            r['strict_repeat_pairs']=sum(c['comparison']=='repeat' for c in records)
    for key,rs in groups(db['plot'],lambda p:(p['config_id'],p['cap_W'],p['driver'],p['torch_version'])).items():
        z=np.array([p['mean_W'] for p in rs])
        weights=[p['valid_s'] for p in rs]
        db['strict_groups'].append(dict(config_id=key[0],cap_W=key[1],driver=key[2],torch_version=key[3],jobs=len(rs),
            boards=len({x['hardware_id'] for x in rs}),mean_W=z.mean(),time_weighted_W=np.average(z,weights=weights),
            sd_W=z.std() if len(z)>1 else None,min_W=z.min(),p25_W=np.quantile(z,.25),p50_W=np.median(z),
            p75_W=np.quantile(z,.75),max_W=z.max(),run_ids='|'.join(p['run_id'] for p in rs)))
    for stat in db['power_stats']:
        rows=[p for p in db['plot'] if p['config_id']==stat['group_key']]
        stat['drivers']='|'.join(sorted(set(p['driver'] for p in rows)))
        stat['enforced_caps_W']='|'.join(map(str,sorted(set(p['cap_W'] for p in rows))))
        stat['strict_same_cap_driver']='|' not in (stat['drivers']+stat['enforced_caps_W'])
        if not stat['strict_same_cap_driver']:
            stat['limitation']+='; heterogeneous cap or driver, see strict_groups.csv'
    for key,rs in groups([r for r in db['bins_1s'] if r['phase']=='core'],lambda r:r['run_id']).items():
        values=np.array([r['W'] if r['W'] is not None else np.nan for r in rs])
        lags={}
        for j in (1,2,5,10,15,30):
            x=values[:-j]
            y=values[j:]
            ok=np.isfinite(x)&np.isfinite(y)
            if ok.sum()>=20 and np.std(x[ok])>0 and np.std(y[ok])>0:
                lags['r_'+str(j)+'s']=np.corrcoef(x[ok],y[ok])[0,1]
        n=len(values)//4
        db['drift'].append(dict(run_id=key,source='NVML adjacent counters, 1 s bins',valid_bins=np.isfinite(values).sum(),
            min_W=np.nanmin(values),min_bin=int(np.nanargmin(values)),max_W=np.nanmax(values),max_bin=int(np.nanargmax(values)),
            first_quarter_mean_W=np.nanmean(values[:n]),last_quarter_mean_W=np.nanmean(values[-n:]),
            late_minus_early_W=np.nanmean(values[-n:])-np.nanmean(values[:n]),**lags))
    mask=groups(db['temporal'],lambda r:(r['phase'],r['scale'],r['rule']))
    for (phase,scale,rule),rows in mask.items():
        vals=[x for x in rows if x.get('peak_mean_ratio') is not None]
        db['scale_summary'].append(dict(phase=phase,scale=scale,rule=rule,windows=len(rows),
            available_windows=len(vals),total_bins=sum(z['n_bins'] for z in rows),valid_bins=sum(z['valid_bins'] for z in rows),
            sd_median_W=st.median(z['bin_sd_W'] for z in vals) if vals else None,
            peak_ratio_median=st.median(z['peak_mean_ratio'] for z in vals) if vals else None))
    for x in db['plot']:
        if x['study'].startswith('seed'):
            pair=[r for r in db['runs'] if r['session_id']==x['session_id']]
            check(len(pair)==2 and len({r['hardware_id'] for r in pair})==1,'seed mismatch')
            pair.sort(key=lambda r:r['record_start_utc'])
            x['seed_order']=1 if x['run_id']==pair[0]['run_id'] else 2

REPORT = """# S15 单卡训练实测与工作量对照

**在相同训练循环数下，H100 的平均功率比 A100 高，而用电量更低。** 同一发布方案的 ResNet-50 合成训练，每块板在计量窗内各执行 1,500 次循环。逐对比较时，功率平均增加 55.29%，计量时长缩短 46.32%，电量减少 16.64%。另一组 Qwen LoRA 日志中，H200 较 H100 的功率低 12.57%，每记录迭代却多用电 7.90%。二者只描述相应任务及板卡，没有节点输入或有效更新证据。

## 工作量和计量范围

[来源登记](sources.csv) 与 [原始清单](inventory.csv) 可按来源家族、版本和记录定位。代码仅解析存档，不运行采集程序。

- S15a 来自 [MLSys·im serverless v1](https://github.com/prawalpokharel/mlsysim-serverless-gpu-energy-raw/releases/tag/v1)，本地 A4_telemetry.tar.gz 与发布摘要相同。归档内外清单逐字节一致，254 个条目的 1,270 个文件均按清单核验。仅对 W3、W4、W5 计算功率。63 次正式窗口实验和 30 对保存与恢复构成 93 个作业、123 次调用，共 67 个容器、66 块板，492 个相邻事件窗。原作者列为失败且没有原始记录的调用不在 254 条分母中，不推测其任务或功率。
- S15b 来自 [MLSys·im 归档](https://github.com/harvard-edge/cs249r_book/tree/b50b788ba87a2174233c394bf052b8ff214a83cb/mlsysim/paper/data)。五种方案的来源记录含 12 项作者排除，另有 60 份可验清单，14 份无训练，46 份有 ResNet 训练。先从本地找到 36 份，再于 2026-12-24 依据 A4plus_index.md 查上游 gpu-energy-seeds，网页直访与常规 API 请求未取到目录，改由 GitHub 官方目录 API 核准两个种子目录，按固定版本下载 24 份清单和 24 份原始试验日志。[补件表](cache.csv) 保留完整链接和指纹。五套来源的清单、试验日志、计划、测量脚本、协议和发布汇总均核对摘要，按文件指纹匹配。共有 34 个容器和 34 块板，双种子方案在其中 12 块板上成对运行。每次调用 1 个完整预热试验和 10 个正式试验，每次试验有驻留空闲和训练两个标记窗，共 1,012 窗。作者曾披露双种子中有容器被抢占，仅保留了重新执行完成的容器，缺失段不计入分析。
- [调用表](runs.csv)、[物理板表](hardware.csv)、[板卡映射](board_map.csv)、[观测窗](windows.csv) 和 [分目标覆盖](coverage.csv) 联合使用。按 NVML UUID 去重并改编代号，100 块板不等同于 100 台主机。139 个作业、169 次调用和 1,504 个窗不能互作样本数。分项只有参与卡的 NVML 板级电量。无全部实装卡、主机输入或 CPU 封装测量，缺项见 [排除表](exclusions.csv)。不能计算整机、非 GPU 合计或剩余项，也无法恢复从资源占用到释放的全程用电量。

W3 的 Qwen2.5-1.5B-Instruct 采用 LoRA，秩 16，缩放系数参数 alpha 32，q/k/v/o 注入，4,358,144 个可训练参数。批量 2、长度 512。W5 是随机初始化的 GPT-2 small 形状，124,439,808 个参数，批量 4、长度 1,024。两者的单位是日志迭代。批量乘序列长度给出标称位置，未见掩码、实际跳步与累积细节，保留 nominal_positions 和 scheduled_positions，不填有效 token、实际处理位置或真实更新数。W4 是随机初始化 ResNet-50，批量 128，每条单位记录为 128 幅图，按图计。三类均使用 FP16 自动混合精度，B200 同时更换软件栈。不能由 W3 与 W5 判断同一模型全参和 LoRA 的因果差异。

S15b 单卡执行 ResNet-50，固定随机种子生成设备驻留张量，每循环一个 256 样本批，FP16 自动混合精度、SGD 和 GradScaler。采集脚本 TrainWorkload 第 244–284 行先做 10 次不计量预热，再同步标记 150 次循环。仅把 10 段正式训练窗的时间和电量分别相加，合计 384,000 个合成样本位置，反复使用同一批张量。无跳过更新日志。全程时长、有效更新、不同样本数均留空。

## 比较结论

[每次调用点值](plot.csv) 是本页作图入口。[功率统计](power_stats.csv) 将各次调用内电量除以计量秒数，再分别按作业等权、有效时长加权。等权分位采用线性插值，加权分位取累计权重首次达到对应比例的观测。标准差按描述总体计算，少于三次不报变异系数。持续时间、电量无需由组均功率倒推。55 个名义条件另按实际功率限制、驱动和软件细分为 [64 个条件组](strict_groups.csv)。单次条件只解释点值。原始 original 方案的 A100-80GB 有 400 和 500 W 两种限制，板卡同时变化，不识别限功率开关效应。

### 同板任务差异和重复波动

S15a 的 study=core 共 7 种型号，每型号一块板、同一容器，三个任务各 3 次。窗口约 180 秒，另有约 120 秒预热。H100 上 W3、W4、W5 的作业等权均值分别为 234.89、504.87、506.96 W，重复极差 8.38、11.54、10.16 W。W3 与 W5 相差 272.07 W，W4 与 W5 仅相差 2.08 W。A10 三任务分别为 149.45、149.41、149.51 W，接近同一 150 W 限值。共 21 个同板任务对，15 对均值绝对差超过两侧中较大的重复极差。重复极差仅作描述，不能设为工程阈值。任务、批量和执行方式同时变化，单一配置既有集中也有分离。受限于每个型号一块板和固定运行顺序，不能据此推出厂商或代际规律。

### 固定循环与单位工作量

[逐对比较](contrasts.csv) 每行右减左，正基准时相对差为差值除以左侧。[组间汇总](contrast_groups.csv) 报告逐对差的平均数、中位和范围。按比较类型及两侧配置联合选行，首尾编号仅供定位。异任务只看功率。相同计划跨板做所有组合，复用同一作业，不把配对数解释为独立观测。下表选取 study=boards，因其三个型号各 4 块板且同种子、同日和同一软件框架，GPU 和部分驱动仍共同变化。

|型号|作业及独立板数|实际限制 W|平均功率 W|计量时长 s|计量电量 Wh|
|---|---:|---:|---:|---:|---:|
|A100 SXM4 80GB|4|400|382.66|148.75|15.81|
|H100|4|700|594.21|79.85|13.18|
|H200|4|700|657.20|66.36|12.11|

A100 到 H100 的 16 对均升功率、降电量，定位 S15-0943 至 S15-0958。均值差为 +211.55 W、−68.90 s、−2.63 Wh。两种驱动均出现于 H100 和 H200。双种子同板对照中，2198 相对 2193 的平均电量变化，A100、H100、H200 依次为 −0.78%、−0.16%、−0.93%，每类仅 4 对。两种子同时改变合成输入与初始权重，顺序、温度也可能改变。

W3 同任务比较 S15-0507 至 S15-0515，H100 与 H200 各 3 次，板均功率 234.89 和 205.31 W，每记录迭代 0.14234 和 0.17569 s、33.43 和 36.07 J。9 对均出现降功率、单位电量升高，逐对相对变化均值为 −12.57%、+23.44%、+7.90%。只支持各一块板的日志单位观察，无法比较同有效 token 的能耗或收敛速度。逐对电量比与平均功率比乘时间比的最大差小于 1e−14，三项同源，仅作算术核对。

### 时间证据和失效边界

S15a 用同容器事件时间戳，减 NVML ready 时刻后以秒计。半开计量窗按累计 mJ 差除以 1000 取 J，除以秒数得 W，除以 3,600,000 得 kWh。沿用归档对完成事件的左开右闭计数规则，事件时间无恰落标记边界者。S15b 用同一单调秒表和同步前后计数器，累计差值只在同一试验两端计算。端点读取非零耗时和硬件刷新影响短窗。S15b 空闲探测的计数器刷新间隔中位约 100 ms，轮询间隔约 51 ms，不把轮询频度解释为独立刷新。

[分段份额](phase_shares.csv) 按调用内已标记段合计。S15a 的 [保存与恢复配对](pause_links.csv) 用相对卷路径、保存作业标识、模型、批量、种子和序号核对。30 对均更换板卡。保存和加载时长中位数分别为 8.55 和 10.70 s，加载段始于 NVML 可用，包括初始化开销。两个容器中间的间隔无计量，不能归作待机或暂停净开销。

[轮询核查](trace_checks.csv) 以采样中位间隔的 3 倍作跨距上限，要求覆盖 95%，另用 2 倍与 99% 同时收紧。轮询功率给出端点梯形和左保持，截到实际交集，不外推。S15a 的采样累计量相邻差分按区间均值入箱，S15b 以功率梯形近似入箱。遇缺口保留空箱。计数器标记自足，采样间隙不扣减端点计量。S15a 主窗 123 条和 S15b 正式 460 条的辅助轨迹在主规则下均合格，收紧后 118 和 459 条。L4 的 S15a-234 轮询梯形均值比端点电量均值低 5.47%，保留差异，未据此修正标签。SMI 文件只核指纹，不作第二只独立电表。

[分箱](temporal.csv)、[一秒数据](bins_1s.csv) 与 [尺度汇总](scale_summary.csv) 均按各相位起点分箱，尾箱不入峰值。core 的 11,340 个完整秒箱有 11,324 个合格，189 个完整分钟箱全部合格，时长加权箱间标准差的窗口中位数从 2.96 降至 0.37 W，峰均比中位数从 1.0513 降至 1.0020。收紧后剩 11,309 个秒箱、183 个分钟箱，对应 1.0504 和 1.0019。无完整 15 分钟箱。S15b 不能把不连续训练窗接成长曲线。日志单次更新未核准，不能把秒箱称为步。

[短时漂移](drift.csv) 在 63 个 core 窗上查看秒均值的 1、2、5、10、15、30 秒相关，忽略跨空箱端点。各滞后相关系数中位数在 −0.030 至 0.043，单窗差异大，无法确认共同训练节拍。首尾四分之一窗口平均值之差为 −8.91 至 +17.66 W。例如最高秒峰均比的 S15a-116，窗内第 51 秒起一秒均值 81.77 W，第 156 秒为 151.24 W。未见同步操作日志，不能归因于某次前向、反向或供数等待。

## 复核与使用

[独立回执](verification.json) 另一路读归档、累计量端点与工作记录，逐段直接求交，核对 1,504 窗、169 个调用点、110 行统计、1,140 个对照的功率差和 11,324 个有效秒箱。秒箱最大功率偏差约 9.04e−11 W。计数严格一致，浮点计算容限 1e−8，依据是 CSV 有效位及累加顺序，不代表传感器精度。[原发布核验](summary_check.csv) 对 14 个方案与型号组合按原试验等权复算功率、每循环秒和焦耳，均按发布的 6 位有效数字吻合。本文每个作业先合并训练计量段后算功率，故与直接等权试验可有小差异。

从 Training/step1 执行 `python -B src/boards.py` 离线重建，`python -B tests/boards_verify.py` 单独复核。只有恢复本地缺失的双种子缓存时才需要 `python -B tests/boards_fetch.py`，该命令访问固定公开归档并按上游摘要核验。

本分支可支持按任务与硬件分组推导 GPU 事前特征、按已定义单位研究时长与电量。需要在同型号增加独立板卡，补充真实更新、有效 token、供数与同步日志后再判断时长和阶段的迁移性。该单卡分支没有多节点并行对照、同平台同模型全参与参数高效微调对照、卸载开关或整机分项。
"""


def main(out):
    output=(out/'boards').resolve()
    check(output.is_relative_to(HERE),'write outside Training/step1 refused')
    before=readcsv(HERE/'audit/before_boards.csv')
    check(set(x['path'] for x in before)=={p.relative_to(ROOT).as_posix() for p in RAW.glob('A4*') if p.is_file()},'input set changed')
    for item in before:
        check(digest((ROOT/item['path']).read_bytes())==item['sha256'],'input hash changed')
    db=defaultdict(list)
    ids={}
    serverless(db,ids)
    fixed_trials(db,ids)
    analyses(db)
    detail_checks(db)
    output.mkdir(exist_ok=True,parents=True)
    for name,data in db.items():
        save_csv(output,name,data)
    (output/'report.md').write_text(REPORT,encoding='utf-8',newline='\n')
    import runpy
    receipt=runpy.run_path(str(HERE/'tests/boards_verify.py'))['verify'](output)
    (output/'verification.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8',newline='\n')
    print('S15 output rows', {k:len(v) for k,v in db.items()})

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=Path('.'))
    main(parser.parse_args().out)
