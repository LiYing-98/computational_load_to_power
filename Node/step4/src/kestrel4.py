"""NLR Kestrel v2. Offline only. Run from Node/step4, python -B -X utf8 src/kestrel4.py.
Uses only the immutable CPU/step2 archive and registered historical tables, not upstream code.
"""
import sys,csv,hashlib,math,json,zipfile,io,re,os,datetime as dt
from pathlib import Path
from collections import defaultdict,Counter
import statistics as st
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import numpy as np
import pandas as pd

R=Path(__file__).resolve().parents[1];D=R/'kestrel';C=R.parents[1]/'CPU/step2'
SOURCE='KNLR312v2'
FAMS=['rate','finite','offline']
CN={'rate':'在线定时','finite':'有限请求','offline':'离线批量'}
METER='代理·双顶层'
WHY='未核实逐机拓扑、采集版本及父域映射，不认完整封装'
def sha(p):
    with p.open('rb')as h:return hashlib.file_digest(h,'sha256').hexdigest()
def rd(p):
    with (C/p).open(encoding='utf-8-sig',newline='')as h:return list(csv.DictReader(h))
def out(name,rows):
    rows=list(rows)
    assert rows,name
    cols=[]
    t=R/'templates'/name
    if t.exists():cols=t.read_text(encoding='utf-8-sig').strip().split(',')
    cols.extend(k for k in dict.fromkeys(k for x in rows for k in x) if k not in cols)
    with (D/name).open('w',encoding='utf-8-sig',newline='') as h:
        w=csv.DictWriter(h,fieldnames=cols,lineterminator='\n');w.writeheader()
        for x in rows:
            row={k:(round(float(v),9) if math.isfinite(v) else '') if isinstance(v,(float,np.floating)) else v for k,v in x.items()}
            w.writerow(row)
def group(rows,*fields):
    g=defaultdict(list)
    for r in rows:g[tuple(r[k]for k in fields)].append(r)
    return g
def med(v):
    a=[x for x in v if x not in ('',None)]
    return st.median(a) if a else None
def pctl(v,p=90):
    a=list(v)
    return np.percentile(a,p) if a else None
def diff(a,b):
    return a-b if a is not None and b is not None else None
def stamp(s):return dt.datetime.fromisoformat(s)
def elapsed(s,origin):return (stamp(s)-origin).total_seconds()
def getinputs():
    files=['01_data/'+f for f in ['raw/dataset.zip','source_manifest.csv','design.csv','window_power.parquet','server_observations.parquet']]+['05_simplification/splits/assignment.csv','00_protocol/upstream_license_and_citation.md']
    h={p:sha(C/p) for p in files}
    manifest={r['path']:r for r in rd('01_data/source_manifest.csv')}
    src=manifest[files[0]]
    assert src['sha256']==h[files[0]]
    out('inputs.csv',[dict(relative_repo_path='CPU/step2/'+p,sha256=v,size=(C/p).stat().st_size)for p,v in h.items()]+[dict(relative_repo_path='Node/step4/kestrel/protocol.md',sha256=sha(D/'protocol.md'),size=(D/'protocol.md').stat().st_size)])
    out('sources.csv',[dict(source_id=SOURCE,family_id='KKestrel',study_id='KNLR312',version='2',url=src['url'],doi=src['doi'],locator='00_raw_datasets/inference*，配置、服务和调用日志、RAPL、NVML；见 members.csv',accessed_date='2026-12-20',evidence_type='归档原始日志重算',license=src['license'],hash=src['sha256'],location_status='CPU/step2/01_data/raw/dataset.zip，离线复查',notes='Vercellino et al., Dataset of Generative AI Workload Power Profiles. NLR Data Catalog. 引用与原许可见 CPU/step2/00_protocol/upstream_license_and_citation.md。三个作业各一台，非新样本。')])
    return manifest
class CounterStream:
    """Integrate over [t_i,t_i+1) by duration. Invalid pieces leave the denominator."""
    def __init__(self,z,name,origin,fam,kind,clocks):
        with z.open(name) as fp:
            hdr=[fp.readline().decode().strip()for _ in range(3)]
            assert hdr[1].startswith('# '+str(origin).replace(' ','_')) and 'Tracking started' in hdr[1]
            names=hdr[2].split()[1:]
            assert names[:2]==['timestamp','reading-time[ns]']
            tab=pd.read_csv(fp,sep=r'\s+',names=names,comment='#',header=None)
        self.job=hdr[0].split()[-1]
        self.t=t=(pd.to_datetime(tab.timestamp,format='%Y-%m-%d_%H:%M:%S.%f')-pd.Timestamp(origin)).dt.total_seconds().to_numpy()
        delta=np.diff(t)
        assert np.all(delta>0)
        typical=np.median(delta);valid=delta<=3*typical
        if kind=='CPU':
            names=['cpu-0[uJ]','cpu-1[uJ]']
            raw=np.diff(tab[names].to_numpy(dtype=float),axis=0)*1e-6/delta[:,None]
            ref=tab[['cpu-0[W]','cpu-1[W]']].to_numpy(dtype=float)
        else:
            names=['gpu-'+str(i)+'[mW]'for i in range(4)]
            raw=tab[names].to_numpy(dtype=float)[:-1]*.001
        self.valid=valid & (np.isfinite(raw)&(raw>=0)).all(axis=1)
        self.data=np.where(self.valid[:,None],raw,0.)
        for j,n in enumerate(names):
            r=dict(family=fam,stream=kind,channel=n,samples=len(t),dt_p50_s=typical,dt_p99_s=np.percentile(delta,99),max_interval_s=max(delta),gaps=int((~valid).sum()),negative=int((raw[:,j]<0).sum()),zero=int((raw[:,j]==0).sum()),nan=int((~np.isfinite(raw[:,j])).sum()),start_s=t[0],end_s=t[-1],usable_stream_s=delta[self.valid].sum(),dropped_stream_s=delta[~self.valid].sum(),median_read_us=tab['reading-time[ns]'].median()/1000)
            if kind=='CPU':
                error=abs(raw[self.valid,j]-ref[:-1,j][self.valid])
                r.update(median_abs_logged_W=np.nanmedian(error),p99_abs_logged_W=np.nanpercentile(error,99),median_abs_wrong_lag_W=np.nanmedian(abs(raw[self.valid,j]-ref[1:,j][self.valid])))
            clocks.append(r)
        self.cum=np.vstack([np.zeros(raw.shape[1]+1),np.cumsum(np.column_stack((self.valid,self.data))*delta[:,None],axis=0)])
        self.cumulative_rate=np.column_stack((self.valid,self.data))
        self.bad=list(zip(t[:-1][~self.valid],t[1:][~self.valid]))
    def at(self,x):
        x=np.clip(np.atleast_1d(x),self.t[0],self.t[-1])
        i=np.minimum(self.t.searchsorted(x,'right')-1,len(self.t)-2)
        return self.cum[i]+self.cumulative_rate[i]*(x-self.t[i])[:,None]
    def measure(self,a,b,other=None):
        q=np.array(self.at([a,b]));v=q[1]-q[0]
        if other is not None:
            for l,h in [(a,other.t[0]),*other.bad,(other.t[-1],b)]:
                u,w=max(l,a),min(h,b)
                if u<w:
                    x,y=self.at([u,w]);v-=y-x
        return v[0],v[1:],sum(v[1:])/v[0] if v[0]>0 else None
    def profile(self,w,tables):
        a,b=w['from_ts'],w['to_ts']
        for sec in [1,5,30,60,900]:
            n=math.floor((b-a)/sec)
            v=np.diff(self.at(a+np.arange(n+1)*sec),axis=0)
            good=v[:,0]>=sec*.95-1e-8
            v=v[good];t=v[:,0]
            p=v[:,1:].sum(axis=1)/t
            tables['time_bins'].append(dict(window_id=w['window_id'],family=w['mode'],scan=w['scan'],bin_seconds=sec,actual_seconds=b-a,full_bins=n,eligible_bins=len(p),used_seconds=sum(t),drop_s=(b-a)-sum(t),sufficient=len(p)>=5,bin_mean_W=np.average(p,weights=t) if len(p) else None,peak_bin_W=max(p) if len(p)else None,cv_pct=100*st.stdev(p)/st.mean(p) if len(p)>=5 else None))
