"""Step2 exploratory extension. No network. Original files are never modified."""
import argparse,csv,json,hashlib,re,io,collections,math,statistics,tarfile,zipfile,struct,zlib
from pathlib import Path
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parents[1]
OLD=P.parent/'step1'
PRE=OLD/'.runtime/survey'
CACHE=P/'.runtime/survey'
KIT=P/'Training_step2_kit'
E='survey/report.md'
def read(k):return (CACHE/k).read_text(encoding='utf8')
def js(k):return json.loads(read(k))
def sha(b):return hashlib.sha256(b).hexdigest()
def h(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def save(name,arr,template=None):
    cols=(KIT/'templates'/template).read_text(encoding='utf-8-sig').splitlines()[0].split(',') if template else []
    cols+=list(dict.fromkeys(k for r in arr for k in r if k not in cols))
    assert cols,name
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols,lineterminator='\n')
        w.writeheader();w.writerows(arr)
def quant(v,t,q):
    ix=np.argsort(v);s=np.cumsum(t[ix]);return v[ix][np.searchsorted(s,np.asarray(q)*s[-1])]
def lookup():
    cat=[r for r in js('X04_catalog') if r['workload_type']=='Training']
    assert len(cat)==len(set(r['run_id'] for r in cat))==251
    ids=sorted(set(r['display_bundle_file_id'] for r in cat))
    return cat,ids
