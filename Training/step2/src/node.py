"""Training_step2 node audit. Purely offline. No fitted models or external code."""
from pathlib import Path
import sys,re,csv,io,json,os,math,subprocess,hashlib,argparse,statistics
from collections import defaultdict,Counter
import numpy as np
from node_fetch import entries,VERS,P
BASE=Path(__file__).resolve().parents[1]
KIT=BASE/'Training_step2_kit'
STEP=BASE.parent/'step1'
OLD=STEP/'node'
CACHE=STEP/'.runtime/node'
R=BASE.parents[1]
RAW=R/'Node/step3/evidence/field/raw'
VERSION='6fe954378efe4a1a1bd665550b18ff8f26018def'
O=defaultdict(list)
def put(tab,**kw):
    O[tab].append(kw)
    return kw
def tab(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def old(name):return tab(OLD/(name+'.csv'))
def fmt(x):
    if x is None or isinstance(x,float) and not math.isfinite(x):return ''
    if isinstance(x,(bool,np.bool_)):return int(x)
    return f'{x:.12g}' if isinstance(x,float) else x
def save(dest):
    dest.mkdir(exist_ok=True,parents=True)
    headers={f.stem:f.read_text(encoding='utf-8-sig').splitlines()[0].split(',') for f in (KIT/'templates').rglob('*.csv')}
    for name,rows in O.items():
        fields=list(dict.fromkeys(headers.get(name,[])+[k for r in rows for k in r]))
        with (dest/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n')
            w.writeheader()
            for x in rows:w.writerow({k:fmt(v) for k,v in x.items()})
    if (dest/'protocol.md').resolve()!=(BASE/'node/protocol.md').resolve():
        (dest/'protocol.md').write_bytes((BASE/'node/protocol.md').read_bytes())
    (dest/'report.md').write_text(report(),encoding='utf8')
def qc(test,n,err=0,tol=0,note=''):
    put('checks',test=test,n=n,max_abs=err,tolerance=tol,status='PASS' if err<=tol else 'FAIL',note=note)
    if not err<=tol:raise ValueError((test,err,tol))
def valid(path,key):
    blob=path.read_bytes()
    if hashlib.sha1(b'blob '+str(len(blob)).encode()+b'\0'+blob).hexdigest()!=key:raise ValueError(path.name)
    return hashlib.sha256(blob).hexdigest()
def logs(f):
    dec=json.JSONDecoder()
    events=defaultdict(list)
    text=f.read_text(encoding='utf8',errors='replace')
    for ln,s in enumerate(text.splitlines(),1):
        if ':::MLLOG {' not in s:continue
        try:j=dec.raw_decode(s.split(':::MLLOG ')[-1])[0]
        except ValueError:continue
        j['line']=ln;events[j['key']].append(j)
    return events,text
def label(z,k):
    return z[k][0].get('value') if z[k] else None
def sig(ms,w):
    return hashlib.sha256(np.stack((np.rint(ms-ms[0]),w),axis=1).astype('<f8').tobytes()).hexdigest()
def readpower(path):
    ev,_=logs(path)
    points=ev['power_reading']
    return np.array([x['time_ms'] for x in points],float),np.array([x['value'] for x in points],float),ev
def measure(t,w,span):
    d=np.diff(t)
    median=np.median(d[d>0]); ok=(w>0)&np.isfinite(w)
    for i in np.flatnonzero(d<=0):ok[(t>=t[i+1])&(t<=t[i])]=False
    ii=np.flatnonzero((d>0)&(d<=3*median+1e-8)&(t[1:]>0)&(t[:-1]<span)&ok[:-1]&ok[1:])
    a=np.maximum(t[ii],0);b=np.minimum(t[ii+1],span)
    assert np.all(a[1:]>=b[:-1]-1e-8)
    dt=b-a;sec=dt.sum();k=(w[ii+1]-w[ii])/d[ii];p=w[ii]+((a-t[ii])+(b-t[ii]))*k/2
    E=dt@p
    alt=d[ii]<=2*median+1e-8
    c=min(1.,sec/span)
    ans=dict(span_s=span,valid_s=sec,coverage=c,missing_s=max(0,span-sec),step_s=median,rows=len(t),nonpositive_dt=sum(d<=0),max_interval_s=d.max(),gap_n=sum(d>3*median+1e-8),invalid_points=sum(~ok),mean_W=E/sec if sec else None,energy_kWh=E/36e5 if sec else None,eligible=int(c>=.95),left_cut=a[0] if len(a) else None,right_cut=span-b[-1] if len(a) else None,inner_gap_s=b[-1]-a[0]-sec if len(a) else None,first_read_s=t[0],last_read_s=t[-1],left_W=dt@w[ii]/sec if sec else None,right_W=dt@w[ii+1]/sec if sec else None,alt2_s=dt[alt].sum(),alt2_W=dt[alt]@p[alt]/dt[alt].sum() if dt[alt].sum()>0 else None)
    return ans,(a,b,p,k)
def quant(p,t,q):
    i=np.argsort(p); c=np.cumsum(t[i])
    return p[i[np.searchsorted(c,q*c[-1])]]
def take(arr,l,h):
    a,b,p,k=arr
    lo=np.maximum(a,l); hi=np.minimum(b,h); d=np.maximum(0.,hi-lo)
    return d.sum(),d@(p+(lo+hi-a-b)*k/2)
def groups(values,key):
    ret=defaultdict(list)
    for x in values:ret[key(x)].append(x)
    return ret
def event_windows(ev,base,stop,rid,ref):
    out=[]
    for typ in ('block','eval'):
        assert len(ev[typ+'_start'])==len(ev[typ+'_stop'])
        for i,(x,y) in enumerate(zip(ev[typ+'_start'],ev[typ+'_stop']),1):
            a=(x['time_ms']-base)/1000;b=(y['time_ms']-base)/1000
            assert 0<=a<b<=(stop-base)/1000
            eid=rid+'-'+typ+str(i)
            put('events',event_id=eid,run_id=rid,event_type=typ,start_s=a,end_s=b,wall_s=b-a,overlaps='不与其他 block/eval 重叠；内部并发未拆分',original_ref=f"{ref} L{x['line']},L{y['line']}",clock_basis='time_ms 减 run_start；毫秒标记，外部校时未知',evidence_level='原始应用事件',evidence_path='node/application.csv',sample_start=x['metadata'].get('samples_count'),sample_end=y['metadata'].get('samples_count'),first_epoch_num=x['metadata'].get('first_epoch_num'),epoch_count=x['metadata'].get('epoch_count'))
            out.append((a,b,typ,eid))
    out.sort();assert all(l[1]<=r[0] for l,r in zip(out,out[1:]))
    return out
def application(rid,path,ref,source,config,n,task,base_row=None):
    ev,txt=logs(path)
    assert len(ev['run_start'])==len(ev['run_stop'])==1,(rid,len(ev['run_start']))
    start=ev['run_start'][0];stop=ev['run_stop'][0]
    t0=start['time_ms'];t1=stop['time_ms'];span=(t1-t0)/1000
    val=lambda k:label(ev,k)
    def setting(k):
        k=re.escape(k)
        r=re.search(r'(?m)^\s*(?:\d+:)?\s*'+k+r':\s*([^\s]+)',txt)
        return r[1] if r else None
    focus=source=='S04' and task in ('gpt3','llama2_70b_lora')
    act=event_windows(ev,t0,t1,rid,ref) if focus else []
    mb=setting('micro_batch_size');gb=val('global_batch_size')
    tp=setting('tensor_model_parallel_size');pp=setting('pipeline_model_parallel_size');cp=setting('context_parallel_size')
    acc=val('gradient_accumulation_steps')
    seq=setting('encoder_seq_length') or val('max_sequence_length')
    dp=None;count=baseline=logiter=positions=None
    work='基准计时'; note='训练样本字段不代表成功更新或有效词元'
    if focus:
        if task=='gpt3':
            count=val('trained_samples')
            first=ev['block_start'][0]['metadata']['first_epoch_num']
            delta=sum(x['metadata']['epoch_count'] for x in ev['block_stop'])
            assert count==delta+first==ev['epoch_stop'][0]['metadata']['epoch_num']
            baseline=first
            positions=count-baseline
            logiter=positions/(float(gb)*int(seq))
            work='基准日志位置'
            note='init_checkpoint_step 是恢复步的起点；块计数自0起，不重复扣除。按满批位置回推的迭代当量，非有效词元'
        else:
            baseline=ev['block_start'][0]['metadata']['samples_count']
            count=stop['metadata']['samples_count']-baseline
            assert count==sum(y['metadata']['samples_count']-x['metadata']['samples_count'] for x,y in zip(ev['block_start'],ev['block_stop']))
            logiter=count/int(gb);work='samples_count 增量'
            note='按全局批量折算迭代当量，非确认更新。变长、填充、重采样未证'
        dp=int(gb)//(int(acc)*int(mb));assert dp*int(mb)*int(acc)==int(gb)
        assert dp*int(tp)*int(pp)*int(cp or 1)==n*8
    if not focus and source!='S04':
        if stop['metadata'].get('samples_count') is not None:
            work='停止事件 samples_count'
            count=stop['metadata']['samples_count']
            baseline=(ev['block_start'][0]['metadata'].get('samples_count') if ev['block_start'] else None)
            note='日志终点计数；按日志语义，不代表有效词元或成功更新'
            if source=='ML61':
                baseline=val('init_checkpoint_step')
                logiter=stop['metadata'].get('step')
                assert baseline==0 and int(gb)*int(logiter)==int(count)
                note+='；起始 step=0，分块样本是单块数，评估与终点为累计数'
            elif baseline==0:
                logiter=count/int(gb)
                note+='；块末标记可能重复块首，取停止事件并与末次评估核对'
            if ev['eval_stop']:assert ev['eval_stop'][-1]['metadata'].get('samples_count')==count
        elif stop['metadata'].get('step_num') is not None:
            work='step_num';count=stop['metadata']['step_num'];logiter=count;note='停止事件原生步号，未核成功更新'
        for phase in ('block','eval'):
            for sn,(startrec,endrec) in enumerate(zip(ev[phase+'_start'],ev[phase+'_stop']),1):
                put('later_events',run_id=rid,phase=phase,idx=sn,start_s=(startrec['time_ms']-t0)/1000,end_s=(endrec['time_ms']-t0)/1000,sample_start=startrec['metadata'].get('samples_count'),sample_stop=endrec['metadata'].get('samples_count'),step_stop=endrec['metadata'].get('step'),line_start=startrec['line'],line_end=endrec['line'],source_ref=ref)
    r=base_row or {}
    put('application',run_id=rid,source_version_id=source,ref=ref,run_start_ms=t0,run_stop_ms=t1,benchmark_s=span,status=stop['metadata'].get('status'),block_n=len(ev['block_start']),eval_n=len(ev['eval_start']),init_starts_n=len(ev['init_start']),init_stops_n=len(ev['init_stop']),train_samples_field=val('train_samples'),trained_samples_field=val('trained_samples'),eval_samples_field=val('eval_samples'),samples_at_stop=stop['metadata'].get('samples_count'),checkpoint_step=val('init_checkpoint_step'),max_steps=setting('max_steps'),lr=val('opt_base_learning_rate'),rank=val('lora_rank'),alpha=val('lora_alpha'),logged_global_batch=gb,accum_steps=acc,dp=dp,cp=cp,tp=tp,pp=pp,log_iterations=logiter)
    row=put('runs',run_id=rid,source_version_id=source,source_id=source,original_job_id=r.get('original_job_id',ref),attempt_id=r.get('attempt_id',rid),session_id=r.get('session_id'),config_id=config,input_kind='公开基准，实际填充及独占未证',objective='基准结束事件',model=r.get('model_id') or task,training_method=r.get('training_method') or ('LoRA' if 'lora' in task else '训练基准'),precision=r.get('precision') or setting('precision'),sequence_length=seq,microbatch=mb,accumulation=acc,data_parallel=dp,global_batch=gb,other_parallel=f'TP{tp or "?"} PP{pp or "?"} CP{cp or "?"}',checkpoint_rule=val('init_checkpoint_step'),node_count=n,clock_basis='run_start 至 run_stop 时间戳相减；物理同步未证',benchmark_s=span,evidence_path='node/application.csv',finish=stop['metadata'].get('status'),independent_jobs=None)
    put('work',work_id=rid+'-work',run_id=rid,work_unit=work,completed=count,baseline=baseline,processed_positions=positions,log_iterations=logiter,count_basis=note,evidence_level='应用日志；计时段，不含资源释放',evidence_path='node/application.csv',missing_reason='未证成功更新，重试与样本内容未知；只记录日志原口径',max_steps=setting('max_steps'),checkpoint_step=val('init_checkpoint_step'))
    return t0,span,act,row
def channel(rid,wid,hw,source,port,meta,loc,m,reason=''):
    ch='CH-'+wid
    sku=meta.get('accelerator_model_name','H100')
    ng=meta.get('accelerators_per_node')
    sockets=meta.get('host_processors_per_node')
    put('hardware',hardware_id=hw,source_version_id=source,physical_id_status='仅源端口内可追溯，不确认为物理机',device_type='节点端口',model=meta.get('system_name'),sku=sku,memory_GB=80 if 'SXM5-80' in sku else 180 if 'B200' in sku and '180' in sku else None,form_factor='SXM5' if 'SXM5' in sku else None,spec_power_kind='单卡 TDP，系统表声明' if '700W' in meta.get('hw_notes','') else None,spec_power_W=700 if '700W' in meta.get('hw_notes','') else None,known_at='提交规格；实际配置需另核',evidence_path='node/files.csv',missing_reason='未核外部定额，端口实测不能折算单卡峰值',cpu=meta.get('host_processor_model_name'),gpu_installed_per_node=ng,locator=loc,run_id=rid,port=port)
    put('channels',channel_id=ch,run_id=rid,source_version_id=source,node_id=hw,hardware_ids=hw,port=port,scope='单节点原报',device_set_ref=loc,gpu_installed=ng,gpu_measured=0,cpu_packages_installed=sockets,cpu_packages_measured=0,topology_verified=0,sharing='未知',role='总体节点，无卡级分表',measure_type='功率点读数，仪表内部刷新未知',unit='W',time_reference='相对基准计时' if source!='S03' else '汇编经过时间',resolution_s=m['step_s'],synchronization_note='以源时钟为条件，未证同步误差',evidence_path='node/files.csv')
    win=put('windows',window_id=wid,run_id=rid,source_version_id=source,source_id=source,hardware_id=hw,channel_id=ch,window_kind='基准计时' if source!='S03' else '发布观察跨度',origin_s=0,start_s=0,end_s=m['span_s'],gap_rule='非正时差两端舍弃，正间隔中位数×3',integration_rule='端点线性裁边梯形，保留正功率',mask_id='M-'+wid,exclusion_reason=reason or ('' if m['eligible'] else '有效覆盖不足95%'),evidence_path='node/files.csv',port=port,source_ref=loc,**m)
    put('components',run_id=rid,node_id=hw,port=port,mask_id=win['mask_id'],common_set='N',channel_refs=ch,start_s=0,end_s=m['span_s'],valid_s=m['valid_s'],gpu_full=0,cpu_full=0,clocks_verified=0,N_W=m['mean_W'],limitation='缺同窗全卡与CPU，原报节点条件读数，无 NG、NGC',evidence_path='node/windows.csv',window_id=wid,eligible=m['eligible'],source_version_id=source)
    return win

def analyze_smc():
    mapped={r['window_id']:r for r in old('windows') if r['source_id']=='S04'}
    oldhw={r['hardware_id'] for r in old('hardware')}
    checkFile=tab(KIT/'reference/01_unlinked_hardware.csv')
    orig={r['run_id']:r for r in old('runs') if r['source_id']=='S04'}
    smc={(r['run_id'],r['branch'],r['path']):r for r in old('smc_nodes')}
    stream=defaultdict(list); blobs={}; obj={}
    for x in old('objects'):
        q=x['branch'];f=x['path'];z=x['git_blob']
        if z not in blobs:blobs[z]=valid(CACHE/'blobs'/z,z)
        assert x['sha256']==blobs[z]
        obj[q,f]=z
        if '/power/' in f and f.split('/')[-1].startswith('node_'):
            stream[q,f.rsplit('/',1)[0].replace('/power/','/')+'.txt'].append(f)
        put('files',source_version_id='S04',port=q,path=f,git_blob=z,sha256=blobs[z])
    qc('S04对象指纹',len(blobs))
    def file(q,k):return CACHE/'blobs'/obj[q,k]
    for x in old('aliases'):
        k=next(t for q,t in obj if q=='ac' and t.endswith('/'+x['duplicate']+'.txt'))
        z=k.replace('_raw_','_')
        for q in ('ac','dc'):
            assert sorted(obj[q,b] for b in stream[q,k])==sorted(obj[q,b] for b in stream[q,z])
            assert [logs(file(q,k))[0][a][0]['time_ms'] for a in ('run_start','run_stop')]==[logs(file(q,z))[0][a][0]['time_ms'] for a in ('run_start','run_stop')]
    missing=[];delta=[];matched=defaultdict(list)
    for rid,x in orig.items():
        ref=x['origin_ref'];n=int(x['num_nodes']);config=x['config_id']
        assert obj['ac',ref]==obj['dc',ref]
        base,duration,ev,job=application(rid,file('ac',ref),ref,'S04',config,n,x['workload'],x)
        assert abs(duration-float(x['wall_s']))<1e-6
        for q in ('ac','dc'):
            profiles=sorted(stream[q,ref])
            assert len(profiles)==n
            meta=json.loads(file(q,'systems/'+ref.split('/')[1]+'.json').read_bytes())
            assert int(meta['number_of_nodes'])==n and int(meta['accelerators_per_node'])==8
            seen={};selected=[]
            net=profiles[0].rsplit('/',1)[0]+'/sw_0.txt'
            sw=label(logs(file(q,net))[0],'interconnect_power_est') if (q,net) in obj else None
            for path in profiles:
                upstream=smc[rid,q,path];alias=upstream['host_id'];key=obj[q,path]
                assert key==upstream['blob']
                if key in seen:
                    assert upstream['same_as']==seen[key][0]
                    put('duplicates',run_id=rid,port=q,path=path,duplicate_of=seen[key][1],blob=key,reason='同尝试同端口字节相同，不增样')
                    continue
                seen[key]=(alias,path)
                assert not upstream['same_as']
                ms,p,pev=readpower(file(q,path))
                fingerprint=sig(ms,p)
                assert fingerprint==upstream['curve_key']
                if q=='dc':matched[fingerprint].append((rid,path,sw,n))
                t=(ms-base)/1000; met,arr=measure(t,p,duration)
                wid=alias+'-'+q
                hw=rid+'-'+q+'-'+path.split('/')[-1][:-4]
                before=mapped[wid]
                assert before['run_id']==rid and before['channel_id']==q and before['raw_locator']==q+'/'+path
                if before['hardware_id'] not in oldhw:missing.append(wid)
                assert int(upstream['pass95'])==met['eligible']
                diff=abs(float(before['mean_W'])-met['mean_W']);delta.append(diff)
                put('R01',run_id=rid,window_id=wid,port=q,old_hardware_id=before['hardware_id'],old_linked=int(before['hardware_id'] in oldhw),new_hardware_id=hw,new_channel_id='CH-'+wid,original_path=path,original_git_blob=key,curve_key=fingerprint,eligible=met['eligible'],old_W=before['mean_W'],new_W=met['mean_W'],abs_delta_W=diff,identity='源记录唯一，未确证物理同机')
                win=channel(rid,wid,hw,'S04',q,meta,q+'/'+path,met)
                win.update(config_id=config,curve_hash=fingerprint,marker_span_s=(pev['power_measurement_stop'][0]['time_ms']-pev['power_measurement_start'][0]['time_ms'])/1000)
                selected.append(win)
                if ev:diagnose(win,arr,ev,base,config)
            for multiple in (3,2):
                for threshold in (.95,.99):
                    vals=[r for r in selected if (r['valid_s'] if multiple==3 else r['alt2_s'])>=threshold*duration-1e-8]
                    col='mean_W' if multiple==3 else 'alt2_W'
                    seconds='valid_s' if multiple==3 else 'alt2_s'
                    mu=lambda f:statistics.mean([f(y) for y in vals]) if vals else None
                    put('attempts',run_id=rid,port=q,config_id=config,session=x['session_id'],threshold=threshold,multiple=multiple,declared=n,unique=len(seen),usable=len(vals),missing_share=1-len(vals)/n,benchmark_s=duration,valid_s=mu(lambda y:y[seconds]),mean_W=mu(lambda y:y[col]),kWh_per_record=mu(lambda y:y[col]*y[seconds]/36e5),interconnect_est_W=sw,eval_n=job['run_id'] and O['application'][-1]['eval_n'],work_done=O['work'][-1]['completed'])
    qc('R01 源端口修复前后 W',len(delta),max(delta),1e-6)
    assert set(missing)=={r['window_id'] for r in checkFile}
    assert len(O['R01'])==len(mapped)==len(set(r['new_hardware_id'] for r in O['R01']))
    assert len({r['session_id'] for r in orig.values()})==26
    for q in ('ac','dc'):
        x=[r for r in O['R01'] if r['port']==q]
        bad=[r for r in x if not r['old_linked']]
        put('corrections',check_id='R01',topic='按尝试、端口、文件重建硬件键',upstream_ref='step1/node/windows.csv',original_key=q+' + 旧 hardware_id',corrected_key='run_id + port + node标签',before=len(x)-len(bad),after=len(x),basis='原始对象、源路径、时间和功率序列共同复算',affected_rows=len(bad),affected_findings='保住原合格窗，避免内连接丢失；原均值不变',unresolved='物理同一性、真实独立数',correction_path='node/R01.csv',evidence_path='node/R01.csv',missing_attempts=len({r['run_id'] for r in bad}),lost_eligible=sum(z['eligible'] for z in bad),eligible_before=sum(z['eligible'] for z in x),eligible_after=sum(z['eligible'] for z in x))
    return matched
def later():
    fps=defaultdict(list)
    for v in VERS:
        items=list(entries(v));paths={}
        src='ML'+v.replace('.','')
        for _,rev,k,z in items:
            f=P/'obj'/z
            digest=valid(f,z)
            paths[k]=f
            put('files',source_version_id=src,path=k,git_blob=z,sha256=digest)
        tree=(P/(v+'_paths.txt'));url='https://github.com/mlcommons/training_results_v'+v+'/tree/'+rev
        keys=sorted(k for k in paths if re.search(r'/results/.+/result_\d+.txt$',k))
        put('search',search_id=src,searched_at='2026-12-24',source_version_id=src,target='后续版本整机记录',query_or_url=url,attempt='按 results/.../power 全目录核对',outcome=str(len(keys))+' 个带功率尝试',alternative='未命中者仅限该提交路径规则',next_action='需校准与端口证明',evidence_path='node/files.csv')
        license_file=next((k for k in paths if k.lower().startswith('license')),'（根目录未见许可，仅本地研究）')
        put('registry',source_version_id=src,seed_id='S04',original_source_id=src,family_id='MLPerf',name='Training v'+v,origin_url=url,version=rev,accessed_on='2026-12-24',artifact_ref=tree.name,sha256=hashlib.sha256(tree.read_bytes()).hexdigest(),license_ref=url+'/'+license_file,access_status='官方树已取回',overlap_group='按时间功率指纹复核',disposition='按提交版本单列',reason='存在配套功率' if keys else '未找到专用功率路径',evidence_path='node/files.csv',tree_entries=len(tree.read_bytes().splitlines()))
        for i,key in enumerate(keys):
            vendor,_,system,task,trial=key.split('/')
            rid=src+'-%02d'%(i+1)
            if v=='4.1' and trial=='result_1.txt':rid='S03-Dell_Llama_8'
            meta=json.loads(paths[vendor+'/systems/'+system+'.json'].read_bytes())
            n=int(meta['number_of_nodes']);cfg=src+'-'+task+'-'+str(n)
            base,duration,_,job=application(rid,paths[key],key,src,cfg,n,task)
            prefix=key.rsplit('/',1)[0]+'/power/'+trial[:-4]+'/'
            files=[x for x in paths if x.startswith(prefix)]
            selected=[];seen=set()
            for k in sorted(files):
                ms,w,ev=readpower(paths[k])
                fp=sig(ms,w)
                fps[fp].append((rid,k))
                c=label(ev,'conversion_eff')
                tag=k.split('/')[-1].split('.')[0]
                aux=tag.startswith('sw_')
                m,_=measure((ms-base)/1000,w,duration)
                put('later_streams',run_id=rid,config_id=cfg,path=k,tag=tag,conversion_eff=c,curve_key=fp,switch=aux,duplicate=fp in seen,**m)
                if aux or fp in seen:continue
                seen.add(fp)
                hw=rid+'-raw-'+tag
                wid=hw+'-obs'
                channel(rid,wid,hw,src,'raw',meta,k,m)
                selected.append(m)
            kept=[x for x in selected if x['eligible']]
            put('later',run_id=rid,v=v,config_id=cfg,task=task,trial=trial,nodes=n,distinct_streams=len(selected),eligible_streams=len(kept),benchmark_s=duration,raw_W=statistics.mean(r['mean_W'] for r in kept) if kept else None,version=rev,notes='端口、换算及同步证据未齐，原报 W，禁与 SMC 合并',overlap='S03 Dell' if rid.startswith('S03') else None)
    return fps
def kilt(dc,new):
    for file in ['L22train.csv','L22test.csv']:
        vals=groups(tab(RAW/file),lambda z:(z['runtype'],z['identifier']))
        ids=Counter()
        for (rt,_),lines in vals.items():
            ids[rt]+=1;alias='L%02d'%ids[rt]
            source=lines[0].get('source') or lines[0]['data_source']
            ms=np.array([round(float(z['elapsed_time_min'])*60000) for z in lines],float)
            p=np.array([float(z['power']) for z in lines])
            fp=sig(ms,p)
            extra=None;role='节点'
            if source=='SMC':
                assert len(dc[fp])==1
                rid,path,sw,n=dc[fp][0]
                extra=(sw or 0)/n
                assert max(abs(float(z['tot_power'])-float(z['power'])-extra) for z in lines)<1e-6
            elif source=='Dell':
                assert len(new[fp])==1
                rid,path=new[fp][0]
                assert rid=='S03-Dell_Llama_8'
                if '/sw_' in path:role='交换机，单列'
            else:
                rid='S03-'+rt;path=file+'/'+rt
                r=next(x for x in old('runs') if x['run_id']==rid)
                put('runs',run_id=rid,source_version_id='S03',original_job_id=rt,attempt_id=rt,config_id=rt,model=r['model_id'],training_method=r['training_method'],clock_basis='发布经过时间，非完整作业',observed_s=(ms[-1]-ms[0])/1000,node_count=1,evidence_path='node/kilt.csv')
                put('work',run_id=rid,work_id=rid+'-work',work_unit='原报工况',count_basis='论文对应，未证完整边界',missing_reason='实际计数未知',evidence_path='node/kilt.csv')
                m,_=measure((ms-ms[0])/1000,p,(ms[-1]-ms[0])/1000)
                channel(rid,rid+'-L01-N',rid+'-L01','S03','processed',{},path,m)
            assert not (fp in dc and fp in new)
            tot=[float(z['tot_power']) for z in lines if z['tot_power']!='NA']
            raw=sum(float(z['estimated_power_consumption']) for z in lines if z['estimated_power_consumption']!='NA')
            right=np.diff(ms)@np.array(tot[1:])/36e5 if tot else None
            put('kilt',source=source,run_id=rid,file=file,runtype=rt,alias=alias,role=role,rows=len(lines),curve_key=fp,source_path=path,median_dt_s=np.median(np.diff(ms))/1000,power_row_W=p.mean(),tot_row_W=np.mean(tot) if tot else None,est_share_W=extra,reported_over_Wh=raw/right if right else None,nonpositive_dt=sum(np.diff(ms)<=0))
    for family in ('SMC','Dell'):
        x=[z for z in O['kilt'] if z['source']==family]
        qc('S03 '+family+' 逐流回连',len(x),note='逐点相对毫秒与功率一致，同源记录未重复登记')

def contiguous(a,b,classes):
    switches=np.flatnonzero((classes[1:]!=classes[:-1])|(a[1:]>b[:-1]+1e-8))+1
    return list(zip(np.r_[0,switches],np.r_[switches,len(a)]))
def describe(wid,parts,names,rule,kind,events):
    a,b,p,k=parts;d=b-a;total=d.sum();J=d@p
    seq=contiguous(a,b,names);means={}
    for state in sorted(set(names)):
        selected=names==state
        sub=d[selected];v=p[selected];t=sum(sub)
        runs=[(i,j) for i,j in seq if names[i]==state]
        secs=[b[j-1]-a[i] for i,j in runs]
        gaps=np.diff([a[i] for i,j in runs])
        means[state]=sub@v/t
        put('states',window_id=wid,layer=kind,rule_id=rule,label=state,count=len(runs),valid_s=t,time_share=t/total,mean_W=means[state],p05_W=quant(v,sub,.05),p50_W=quant(v,sub,.5),p95_W=quant(v,sub,.95),energy_kWh=sub@v/36e5,energy_share=sub@v/J,longest_s=max(secs),median_duration_s=np.median(secs),median_start_gap_s=np.median(gaps) if len(gaps) else None,mean_contribution_W=sub@v/total,evidence_path='node/windows.csv')
    for z,(i,j) in enumerate(seq):
        du=sum(d[i:j]);e=d[i:j]@p[i:j]
        put('intervals',interval_id=wid+'/'+rule+'/'+str(z+1),window_id=wid,layer=kind,rule_id=rule,label=names[i],start_s=a[i],end_s=b[j-1],valid_s=du,energy_kWh=e/36e5,mean_W=e/du,event_refs=','.join(s for l,h,_,s in events if l<b[j-1] and h>a[i]) if kind=='events' else None,left_censored=i==0 or a[i]-b[i-1]>1e-8,right_censored=j==len(a) or a[j]-b[j-1]>1e-8,evidence_level='应用时间裁边，非更新步' if kind=='events' else '原生相邻点均值分类',evidence_path='node/events.csv' if events else 'node/windows.csv')
    return np.array([means[z] for z in names]),len(seq)
def split_events(parts,events):
    a,b,p,k=parts
    marks=np.unique([v for x,y,_,_ in events for v in (x,y)])
    cuts=np.unique(np.r_[a,b,marks])
    idx=np.searchsorted(b,cuts[:-1],side='right');idx=np.minimum(idx,len(a)-1)
    ok=(cuts[:-1]>=a[idx])&(cuts[1:]<=b[idx])&(cuts[1:]>cuts[:-1])
    l=cuts[:-1][ok];h=cuts[1:][ok];idx=idx[ok]
    v=p[idx]+(l+h-a[idx]-b[idx])*k[idx]/2
    name=np.full(len(l),'other',dtype='<U6')
    for left,right,typ,eid in events:name[(l>=left)&(h<=right)]=typ
    return (l,h,v,k[idx]),name
def cumulative(parts,edges):
    a,b,p,k=parts;d=b-a
    i=np.searchsorted(b,edges,side='right')
    j=np.minimum(i,len(a)-1);rem=np.clip(edges-a[j],0,d[j]);rem[i==len(a)]=0
    t=np.r_[0,np.cumsum(d)][i]+rem
    e=np.r_[0,np.cumsum(d*p)][i]+rem*(p[j]+(rem-d[j])*k[j]/2)
    return np.diff(t),np.diff(e)
def summarize_bins(w,orig,variants,base):
    wid=w['window_id'];span=w['span_s']
    for align in ('start','offset30','clock'):
        for scale in (60,900):
            offset={'start':0,'offset30':30,'clock':(-int(base))%(scale*1000)/1000}[align]
            count=max(0,int((span-offset+1e-9)//scale))
            start=min(span,offset)
            edges=start+np.arange(count+1)*scale
            edges=np.unique(np.r_[0,edges[edges<span-1e-8],span])
            t,e=cumulative(orig,edges)
            keep=(np.diff(edges)>=scale-1e-8)&(t+1e-7>=.95*scale)
            head=(np.diff(edges)<scale-1e-8)&(edges[:-1]<start-1e-8)
            tail=(np.diff(edges)<scale-1e-8)&~head
            reps={}
            for label,(arr,nseg) in variants.items():
                dt,E=cumulative(arr,edges)
                assert max(abs(dt-t))<1e-6 and abs(sum(e)-sum(E))<1e-4
                reps[label]=E
            def safe(z,i):return z[i]/t[i] if t[i]>1e-8 else None
            for i in range(len(t)):
                put('bins',window_id=wid,mask_id=w['mask_id'],representation='同掩码并列',rule_id=align,scale_s=scale,origin_s=offset,bin_start_s=edges[i],bin_end_s=edges[i+1],valid_s=t[i],is_tail=tail[i],kept=keep[i],actual_W=safe(e,i),actual_kWh=e[i]/36e5,reason='首段' if head[i] else '尾段' if tail[i] else '低覆盖' if not keep[i] else '',**{name+'_W':safe(E,i) for name,E in reps.items()})
            views=[('own',keep)]
            if scale==900:
                both=np.zeros_like(keep)
                for i in np.flatnonzero(keep):
                    split=edges[i]+np.arange(16)*60.
                    mt,me=cumulative(orig,split)
                    assert abs(sum(mt)-t[i])<1e-6 and abs(sum(me)-e[i])<1e-4
                    both[i]=np.all(mt+1e-7>=57)
                views.append(('joint',both))
            elif scale==60:
                mask=np.zeros_like(keep)
                origin=offset if align!='clock' else (-int(base))%900000/1000
                for left in np.arange(origin,span-900+1e-7,900):
                    sel=(edges[:-1]>=left-1e-8)&(edges[1:]<=left+900+1e-8)
                    if sel.sum()==15 and keep[sel].all():mask|=sel
                views.append(('joint',mask))
            for view,mask in views:
                duration=t[mask].sum()
                for label,E in reps.items():
                    row={}
                    if duration:
                        p=e[mask]/t[mask];pv=E[mask]/t[mask];err=abs(pv-p)
                        starts=edges[:-1][mask]
                        row=dict(weighted_mae_W=t[mask]@err/duration,max_abs_error_W=max(err),peak_bias_W=max(pv)-max(p),sum_abs_error_kWh=t[mask]@err/36e5,worst_bin_ref=starts[np.argmax(err)],peak_start_s=starts[np.argmax(p)],approx_peak_start_s=starts[np.argmax(pv)],peak_actual_W=max(p),kept_kWh=sum(e[mask])/36e5)
                    put('simplification',window_id=wid,mask_id=w['mask_id'],representation=label,rule_id=align,scale_s=scale,origin_s=offset,bins_kept=sum(mask),valid_s=duration,retained_share=duration/span,tail_s=sum(np.diff(edges)[tail]),tail_kWh=sum(e[tail])/36e5,segment_count=variants[label][1],extra_information=label,limitation='事后压缩，单箱不论稳态',evidence_path='node/bins.csv',run_id=w['run_id'],port=w['port'],config_id=w['config_id'],support=view,share_of_valid=duration/w['valid_s'],head_s=sum(np.diff(edges)[head]),head_kWh=sum(e[head])/36e5,**row)
def diagnose(w,arr,ev,base,cfg):
    if not w['valid_s']:return
    a,b,p,k=arr;wid=w['window_id'];delta=b-a
    event,labels=split_events(arr,ev)
    l,h,v,slope=event
    pair=True
    for typ in ('block','eval'):
        obs=[(x,y) for x,y,q,key in ev if q==typ];nominal=sum(y-x for x,y in obs)
        actual=(h-l)[labels==typ];watts=v[labels==typ]
        seconds=actual.sum();E=actual@watts
        good=nominal>0 and min(y-x for x,y in obs)>=2*w['step_s']
        accept=good and seconds>=nominal*.95 and w['eligible']
        pair=pair and accept
        whole=np.zeros(len(a),bool)
        for x,y in obs:whole|=(a>=x)&(b<=y)
        put('phase_nodes',run_id=w['run_id'],window_id=wid,port=w['port'],config_id=cfg,phase=typ,nominal_s=nominal,span_min_s=min(y-x for x,y in obs),valid_s=seconds,coverage=seconds/nominal,energy_share=E/36e5/w['energy_kWh'],mean_W=E/seconds if seconds and good else None,resolved=good,accepted=int(accept),inside_only_W=delta[whole]@p[whole]/delta[whole].sum() if whole.any() and good else None,inside_only_s=sum(delta[whole]),reason='短于两倍采样间隔，仅发生信息' if not good else '覆盖不足' if not accept else '')
    if not w['eligible']:return
    zero=np.zeros(len(a))
    median=quant(p,delta,.5)
    variants={'whole':((a,b,np.full(len(a),w['mean_W']),zero),len(contiguous(a,b,np.zeros(len(a)))))}
    if pair:
        evp,segs=describe(wid,event,labels,'event','events',ev)
        variants['phase']=((l,h,evp,np.zeros(len(l))),segs)
    for frac in (.90,.80):
        test=p<median*frac
        low=np.zeros(len(a),bool)
        prev=None
        code='low'+str(round(frac*100))
        for i,j in contiguous(a,b,test):
            if not test[i]: continue
            elapsed=b[j-1]-a[i];dur=sum(delta[i:j]);J=p[i:j]@delta[i:j]
            if elapsed>=5:low[i:j]=True
            overlap=sum(max(0,min(b[j-1],y)-max(a[i],x)) for x,y,z,_ in ev if z=='eval')
            put('dips',dip_id=wid+code+'-'+str(i),window_id=wid,rule_id=code,threshold_W=median*frac,start_s=a[i],end_s=b[j-1],duration_s=dur,relative_start=a[i]/w['span_s'],position='前段' if a[i]<.1*w['span_s'] else '尾段' if a[i]>.9*w['span_s'] else '内部',phase_overlap_s=overlap,depth_W=median-min(p[i:j]),mean_W=J/dur,energy_kWh=J/36e5,start_gap_s=a[i]-prev[0] if prev else None,gap_after_previous_s=a[i]-prev[1] if prev else None,censored=i==0 or j==len(a) or (i>0 and a[i]>b[i-1]+1e-8) or (j<len(a) and b[j-1]<a[j]-1e-8),evidence_path='node/windows.csv',retained=elapsed>=5)
            prev=(a[i],b[j-1])
        powerlabels=np.where(p<.5*median,'deep',np.where(test,'low','high'))
        describe(wid,arr,powerlabels,code,'power',[])
        if np.any(low) and not np.all(low):
            new=np.where(low,np.average(p[low],weights=delta[low]),np.average(p[~low],weights=delta[~low]))
            variants[code]=((a,b,new,zero),len(contiguous(a,b,low)))
    summarize_bins(w,arr,variants,base)

def cooling():
    files=[R/'Node/step5/.runtime/raw'/x for x in ('cooling','cooling_ieee')]+[RAW/'SMwhite_nvidia.pdf']
    interp=os.getenv('STEP1_PDF_PYTHON') or str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe')
    code="""import sys,json,pypdfium2 as pdf
docs=[]
for f in sys.argv[1:]:
 with pdf.PdfDocument(f) as doc:docs.append([page.get_textpage().get_text_bounded() for page in doc])
print(json.dumps(docs))"""
    docs=json.loads(subprocess.check_output([interp,'-B','-X','utf8','-c',code,*map(str,files)]))
    for j,path in enumerate(files):
        put('files',source_version_id='S02',path=path.relative_to(R).as_posix(),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    pattern=r'(Liquid|Air)-Cooled\s+([\d.]+)%\s*/\s*(\S+)\s+([\d.]+)\s+([\d.]+)\s+(\d+)\s+(\d+)\s+([\d.]+)'
    for f in old('cooling'):
        for doc,pg in zip(docs,[int(f['arxiv_page']),int(f['accepted_page'])]):
            row=re.findall(pattern,doc[pg-1])[int(f['ordinal'])-1]
            assert row[0]==f['side'] and float(row[1])==float(f['trainable_pct']) and row[2]==f['params']
            assert list(map(float,row[3:]))==[float(f[k]) for k in ['duration_s','utilization_pct','G_W','N_W','flops_gpu']]
        put('cooling',summary_id=f['key'],model=f['model'],platform=f['side'],training=f['training'],G8_W=int(f['G_W']),N_W=int(f['N_W']),difference_reported_W=int(f['N_W'])-int(f['G_W']),duration_s=float(f['duration_s']),table=f['table'],row=f['ordinal'],scope='报告均值，非 NG 共同区间')
    for j,f in enumerate(old('cooling_pairs')):
        l,r=O['cooling'][2*j:2*j+2]
        vals=[float(f[k]) for k in ['time_reduction_pct','delta_G_W','delta_N_W','throughput_gain_pct']]
        for doc in docs:
            assert any(list(map(float,z))==vals for z in re.findall(r'(\d+\.\d+)%?\s+(\d+)\s+(\d+)\s+(\d+\.\d+)%?',' '.join(doc)))
        dn=r['N_W']-l['N_W'];dg=r['G8_W']-l['G8_W']
        assert dn==vals[2] and dg==vals[1]
        put('cooling_pairs',model=f['model'],liquid=l['summary_id'],air=r['summary_id'],delta_N_W=dn,delta_G8_W=dg,delta_reported_W=dn-dg,scope='风冷减液冷，双路处理器与散热同变')
    qc('S02 同源核对',len(O['cooling'])+len(O['cooling_pairs']),note='两稿表I、II与三份表III差值一致')
def summaries():
    byid={r['window_id']:r for r in O['windows']}
    ck=[]
    for k,x in sorted(groups([x for x in O['attempts'] if x['usable']],lambda x:(x['config_id'],x['port'],x['multiple'],x['threshold'])).items()):
        cfg,q,m,c=k
        vals=[r['mean_W'] for r in x];seconds=[r['valid_s'] for r in x]
        mean=statistics.mean(vals)
        z=put('summary',config_id=cfg,port=q,multiple=m,threshold=c,attempts=len(x),prefixes=len(set(r['session'] for r in x)),curves=sum(r['usable'] for r in x),mean_W=mean,seconds_weighted_W=sum(r['kWh_per_record'] for r in x)*36e5/sum(seconds),p25_W=np.percentile(vals,25),median_W=np.median(vals),p75_W=np.percentile(vals,75),min_W=min(vals),max_W=max(vals),range_W=max(vals)-min(vals),benchmark_s=statistics.mean(r['benchmark_s'] for r in x),valid_s=np.mean(seconds),mean_partial_kWh=statistics.mean(r['kWh_per_record'] for r in x),evaluations=statistics.mean(r['eval_n'] for r in x),work=x[0]['work_done'],support='|'.join(r['run_id'] for r in x))
        if m==3:
            ref=next(r for r in tab(KIT/'reference/15_node_coverage.csv') if r['config_id']==cfg and r['branch']==q and r['rule']==f'pass{int(c*100)}')
            assert len(x)==int(ref['attempts']) and z['curves']==int(ref['curves'])
            ck.append(abs(float(ref['node_W'])-mean))
    qc('15_node_coverage 重算',len(ck),max(ck),1e-5,'旧表精度')
    ck=[]
    for (cfg,q,ph),xx in groups([x for x in O['phase_nodes'] if x['accepted']],lambda x:(x['config_id'],x['port'],x['phase'])).items():
        jobs=groups(xx,lambda x:x['run_id'])
        mean=statistics.mean(np.mean([v['mean_W'] for v in rows]) for rows in jobs.values())
        inside=[r for r in xx if r['inside_only_W'] is not None]
        put('phase_summary',config_id=cfg,port=q,phase=ph,curves=len(xx),attempts=len(jobs),mean_W=mean,inside_only_W=statistics.mean(np.mean([r['inside_only_W'] for r in rows]) for rows in groups(inside,lambda x:x['run_id']).values()) if inside else None,boundary_max_abs_W=max([abs(r['inside_only_W']-r['mean_W']) for r in inside],default=None),inside_curves=len(inside))
        if q=='ac':
            ref=next(r for r in tab(KIT/'reference/16_node_phases.csv') if r['config_id']==cfg and r['phase']==ph)
            ck.append(abs(float(ref['mean_W'])-mean))
    qc('16_node_phases 重算',len(ck),max(ck),1e-5,'同表支持；分阶段单独筛选')
    for (cfg,q,scale,view,align),rows in groups([r for r in O['simplification'] if r['bins_kept']],lambda r:(r['config_id'],r['port'],r['scale_s'],r['support'],r['rule_id'])).items():
        base={x['window_id']:x for x in rows if x['representation']=='whole'}
        for label,xs in groups(rows,lambda r:r['representation']).items():
            jobs=groups(xs,lambda r:r['run_id'])
            jmean=lambda f:np.mean([np.mean([f(z) for z in trial]) for trial in jobs.values()])
            worst=max(xs,key=lambda r:r['max_abs_error_W'])
            put('curve_summary',config_id=cfg,port=q,scale_s=scale,rule=align,support=view,method=label,attempts=len(jobs),windows=len(xs),bins=sum(r['bins_kept'] for r in xs),multi_bin_n=sum(r['bins_kept']>1 for r in xs),mean_mae_W=jmean(lambda r:r['weighted_mae_W']),same_whole_mae_W=jmean(lambda r:base[r['window_id']]['weighted_mae_W']),mean_peak_bias_W=jmean(lambda r:r['peak_bias_W']),mean_segments=jmean(lambda r:r['segment_count']),max_abs_error_W=worst['max_abs_error_W'],worst_window=worst['window_id'],worst_start=worst['worst_bin_ref'],avg_retained=jmean(lambda r:r['retained_share']),mean_abs_kWh=jmean(lambda r:r['sum_abs_error_kWh']))
    state=defaultdict(dict)
    for x in O['states']:state[(x['window_id'],x['rule_id'])][x['label']]=x
    clusters=defaultdict(list)
    for (wid,rule),rows in state.items():
        w=byid[wid];cfg=w['config_id']
        assert abs(sum(r['time_share'] for r in rows.values())-1)<1e-7
        assert abs(sum(r['mean_contribution_W'] for r in rows.values())-w['mean_W'])<1e-5
        if 'llama' in cfg:clusters[(int(cfg.split('-')[2]),w['port'],rule)].append((w,rows))
    values={}
    for (n,port,rule),rows in clusters.items():
        jobmap=groups(rows,lambda t:t[0]['run_id'])
        labels=set().union(*(r.keys() for _,r in rows))
        for kind in ('attempt','time'):
            def expectation(fn):
                bytrial=[np.mean([fn(x,z)*(x['valid_s'] if kind=='time' else 1) for x,z in pairs]) for pairs in jobmap.values()]
                return np.mean(bytrial)/(np.mean([np.mean([x['valid_s'] for x,_ in pairs]) for pairs in jobmap.values()]) if kind=='time' else 1)
            data={}
            for lab in sorted(labels):
                f=expectation(lambda x,z:z.get(lab,{}).get('time_share',0))
                fp=expectation(lambda x,z:z.get(lab,{}).get('mean_contribution_W',0))
                data[lab]=(f,fp,fp/f)
                put('state_groups',n=n,port=port,rule=rule,weight=kind,state=lab,attempts=len(jobmap),curves=len(rows),f=f,fP_W=fp,P_W=fp/f)
            values[n,port,rule,kind]=(data,expectation(lambda x,z:x['mean_W']))
    for (n,q,rule,kind),(left,mu0) in values.items():
        for target in (8,64):
            if n>=target or (target,q,rule,kind) not in values:continue
            right,mu1=values[target,q,rule,kind];power=time=net=0
            cid=f'S04-{q}-{n}to{target}-{rule}-{kind}'
            layer='events' if rule=='event' else 'power'
            for state in sorted(set(left)|set(right)):
                f0,fp0,p0=left.get(state,(0,0,None));f1,fp1,p1=right.get(state,(0,0,None))
                a=b=0;u=fp1-fp0
                if p0 is not None and p1 is not None:
                    a=(f1+f0)*(p1-p0)/2;b=(p1+p0)*(f1-f0)/2;u=0
                power+=a;time+=b;net+=u
                put('decomposition',contrast_id=cid,layer=layer,rule_id=rule,state=state,f0=f0,f1=f1,fP0_W=fp0,fP1_W=fp1,P0_W=p0,P1_W=p1,power_effect_W=a,time_effect_W=b,undivided_W=u,net_W=fp1-fp0,reason='仅观察支持；无状态时不填功率',evidence_path='node/state_groups.csv')
            diff=mu1-mu0-power-time-net
            assert abs(diff)<1e-6
            put('closure',contrast_id=cid,layer=layer,rule_id=rule,delta_W=mu1-mu0,sum_power_effect_W=power,sum_time_effect_W=time,sum_undivided_W=net,residual_W=diff,tolerance_W=1e-6,evidence_path='node/decomposition.csv')
def finish():
    byrun={z['run_id']:z for z in O['runs']}
    work={z['run_id']:z for z in O['work']}
    for z in O['windows']:
        r=byrun[z['run_id']];u=work[z['run_id']]
        same=z['coverage']>=1.-1e-9 and r.get('benchmark_s') is not None
        elapsed=r.get('benchmark_s')
        den=u.get('completed')
        put('time_energy',run_id=r['run_id'],window_id=z['window_id'],work_id=u['work_id'],objective=r.get('objective'),scope=z['port'],elapsed_s=elapsed,observed_s=z['last_read_s']-z['first_read_s'],valid_s=z['valid_s'],mean_W=z['mean_W'],valid_kWh=z['energy_kWh'],full_kWh=None,work_unit=u['work_unit'],work_done=den,seconds_per_unit=elapsed/den if den and elapsed else None,joules_per_unit=z['energy_kWh']*36e5/den if den and same else None,boundary_note='计时段而非全程，秒/单位仅按同次基准计时，J/单位仅限完整计时段，限原单位',evidence_path='node/work.csv')
    assert len({r['hardware_id'] for r in O['hardware']})==len(O['windows'])==len(O['hardware'])
    for s,rows in groups(O['windows'],lambda x:(x['source_version_id'],x['port'])).items():
        qualified=[r for r in rows if r['eligible']]
        put('coverage',question_id='Q5',source_version_id=s[0],target='N',scope=s[1],eligible_attempts=len({z['run_id'] for z in qualified}),eligible_windows=len(qualified),usable_s=sum(z['valid_s'] for z in qualified),omitted_count=len(rows)-len(qualified),limitation='端口时长合计，不作为墙钟；完整物理机身份、NG、NGC 均未确认',evidence_path='node/windows.csv')
    for (cfg,samples),xs in groups(O['later'],lambda x:(x['config_id'],work[x['run_id']].get('completed'))).items():
        ok=[r for r in xs if r['raw_W'] is not None]
        put('later_summary',config_id=cfg,logged_work=samples,unit=work[xs[0]['run_id']]['work_unit'],attempts=len(xs),usable=len(ok),mean_raw_W=statistics.mean(r['raw_W'] for r in ok) if ok else None,benchmark_s=statistics.mean(r['benchmark_s'] for r in xs),scope='计时按全部尝试，节点功率按完整合格尝试',min_W=min((r['raw_W'] for r in ok),default=None),max_W=max((r['raw_W'] for r in ok),default=None))
    for h in old('sources'):
        put('registry',source_version_id=h['source_id'],seed_id=h['seed_id'],original_source_id=h['source_id'],family_id=h['family_id'],name=h['source_name'],origin_url=h['url'],version=h['version'],accessed_on='2026-12-24',artifact_ref=h['locator'],sha256=h['sha256'],license_ref=h['license'],access_status='历史来源索引或本地重读',overlap_group=h['duplicate_of'],disposition='既有来源，按映射去重',reason=h['reason'],evidence_path='node/report.md')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=BASE)
    opt=p.parse_args()
    if not __debug__:raise RuntimeError('validation requires asserts')
    dc=analyze_smc()
    extra=later()
    kilt(dc,extra)
    cooling()
    summaries()
    finish()
    save(opt.out/'node')
    print({k:len(v) for k,v in O.items()})
def report():
    return """# 节点证据复核与曲线信息损失

## 读数属于哪个对象

[MLPerf v4.0 原提交](https://github.com/mlcommons/training_results_v4.0/tree/6fe954378efe4a1a1bd665550b18ff8f26018def) 中 SMC 有两组并列的 AC、DC 结果。相同计时文件归入同一次尝试，端口分开核算。153 份结果各去掉 5 份重复提交，留下 148 次尝试、26 种会话前缀，实际独立作业数未知。各端口的 1427 条节点文件中，536 条与同尝试内其他时间和功率记录重复，各保留 891 条。以提交版本、尝试、端口、原始文件位置和相对毫秒功率指纹核对，保留上一阶段 run_id 和 window_id。相同源标签不能证明同一物理机。重复记录去除也不能排除多个传感器恰巧同值，故不按声明规模补齐总功率。见 [原始索引](files.csv)、[重复清单](duplicates.csv) 和 [尝试支持](attempts.csv)。

R01 重建后，[逐条对账](R01.csv) 的 1782 个窗与硬件记录一一对应。旧硬件键只有 AC 去重记录，按旧键内连接会漏 47 次尝试中的 69 个 DC 窗，其中 62 个合格。DC 从可关联 822 个、合格 702 个恢复至 891 个、合格 764 个。AC 保持 891 个、合格 768 个。两口各有 121 次尝试至少一条合格。已发布逐窗均值与重算值最大差不到 0.000001 W，旧表独立核算各口的结论保留。新键不将 AC 和 DC 逐行配对，不相加，不倒算转换效率。

[协议](protocol.md) 按 run_start 至 run_stop 裁边。首尾不足、内部间断和异常间隔分别核算。计时窗不覆盖全程初始化、资源释放，电量仅在有效时间上积分。[窗口表](windows.csv) 给出前后保持法、两倍间距及主规则的逐流量值。[汇总](summary.csv) 先在每次尝试内平均合格的唯一记录，再对尝试等权，另列按秒加权结果，改为 99% 覆盖或两倍间距时重新列支持。各尝试缺失比例包括去重与覆盖淘汰，不能解释成确证物理机失联率。

## 同一任务的功率、时间和工作量

以下 AC 数据按三倍中位采样间隔、最低 95% 覆盖，均指基准计时内单条合格节点记录。表中极差取尝试均值最大减最小，电量仅含实测覆盖。

|任务与声明节点数|尝试 / 曲线|均值 W|极差 W|计时 s|有效 kWh|日志量|评估次数|
|---|---:|---:|---:|---:|---:|---:|---:|
|Llama2 70B LoRA 1|7 / 7|7161.65|23.17|1686.45|3.319|3072 样本|5|
|同任务 8|10 / 33|5826.32|41.34|318.25|0.512|3072 样本|5|
|同任务 64|10 / 363|5085.84|61.35|117.25|0.163|6912 样本|8|
|GPT-3 175B 64|3 / 102|6849.23|3.67|3411.91|6.487|1207959552 位置|24|

LoRA 前两组总批量 8，但 CP 从 1 到 2、数据并行从 2 到 8、累积从 4 到 1，学习率也变化。64 节点总批量 64、数据并行 64、CP 2。三组每节点声明 8 卡，TP 4、PP 1、微批 1，序长配置 8192。按块增量除总批量折合 384、384、108 次迭代，不能据此认定成功更新或有效词元相同。收紧至 99% 后 AC 支持降至 5、10、4 次尝试和 5、32、60 条记录，均值为 7163.77、5825.05、5078.83 W。DC 在主规则下为 6954.14、5717.03、4986.90 W。随规模下降的方向在这些记录上重复出现，不能解释为节电效果或规模的独立因果效应。逐次查看 [应用日志](application.csv)、[计数](work.csv)、[同窗能量](time_energy.csv)。

GPT-3 从检查点 step 3000 开始，块计数起点为零。24 块每块增加 50331648，与末值相合。按 2048 总批量、2048 位置折合 288 次，未重复扣减恢复步。三个尝试各有 34 条 AC 唯一记录。按 [应用事件](events.csv) 线性裁边后，块内 6902.05 W，评估 6322.10 W，同支持相差 579.95 W。仅完整落在事件内的采样间隔给出 6906.62 和 6328.01 W。外部校时未核，不能把差值移作其他型号的常数。LoRA 64 节点评估片段过短，未通过两倍间距门槛，保留发生信息。见 [逐窗判定](phase_nodes.csv) 和 [汇总](phase_summary.csv)。

## 哪些变化影响均值和分箱

按每窗时间加权中位功率的 90% 划低位，50% 以下另分深谷。1、8、64 节点 AC 高位占时为 97.19%、79.10%、69.81%，高位水平为 7234.45、6231.58、5905.21 W，深谷占时为 1.03%、6.86%、17.07%。[状态表](state_groups.csv) 用组内平均贡献除以平均占时求水平，使占时乘水平回到组均值。对共同状态以两组平均占时乘水平差、平均水平乘占时差对称分解，不共同的状态另列。[闭合](closure.csv) 中 1 至 64 的 −2075.80 W 分成 −1266.97 与 −808.83 W。低位改用 80% 后为 −1277.19 与 −798.61 W。8 至 64 的分解则由 −410.01 与 −330.47 变成 −248.91 与 −491.57 W，主次会交换。用事件分层，1 至 8 仅在双阶段均合格的 6 与 10 次尝试上分解，−1336.56 W 中水平 −1331.26 W、占时 −5.30 W。事件层与功率层各自解释同一曲线，不能跨层求和。

[低位记录](dips.csv) 标出位置、深度、时长、相邻起点与间隔、截断和评估重叠。按 90% 且持续至少 5 秒，LoRA 三组 AC 共 17、192、730 段，时长中位数 10.04、8.03、16.09 秒，内部起始 10、130、367 段。低位累计时长与评估相交约 26%、51%、11%，仅表明名义时间重合。未证明跨设备同步，无法据此区分等待、检查点和通信。全状态分解包括短段，事后压缩才合并短低位为背景。

[分箱明细](bins.csv) 同行列出实测及各重建 W，乘有效秒再除 3600000 即为各自 kWh。方法使用同一观测掩码。whole 用窗内均值，phase 用块、评估与余时类别均值，low90 和 low80 保留长低位位置及水平，未发现长低位时不单独增加方法。所有方法已使用当次曲线，均为事后信息损失。每个尺度独立保留足长且覆盖达 95% 的箱，首尾及其电量单列。joint 要求 900 秒及所含 15 个连续分钟均合格。分别按计时起点、起点后移 30 秒、时间戳向上对齐到 Unix 整分或整刻钟边界。原时间戳同步精度未知。各窗按箱有效秒计算绝对误差的加权均值，再按记录和尝试两层等权。[逐窗表](simplification.csv) 同列峰值偏差、最差箱、峰位、未入箱时长与能量，[对照汇总](curve_summary.csv) 的 same_whole_mae_W 仅用相同支持。

|GPT-3 AC 对齐与支持|分钟箱 / 刻钟箱|分钟 MAE W，整体 → 事件|刻钟 MAE W，整体 → 事件|
|---|---:|---:|---:|
|计时起点，各自支持|5712 / 306|64.27 → 43.32|8.96 → 8.59|
|计时起点，共同支持|4590 / 306|64.76 → 43.67|8.96 → 8.59|
|后移 30 秒，共同支持|4590 / 306|63.88 → 42.26|8.21 → 7.66|
|自然时钟，共同支持|4590 / 306|63.14 → 42.28|7.71 → 6.08|

分钟级保留评估位置有帮助。计时起点的刻钟最大绝对误差反从 32.45 升至 35.19 W。LoRA 8 节点 AC 33 条记录的 165 个起点分钟箱中，整体、事件、低位 90%、低位 80% 的 MAE 分别为 364.80、382.91、170.66、74.69 W。1 节点 189 个分钟箱整体 115.76 W，低位 90% 后 32.54 W。64 节点 363 条记录各只有一个完整分钟，1 节点只有六条记录各保留一个刻钟，8 和 64 节点无完整刻钟。单箱无法辨别持续波动，不跨尝试拼接。

## 后续版本、镜像及分项边界

[官方树与版本检索](search.csv) 按提交路径下专用功率目录枚举，选中层内扩展到所有带功率尝试，未凭结果挑选。v5.1、v6.0 未命中该目录规则。原始读数另列 raw，源记录给出的 conversion_eff 分别为 0.96 或 0.94，未据此改算 AC 或 DC。[原始流](later_streams.csv)、[事件](later_events.csv) 与 [分层重复](later_summary.csv) 可追溯。

- v4.1 Dell 8 节点、每节点 8 张 H100，Llama2 LoRA 总批量 8，停止样本数 2688、3072、3456 各 1、6、3 次。80 条节点流有 4544 个非正时间差，严格掩码无合格窗。交换机另列。与 SMC 同名同规模也不能合并。
- v5.0 Lenovo 单机 8 张 B200，35 次均有合格功率。LoRA 总批量 8，3072 样本 8 次均值 9581.44 W、655.99 秒，3456 样本 2 次 9569.98 W、743.33 秒。BERT 10 次、RetinaNet 5 次仅作计时，扩散模型 10 次另分 6000、8000 步，未证明跨任务工作量可比。
- v6.1 TTA 单机 4 张 H100 NVL，Llama 3.1 8B 总批量 32，起步 0，终点样本数 208896、221184、270336 各 4、5、1 次，均值 2370.49、2370.58、2357.75 W。单例不给重复稳定性。不同版本、模型、目标质量、并行与设备共同变化。新增 45 个合格窗均缺同机全卡同步功率。

[KiltHub v1](https://doi.org/10.1184/R1/29067572.v1) 两表逐流恢复相对毫秒和原报功率。[回连](kilt.csv) 中 SMC 156 条记录的 99 种指纹均命中 S04 DC，Dell 九条均命中 v4.1 result_1，含八节点与一个交换机。沿用原尝试，不增样。SMC 的 tot_power 含分摊互连，禁止重复加计。UNet 有发布电量与按 Wh 换算相差约 60 倍的记录，未采用。BNL 两条 ResNet 间距 900 秒，另一条 60 秒，与 S13 同源，仅作发布观察窗。原生间距不能证明瞬时功率细节或完整训练时长。

[Latif 等的原文](https://arxiv.org/pdf/2507.16781v1)、接收稿及白皮书同源。[16 行表值](cooling.csv) 与 [8 组配对](cooling_pairs.csv) 中风冷减液冷平均整机 980.375 W、八卡 148.375 W、两报告差值之差 832 W。CPU 型号和风扇等也随平台变化。X-CLIP 整机增加 85 W，八卡增加 115 W，报告均值相减再比较得到 −30 W，不能按统一比例分摊。仅凭报告均值不能证明同一时间掩码和覆盖，不提升为 NG。

[分项核算](components.csv) 仅登记节点读数，缺全卡、CPU 和对时，B、R 均留空。新增证据要同时具备物理节点与作业绑定、全部已装卡覆盖、同窗 CPU、外部计量端口及校时信息。事前至少区分设备规格、实际分配、任务与训练方式、工作量目标、批量与序长、并行、恢复起点及计划评估节奏。实测结束步、事件边界、功率低谷和覆盖结果仅供事后核查。

## 重建与复查

在 step2 下执行 `python -B src/node.py --out .` 后执行 `python -B tests/node_review.py --out .`。前者离线读本地固定对象和 [登记](registry.csv)，后者独立用毫秒端点积分 1907 条原始计时窗，复查 204 个 GPT-3 事件类别均值、分箱电量和独立尺度误差、闭合、镜像和论文表值。三个 BNL 处理窗不算原始基准复算。只读冻结上游，不执行来源仓库代码。
"""
if __name__=='__main__':main()