def get_snapshots(z,prefix,origin,family,snap_old):
    regex=re.compile(rb'pid=(\d+).*?INFO (\d\d-\d\d \d\d:\d\d:\d\d).*?Avg prompt throughput: ([0-9.]+) tokens/s, Avg generation throughput: ([0-9.]+) tokens/s, Running: (\d+) reqs, Waiting: (\d+) reqs')
    obs=[];http=0;flags=set()
    markers=[b'vLLM API server version 0.11.0',b"'tensor_parallel_size': 4",b'dtype=torch.bfloat16']
    with z.open(prefix+'/vllm_server.log') as f:
        for n,s in enumerate(f,1):
            http+=int(b'POST /v1/' in s)
            if len(flags)<3:flags.update(i for i,k in enumerate(markers) if k in s)
            if b'Avg prompt throughput' not in s:continue
            m=regex.search(s)
            if m:
                sec=elapsed(str(origin.year)+'-'+m[2].decode(),origin)
                obs.append((sec,int(m[1]),float(m[3]),float(m[4]),int(m[5]),int(m[6]),http,n))
    assert len(flags)==3 and len(obs)==len(snap_old) and len({q[1]for q in obs})==1
    for x,r in zip(obs,snap_old.itertuples()):
        assert abs(r.t_s-x[0])<1e-6 and list(x[2:])==[r.prompt_tok_s,r.generation_tok_s,r.running,r.waiting,r.cumulative_http_records,r.line]
    return obs