def x04():
    cat,ids=lookup();seen={};outputs=[];matches=[];hashes=collections.defaultdict(list)
    fields='gpu_type model model_family method microbatch_size sequence_length grad_accum_steps checkpoint_interval global_batch_size precision compute_dtype parallelism source_family quality_status duration_observed_s mean_total_power_w total_energy_wh power_aggregation sampling_interval_observed_median_s num_samples gpu_count num_gpus_observed logging_method has_stage_labels quantization_bits'.split()
    with (OUT/'x04_curves.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(['run_id','time_s','gpu0_W','gpu1_W','gpu2_W','gpu3_W'])
        for bi,idx in enumerate(ids):
            key=f'X04_bundle{bi:02d}'
            content=js(key) if (CACHE/key).exists() else {}
            for n,r in enumerate(cat):
                if r['display_bundle_file_id']!=idx:continue
                run=f'X04_{n+1:03d}'
                entry=r['display_bundle_entry']
                row=dict(run_id=run,source_version_id='X04',family_id='X04',catalog_ordinal=n+1,local_bundle=key,source_run_sha256=sha(r['run_id'].encode()),**{k:r.get(k) for k in fields})
                outputs.append(row)
                if entry not in content:
                    row.update(used=0,reason='未取得分片');continue
                payload=content[entry];x=payload['run'];s=payload['samples']
                dif=[k for k in fields+['run_id'] if x.get(k)!=r.get(k)]
                row.update(metadata_differences=','.join(dif),stage_points=sum(bool(a.get('stage')) for a in s))
                trace=collections.defaultdict(dict)
                for a in s:
                    ts=float(a['time_relative_s']);g=int(a['gpu_id'])
                    assert g not in trace[ts] and 0<=g<=3
                    trace[ts][g]=a.get('power_w')
                t=np.array(sorted(trace));watts=np.array([[trace[ts].get(g,np.nan) for g in range(4)] for ts in t],float)
                for tt,v in zip(t,watts):
                    writer.writerow([run,tt]+[w if np.isfinite(w) else '' for w in v])
                d=np.diff(t);sample_dt=np.median(d);total=watts.sum(axis=1)
                ok=np.isfinite(watts).all(axis=1)&(watts>=0).all(axis=1)
                mask=ok[:-1]&ok[1:]&(d>0)&(d<=3*sample_dt)
                valid=d[mask].sum();span=t[-1]-t[0]
                assert valid>0 and span>0
                p=(total[:-1]+total[1:])/2
                joules=(p[mask]*d[mask]).sum()
                mean=joules/valid;cov=min(1.,valid/span);good2=mask&(d<=2*sample_dt)
                ref=float(r['mean_total_power_w'])
                fingerprint=sha(np.c_[t,watts].astype('<f8').tobytes())
                p_hash=sha(watts.astype('<f8').tobytes());hashes[p_hash].append(run)
                dup=seen.get(fingerprint,'');seen.setdefault(fingerprint,run)
                reason='；'.join(msg for test,msg in [(bool(dup),'完整功率时标重复'),(cov<.95,'共同覆盖不足95%'),(bool(dif),'目录与分片字段不符'),(r.get('gpu_count_mismatch') is True,'卡数冲突'),(r.get('duplicate_warning') is True,'目录疑似重复')] if test)
                q=quant(p[mask],d[mask],[.05,.5,.95])
                row.update(t0_s=t[0],t1_s=t[-1],valid_s=valid,coverage=cov,mean_W=mean,energy_kWh=joules/3600000,used=int(not reason),reason=reason,dt_s=sample_dt,dt_max_s=d.max(),span_s=span,missing_s=span-valid,clock_count=len(t),point_count=len(s),all4_clock_count=int(ok.sum()),dt2_coverage=min(1.,d[good2].sum()/span),dt2_mean_W=(d[good2]*p[good2]).sum()/d[good2].sum(),hold_W=(d[mask]*total[:-1][mask]).sum()/valid,p05_W=q[0],p50_W=q[1],p95_W=q[2],duplicate_of=dup,trace_sha256=fingerprint,watts_sha256=p_hash,observed_minus_reported_W=mean-ref,catalog_E_minus_Pt_Wh=float(r['total_energy_wh'])-float(r['duration_observed_s'])*ref/3600,source_evidence='压缩导出相对时标，四卡同时，非逐步或完整墙钟',work_status='未给实际步数、词元及事件')
    outputs.sort(key=lambda r:r['run_id'])
    for r in outputs:
        if r.get('watts_sha256'):r['same_W_sequences']=len(hashes[r['watts_sha256']])
    save('x04_runs.csv',outputs)
    return outputs

def x06():
    out=[]; cycles=[];events=[];labels=[]
    for n in range(51):
        k=3*n; sources=[f'X06_{x:03d}' for x in [k,k+1,k+2]]
        ann=js(sources[0])[0]
        nvml=np.load(CACHE/sources[1],allow_pickle=False).item()
        rec=js(sources[2]);lbl=rec['labels'];meta=rec['batch_metadata']['primary'];wid=f'X06_{n+1:02d}'
        label=lbl['workload_label']; labels.append(label)
        assert rec['index']==0 and len(meta['cycles'])==ann['n_cycles_in_window'] and lbl['cls']=='ml_training'
        duration=float(meta['window_s']); whole=0;opt=0;times=[];seconds=0;seen=0
        for index,cy in enumerate(meta['cycles']):
            t0,t1=cy['start_s'],cy['end_s']
            complete=t0>=0 and t1<=duration
            if complete:whole+=1;times.append(t1-t0)
            cycles.append(dict(capture_id=wid,cycle=index,begin_s=t0,end_s=t1,duration_s=t1-t0,visible_s=min(t1,duration)-max(t0,0),whole=complete,published_whole=cy['whole']))
            for phase,(a,b) in cy['phases'].items():
                assert a<=b
                left=max(a,0);right=min(b,duration)
                if left>=right:continue
                if phase=='optimizer' and a>=0 and b<=duration:opt+=1
                events.append(dict(capture_id=wid,cycle=index,label=phase,clipped_start_s=left,clipped_end_s=right,seconds=right-left,left_cut=a<0,right_cut=b>duration))
                seconds+=max(0,right-max(seen,left));seen=max(seen,right)
        out.append(dict(capture_id=wid,source_version_id='X06',locator='|'.join(sources),model=lbl['model'],training=lbl['task'],family=label.split('_training')[0],batch_size=lbl['batch_size'],sequence_length=lbl['seq_len'],optimizer=lbl['optimizer'],label=label,hardware='H200 NVL',nvml_snapshot_W=nvml,window_s=duration,cycles_seen=len(meta['cycles']),whole_cycles=whole,reported_whole_cycles=meta['n_whole_cycles'],optimizer_intervals_complete=opt,median_whole_cycle_s=statistics.median(times) if times else '',event_union_s=seconds,unlabeled_s=duration-seconds,confirmed_updates='',energy_kWh='',reason='单点 NVML，不可积分。优化器调用不证实成功更新。'))
    assert len(set(labels))==51
    save('x06_snapshots.csv',out);save('x06_cycles.csv',cycles);save('x06_events.csv',events)
    return out

def segments(run,t,w,valid,states,dips,bins,rec):
    # Relative timestamps and simultaneous linear segments. Classification at the segment mean.
    t=t-t[0];dt=np.diff(t); p=(w[:-1]+w[1:])/2
    mid=(t[:-1]+t[1:])/2
    d=dt*valid; span=t[-1]; mean=(p*d).sum()/d.sum();med=quant(p,d,.5)
    levels=[]
    proposals={'whole':(np.full_like(p,mean),1)}
    for rule,labels in [('position',np.where(mid<.1*span,0,np.where(mid<.9*span,1,2))),
                        ('p50_90',np.where(p<.5*med,0,np.where(p<.9*med,1,2))),
                        ('p60_95',np.where(p<.6*med,0,np.where(p<.95*med,1,2)))]:
        code=np.where(valid,labels,-1)
        ix=np.r_[0,np.flatnonzero(np.diff(code)!=0)+1,len(code)]
        local=np.empty_like(p);detail=np.zeros(len(ix)-1,dtype=int)
        for category,label in enumerate(('first','core','last') if rule=='position' else ('low','transition','high')):
            m=code==category
            ai=np.where(code[ix[:-1]]==category)[0]
            left=ix[ai];right=ix[ai+1];length=t[right]-t[left]
            if m.sum()==0:
                states.append(dict(window_id=run,layer='position' if rule=='position' else 'power',rule_id=rule,label=label,count=0,valid_s=0,time_share=0,energy_kWh=0,mean_contribution_W=0,evidence_path=E))
                continue
            seconds=d[m].sum(); joules=(d[m]*p[m]).sum(); local[m]=joules/seconds
            q=quant(p[m],d[m],[.05,.5,.95])
            states.append(dict(window_id=run,layer='position' if rule=='position' else 'power',rule_id=rule,label=label,count=len(left),valid_s=seconds,time_share=seconds/d.sum(),mean_W=joules/seconds,p05_W=q[0],p50_W=q[1],p95_W=q[2],energy_kWh=joules/3600000,energy_share=joules/(p*d).sum(),longest_s=max(length),median_duration_s=np.median(length),median_start_gap_s=np.median(np.diff(t[left])) if len(left)>1 else '',mean_contribution_W=joules/d.sum(),evidence_path=E))
            if category==0 and rule!='position':
                line=med*(.5 if rule=='p50_90' else .6); last=None
                for n,(a,b) in enumerate(zip(left,right)):
                    sec=t[b]-t[a];power=(d[a:b]*p[a:b]).sum()/sec
                    censored=a==0 or b==len(p) or (a>0 and not valid[a-1]) or (b<len(p) and not valid[b])
                    observed=last is not None and valid[last[1]:a].all()
                    dips.append(dict(dip_id=f'{run}_{rule}_{n:06d}',window_id=run,rule_id=rule,threshold_W=line,start_s=t[a],end_s=t[b],duration_s=sec,relative_start=t[a]/span,position='first' if t[a]<span*.1 else 'last' if t[a]>=span*.9 else 'core',depth_W=line-power,mean_W=power,energy_kWh=power*sec/3600000,start_gap_s=t[a]-t[last[0]] if observed else '',gap_after_previous_s=t[a]-t[last[1]] if observed else '',censored=censored,evidence_path=E))
                    if rule=='p50_90' and sec>=5:levels.append((a,b))
                    last=(a,b)
        if rule=='position':
            local[~valid]=0;proposals['position']=(local,len(ix)-1)
    if levels:
        marker=np.zeros(len(p),dtype=bool)
        for a,b in levels:marker[a:b]=True
        important=np.zeros_like(p)
        for section in [marker&valid,~marker&valid]:
            if section.any():important[section]=np.average(p[section],weights=d[section])
        proposals['low5']=(important,len(levels)*2+1)
    def integral(values,edges,linear=False):
        x=np.minimum(np.searchsorted(t,edges,side='right')-1,len(p)-1)
        delta=edges-t[x]; part=values[x] if not linear else w[x]+(w[x+1]-w[x])*delta/dt[x]/2
        return np.diff(np.r_[0.,np.cumsum(values*d)][x]+part*valid[x]*delta)
    for offset in (0,30):
        for scale in (60,900):
            count=int((span-offset)//scale)
            if count<=0:continue
            boundaries=offset+np.arange(count+1)*scale
            if boundaries[-1]<span:boundaries=np.r_[boundaries,span]
            sec=integral(np.ones_like(p),boundaries)
            energy=integral(p,boundaries,True)
            kept=(np.arange(len(sec))<count)&(sec>=.95*scale)
            # Direct 900 s support and the nested set where all 15 minutes qualify.
            minutes=int((span-offset)//900)
            common=np.zeros(len(sec),dtype=bool)
            if minutes:
                em=offset+np.arange(minutes*15+1)*60
                sm=integral(np.ones_like(p),em)
                eligible=np.all(sm.reshape(minutes,15)>=57,axis=1)
                common[:minutes*(900//scale)]=np.repeat(eligible,900//scale)
            for name,(replacement,num) in proposals.items():
                calc=integral(replacement,boundaries)
                for n,(a,b) in enumerate(zip(boundaries,boundaries[1:])):
                    bins.append(dict(window_id=run,mask_id=run+'_dt3',representation=name,rule_id='relative',scale_s=scale,origin_s=offset,bin_start_s=a,bin_end_s=b,valid_s=sec[n],is_tail=n>=count,kept=bool(kept[n]),actual_W=energy[n]/sec[n] if sec[n]>0 else '',reconstructed_W=calc[n]/sec[n] if sec[n]>0 else '',delta_W=(calc[n]-energy[n])/sec[n] if sec[n]>0 else '',actual_kWh=energy[n]/3600000 if sec[n]>0 else '',reconstructed_kWh=calc[n]/3600000 if sec[n]>0 else '',reason='tail' if n>=count else '' if kept[n] else 'coverage',common900=bool(common[n])))
                for norm,sel in [('native',kept),('common900',common&kept)]:
                    if not sel.any():continue
                    delta=(calc[sel]-energy[sel])/sec[sel]
                    actual=energy[sel]/sec[sel];est=calc[sel]/sec[sel]
                    rec.append(dict(window_id=run,mask_id=run+'_dt3',representation=name,rule_id=norm,scale_s=scale,origin_s=offset,bins_kept=int(sel.sum()),valid_s=sec[sel].sum(),retained_share=sec[sel].sum()/d.sum(),retained_span_share=sec[sel].sum()/span,tail_s=span-offset-count*scale,tail_kWh=energy[count:].sum()/3600000,segment_count=num,weighted_mae_W=np.average(abs(delta),weights=sec[sel]),max_abs_error_W=max(abs(delta)),peak_bias_W=max(est)-max(actual),sum_abs_error_kWh=sum(abs(calc[sel]-energy[sel]))/3600000,worst_bin_ref=boundaries[:-1][sel][np.argmax(abs(delta))],actual_peak_t=boundaries[:-1][sel][np.argmax(actual)],estimated_peak_t=boundaries[:-1][sel][np.argmax(est)],limitation='事后重构，位置不代表应用事件',evidence_path=E))

def mit():
    labels={x['id_job']:x['model'] for x in rows(PRE/'S05_d_labelled_jobids') if 'bert' in x['model']}
    gpu=collections.defaultdict(list);first=collections.defaultdict(list)
    for n in range(100):
        for k in ['g','p']:
            for path in re.findall('<Key>([^<]+)</Key>',(PRE/f'S05_{k}{n:02d}').read_text(encoding='utf8')):
                job=path.split('/')[-1].split('-')[0]
                if job in labels:
                    gpu[job].append(path)
                    if k=='g':first[job].append(path)
    with (PRE/'S05_d_slurm-log').open() as f:
        scheduler={r['id_job']:r for r in csv.DictReader(f) if r['id_job'] in labels}
    ref={x['run_id']:x for x in rows(OLD/'survey/windows.csv') if x['device_set']=='GPU01'}
    assert len(gpu)==len(labels)==len(scheduler)==361
    windows=[];states=[];dips=[];bins=[];rec=[]
    for model in sorted(set(labels.values())):
        selected=sorted([k for k in first if len(first[k])==1 and labels[k]==model],key=lambda k:sha(k.encode()))[:4]
        for i,job in enumerate(selected):
            run='S05_'+model[0]+str(i)
            raw=json.loads((PRE/(run+'_log.jsonl')).read_text().splitlines()[-1])
            assert len(gpu[job])==1 and raw['url'].endswith(gpu[job][0]) and h(PRE/run)==raw['sha256']
            s=scheduler[job];assert int(s['nodes_alloc'])==1 and '1002=2' in s['tres_alloc']
            f=pd.read_csv(PRE/run,usecols=['gpu_index','timestamp','power_draw_W'])
            assert set(f.gpu_index)=={0,1}
            tracks=[]
            for _,v in f.groupby('gpu_index'):
                t=v.timestamp.to_numpy();w=v.power_draw_W.to_numpy()
                assert np.all(np.diff(t)>0) and (w>=0).all() and np.isfinite(w).all()
                tracks.append((t,w))
            a=max(x[0][0] for x in tracks);b=min(x[0][-1] for x in tracks)
            t=np.unique(np.concatenate([x[(x>=a)&(x<=b)] for x,_ in tracks]))
            w=sum(np.interp(t,x,y) for x,y in tracks)
            d=np.diff(t);p=(w[:-1]+w[1:])/2
            hold=np.zeros(len(d));gap=np.zeros(len(d))
            for x,y in tracks:
                ix=np.searchsorted(x,t[:-1],side='right')-1
                hold+=y[ix];gap=np.maximum(gap,np.diff(x)[ix]/np.median(np.diff(x)))
            for limit in [3,2]:
                ok=gap<=limit;valid=d[ok].sum()
                mean=np.average(p[ok],weights=d[ok]);frac=valid/(b-a)
                if limit==3:
                    assert abs(mean-float(ref[run]['mean_W']))<1e-7
                    segments(run,t,w,ok,states,dips,bins,rec)
                windows.append(dict(run_id=run,source_version_id='S05',job_text_hash=sha(job.encode())[:16],model=model,gpu_allocated=2,gpu_measured=2,gpu_participating='',gpu_installed='',device='gpu:volta',gap_limit=limit,valid_s=valid,span_s=b-a,coverage=frac,pass95=frac>=.95,pass99=frac>=.99,mean_W=mean,hold_W=np.average(hold[ok],weights=d[ok]),observed_kWh=mean*valid/3600000,slurm_duration_s=int(s['time_end'])-int(s['time_start']),timestamp_offset_s=a-int(s['time_start']),sha256=h(PRE/run),reason='无训练事件，独占及有效工作量未证'))
    save('mit_windows.csv',windows)
    for name,arr in [('states',states),('dips',dips),('bins',bins),('simplification',rec)]:
        save('mit_'+name+'.csv',arr,'results/'+name+'.csv')
    return windows,states,dips,bins,rec

def x09():
    z=zipfile.ZipFile(CACHE/'X09_zip')
    with (CACHE/'X09_zip').open('rb') as f:assert hashlib.file_digest(f,'md5').hexdigest()==js('X09_meta')['files'][0]['computed_md5']
    inventory=[];runs=[];channels=[];states=[];dips=[];bins=[];summary=[];dup={};finger={};locators=[]
    names=sorted(p for p in z.namelist() if p.lower().endswith('.csv'))
    for index,path in enumerate(names):
        raw=z.read(path);digest=sha(raw);name=path.split('/')[-1]
        kind=path.split('/')[2];multi='/Node_Dataset/' in path
        gpu=path.split('/')[3] if multi else 'RTX3060'
        run='X09_'+str(index+1).zfill(3)
        inv=dict(member_id=run,member=path,bytes=len(raw),sha256=digest,task=kind,gpu_type=gpu)
        inventory.append(inv)
        if digest in dup:
            inv.update(reference=dup[digest],duplicate='byte_equal')
            continue
        cols=['gpu%d_power_W'%i for i in range(8)] if multi else ['GPU Power [W]']
        cpu='cpu_power_W' if multi else 'CPU Package Power [W]'
        timecols=['timestamp'] if multi else ['Date','Time']
        df=pd.read_csv(io.BytesIO(raw),usecols=timecols+cols+[cpu],encoding='latin1',low_memory=False)
        date=pd.to_datetime(df['timestamp'],format='ISO8601',errors='coerce') if multi else pd.to_datetime(df.Date.astype(str)+' '+df.Time.astype(str),format='%d.%m.%Y %H:%M:%S.%f',errors='coerce')
        ok=date.notna()
        if not ok.any():
            dup[digest]=run;inv.update(reference=run,duplicate='none',issue='missing hour field; no integration')
            runs.append(dict(run_id=run,source_version_id='X09',member_index=index+1,model_variant=name.rsplit('.',1)[0],task=kind,gpu_type=gpu,gpu_measured=len(cols),status='unresolved_clock',bad_clock_rows=len(df)))
            continue
        valid_dates=date[ok]
        ts=(valid_dates-valid_dates.iloc[0]).dt.total_seconds().to_numpy(dtype=float)
        clocks=np.diff(ts); cut=valid_dates.iloc[0].isoformat()
        gpu_w=df.loc[ok,cols].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float)
        cpu_w=pd.to_numeric(df.loc[ok,cpu],errors='coerce').to_numpy(dtype=float)
        fp=sha(cut.encode()+np.c_[ts,gpu_w].astype('<f8').tobytes())
        if fp in finger:
            inv.update(reference=finger[fp],duplicate='same_time_and_GPU')
            dup[digest]=finger[fp]
            continue
        inv.update(reference=run,duplicate='none');dup[digest]=run;finger[fp]=run
        power=gpu_w.sum(axis=1)
        pos=np.isfinite(gpu_w).all(axis=1)&(gpu_w>=0).all(axis=1)
        step=np.median(clocks[clocks>0]);mask=(clocks>0)&(clocks<=3*step)&pos[:-1]&pos[1:]
        mask2=mask&(clocks<=2*step)
        nonpos=int((clocks<=0).sum())
        if nonpos:print(run,'nonpositive gaps',nonpos,flush=True)
        span=ts[-1]; valid=clocks[mask].sum();frac=min(1.,valid/span)
        row=dict(run_id=run,source_version_id='X09',member_index=index+1,model_variant=name.rsplit('.',1)[0],task=kind,gpu_type=gpu,gpu_measured=len(cols),cpu_readings=int(np.isfinite(cpu_w).sum()),gpu_channels_missing_rows=int((~pos).sum()),bad_clock_rows=int((~ok).sum()),rows=len(ts),nonpositive_dt=nonpos,dt_s=step,dt_min_s=clocks.min(),dt_max_s=clocks.max(),span_s=span,valid_s=valid,coverage=frac,dt2_coverage=min(1.,clocks[mask2].sum()/span),source_clock='native local timezone unknown',timing='observation_only',status='ok' if frac>=.95 and not nonpos else 'diagnostic',trace_sha256=fp)
        if name.startswith('LLM_'):
            variant=re.search(r'Lamma(\d+)B_SeqLength(\d+)_Deepspeedds_z(\d+)_BatchSize(\d+)',name)
            if variant:
                sz,seq,ds,batch=map(int,variant.groups());row.update(model_B=sz,cutoff=seq,zero_stage=ds,batch_label=batch)
        if nonpos or not valid:
            row.update(status='clock_or_coverage_excluded',coverage='',valid_s='',dt2_coverage='');runs.append(row);continue
        avg=(power[1:]+power[:-1])/2
        row.update(mean_W=np.average(avg[mask],weights=clocks[mask]),hold_W=np.average(power[:-1][mask],weights=clocks[mask]),dt2_mean_W=np.average(avg[mask2],weights=clocks[mask2]),energy_kWh=(clocks[mask]*avg[mask]).sum()/3600000,mean_per_measured_GPU_W=np.average(avg[mask],weights=clocks[mask])/len(cols),pass95=frac>=.95,pass99=frac>=.99)
        for i,v in enumerate(cols):
            a=gpu_w[:,i]
            channels.append(dict(run_id=run,local_channel=v,rows=len(a),missing=int(np.isnan(a).sum()),nonpositive=int((a<=0).sum()),unchanged_fraction=float((np.diff(a)==0).mean()),mean_W=np.average(((a[:-1]+a[1:])/2)[mask],weights=clocks[mask]),scope='reported_board',physical_key='unverified'))
        cvalid=(cpu_w>=0)&np.isfinite(cpu_w)
        cm=mask&cvalid[1:]&cvalid[:-1]
        if cm.any():
            cp=(cpu_w[1:]+cpu_w[:-1])/2
            row.update(cpu_common_s=clocks[cm].sum(),cpu_reported_package_W=np.average(cp[cm],weights=clocks[cm]),gpu_on_CPU_common_W=np.average(avg[cm],weights=clocks[cm]),cpu_scope='原报 package，独占与分域未核')
        if row['status']=='ok':
            segments(run,ts,power,mask,states,dips,bins,summary)
        runs.append(row)
    save('x09_inventory.csv',inventory)
    save('x09_runs.csv',runs)
    save('x09_channels.csv',channels)
    for name,arr in [('states',states),('dips',dips),('bins',bins),('simplification',summary)]:
        save('x09_'+name+'.csv',arr,'results/'+name+'.csv')
    controls=[]
    compare=['model_B','cutoff','zero_stage','batch_label','gpu_type']
    baseline={'model_B':8,'cutoff':2048,'zero_stage':3,'batch_label':16}
    for a in runs:
        if not all(a.get(k)==v for k,v in baseline.items()):continue
        for b in runs:
            if 'model_B' not in b:continue
            varied=[k for k in compare if a[k]!=b[k]]
            if len(varied)!=1 or (varied==['gpu_type'] and a['gpu_type']!='H100'):continue
            controls.append(dict(base=a['run_id'],other=b['run_id'],axis=varied[0],from_value=a[varied[0]],to_value=b[varied[0]],power0_W=a['mean_W'],power1_W=b['mean_W'],observed_difference_W=b['mean_W']-a['mean_W'],limitation='名义配置对照，未知实绩、测量起点和软件变化'))
    save('x09_contrasts.csv',controls)
    return inventory,runs,summary


def sources():
    import tarfile
    ledger=rows(OLD/'sources/sources.csv')
    assert (OLD/'audit/search.md').read_text(encoding='utf8') and len(ledger)>=30
    history={r['source_id']:r for r in ledger}
    prior={x['key']:x for x in rows(OLD/'survey/download_log.csv')}
    logs={};attempt=[];lines=[]
    for p in sorted(CACHE.glob('*.log')):
        for s in p.read_text(encoding='utf8').splitlines():
            line=json.loads(s);k=line['key']
            if k.startswith('X04_bundle') or k=='X04_catalog':
                line['url']='https://systems-power-review.github.io/AI-power-trace-explorer/'
            if k!='X04_display' and line['code'] in [200,206]:
                assert h(CACHE/k)==line['sha256']
            line['identical_to_step1']=prior[k]['sha256']==line.get('sha256') if k in prior and 'sha256' in line else ''
            logs[k]=line;lines.append(line)
    save('access.csv',lines)
    with tarfile.open(CACHE/'X04_paper') as tar:
        assert len([p for p in tar if p.name.endswith(('.csv','.parquet','.h5'))])==0
    with zipfile.ZipFile(PRE/'S06_tail') as z:
        training=[x.filename for x in z.infolist() if x.filename.startswith('llm/training/') and not x.is_dir()]
        assert len(training)==240 and not any(x.endswith(('.csv','.log')) for x in training)
    assert js('S06_zen2')['id']==js('S06_zen')['id']
    rr=re.findall('currentOid":"([a-f0-9]{40})',read('S06_site'))[0]
    x4=re.findall('currentOid":"([a-f0-9]{40})',read('X04_site'))[0]
    assert rr==history['S06g']['version'] and x4==history['X04']['version']
    registry=[]
    def register(s,k,name,version,license,reason,decision):
        m=logs[k];r=history.get(s,{})
        registry.append(dict(source_version_id=s,seed_id=s if s in ('S05','S06','X04') else '',original_source_id=s if r else '',family_id=r.get('family_id',s),name=name,origin_url=m['url'],version=version,accessed_on=m['date'],artifact_ref=k,sha256=m.get('sha256',''),license_ref=license,access_status=m['code'],overlap_group=r.get('family_id',s),disposition=decision,reason=reason,evidence_path=E))
    register('S05','S05_data','MIT Supercloud','DCC V1 202201','CC BY-NC-ND 4.0；限本地非商用核查','原八条双卡同窗复算，V2需批准未申请','复用')
    register('S06','S06_zen2','RRZE-HPC','Zenodo 20083679 / '+rr,'CC BY 4.0 归档','Zenodo latest 与旧版同，训练分支无日志，仓库无新版本。原文 Table 4 为吞吐','配置')
    register('X04','X04_catalog','LLM-PowerTrace',x4+' / 目录见指纹','CC BY 4.0，见 LICENSE-DATA','实取四卡压缩导出，分片哈希见 access.csv，缺应用事件','观测段')
    register('X06','X06_info','H200 GPU Power-Draw Workload Traces',js('X06_info')['sha'],'CC BY 4.0','仅 genuine 训练每配置首个捕获，NVML 单点与应用间隔','事件与快照')
    register('X09','X09_zip','High-resolution AI Data Center Training Workloads',js('X09_meta')['doi'],'公开非受限，元数据许可字段为空，不再分发原件','原包完整回读，按时标和功率去重，无独立整机','观测段')
    for sid,k in [('S07','S07_readme'),('S08','S08_readme'),('S09','S09_meta'),('S10','S10_readme'),('S11','S11_readme'),('S12','S12_readme'),('S14','S14_readme'),('X01','X01_readme'),('X02','X02_readme'),('X03','X03_zen'),('X05','X05_zen')]:
        r=history[sid];assert logs[k]['identical_to_step1']
        register(sid,k,r['source_name'],('旧目录 '+r['version'] if sid!='S09' else js(k)['sha']),r['license'],r['reason']+'；本次说明或目录字节未变','不增样')
    register('X07','X07_index','gridpass data-center-datasets','本次快照','不再分发','从目录定位 X09，不另计','索引')
    register('X08','X08_guide','OpenG2G','本次快照','不再分发','训练功率为生成器输出，非实测','排除')
    save('registry.csv',registry,'sources/registry.csv')
    for n,r in enumerate(lines):
        s=r['key'][:3];status=r['code']
        attempt.append(dict(search_id=f'web{n+1:03d}',searched_at=r['date'],source_version_id=s,target=r['key'],query_or_url=r['url'],attempt='公开资料只读',outcome=status,alternative='查 GitHub 网页及原作者 README、Step1 固定清单' if status in (403,404) else '',next_action='见登记表',evidence_path=E))
    for n,(s,q) in enumerate(zip(['X04','X04','X06','X09'],QUERIES)):
        attempt.append(dict(search_id=f'query{n+1}',searched_at='2026-12-24',source_version_id=s,target='训练功率与工作量补证',query_or_url=q,attempt='主题检索后定向核查',outcome='候选与转引后续见 access 和 registry',alternative='同工作量卸载开关未见可直接验证的配对',next_action='补原始事件、时钟、独立作业映射',evidence_path=E))
    save('search.csv',attempt,'sources/search.csv')
    return registry

QUERIES=["\"LLM-PowerTrace\" \"download\" dataset CC BY 4.0  power training systems-power-review L40S Google Drive csv","\"AI-power-trace-explorer\" \"data\" systems-power-review catalog training data public download Zenodo","\"LLaMA\" \"training\" \"power traces\" download GPU full parameter LoRA QLoRA Huggingface Zenodo power dataset energy profiling CPU offload","\"LLM\" \"training\" \"power\" \"power traces\" real workloads fixed batch offloading pretraining across GPUs power measurement open dataset "]

def report():
    x4=rows(OUT/'x04_runs.csv')
    x6=rows(OUT/'x06_snapshots.csv')
    x9=rows(OUT/'x09_runs.csv')
    mit3=[r for r in rows(OUT/'mit_windows.csv') if r['gap_limit']=='3']
    assert len(x4)==sum(int(r['used']) for r in x4)==251 and all(int(r['stage_points'])==0 and int(r['same_W_sequences'])==1 for r in x4)
    assert len(x9)==72 and sum(r['status']=='ok' for r in x9)==68 and len(mit3)==8
    assert sum(int(r['whole_cycles']) for r in x6)==254 and sum(int(r['optimizer_intervals_complete']) for r in x6)==300
    def check(rr):
        return '、'.join(f'{n} 通过 {sum(float(r[n])>=.95 for r in rr)}/{sum(float(r[n])>=.99 for r in rr)}' for n in ['coverage','dt2_coverage'])
    (OUT/'report.md').write_text(f"""# 公开补数与历史回查

本分支按来源划分支持范围。观测窗、独立作业、整机输入和成功更新具有不同的证据要求。标签只描述归档中可直接核实的层级。所有简化指标均用已观测曲线事后计算。

## 目录、访问与保护

registry.csv 登记 18 个来源或索引。search.csv、access.csv 逐项记录定向检索、回读状态、日期及指纹。若 GitHub 目录接口失败，用项目网页版本、原作者说明与前次快照交叉核对。S07 至 S12、S14、X01 至 X03、X05 复查说明或目录字节未变，仅沿用前期边界，未声称重新下载每个对象。X07 是检索索引，X08 为生成负荷。S01 至 S04、S15 见其他分支。本次补查未找到足以证明等工作量、同一平台、仅改变 CPU 卸载的可用实测对。

只读原数据保留在本地。离线命令为 python -B src/survey.py --out . 和 python -B tests/survey_review.py --out . ，依赖本次及 Step1 原缓存。联网取证与离线复算分开，survey_fetch.py 的模式依次为 index、website more public_index、bundles h200 figshare、figzip。访问日志区分目录失败与替代入口成功。网页内容只按文本定位公开目录，X04_display 日志指向网页资源指纹，未存其原代码。原始分片、下载标识、MIT 原件、X09 原包及细粒度派生轨迹限本地使用，发布前需另核授权与脱敏。

## X04 四卡推理与训练分流

[项目](https://github.com/systems-power-review/AI-power-trace-explorer) · [数据授权](https://github.com/systems-power-review/AI-power-trace-explorer/blob/main/LICENSE-DATA) · [公开目录入口](https://systems-power-review.github.io/AI-power-trace-explorer/) · [论文](https://arxiv.org/abs/2610.38315)

论文源包中未见 CSV、Parquet 或 H5。按 CC BY 4.0 数据说明从展示站点的公开目录取 302 条中的全部 251 条训练，剔除 51 条推理，回读 40 份公开展示分片。原始 run 标识、四卡功率及功率加时标哈希各有 251 个不同值。不能据此排除同作业截段。159 条审查语料导出、92 条限时截段，均为压缩展示。A100、H100、H200、L40S 分别 35、52、150、14 条。全参数、LoRA、QLoRA 标签各 75、82、94 条。无真实阶段点、成功步数或有效词元。检查点间隔仅为配置。

x04_runs.csv 的 run_id 关联 x04_curves.csv 的相对秒 time_s 及 gpu0_W 至 gpu3_W。四卡同标，共 {sum(int(r['clock_count']) for r in x4):,} 个时间点、{sum(int(r['point_count']) for r in x4):,} 个卡读数。目录采样中位数为 0.1 或 0.3 秒，实际导出每卡仅 597 至 600 点，间隔中位数跨窗约 0.1 至 15 秒。mean_total_power_w、duration_observed_s 和 total_energy_wh 保留发布口径。mean_W、valid_s 和 energy_kWh 限 t0_s 到 t1_s 间有效段，按导出序列积分，与发布均值最大相差 {max(abs(float(r['observed_minus_reported_W'])) for r in x4):.3f} W。覆盖率 95%/99% 两门槛下，{check(x4)}。不据压缩点推原生瞬时峰值。局部设备序号未能证明物理身份、独占或节点拓扑。

## X06 五秒事件与单点

[Gargiulo 与 Kulp 数据卡](https://huggingface.co/datasets/simgar/h200-power-workload-traces-10MHz_5s) 的 CC BY 4.0 记录中只取真实训练组，每种模型与训练配置固定抽取第 0 号，17×3 共 51 次，核对 153 个记录、标注和传感器文件。x06_snapshots.csv 以 capture_id 关联 x06_cycles.csv 的 cycle 和 x06_events.csv 的阶段 label。相对 5 秒窗剪裁后有 254 个完整周期，300 个完整优化器区间。三窗无完整周期。按全参、LoRA、梯度累积标签分别计 90、143、21 个完整周期及 103、159、38 个完整优化器区间。各捕获先取完整周期时长中位，再对同类有完整周期的捕获取中位，约为 0.773、0.601、1.899 秒。累积组包含 accum0 至 accum3，工作单位不同。主机和 CUDA 事件时间不可当成硬件同步触发，调用次数不能证明成功更新。H200 NVL 每次只有一个 NVML 功率值，交流耦合幅值无绝对瓦特基准，未将其积分或按阶段分摊。

## X09 多平台遥测

[原数据](https://doi.org/10.6084/m9.figshare.31654879.v1) · [论文](https://www.nature.com/articles/s41597-026-07496-6)

按作者 MD5 校验 21 个分段合成的 209685111 字节归档，另存 SHA256。x09_inventory.csv 逐项列 95 个 CSV，23 个字节重复项仅指向首份，再核对原始首时刻和 GPU 序列。x09_runs.csv 有 72 条。X09_068、070、077 缺小时，X09_046 含非正间隔，不推断修复。其余 68 条中，覆盖率 95%/99% 门槛下，{check([r for r in x9 if r['status']=='ok'])}。本地时间无时区证据，仅核算同表内经过时间。采集间隔与传感器真实刷新间隔须区分，x09_channels.csv 列各卡不变比例和缺失。以上均无独立整机输入。

H100 和 B200 各 16 条八卡曲线，分别有 9 条 LLM 和 7 条扩散训练，八个本地序号逐行求和，CPU 列为空。约 0.02 秒采样，首末差均约 899.98 秒，严格没有完整 900 秒箱。RTX3060 有 36 条有效单卡窗，原表报告同一行的 CPU package 功率，两个分项分别按共同支持积分。采样中位间隔约 93 至 99 毫秒，GPU 均值 7.97 至 107.17 W，CPU 均值 32.45 至 60.70 W。RTX3060 的两条非时间行抽查为末尾重复表头和系统描述，未填零。CPU 拓扑、独占和分域未证。该组每窗提供一个从 0 对齐的完整 900 秒箱。

x09_contrasts.csv 以 8B、上下文上限 2048、ZeRO 3、批量标签 16 为中心列 17 个仅一项名义标签不同的对照。批量标签按 2、16、32 排列，B200 八卡均值约 2997、5342、5884 W，H100 约 2137、4231、4423 W。未证实实际处理词元、有效批量、软件等价或 CPU 卸载，不据此估计固定工作量能耗效应。

## S05 与 S06

[MIT Supercloud](https://dcc.mit.edu/) V1 按 CC BY-NC-ND 4.0 限本地非商用核查。361 条 BERT 系元数据回连调度和对象清单，按原规则对两类名称分别取带唯一 GPU 对象且作业号摘要排序前四项。mit_windows.csv 的八条主窗均复现上次双卡结果。分配和实测各两张 Volta，装机与实际参训数未证。GPU 和调度时间约差四小时，不平移拼接。只对两个时间轴共同支持部分线性插值，任一卡原段超限即弃。CPU 利用率不代替 CPU 功率。

[RRZE 归档](https://zenodo.org/records/20083679) 与[仓库](https://github.com/RRZE-HPC/hpc-ai-perf-bench) 版本复核无新增，旧归档 llm/training 下 240 个文件无 CSV 或 LOG。论文 Table 4 给吞吐，未见同运行的功率日志。文本与合成负载口径不得混配。

## 时间口径和独立复核

相邻同窗非负有效功率按梯形积分，主规则拒绝超过中位间隔 3 倍的空档，同时核算 2 倍上限和左保持。能量使用有效秒数，分位数按段平均值和段长加权。mit 与 x09 的 states、dips、bins、simplification 通过 window_id 对应 run_id。位置按段中点前 10%、中 80%、后 10% 切分。相对中位功率的 50% 和 90% 界定低、中、高，另查 60% 和 95%，不解释为应用事件。深低段遇缺口或边界标删失。

整窗均值、三位置均值、保留低于半中位且至少 5 秒低段位置的双均值仅作事后近似。1 和 15 分钟箱按线性段与箱边界的交点精确分配，起点取 0、30 秒，尾箱排除，完整箱要求有效时间至少 95%。common900 再要求其内 15 个分钟箱全合格。weighted_mae_W 按有效时间加权，同一窗口多种规则不能重复计样。

0 秒对齐整窗常值重构中，MIT 的 1 分钟共 1019 箱、15 分钟共 63 箱，各窗时间加权 MAE 的中位数分别为 6.98 W 和 3.68 W。S05_b3 分钟 MAE 为 14.57 W，S05_d3 为 0.90 W。X09 的分钟箱共 985 个，15 分钟共 36 箱。后者每窗仅一个箱，整体均值误差很小主要源于求平均的范围近乎一致，不作跨尺度效果证明。

独立脚本从原始文件另算全部 X04、全部入选 MIT 及 X09 各平台任务首条、最小覆盖与最大均值去重样本，另查 X06 和重构能量关系。实际偏差见 independent.csv。
""",encoding='utf8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',default='.')
    OUT=Path(parser.parse_args().out)/'survey'
    OUT.mkdir(parents=True,exist_ok=True)
    sources();x04();x06();mit();x09();report()
    print('survey offline complete',flush=True)