def analyze_fam(z,fam,tables,old,manifest,history,snap_old,split):
    first=old[0];prefix=first['rapl_member'].rsplit('/',1)[0];origin=stamp(first['origin'])
    conf=json.loads(z.read(prefix+'/config.json'));slurm=conf.get('slurm',conf)
    host='K'+hashlib.sha256(slurm['SLURM_NODELIST'].encode()).hexdigest()[:9]
    job=first['job_id'];ses='K_'+fam+'_'+job;on=fam!='offline';dep='Kdep_'+fam
    assert host==first['host_id'] and all(slurm['SLURM_NODELIST']in first[p]for p in ['rapl_member','nvml_member'])
    assert slurm['SLURM_CPUS_ON_NODE']=='128' and slurm['SLURM_GPUS_ON_NODE']=='4'
    pref=[first['rapl_member'],first['nvml_member'],prefix+'/log.json',prefix+'/config.json']
    if on:pref.extend([prefix+'/vllm_server.log',prefix+'/vllm_bench.log'])
    finite={}
    if fam=='finite':
        pref.append(prefix+'/log_vllm.json')
        for line in z.read(pref[-1]).splitlines():
            if line.strip():
                q=json.loads(line);assert q['id']not in finite;finite[q['id']]=q
    for name in pref:
        row=manifest['01_data/raw/dataset.zip!/'+name]
        assert int(row['bytes'])==z.getinfo(name).file_size
        desc=name.replace(slurm['SLURM_NODELIST'],'{SLURM_NODELIST}')
        tables['members'].append(dict(source_id=SOURCE,host_id=host,session=ses,member=desc,sha256= row['sha256'],bytes=row['bytes'],check='整包 SHA-256 + ZIP 成员 CRC，成员散列据上游表'))
    cpu=CounterStream(z,first['rapl_member'],origin,fam,'CPU',tables['clocks'])
    gpu=CounterStream(z,first['nvml_member'],origin,fam,'GPU',tables['clocks'])
    assert cpu.job==job==gpu.job
    serial=json.loads(z.read(prefix+'/log.json'))
    assert len(serial)==len(old)
    tables['hosts'].append(dict(host_id=host,host_id_quality='作业日志双流和配置确认同一主机名，未获机箱序列号',source_id=SOURCE,platform='Kestrel',node_unit='node',gpu_installed=4,host_evidence_id='Kjob_'+job,job=job,host_cpu_platform_ref='AMD EPYC 9554',socket_platform_ref=2,cores_per_socket_ref=64,tdp_per_socket_ref_W=360,gpu_platform_ref='H100 SXM 80 GB',slurm_cpu_count=128,clock_origin=str(origin),reason=WHY))
    snap=[];ns=[];t0=None
    if on:
        snap=get_snapshots(z,prefix,origin,fam,snap_old[snap_old.session_id=='S_'+fam])
        bench=z.read(prefix+'/vllm_bench.log').decode('utf8','replace').splitlines()
        ns=[s for s in bench if 'Namespace(' in s]
        wait,ready=[elapsed(s[1:s.index(']')],origin) for s in bench[:2]]
        assert 'Server is ready!' in bench[1] and abs(ready-float(first['ready_s']))<1e-7
        assert len(ns)==len(serial)
        t0=ready
    base=dict(source_id=SOURCE,host_id=host,session_id=ses,deployment_id=dep,mode=fam,model=first['model'],engine='vLLM 0.11.0'if on else '',tp=4 if on else '',precision='BF16'if on else '',background='未核客户端占用或其他后台',stat='等效有效时长加权均值',meter_class=METER,CPU_port='RAPL cpu-0 + cpu-1',CPU_scope='两个顶层通道，core 未加',DRAM_scope='未独立计量，域边界待核',clock_origin=str(origin),time_unit='s since job origin, naive local',reason=WHY,policy='unknown',accelerator_inventory='4 NVML UUID索引未核' )
    def window(wid,a,b,state,proof,wtype,**details):
        v,j,p=cpu.measure(a,b)
        assert v/(b-a)>=.95
        w=dict(base,window_id=wid,state=state,state_quality='原报有限'if state=='S2'else '候选或过渡',state_proof=proof,from_ts=a,to_ts=b,duration_s=b-a,covered_s=v,cpu_raw_value=float(sum(j)),raw_unit='J integrated',cpu_proxy_W=p,status=wtype,coverage=v/(b-a),**details)
        for k,e in enumerate(j):
            tables['socket_readings'].append(dict(row_id=wid+'_ch'+str(k),window_id=wid,time_s=a,wall_time=(origin+dt.timedelta(seconds=float(a))).isoformat(),counter_name='cpu-'+str(k),domain='top-level proxy',meter_port='RAPL',unit='J',value=e,read_status='分段正向差分并按窗边界交长分配，未认物理插槽',clock='local',notes='未重建负跳变，无上限与复位日志',valid_s=v,mean_W=e/v,member=first['rapl_member'].replace(slurm['SLURM_NODELIST'],'{SLURM_NODELIST}'),interval_end_s=b))
            w['top'+str(k)+'_W']=e/v
        tables['windows'].append(w)
        return w
    if on:window('Kwait_'+fam,wait,ready,'startup','bench.log 前两行等待至可接单标记','transient',run_id='Kstart_'+fam,block_id=ses)
    current=[];allcalls=[];secs=np.array([x[0]for x in snap])
    for i,(u,v) in enumerate(zip(serial,old)):
        a=elapsed(u['start_time'],origin);b=elapsed(u['end_time'],origin)
        assert 0<=a<b and (not i or a>=allcalls[-1][1])
        assert abs(a-float(v['outer_start_s']))<1e-6 and abs(b-float(v['outer_end_s']))<1e-6
        wid='K_'+v['run_id'];allcalls.append((a,b,wid))
        seed=int(v['seed']);rep=int(float(v['repeat']))if v['repeat']else 0
        d=u['request_rate']if on else u['batch_size'];cap=u.get('hf-output-len',u.get('max_output_tokens',''))
        assert int(v['demand'])==d and (not cap or cap==float(v['max_output_tokens']))
        if on:
            assert float(re.search(r'request_rate=([\d.]+)',ns[i])[1])==d and 'max_concurrency=None'in ns[i] and u['id']==v['original_id']
            assert int(re.search(r'\bseed=(\d+)',ns[i])[1])==seed and u['dataset-path']in ns[i] and u['burstiness']==100000
            assert (not cap or int(re.search(r'\bhf_output_len=(\d+)',ns[i])[1])==cap)
        if fam=='finite':
            if u['id']not in finite:
                assert v['primary_identified']=='False'
                tables['rejected_calls'].append(dict(run_id=wid,host_id=host,session_id=ses,index=i,reason='缺 log_vllm.json 结果，不能回推执行窗'))
                continue
            ex=finite[u['id']]
            y=(dt.datetime.strptime(ex['date'],'%Y%m%d-%H%M%S')-origin).total_seconds();x=y-ex['duration']
            assert ex['request_rate']==d and ex['num_prompts']==u['num-prompts'] and ex['completed']==1000
            assert y+ex['duration']>b and x>=a-1 and y<=b
            proof='vLLM 结果整秒完成戳回推 duration，含尾段，写入延迟未核'
        elif fam=='rate':
            x,y=a+60,a+240
            assert u['num-prompts']==300*d and y<b and 'hf_output_len=None' in ns[i]
            proof='协议候选内段 60–240 s，有运行快照，未证稳态或持续供给'
        else:
            x,y=a,b;assert abs(u['elapsed']-(b-a))<1e-5 and u['seed']==seed and u['repeat']==rep
            proof='离线任务起止，未核服务就绪段'
        assert abs(x-float(v['start_s']))<1e-6 and abs(y-float(v['end_s']))<1e-6
        rows=snap[secs.searchsorted(x):secs.searchsorted(y)]
        if fam=='rate':assert rows and sum(s[4]for s in rows)>0
        scan='K_'+v['scan_group_id'];block=scan+('_rep'+str(rep)if on else '_seed'+str(seed))
        w=window(wid,x,y,'S2',proof,'proxy_only',block_id=block,run_id=wid,scan=scan,dataset=v['dataset'],subgroup=scan.split('_S')[0],seed=seed,repeat=rep,plan_rate_req_s=d if on else '',batch_size=d if not on else '',output_tokens_plan=cap,planned_prompts=u.get('num-prompts',''),completed_tok_s=v['Q_tok_out'],completed_requests=v['completed'],actual_completed_req_s=v['Q_completed'],source_index=i,caller_start_s=a,caller_end_s=b,demand=d,load_unit='req/s plan' if on else 'batch',snapshots=len(rows),waiting_seen=sum(q[5]>0 for q in rows) if rows else None,waiting_max=max((q[5]for q in rows),default=None),assignment=split[v['run_id']],input_tokens_X=v['input_tokens'])
        current.append(w)
        cv,_,cp=cpu.measure(x,y,gpu)
        hist=history.loc[v['window_id']]
        assert max(abs(hist.cpu_own_W-w['cpu_proxy_W']),abs(hist.cpu_W-cp),abs(hist.valid_s-cv))<1e-5,(wid,hist.cpu_own_W-w['cpu_proxy_W'],hist.cpu_W-cp)
        tr=(y-x)/10
        w['central80_W']=cpu.measure(x+tr,y-tr)[2]
        if fam=='finite':w['shift_plus1_W']=cpu.measure(x+1,y+1)[2]
        tables['history_windows'].append(dict(window_id=wid,historical_id=v['window_id'],host_id=host,mode=fam,split=w['assignment'],CPU_common_W=w['cpu_proxy_W'],paired_s=cv,paired_W=cp,historical_W=hist.cpu_W,paired_recomputed_diff_W=cp-hist.cpu_W,cpu_only_s=w['covered_s'],cpu_minus_paired_W=w['cpu_proxy_W']-cp))
        cpu.profile(w,tables)
    tables['sessions'].append(dict(mode=fam,host_id=host,session_id=ses,n_calls=len(allcalls),n_primary=len(current),snapshots=len(snap),ready_s=t0,first_call_s=allcalls[0][0],last_call_end_s=allcalls[-1][1],first_sensor_s=cpu.t[0],last_sensor_s=cpu.t[-1],unresolved_before_s=(wait if on else allcalls[0][0])-cpu.t[0],unresolved_after_s=cpu.t[-1]-allcalls[-1][1],note='无裸空闲/无业务证明。离线执行间隙无就绪证据，在线抓取另查。'))
    quiet=[]
    for prev,next_ in zip(snap,snap[1:]):
        if any(next_[2:6]):continue
        gap=next_[0]-prev[0];l,h=prev[0]+1,next_[0]-1
        checks=dict(gap_ok=9<=gap<=11,same_process=prev[1]==next_[1],ends_clear=not any(prev[4:6]),no_posts=prev[6]==next_[6])
        if h<=l:continue
        cv,j,p=cpu.measure(l,h)
        checks['coverage_ok']=cv/(h-l)>=.95
        rid='Kquiet_'+fam+'_'+str(next_[7])
        a=dict(candidate_id=rid,family=fam,session_id=ses,host_id=host,line1=prev[7],line2=next_[7],t1=prev[0],t2=next_[0],from_s=l,to_s=h,duration_s=h-l,coverage=cv/(h-l),**checks,accepted=all(checks.values()),first_running=prev[4],first_waiting=prev[5],pre_generation_rate=prev[3],pre_prompt_rate=prev[2],post_generation_rate=next_[3],post_prompt_rate=next_[2],post_running=next_[4],post_waiting=next_[5],new_HTTP_lines=next_[6]-prev[6],not_formal='没有逐请求事件、完整就绪及后台证明')
        tables['quiet_screen'].append(a)
        if not a['accepted']:continue
        touch=[call for call in allcalls if call[0]<h and call[1]>l]
        qw=window(rid,l,h,'quiet_candidate','server.log '+str(prev[7])+'–'+str(next_[7])+'，两端空队列，末次区间无吞吐且无新增 HTTP 记录','proxy_only_candidate',run_id='Kq'+str(next_[7])+'_'+fam,block_id=ses+'_q'+str(next_[7]),queue_empty='仅两端',in_flight='仅两端为零',trim2_W=cpu.measure(l+1,h-1)[2],caller_ids=' '.join(q[2]for q in touch))
        quiet.append(qw)
    pairs_quiet(current,quiet,allcalls,secs,snap,tables)
    print('K',fam,len(current),'quiet',len(quiet),flush=True)

def pair(tables,before,after,grade,kind,dependency,note,**more):
    pid='Kpair_'+str(len(tables['pairs'])+1).zfill(5)
    assert before['host_id']==after['host_id']
    o=dict(pair_id=pid,source_id=SOURCE,host_id=before['host_id'],run_block_id=after['block_id'],baseline_id=before['window_id'],from_window_id=before['window_id'],to_window_id=after['window_id'],pair_grade=grade,pair_kind=kind,meter_class=METER,state_quality='原报有限' if grade=='C'else '候选未确证',valid_controls=False,can_dC01=False,can_dC12=False,can_dC02=False,can_dC22=False,proxy_delta_W=after['cpu_proxy_W']-before['cpu_proxy_W'],time_gap_s=max(0,after['from_ts']-before['to_ts'],before['from_ts']-after['to_ts']),reason=WHY+'。'+note,dependency_group=dependency,mode=after['mode'],deployment_id=after['deployment_id'],**more)
    tables['pairs'].append(o)
    return o
def pairs_quiet(current,quiet,calls,secs,snap,tables):
    if not quiet:return
    T=np.array([q['from_ts'] for q in quiet])
    history={k['source_index']:k for k in current}
    used=set()
    for w in current:
        f=w['mode'];i=w['source_index'];r=w['window_id'];x=w['from_ts'];y=w['to_ts']
        max_s=60 if f=='finite' else 120
        low=max(x-max_s,history[i-1]['to_ts'] if i-1 in history else calls[i-1][1] if i>0 else calls[0][0])
        hi=min(y+max_s,history[i+1]['from_ts'] if i+1 in history else calls[i+1][0] if i+1<len(calls)else math.inf)
        qs=quiet[T.searchsorted(low):T.searchsorted(hi)]
        pre=next((q for q in reversed(qs) if q['to_ts']<=x),None)
        post=next((q for q in qs if q['from_ts']>=y and q['to_ts']<=hi),None)
        z=dict(window_id=r,mode=f,assignment=w['assignment'],host_id=w['host_id'],demand=w['demand'],scan=w['scan'],C2_proxy_W=w['cpu_proxy_W'],ref_pre=pre['window_id'] if pre else '',ref_post=post['window_id'] if post else '')
        for side,q in [('pre',pre),('post',post)]:
            if not q:continue
            z[side+'_W']=q['cpu_proxy_W']
            z['active_minus_'+side+'_W']=w['cpu_proxy_W']-q['cpu_proxy_W']
            z['gap_'+side+'_s']=x-q['to_ts'] if side=='pre'else q['from_ts']-y
        if pre and post:
            t1,t2=[(q['from_ts']+q['to_ts'])/2 for q in [pre,post]]
            wgt=((x+y)/2-t1)/(t2-t1)
            z.update(post_minus_pre_W=post['cpu_proxy_W']-pre['cpu_proxy_W'],active_minus_interp_W=w['cpu_proxy_W']-(wgt*post['cpu_proxy_W']+(1-wgt)*pre['cpu_proxy_W']))
        if post:
            assert post['window_id']not in used
            used.add(post['window_id'])
            note='后置短窗，仅观察的无活动候选，不确认 S1、无后台、持续待机或控制时延'
            q=pair(tables,post,w,'E','quiet_candidate_to_S2',post['window_id'],note)
            z.update(pair_id=q['pair_id'],active_minus_post_trim2_W=w['cpu_proxy_W']-post['trim2_W'],post_minus_outer_end_s=post['from_ts']-w['caller_end_s'],post_overlap_other_call=any(k!=r for k in post['caller_ids'].split()),post_overlap_this_call=r in post['caller_ids'].split())
            a=secs.searchsorted(y)
            b=secs.searchsorted(post['from_ts'])
            first=next((s[0] for s in snap[a:b] if s[4]==0 and s[5]==0),None)
            z['first_logged_queue_empty_s']=diff(first,y)
        tables['quiet_pairs'].append(z)

def extract():
    manifest=getinputs();tables=defaultdict(list)
    design=rd('01_data/design.csv')
    roles=[r for r in rd('05_simplification/splits/assignment.csv')if r['evaluation']=='condition']
    split={r['run_id']:r['role']for r in roles}
    history=pd.read_parquet(C/'01_data/window_power.parquet').set_index('window_id')
    snaps=pd.read_parquet(C/'01_data/server_observations.parquet')
    with zipfile.ZipFile(C/'01_data/raw/dataset.zip') as z:
        for f in FAMS:
            analyze_fam(z,f,tables,[r for r in design if r['family']==f],manifest,history,snaps,split)
    main=[r for r in tables['windows']if r['state']=='S2']
    assert len(main)==2424 and sum(v!='missing_event_window'for v in split.values())==2424
    assert len(tables['rejected_calls'])==2
    assert len({r['window_id'] for r in tables['windows']})==len(tables['windows'])
    for name,rows in tables.items():out(name+'.csv' if name!='pairs' else 'quiet_pair_links.csv',rows)
    analyze()

def table(name):
    return rd(D/(name+'.csv'))
def numeric(x):return float(x)if x not in ('',None)else None
def _v(q,field):return [numeric(r[field])for r in q if r[field] not in ('',None)]
def summarize(v):
    a=list(v)
    return dict(n=len(a),mean_W=st.mean(a)if a else None,median_W=med(a),p10_W=pctl(a,10),p90_W=pctl(a),min_W=min(a)if a else None,max_W=max(a)if a else None)
def temporal(T):
    for (f,k),v in group(table('time_bins'),'family','bin_seconds').items():
        n=sum(int(x['full_bins'])for x in v);b=sum(int(x['eligible_bins'])for x in v);s=sum(_v(v,'actual_seconds'));t=sum(_v(v,'used_seconds'))
        T['scales'].append(dict(mode=f,host_n=1,session_n=1,runs=len(v),bin_seconds=int(k),full_bins=n,valid_bins=b,runs_with_one=sum(int(x['eligible_bins'])>=1 for x in v),runs_with_five=sum(x['sufficient']=='True'for x in v),actual_s=s,used_s=t,dropped_pct=(1-t/s)*100,median_eligible_CV_pct=med(_v(v,'cv_pct')),max_bin_W=max(_v(v,'peak_bin_W'),default=None)))
    for (f,),v in group(table('quiet_pairs'),'mode').items():
        post=[x for x in v if x['ref_post']]
        both=[x for x in post if x['ref_pre']]
        for a,rows in [('main',post),('paired_pre_post',both),('no_next_client',[r for r in post if r['post_overlap_other_call']=='False'])]:
            for field in ('active_minus_post_W','post_W','C2_proxy_W','post_minus_pre_W','active_minus_pre_W','active_minus_interp_W','active_minus_post_trim2_W','gap_post_s','first_logged_queue_empty_s','post_minus_outer_end_s'):
                if a!='paired_pre_post'and field in ('post_minus_pre_W','active_minus_pre_W','active_minus_interp_W'):continue
                data=_v(rows,field)
                if not data:continue
                T['quiet_summary'].append(dict(mode=f,subset=a,field=field,unit='s' if field.endswith('_s')else 'W',supported=len(data),total_runs=len(v),host_n=1,mean=st.mean(data),median=med(data),p10=pctl(data,10),p90=pctl(data),negative=sum(x<0 for x in data),min=min(data),max=max(data)))
        ranked=sorted(post,key=lambda x:float(x['active_minus_post_W']))
        print(f,'quiet n/post/paired',len(v),len(post),len(both),'P10, median, P90',*[round(pctl(_v(post,'active_minus_post_W'),p),3)for p in (10,50,90)],'W',flush=True)
def historical(T):
    for (f,),v in group(table('history_windows'),'mode').items():
        train=[x for x in v if x['split']=='development'];test=[x for x in v if x['split']=='holdout']
        cn=st.median_low(_v(train,'paired_W'))
        mae=st.mean(abs(cn-y)for y in _v(test,'paired_W'))
        assert round(mae,2)==dict(rate=1.70,finite=.76,offline=.45)[f]
        T['legacy'].append(dict(mode=f,host_id=v[0]['host_id'],windows=len(v),historical_median_W=med(_v(v,'historical_W')),CPU_only_median_W=med(_v(v,'CPU_common_W')),max_reproduction_error_W=max(map(abs,_v(v,'paired_recomputed_diff_W'))),max_change_cpu_only_W=max(map(abs,_v(v,'cpu_minus_paired_W'))),dev=len(train),holdout=len(test),M0_low_median_W=cn,MAE_W=mae))
def calc_scans(vals,T):
    repeat_by_scan={}
    for (f,g),v in group(vals,'mode','scan').items():
        demand=sorted({z['demand']for z in v})
        mid=demand[(len(demand)-1)//2]
        assert all((d['assignment']=='holdout')==(demand.index(d['demand'])%5==2)for d in v)
        assert len({x['deployment_id'] for x in v})==1
        effects=[];spreads=[];points=[];raw={}
        for (level,),q in sorted(group(v,'demand').items()):
            seeds=[];seedcenter=[];rep_delta=[];rep_ranges=[]
            for (seed,),items in sorted(group(q,'seed').items()):
                items=sorted(items,key=lambda x:x['repeat'])
                assert len({x['repeat']for x in items})==len(items)
                p=[x['cpu_proxy_W']for x in items]
                center=med(p);seedcenter.append(med([x['central80_W']for x in items]))
                seeds.append(center)
                if len(p)>1:
                    rep_delta.append(p[1]-p[0]);rep_ranges.append(max(p)-min(p))
                    T['repeats'].append(dict(mode=f,scan=g,demand=level,seed=seed,n=len(items),window_ids=' '.join(x['window_id'] for x in items),cpu_median_W=center,rep_second_minus_first_W=rep_delta[-1],range_W=rep_ranges[-1]))
            effects.extend(abs(z)for z in rep_delta);spreads.extend(rep_ranges)
            raw[level]=q
            point=dict(mode=f,host_id=q[0]['host_id'],scan=g,deployment_id=q[0]['deployment_id'],level=level,unit=q[0]['load_unit'],n_windows=len(q),seeds=len(seeds),same_seed_repeats=len(rep_ranges),median_abs_rep_W=med(abs(z)for z in rep_delta),median_rep_range_W=med(rep_ranges),seed_median_range_W=max(seeds)-min(seeds)if len(seeds)>1 else None,CPU_proxy_W=med(seeds),central80_W=med(seedcenter),active_seconds=sum(x['covered_s']for x in q),start_order=med(x['source_index']for x in q),waiting_snapshot_fraction=sum(int(x['waiting_seen'])for x in q if x['waiting_seen'])/sum(int(x['snapshots'])for x in q) if sum(int(x['snapshots'])for x in q) else None,output_tokens_plan=q[0]['output_tokens_plan'],prompts=q[0]['planned_prompts'],assignment=q[0]['assignment'])
            points.append(point);T['levels'].append(point)
        repeat_by_scan[g]=pctl(effects)
        x=np.array(demand);y=np.array([z['CPU_proxy_W']for z in points])
        order=np.array([z['start_order']for z in points])
        diffs=np.diff(y)
        for j,(a,b) in enumerate(zip(points,points[1:])):
            step=b['CPU_proxy_W']-a['CPU_proxy_W']
            T['adjacent'].append(dict(mode=f,scan=g,level_a=a['level'],level_b=b['level'],proxy_delta_W=step,repeat_p90_abs_W=repeat_by_scan[g],distinguishable=abs(step)>repeat_by_scan[g] if effects else None,dependency_group=g))
        def ordered(a):
            per_seed=sorted({item['seed']for item in a},key=lambda seed:min(z['source_index']for z in a if z['seed']==seed))
            return {(per_seed.index(z['seed']),z['repeat']):z for z in a}
        for lower,upper,kind in [(demand[0],demand[-1],'endpoint')]+[(d0,d1,'adjacent')for d0,d1 in zip(demand,demand[1:])]:
            aa=ordered(raw[lower]);bb=ordered(raw[upper])
            for cfg in sorted(aa.keys()&bb.keys()):
                a=aa[cfg];b=bb[cfg]
                note={'finite':'同种子同轮，顺序升载及干扰未解','rate':'连续升载，总请求数同时变动，无同档重复','offline':'种子随批量变化，同档按种子出现次序及重复号对应，仅作复合对照'}[f]
                pair(T,a,b,'C','S2_to_S2_'+kind,g,note,from_level=lower,to_level=upper,same_seed=a['seed']==b['seed'],repeat=a['repeat'])
        central=[v['central80_W']for v in points]
        T['scans'].append(dict(mode=f,host_id=v[0]['host_id'],scan=g,unit=v[0]['load_unit'],n=len(v),levels=len(points),level_low=x[0],level_mid=mid,level_high=x[-1],low_W=y[0],mid_W=y[demand.index(mid)],high_W=y[-1],endpoint_W=y[-1]-y[0],central_endpoint_W=central[-1]-central[0],range_W=np.ptp(y),pct_range=100*np.ptp(y)/med(y),within_SD_W=st.stdev(y),median_abs_adjacent_W=med(abs(diffs)),p90_abs_adjacent_W=pctl(abs(diffs)),slope_W_per_100=np.polyfit(x,y,1)[0]*100,demand_order_corr=np.corrcoef(x,order)[0,1],repeat_cells=len(effects),median_abs_repeat_W=med(effects),repeat_p90_abs_W=repeat_by_scan[g],median_repeat_range_W=med(spreads),adjacent_within_repeat_p90=sum(abs(diffs)<=repeat_by_scan[g])if effects else None,endpoint_gt_repeat_p90=abs(y[-1]-y[0])>repeat_by_scan[g]if effects else None))
    assert len(T['scans'])==22
    return repeat_by_scan

def model_fit(train,target,method):
    # Rolling telemetry never enters X. Lookup specific to the host and serving mode belongs to K.
    if method=='zero':
        return (lambda level:0.),dict(intercept_W=0)
    grouped=group(train,'host_id')
    y=[r[target] for r in train]
    b0=st.mean(st.median_low([r[target]for r in xs])for xs in grouped.values())
    if method!='M3':
        return (lambda level:b0),dict(intercept_W=b0)
    x=np.log([r['demand']for r in train])
    raw=np.column_stack((np.ones(len(x)),x));rnk=np.linalg.matrix_rank(raw)
    assert rnk==2
    a,b=np.linalg.lstsq(raw,y,rcond=None)[0]
    hat=np.sum((raw@np.linalg.inv(raw.T@raw))*raw,axis=1)
    lo,hi=min(x),max(x)
    return (lambda level:a+b*math.log(level)),dict(rank=rnk,intercept_W=a,log_slope_W=b,condition_number=np.linalg.cond(raw),max_train_leverage=max(hat),min_level=round(math.exp(lo)),max_level=round(math.exp(hi)))
def build_models(vals,rep,T):
    windows={r['window_id']:r for r in table('windows')}
    grouped=group(vals,'mode')
    Q={r['window_id']:r for r in table('quiet_pairs') if r['ref_post']}
    for w in vals:
        w['C2_proxy']=w['cpu_proxy_W']
        if w['window_id']in Q:
            q=Q[w['window_id']]
            w.update(quiet_ref=q['ref_post'],gap_proxy=w['C2_proxy']-float(q['post_W']),quiet_W=float(q['post_W']))
    def parents(w,include):
        ids={w['window_id']}
        if include:
            ids.add(w['quiet_ref']);ids.update(windows[w['quiet_ref']]['caller_ids'].split())
        return ids
    def nameids(v,include=False):
        return set().union(*(parents(w,include) for w in v))
    def fold(fid,train,test,mode,validation,f,target='C2_proxy',purge=False):
        isq=target=='gap_proxy'
        tr=len(train)
        if purge:
            keep=nameids(test,isq)
            train=[w for w in train if not parents(w,isq).intersection(keep)]
        assert not nameids(train,isq)&nameids(test,isq)
        assert train and test
        if mode=='P':assert not {w['host_id']for w in train}&{w['host_id']for w in test}
        if validation.startswith('hold'):
            assert not {w['demand']for w in train}&{w['demand']for w in test}
            assert all(w['assignment']=='holdout'for w in test)
        T['folds'].append(dict(fold_id=fid,validation=validation,mode=mode,family=f,training_windows=len(train),test_windows=len(test),excluded_overlap=tr-len(train),train_hosts=len({w['host_id']for w in train}),test_hosts=len({w['host_id']for w in test}),parent_overlap=0,train_levels=' '.join(str(k)for k in sorted({w['demand']for w in train})),test_levels=' '.join(str(k)for k in sorted({w['demand']for w in test})),target=target))
        for tag,items in [('K_calibration'if mode=='K'else 'P_training',train),('test',test)]:
            for v in items:
                T['membership'].append(dict(fold_id=fid,role=tag,window_id=v['window_id'],host_id=v['host_id'],group_id=v['subgroup'],planned_demand=v['demand'],duration_s=v['duration_s'],calibration_ref=v.get('quiet_ref')if isq else None,parents=' '.join(sorted(parents(v,isq)))))
        cache={};outcome={}
        methods=['M0','M1','M2','M2+','M3']
        if isq:methods=['zero','M0','M2+','M3','direct_M3','decomp_M3']
        if validation=='one_low':methods=['M0']
        if validation=='task_transfer':methods=['M0','M2+','M3']
        for w in test:
            wid=w['window_id']
            for method in methods:
                m='M3'if method.endswith('_M3')else method
                subset='all' if m in ('M0','zero') else f if m in ('M1','M2') else w['subgroup']
                t='C2_proxy' if method=='direct_M3'else target
                key=(m,subset,t)
                if key not in cache:
                    donor=[] if m=='zero'else [k for k in train if subset in ('all',k['mode'],k['subgroup'])]
                    eligible=bool(donor)or m=='zero'
                    reason='' if eligible else '没有该模式或任务组合供体'
                    meta={};fn=None
                    if eligible:fn,meta=model_fit(donor,t,m)
                    training_id=fid+'_train'+str(len(cache)+1)
                    T['training'].append(dict(training_id=training_id,fold_id=fid,model=m,subset=subset,target=t,training_n=len(donor),n_hosts=len({x['host_id']for x in donor}),active_seconds=sum(k['duration_s']for k in donor),quiet_seconds=sum(float(windows[k['quiet_ref']]['duration_s']) for k in donor)if isq and t=='gap_proxy'else None,window_ids=' '.join(k['window_id']for k in donor),parent_ids=' '.join(sorted(nameids(donor,isq and t=='gap_proxy'))),features={'zero':'none','M0':'trained constant','M1':'mode','M2':'mode + engine deployment (invariant)','M2+':'M2 + dataset/length plan','M3':'M2+ + log(plan rate or batch)'}[m],reason=reason,**meta))
                    cache[key]=(training_id,fn,meta,reason,med(k['quiet_W'] for k in donor) if isq and donor else None)
                training_id,fn,meta,reason,qpred=cache[key]
                prediction=fn(w['demand']) if fn else None
                if method=='decomp_M3'and prediction is not None:prediction+=qpred
                category='C2_same_quiet_support' if method in ('direct_M3','decomp_M3')else target
                truth=w['C2_proxy'] if category=='C2_same_quiet_support' else w[t]
                excess=0
                if fn and m=='M3':excess=max(0,w['demand']-meta['max_level'],meta['min_level']-w['demand'])
                p=dict(evaluation_id='K_'+validation,fold_id=fid,model_id=method,mode=mode,target=category,host_id=w['host_id'],dependency_group=w['block_id'],case_id=wid,truth_W=truth,prediction_W=prediction,error_W=diff(prediction,truth),donor_ids=training_id,calibration_windows=training_id if mode=='K'else '',test_window_ids=wid+(' '+w['quiet_ref']if isq else ''),training_manifest='training.csv',available=prediction is not None,reason=reason,service_mode=f,scan=w['scan'],level=w['demand'],extrapolation=excess if m=='M3' else None,scope='双顶层代理，仅诊断',quiet_calib_W=qpred if method=='decomp_M3'else None,deployment_id=w['deployment_id'])
                T['predictions'].append(p)
                outcome[(wid,method)]=p
        return outcome
    for (f,),v in grouped.items():
        train=[x for x in v if x['assignment']=='development'];test=[x for x in v if x['assignment']=='holdout']
        fold('K_OtherHost_'+f,[x for x in vals if x['mode']!=f],v,'P','host_out',f)
        q_train=[x for x in train if 'gap_proxy'in x]
        q_test=[x for x in test if 'gap_proxy'in x]
        if q_train:fold('K_Quiet_'+f,q_train,q_test,'K','hold_quiet',f,'gap_proxy',True)
        for (sg,),items in group(v,'subgroup').items():
            transfer=[x for x in v if x['subgroup']!=sg]
            fold('K_X_'+sg,transfer,items,'K','task_transfer',f)
        single=min(train,key=lambda w:(w['demand'],w['source_index']))
        fold('K_one_'+f,[single],test,'K','one_low',f)
        preds=fold('K_Demand_'+f,train,test,'K','hold_load',f)
        # Freeze reference dead bands from the calibration fold only.
        noise=defaultdict(list)
        for (g,ld,seed),rows in group(train,'scan','demand','seed').items():
            if len(rows)>1:
                ys=sorted(rows,key=lambda x:x['repeat'])
                noise[g].append(abs(ys[0]['cpu_proxy_W']-ys[1]['cpu_proxy_W']))
        for (g,),q in group(test,'scan').items():
            levels=sorted({r['demand']for r in q})
            band=pctl(noise[g])
            ties={}
            for (ld,),m in group(q,'demand').items():
                uniq=sorted({r['seed']for r in m},key=lambda s:min(x['source_index']for x in m if x['seed']==s))
                ties[ld]={(uniq.index(x['seed']),x['repeat']):x for x in m}
            pairs=[(levels[0],levels[-1],'held_endpoint')]+[(l,h,'held_disjoint')for l,h in zip(levels[::2],levels[1::2])]
            for l,h,name in pairs:
                for key in sorted(set(ties[l])&set(ties[h])):
                    one=ties[l][key];two=ties[h][key]
                    a,b=one['window_id'],two['window_id']
                    truth=two['cpu_proxy_W']-one['cpu_proxy_W']
                    for method in ['M0','M1','M2','M2+','M3']:
                        pa,pb=preds[(a,method)],preds[(b,method)]
                        assert pa['donor_ids']==pb['donor_ids']
                        yhat=pb['prediction_W']-pa['prediction_W']
                        sign='无重复' if band is None else '波动内' if abs(truth)<=band else '方向对' if truth*yhat>0 else '预测零' if yhat==0 else '方向错'
                        T['predictions'].append(dict(pa,evaluation_id='K_'+name,target='dC22_proxy',case_id=a+'__'+b,truth_W=truth,prediction_W=yhat,error_W=yhat-truth,test_window_ids=a+' '+b,level=l,level_after=h,train_repeat_p90_W=band,direction=sign,extrapolation=max(pa['extrapolation']or 0,pb['extrapolation']or 0)))
                        if name=='held_disjoint':
                            for row in [pa,pb]:
                                T['joint_errors'].append(dict(mode=f,scan=g,model_id=method,pair=a+'__'+b,window_id=row['case_id'],C2_abs_err_W=abs(row['error_W']),dC22_abs_err_W=abs(yhat-truth),dC22_truth_W=truth,dC22_pred_W=yhat))
    for ix,p in enumerate(T['predictions']):p['prediction_id']='Kpred_'+str(ix+1).zfill(6)
    metrics(T)
def metrics(T):
    levels=group(T['predictions'],'evaluation_id','mode','model_id','target')
    for (evaluation,mode,method,target),raw in levels.items():
        segments=[(g[0],v)for g,v in group(raw,'service_mode').items()]+[('all',raw)]
        for family,rows in segments:
            valid=[r for r in rows if r['available']]
            errors=[r['error_W']for r in valid]
            ae=[abs(a)for a in errors]
            byhost=group(valid,'host_id')
            common=dict(evaluation_id=evaluation,mode=mode,method=method,target=target,family=family,n_total=len(rows),n=len(valid),hosts=len(byhost),deployments=len({r['service_mode']for r in valid}),coverage=len(valid)/len(rows),unit='W',scope='以运行或对照对为单位，代理')
            if valid:
                worst=max(valid,key=lambda r:abs(r['error_W']))
                common.update(MAE_W=st.mean(ae),bias_W=st.mean(errors),p90_abs_W=pctl(ae),max_abs_W=max(ae),worst_case=worst['case_id'],host_equal_MAE_W=st.mean(st.mean(abs(p['error_W'])for p in k)for k in byhost.values()),host_equal_bias_W=st.mean(st.mean(p['error_W']for p in k)for k in byhost.values()),scan_equal_MAE_W=st.mean(st.mean(abs(p['error_W'])for p in k) for k in group(valid,'scan').values()),outside_training=sum((r.get('extrapolation')or 0)>0 for r in valid))
                common.update({'within_'+str(tol)+'W':sum(y<=tol for y in ae)for tol in (5,10,20,50)})
                if target=='dC22_proxy':
                    common.update(direction_correct=sum(r['direction']=='方向对' for r in valid),direction_wrong=sum(r['direction']=='方向错' for r in valid),pred_zero_outside=sum(r['direction']=='预测零' for r in valid),noise_region=sum(r['direction']=='波动内' for r in valid),unverified_sign=sum(r['direction']=='无重复' for r in valid))
                if target.startswith('C2'):common['MAPE_pct']=100*st.mean(abs(r['error_W'])/r['truth_W'] for r in valid if r['truth_W']>0)
            T['metrics'].append(common)
    for (ev,f,t),rows in group(T['predictions'],'evaluation_id','service_mode','target').items():
        z=group(rows,'model_id')
        for al,bl in [('M0','M1'),('M1','M2'),('M0','M2+'),('M2','M2+'),('M2+','M3'),('M0','M3'),('zero','M0'),('zero','M3'),('direct_M3','decomp_M3')]:
            if (al,)not in z or (bl,)not in z:continue
            a={r['case_id']:r['error_W']for r in z[al,] if r['available']}
            b={r['case_id']:r['error_W']for r in z[bl,] if r['available']}
            shared=sorted(set(a)&set(b))
            T['paired_models'].append(dict(evaluation=ev,mode=f,target=t,first=al,second=bl,first_n=len(a),second_n=len(b),common=len(shared),coverage_n_delta=len(b)-len(a),delta_MAE_W=st.mean(abs(b[k])-abs(a[k]) for k in shared)if shared else None))
    for (mode,method),rows in group(T['joint_errors'],'mode','model_id').items():
        assert len({r['window_id'] for r in rows})==len(rows)
        T['joint_metrics'].append(dict(mode=mode,method=method,windows=len(rows),pairs=len(rows)//2,hosts=1,C2_MAE_W=st.mean(x['C2_abs_err_W'] for x in rows),dC22_MAE_W=st.mean(x['dC22_abs_err_W']for x in rows),dC22_P90_W=pctl(x['dC22_abs_err_W']for x in rows)))

def auxiliary(vals,T):
    for (f,),rows in group(vals,'mode').items():
        for key in ('central80_W','shift_plus1_W'):
            z=[float(x[key])-x['cpu_proxy_W']for x in rows if x[key]!='']
            if z:T['window_sensitivity'].append(dict(mode=f,variant=key,scope='备选窗减主窗',**summarize(z)))
        for measurement in ('cpu_proxy_W','top0_W','top1_W'):
            T['mode_summary'].append(dict(mode=f,scope=measurement,hosts=1,sessions=1,deployment_n=1,scans=len({r['scan']for r in rows}),valid_s=sum(x['covered_s']for x in rows),coverage_min=min(float(r['coverage'])for r in rows),short_under10s=sum(r['duration_s']<10 for r in rows),n_any_waiting=sum(int(r['waiting_seen'] or 0)>0 for r in rows) if f!='offline'else None,**summarize(_v(rows,measurement))))
        for method in ('M0','M3'):
            z=[q for q in T['predictions']if q['model_id']==method and q['service_mode']==f and q['target']=='C2_proxy'and q['evaluation_id']=='K_hold_load']
            for k,v in group(z,'scan').items():
                T['scan_holdout'].append(dict(mode=f,scan=k[0],method=method,n=len(v),MAE_W=st.mean(abs(i['error_W'])for i in v),bias_W=st.mean(i['error_W']for i in v),max_abs_W=max(abs(i['error_W'])for i in v)))
    old=group(table('quiet_pairs'),'mode')
    for (f,),v in old.items():
        k=[x for x in v if x['ref_post']]
        # Does the whole 8 s fall outside ALL observed online client invocations?
        for (this,other),g in group(k,'post_overlap_this_call','post_overlap_other_call').items():
            T['client_overlap'].append(dict(mode=f,intersects_target_client=this,intersects_other_client=other,candidates=len(g),all_candidates=len(k),max_gap_s=max(_v(g,'gap_post_s')),proxy_median_W=med(_v(g,'active_minus_post_W'))))
        assert all('True'in [x['post_overlap_this_call'],x['post_overlap_other_call']]for x in k)
        active=[x for x in T['predictions'] if x['service_mode']==f and x['evaluation_id']=='K_hold_quiet' and x['model_id']=='M3']
        for extra in [False,True]:
            z=[a for a in active if (a['extrapolation']>0)==extra]
            a={x['case_id'] for x in z}
            for m in ('zero','M0','M3','direct_M3','decomp_M3'):
                zz=[q for q in T['predictions'] if q['model_id']==m and q['service_mode']==f and q['evaluation_id']=='K_hold_quiet'and q['case_id']in a]
                e=[k['error_W']for k in zz]
                assert len(e)==len(z)
                T['quiet_support'].append(dict(mode=f,method=m,target=zz[0]['target'],M3_domain='outside'if extra else'inside',n=len(e),MAE_W=st.mean(map(abs,e)),bias_W=st.mean(e),p90_abs_W=pctl(map(abs,e)),max_abs_W=max(map(abs,e))))
    for (mode,kind),rows in group(T['pairs'],'mode','pair_kind').items():
        T['pair_summary'].append(dict(mode=mode,pair_kind=kind,hosts=len({r['host_id']for r in rows}),sessions=1,deployments=1,dependency_groups=len({r['dependency_group']for r in rows}),reused_windows=len(rows)*2-len({r[k]for r in rows for k in ('from_window_id','to_window_id')}),formal=0,**summarize(_v(rows,'proxy_delta_W'))))

def analyze():
    T=defaultdict(list)
    T['pairs']=table('quiet_pair_links')
    vals=[x for x in table('windows')if x['state']=='S2']
    for w in vals:
        for k in ('from_ts','to_ts','covered_s','duration_s','cpu_proxy_W','central80_W'):w[k]=float(w[k])
        for k in ('seed','repeat','source_index','demand'):w[k]=int(w[k])
    historical(T);temporal(T)
    rep=calc_scans(vals,T)
    build_models(vals,rep,T)
    auxiliary(vals,T)
    for name,rows in T.items():out(name+'.csv',rows)

if __name__=='__main__':
    if '--tables' in sys.argv:analyze()
    else:extract()
