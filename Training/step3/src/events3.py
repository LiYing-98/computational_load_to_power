"""Training Step3 event stream processing. Only cached acquisition objects are read.
Invocation: python -B src/events3.py --repo ../.. --out .
The same CLI supports an isolated output root. No ML fitting and no network.
"""
from __future__ import annotations
import argparse, csv, hashlib, io, json, math, os
from collections import Counter,defaultdict
from pathlib import Path
from statistics import mean,median
import numpy as np

def args():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[3])
    p.add_argument('--out',type=Path,default=Path(__file__).resolve().parents[1])
    return p.parse_args()

def ensure(v,msg):
    if not v:
        raise RuntimeError(msg)
def mu(x):
    ys=[float(y) for y in x if y is not None and y!='']
    return mean(ys) if ys else None
def counts(arr,field):
    return len({r[field] for r in arr})
def groups(arr,*keys):
    ans=defaultdict(list)
    for x in arr:
        ans[tuple(x[k] for k in keys)].append(x)
    return ans
def within(a,b,c,d):
    return max(0,min(b,d)-max(a,c))
def quant(x,q):
    return float(np.quantile(x,q))
def fmt(v):
    if v is None:return ''
    if isinstance(v,(bool,np.bool_)):return int(v)
    if isinstance(v,(float,np.floating)):
        ensure(math.isfinite(v),'nonfinite')
        return f'{v:.15g}'
    return v

class IO:
    def __init__(self,repo,out):
        self.root=repo.resolve()
        self.out=out.resolve()
        self.s=self.root/'Training/step2'
        self.inputs={}
        self.tables=defaultdict(list)
        self.evd='results/ev/'
        for p in ['results/ev','figures','reports','audit']:
            (self.out/p).mkdir(parents=True,exist_ok=True)

    def get(self,p,ref=None):
        raw=p.read_bytes()
        h=hashlib.sha256(raw).hexdigest()
        if ref:
            ensure(h==ref['sha256'],'cache SHA mismatch')
            if ref.get('git_blob'):
                ensure(hashlib.sha1(('blob %d\0'%len(raw)).encode()+raw).hexdigest()==ref['git_blob'],'cache git mismatch')
        loc=p.relative_to(self.root).as_posix()
        self.inputs[loc]=dict(path=loc,bytes=len(raw),sha256=h,role='原件，仅本地核查' if '.runtime' in loc else '历史明细')
        return raw

    def read(self,rel):
        return list(csv.DictReader(io.StringIO(self.get((self.s/rel).resolve()).decode('utf-8-sig'))))

    def put(self,name,**row):
        self.tables[name].append(row)
        return row

    def save(self,name,rows,cols=None):
        cols=list(dict.fromkeys((cols or [])+[k for r in rows for k in r]))
        with (self.out/name).open('w',encoding='utf-8-sig',newline='') as fp:
            w=csv.DictWriter(fp,fieldnames=cols,lineterminator='\n')
            w.writeheader()
            for r in rows:w.writerow({k:fmt(v) for k,v in r.items()})

    def finish(self):
        self.save('audit/up_events.csv',[self.inputs[k] for k in sorted(self.inputs)])
        for name,r in self.tables.items():
            path='results/'+('' if name in ('events','claims_events','relations_events') else 'ev/')+name+'.csv'
            self.save(path,r)

def parsed(data,kinds):
    dec=json.JSONDecoder()
    for i,s in enumerate(data.splitlines(),1):
        if b':::MLLOG {' not in s:continue
        obj=dec.raw_decode(s.rsplit(b':::MLLOG ',1)[1].decode('utf-8'))[0]
        k=obj['key']
        if k in kinds:
            yield i,k,obj

def windows_for(io,rid,src,app,workload,metas):
    wanted=('run_start','block_start','block_stop','eval_start','eval_stop','run_stop')
    lines=list(parsed(app,wanted))
    ensure(lines[0][1]=='run_start' and lines[-1][1]=='run_stop',rid)
    left,right=lines[0][2]['time_ms'],lines[-1][2]['time_ms']
    ensure(int(metas['run_start_ms'])==left and int(metas['run_stop_ms'])==right,rid)
    spans=[]
    prev=left
    for a,b in zip(lines[1:-1:2],lines[2:-1:2]):
        ai,ak,x=a
        bi,bk,y=b
        typ=ak.split('_')[0]
        ensure(ak==typ+'_start' and bk==typ+'_stop' and prev<=x['time_ms']<y['time_ms']<=right,('order',rid))
        xm,ym=x['metadata'],y['metadata']
        if src=='ML61':
            num=ym['step']
            n0=xm['step']
            unit='日志步'
        elif workload=='gpt3':
            if typ=='block':
                n0=xm['first_epoch_num']
                num=n0+ym['epoch_count']
            else:n0=num=xm['epoch_num']
            unit='日志位置'
        else:
            n0=xm['samples_count']
            num=ym['samples_count']
            unit='累计样本'
        idx=1+sum(v['activity']==typ for v in spans)
        row=dict(source=src,run_id=rid,event_id=f'{rid}-{typ}{idx}',activity=typ,ordinal=idx,
                 origin_ms=left,start_s=(x['time_ms']-left)/1000,end_s=(y['time_ms']-left)/1000,
                 line_start=ai,line_end=bi,native_counter=num,counter0=n0,unit=unit,
                 gap_s=(x['time_ms']-prev)/1000,samples=ym.get('samples_count'),task=workload,
                 from_ref='Training/step2/node/application.csv#'+rid)
        io.put('activity',**row)
        spans.append(row)
        prev=y['time_ms']
    ensure(len(spans)*2+2==len(lines),rid)
    ensure(sum(r['activity']=='eval' for r in spans)==int(metas['eval_n']),rid)
    return left,(right-left)/1000,spans

class Meter:
    """Absolute samples -> clipped valid linear pieces with prefix seconds and joules."""
    def __init__(self,raw,origin,span):
        obs=[(ln,(x['time_ms']-origin)/1000,float(x['value'])) for ln,_,x in parsed(raw,('power_reading',))]
        ln,t,w=(np.asarray(a) for a in zip(*obs))
        dt=np.diff(t)
        self.med=float(np.median(dt[dt>0]))
        good=np.isfinite(w)&(w>0)
        for j in np.where(dt<=0)[0]:good[(t>=t[j+1])&(t<=t[j])]=False
        mask=(dt>0)&(dt<=3*self.med+1e-8)&good[:-1]&good[1:]&(t[:-1]<span)&(t[1:]>0)
        idx=np.flatnonzero(mask)
        a,b=np.maximum(0,t[idx]),np.minimum(span,t[idx+1])
        ensure(len(a)>0 and np.all(a[1:]>=b[:-1]-1e-9),'bad meter mask')
        self.a,self.b=a,b
        self.l0,self.l1=ln[idx],ln[idx+1]
        self.k=(w[idx+1]-w[idx])/dt[idx]
        self.wa=w[idx]+self.k*(a-t[idx])
        self.avg=self.wa+self.k*(b-a)*.5
        self.sec=np.r_[0.,(b-a).cumsum()]
        self.joules=np.r_[0.,((b-a)*self.avg).cumsum()]
        self.eligible=self.sec[-1]>=span*.95-1e-8
        order=self.avg.argsort()
        self.baseline=float(self.avg[order][np.searchsorted((b-a)[order].cumsum(),self.sec[-1]/2)])

    def at(self,t):
        i=int(self.b.searchsorted(t,'right'))
        dt=0 if i==len(self.b) else max(0,t-self.a[i])
        return self.sec[i]+dt,self.joules[i]+(dt*(self.wa[i]+dt*self.k[i]/2) if dt else 0)

    def cut(self,l,h):
        s0,j0=self.at(l)
        s1,j1=self.at(h)
        s=s1-s0
        return s,j1-j0,((j1-j0)/s if s>1e-10 else None)

    def observable(self,l,h):
        s,j,v=self.cut(l,h)
        return v if self.eligible and h-l>=2*self.med-1e-8 and s>=(h-l)*.95-1e-8 else None

    def bracket(self,l,h):
        i=int(self.b.searchsorted(l,'right'))
        k=int(self.a.searchsorted(h,'left'))-1
        return (self.l0[i],self.l1[k]) if 0<=i<=k<len(self.b) else ('','')

    def dips(self):
        low=self.avg<.9*self.baseline
        gap=self.a[1:]>self.b[:-1]+1e-8
        start=np.flatnonzero(low & np.r_[True,(~low[:-1])|gap])
        end=np.flatnonzero(low & np.r_[(~low[1:])|gap,True])
        return [(self.a[i],self.b[k],int(i==0 or self.a[i]>self.b[i-1]+1e-8),int(k+1==len(self.b) or self.a[k+1]>self.b[k]+1e-8)) for i,k in zip(start,end) if self.b[k]-self.a[i]>=5-1e-8]

def cadence(io,spans,cfg,whole_s,gb):
    pairs=list(zip(spans[::2],spans[1::2]))
    ensure(all(z['activity']=='block' and e['activity']=='eval' and z['native_counter']==e['native_counter'] for z,e in pairs),cfg)
    for i,(p,e) in enumerate(pairs):
        e['is_final']=i==len(pairs)-1
        e['block_id']=p['event_id']
        if i==0:continue
        p0,old=pairs[i-1]
        key=e['run_id']
        dk=e['native_counter']-old['native_counter']
        ds=e['samples']-old['samples'] if e['samples'] is not None and old['samples'] is not None else None
        if e['source']=='ML61':
            ensure(ds==dk*gb==p['samples'],'bad sample delta')
        dt=e['start_s']-old['start_s']
        eva=old['end_s']-old['start_s']
        block=p['end_s']-p['start_s']
        rest=p['start_s']-old['end_s']+e['start_s']-p['end_s']
        # Descriptive one-cycle persistence check: previous throughput, previous count, prior observed eval.
        prior=p0['native_counter']-p0['counter0']
        est=(p0['end_s']-p0['start_s'])+eva
        io.put('cadence',run_id=key,config=cfg,prev_id=old['event_id'],block_id=p['event_id'],eval_id=e['event_id'],
               count_delta=dk,counter_unit=e['unit'],sample_delta=ds,prior_count=prior,equal_count=dk==prior,
               interval_s=dt,eval_before_s=eva,train_between_s=block,unclassified_s=rest,
               closure_s=dt-eva-block-rest,lagged_estimate_s=est,lagged_error_s=est-dt)
    wall=sum(r['end_s']-r['start_s'] for r in spans)
    gaps=[r['gap_s'] for r in spans]+[whole_s-spans[-1]['end_s']]
    ensure(abs(whole_s-wall-sum(gaps))<1e-6,cfg)
    io.put('run',source=spans[0]['source'],run_id=spans[0]['run_id'],config=cfg,span_s=whole_s,
           eval_n=len(pairs),interval_n=len(pairs)-1,global_batch=gb,classified_s=wall,
           overlap_n=sum(g<0 for g in gaps),gap_n=sum(g>0 for g in gaps),uncategorized_s=sum(gaps),terminal_s=gaps[-1])
    return pairs

def event(io,source,run_id,domain,event_id,activity,native_counter,unit,start_s,end_s,gap_s,
          calibration,tolerance_s,match_kind,matched_id,lag_s,pre_W,during_W,delta_W,control_W,
          counterexample,evidence,**other):
    vals=locals().copy()
    vals.pop('io')
    vals.update(vals.pop('other'))
    return io.put('events',**vals)

def response(io,cfg,w,m,pairs,span,graph):
    rid=w['run_id']
    wid=w['window_id']
    src=w['source_version_id']
    port=w['port']
    base=dict(config=cfg,run_id=rid,domain=port,window_id=wid)
    line=[]
    for j in range(2):
        typ=['block','eval'][j]
        intervals=[(p[j]['start_s'],p[j]['end_s']) for p in pairs]
        nom=sum(h-l for l,h in intervals)
        resolved=min(h-l for l,h in intervals)>=2*m.med-1e-8
        secs,joules,_=zip(*(m.cut(l,h) for l,h in intervals))
        ok=m.eligible and resolved and sum(secs)>=.95*nom-1e-8
        line.append((sum(joules)/sum(secs) if ok else None,ok))
        io.put('phase',**base,phase=typ,nominal_s=nom,valid_s=sum(secs),eligible=m.eligible,resolved=resolved,
               accepted=ok,mean_W=line[-1][0])
    dips=m.dips()
    used=set()
    for p,e in pairs:
        bl,bh=p['start_s'],p['end_s']
        l,h=e['start_s'],e['end_s']
        dur=h-l
        L0,L1=m.bracket(l,h)
        b0,b1=m.bracket(bl,bh)
        pre=m.observable(bl,bh)
        now=m.observable(l,h)
        control=m.observable(bh-dur,bh) if bh-dur>=bl else None
        why=''
        if None in (now,pre):
            if not m.eligible:why='整窗覆盖不足'
            elif min(bh-bl,dur)<2*m.med-1e-8:why='事件短于两次间距'
            else:why='单窗覆盖不足'
        ok=not why
        def paired(a,b):
            return a-b if None not in (a,b) else None
        shift=[]
        for s in [-m.med,m.med]:
            shift.append(paired(m.observable(l+s,h+s),m.observable(bl+s,bh+s)) if ok else None)
        trim=paired(m.observable(l,h-15),pre) if ok and src=='ML61' and e['is_final'] and dur>15 else None
        overlaps=[k for k,(a,b,u,v) in enumerate(dips) if within(a,b,l,h)>0]
        close=sorted((abs(a-l),k) for k,(a,b,u,v) in enumerate(dips) if abs(a-l)<=m.med+1e-8 and k not in used)
        linked=close[0][1] if ok and close else None
        kind='不可判' if why else '严格' if linked is not None else '仅重叠' if overlaps else '未命中'
        lag=None
        if linked is not None:
            used.add(linked)
            lag=dips[linked][0]-l
        def tag(k):return wid+'#'+str(k+1)
        info=dict(config=cfg,window_id=wid,block_id=p['event_id'],is_final=e['is_final'],
                  app_start_line=e['line_start'],app_stop_line=e['line_end'],
                  eval_meter_first=L0,eval_meter_last=L1,block_meter_first=b0,block_meter_last=b1,
                  pre_valid_s=m.cut(bl,bh)[0],eval_valid_s=m.cut(l,h)[0],
                  eval_minus_control_W=paired(now,control) if ok else None,shift_minus_W=shift[0],shift_plus_W=shift[1],
                  trimmed_delta_W=trim,overlap_ids='|'.join(tag(k) for k in overlaps),sample_count=e['samples'])
        event(io,src,rid,port,e['event_id'],'eval',e['native_counter'],e['unit'],l,h,e['gap_s'],
              'time_ms 原报同名，未证外部校时',m.med,kind,'' if linked is None else tag(linked),
              lag,pre,now,paired(now,pre),control,why or ('无严格起点' if linked is None else '非因果'),
              'results/ev/activity.csv',**info)
        if ok and (src=='ML61' or 'gpt3' in cfg):
            anchor=h if src=='ML61' else l
            bounds=range(-40,1,2) if src=='ML61' else range(-20,21,5)
            subset=('末次' if e['is_final'] else '中途') if src=='ML61' else port.upper()
            for a,b in zip(bounds,bounds[1:]):
                value=m.observable(anchor+a,anchor+b)
                if value is not None:
                    graph[src,subset,rid,e['event_id'],a,b].append((value-pre,pre,value))
    for j,(a,b,u,v) in enumerate(dips):
        ov=[e['event_id'] for _,e in pairs if within(a,b,e['start_s'],e['end_s'])>0]
        io.put('dips',**base,dip_id=wid+'#'+str(j+1),start_s=a,end_s=b,
               left_cut=u,right_cut=v,eligible=m.eligible,strict=j in used,
               eval_overlap_ids='|'.join(ov),extra=(j not in used and m.eligible),
               overlap_s=sum(within(a,b,e['start_s'],e['end_s']) for _,e in pairs))
    io.put('meter',**base,dt_s=m.med,coverage=m.sec[-1]/span,valid_s=m.sec[-1],eligible=m.eligible,
           threshold_W=m.baseline*.9,dips=len(dips),strict=len(used),object_sha256=w['object_sha256'])

def nodes(io):
    windows=io.read('node/windows.csv')
    ml={(x['run_id'],x['role']):x for x in io.read('revision/results/z04/sources.csv')}
    obj={(x['port'],x['path']):x for x in io.read('node/files.csv') if x['source_version_id']=='S04'}
    apps=io.read('node/application.csv')
    graph=defaultdict(list)
    for item in apps:
        src=item['source_version_id']
        rid=item['run_id']
        ref=item['ref']
        if not (src=='ML61' or (src=='S04' and any(s in ref for s in ['/gpt3/','/llama2_70b_lora/']))):continue
        files=[x for x in windows if x['run_id']==rid]
        if src=='ML61':
            root=io.s/'.runtime/node/obj'
            app=ml[rid,'application']
            cfg='ML61-TTA-4xH100NVL'
        else:
            root=io.s.parent/'step1/.runtime/node/blobs'
            app=obj['ac',ref]
            ensure(obj['dc',ref]['sha256']==app['sha256'],rid)
            cfg=files[0]['config_id']
        raw=io.get(root/app['git_blob'],app)
        left,span,acts=windows_for(io,rid,src,raw,ref.split('/')[-2],item)
        pairs=cadence(io,acts,cfg,span,int(item['logged_global_batch']))
        hashes=set()
        for x in files:
            if src=='ML61': f=ml[rid,'meter']
            else: f=obj[x['port'],x['source_ref'].split('/',1)[1]]
            ensure((x['port'],f['sha256']) not in hashes,('duplicate stream',rid))
            hashes.add((x['port'],f['sha256']))
            x['object_sha256']=f['sha256']
            stream=Meter(io.get(root/f['git_blob'],f),left,span)
            ensure(abs(stream.sec[-1]-float(x['valid_s']))<1e-5 and stream.eligible==bool(int(x['eligible'])),x['window_id'])
            response(io,cfg,x,stream,pairs,span,graph)
    # Average across accepted streams first, then events, then attempts.
    byrun=defaultdict(list)
    for (src,g,rid,e,a,b),v in graph.items():
        d,p,x=zip(*v)
        byrun[src,g,a,b,rid].append([mean(d),mean(p),mean(x),len(v)])
    for (src,g,a,b,rid),v in byrun.items():
        d,p,x,n=zip(*v)
        io.put('alignment_runs',source=src,group=g,left_s=a,right_s=b,run_id=rid,delta_W=mean(d),pre_W=mean(p),
               during_W=mean(x),event_n=len(v),meter_pairs=sum(n))
    for (src,g,a,b),v in groups(io.tables['alignment_runs'],'source','group','left_s','right_s').items():
        vals=[r['delta_W'] for r in v]
        io.put('alignment',source=src,group=g,anchor='eval_stop' if src=='ML61' else 'eval_start',
               left_s=a,right_s=b,delta_W=mean(vals),q25_W=quant(vals,.25),q75_W=quant(vals,.75),
               pre_W=mu(r['pre_W'] for r in v),during_W=mu(r['during_W'] for r in v),
               runs=len(v),events=sum(r['event_n'] for r in v),meter_pairs=sum(r['meter_pairs'] for r in v))

def unions(spans):
    z=0
    hi=-float('inf')
    for a,b in sorted(spans):
        z+=max(0,b-max(a,hi))
        hi=max(b,hi)
    return z

def x06(io):
    ac={r['key']:r for r in io.read('survey/access.csv') if r['key'].startswith('X06_')}
    for r in io.read('survey/x06_snapshots.csv'):
        rid=r['capture_id']
        data=[io.get(io.s/'.runtime/survey'/k,ac[k]) for k in r['locator'].split('|')]
        ann=json.loads(data[0])[0]
        snap=np.load(__import__('io').BytesIO(data[1]),allow_pickle=False)
        ensure(snap.size==1 and abs(float(snap.item())-float(r['nvml_snapshot_W']))<1e-9,rid)
        rec=json.loads(data[2])
        meta=rec['batch_metadata']['primary']
        dur=meta['window_s']
        ensure(len(meta['cycles'])==ann['n_cycles_in_window'] and rec['index']==0,rid)
        spans=[]
        last=0
        for k,c in enumerate(meta['cycles']):
            whole=0<=c['start_s']<c['end_s']<=dur
            times={}
            phases=[]
            for name,(a,b) in sorted(c['phases'].items(),key=lambda q:q[1]):
                left,right=max(a,0),min(b,dur)
                if right<=left:continue
                ref=r['locator'].split('|')[-1]+f'#/batch_metadata/primary/cycles/{k}/phases/'+name
                event(io,'X06',rid,'H200 NVL 调用',f'{rid}-{k}-{name}',name,k,'原生循环索引',left,right,
                    left-last,'捕获相对秒',None,'无瓦数时序','',None,None,None,None,None,
                    '仅一次 NVML，不能分配阶段功率',ref,cycle_whole=whole,left_cut=a<0,right_cut=b>dur,config=r['training'])
                last=max(last,right)
                times[name]=right-left
                phases.append((left,right))
                spans.append((left,right))
            visible=within(c['start_s'],c['end_s'],0,dur)
            mic=[v for name,v in times.items() if name.startswith('accum')]
            us=unions(phases)
            approx=(len(mic)*median(mic)+times.get('zero_grad',0)+times.get('optimizer',0)) if mic and whole else None
            io.put('x06_cycles',run_id=rid,training=r['training'],cycle=k,whole=whole,published_whole=c['whole'],
                   start_s=c['start_s'],end_s=c['end_s'],visible_s=visible,union_s=us,unclassified_s=visible-us,
                   overlap_s=sum(times.values())-us,zero_s=times.get('zero_grad'),micro_n=len(mic) if mic else None,
                   micro_sum_s=sum(mic) if mic else None,forward_s=times.get('forward'),backward_s=times.get('backward'),
                   optimizer_s=times.get('optimizer'),median_micro_estimate_s=approx,
                   median_micro_error_s=approx-visible if approx is not None else None)
        io.put('x06_capture',run_id=rid,training=r['training'],model=r['model'],duration_s=dur,union_s=unions(spans),
               unlabeled_s=dur-unions(spans),nvml_points=snap.size,power_trace='无绝对瓦数波形',
               source_ref='Training/step2/survey/x06_snapshots.csv#'+rid)

def summarize(io):
    # Restore each historical denominator exactly; then add per-attempt estimates.
    for (cfg,port),ph in groups(io.tables['phase'],'config','domain').items():
        ok=[x for x in ph if x['accepted']]
        vals=groups(ok,'window_id')
        both={k[0] for k,g in vals.items() if len(g)==2}
        for key,items in [('historical',ok),('joint',[x for x in ok if x['window_id'] in both])]:
            summary={}
            for phase in ['block','eval']:
                selected=[r for r in items if r['phase']==phase]
                subset=groups(selected,'run_id')
                v=mu(mu(u['mean_W'] for u in z) for z in subset.values())
                summary[phase+'_W']=v
                summary[phase+'_n']=len(selected)
                summary[phase+'_runs']=len(subset)
            io.put('phase_summary',config=cfg,domain=port,support=key,**summary,
                   delta_W=summary['eval_W']-summary['block_W'] if key=='joint' and both else None)
    allpairs=[x for x in io.tables['events'] if x['activity']=='eval']
    for (cfg,port),arr in groups(allpairs,'config','domain').items():
        low=[x for x in io.tables['dips'] if x['config']==cfg and x['domain']==port and x['eligible']]
        for kind,subset in [('all',arr),('interim',[x for x in arr if not x['is_final']]),('final',[x for x in arr if x['is_final']])]:
            ok=[x for x in subset if x['delta_W'] is not None]
            tally=Counter(r['match_kind'] for r in subset)
            by_event=groups(ok,'event_id')
            reduced=[]
            for (eid,),g in by_event.items():
                reduced.append(dict(run_id=g[0]['run_id'],delta_W=mu(x['delta_W'] for x in g)))
            agg=groups(reduced,'run_id')
            runs=[mu(x['delta_W'] for x in g) for g in agg.values()]
            metrics={}
            for field in ['shift_minus_W','shift_plus_W','trimmed_delta_W','eval_minus_control_W']:
                valid=[x for x in ok if x[field] is not None]
                metrics[field]=mu(x[field] for x in valid)
                metrics[field+'_n']=len(valid)
                metrics[field+'_paired_base']=mu(x['delta_W'] for x in valid)
            io.put('response',config=cfg,domain=port,group=kind,attempts=counts(subset,'run_id'),
                   unique_activities=counts(subset,'event_id'),event_meter_pairs=len(subset),
                   qualified=len(ok),events_accepted=len(reduced),runs_accepted=len(runs),strict=tally['严格'],
                   overlap_only=tally['仅重叠'],miss=tally['未命中'],excluded=tally['不可判'],
                   dips=len(low) if kind=='all' else None,extra=sum(x['extra'] for x in low) if kind=='all' else None,
                   extra_no_overlap=sum(x['extra'] and not x['eval_overlap_ids'] for x in low) if kind=='all' else None,
                   neg_pairs=sum(r['delta_W']<0 for r in ok),
                   pair_W=mu(x['delta_W'] for x in ok),event_W=mu(x['delta_W'] for x in reduced),
                   neg_events=sum(x['delta_W']<0 for x in reduced),run_W=mu(runs),neg_runs=sum(x<0 for x in runs),**metrics)
    for (cfg,),g in groups(io.tables['cadence'],'config').items():
        hi=[x for x in g if x['equal_count']]
        dt=[x['interval_s'] for x in g]
        io.put('cadence_summary',config=cfg,runs=counts(g,'run_id'),intervals=len(g),
               step_or_position=','.join(map(str,sorted({x['count_delta'] for x in g}))),unit=g[0]['counter_unit'],
               sample_increments=','.join(map(str,sorted({x['sample_delta'] for x in g if x['sample_delta'] is not None}))),
               min_s=min(dt),q25_s=quant(dt,.25),median_s=median(dt),mean_s=mean(dt),q75_s=quant(dt,.75),max_s=max(dt),
               run_equal_s=mu(mu(y['interval_s'] for y in v) for v in groups(g,'run_id').values()),
               max_abs_closure_s=max(abs(x['closure_s']) for x in g),lag_MAE_s=mu(abs(x['lagged_error_s']) for x in g),
               lag_MAE_equal_count_s=mu(abs(x['lagged_error_s']) for x in hi),equal_count_n=len(hi))
    for (kind,),g in groups(io.tables['x06_cycles'],'training').items():
        ww=[x for x in g if x['whole']]
        bycap=groups(ww,'run_id')
        opt=[x for x in io.tables['events'] if x['config']==kind and x['activity']=='optimizer' and not x['left_cut'] and not x['right_cut']]
        for sample in bycap.values():
            for a,b in zip(sample,sample[1:]):
                if b['cycle']==a['cycle']+1:
                    io.put('x06_adjacent',run_id=b['run_id'],training=kind,prev=a['cycle'],cycle=b['cycle'],
                           interval_s=b['start_s']-a['start_s'],between_s=b['start_s']-a['end_s'],
                           hold_error_s=a['visible_s']-b['visible_s'])
        pairs=[x for x in io.tables['x06_adjacent'] if x['training']==kind]
        io.put('x06_summary',training=kind,captures=counts(g,'run_id'),cycles_seen=len(g),
               whole_n=len(ww),with_whole=len(bycap),optimizer_n=len(opt),
               cap_median_s=median(median(x['visible_s'] for x in v) for v in bycap.values()),
               adjacent=len(pairs),adjacent_captures=counts(pairs,'run_id'),hold_MAE_s=mu(abs(x['hold_error_s']) for x in pairs),
               median_micro_MAE_s=mu(abs(x['median_micro_error_s']) for x in ww if x['median_micro_error_s'] is not None))
    x06groups=groups(io.tables['x06_cycles'],'run_id')
    for x in io.tables['x06_capture']:
        g=x06groups[x['run_id'],]
        x['whole_n']=sum(v['whole'] for v in g)
        x['status']='完整活动' if x['whole_n'] else '仅裁切片段'

def evidence(io):
    v=io.tables
    def select(name,**kw):
        return next(r for r in v[name] if all(r[k]==a for k,a in kw.items()))
    ml='ML61-TTA-4xH100NVL'
    gpt='S04-gpt3-64-GB2048'
    m=select('cadence_summary',config=ml)
    k=select('cadence_summary',config=gpt)
    inter=select('response',config=ml,group='interim')
    fin=select('response',config=ml,group='final')
    ac=select('phase_summary',config=gpt,domain='ac',support='joint')
    dc=select('phase_summary',config=gpt,domain='dc',support='joint')
    micro=select('x06_summary',training='training_accum')
    x=select('x06_cycles',run_id='X06_04',cycle=1)
    for row in [
        ('E1','P04','ML61','TTA 4×H100 NVL','原生日志每段评估间增量 '+m['step_or_position']+' 日志步、'+m['sample_increments']+' 样本','已验证事实',1,1,4,'cadence.csv','同批量的样本触发与步数触发等价','间隔实际发生可查，日志步不证明更新成功或唯一触发器','执行版本的具体触发条件与成功更新日志'),
        ('E2','P04','ML61','中途及末评',f"中途评估相对前块均差 {inter['pair_W']:+.3f} W，末评去尾后 {fin['trimmed_delta_W']:+.3f} W",'已验证事实',1,1,1,'response.csv','尾部退出或数据清理，功率器件响应滞后','一级仅同源毫秒条件下窗口对应，功率周期的成因未知，非 GPU 标签','外部校时、退出与同步事件、分卡功率'),
        ('E3','P04','S04','GPT-3，AC 与 DC 分列',f"同支持尝试等权 AC {ac['delta_W']:+.2f}、DC {dc['delta_W']:+.2f} W",'已验证事实',1,1,1,'phase_summary.csv','并行任务、同步、冷却与评估计算均可能伴随改变','非卡级，严格起点命中率有限，一级仅限日志标记对应','端口校时及同机 GPU 活动'),
        ('E4','P04','S04','64 节点 LoRA','过短评估不能支持完整类别功率差','阶段性判断',1,1,4,'phase.csv','短时变化经仪表平滑或错位','个别较长首评不能代替全部','更新更快且校时的连续仪表'),
        ('E5','P04','X06','X06_04#1',f"一次完整四微批循环 {x['visible_s']:.6f} s，仅活动可分解",'已验证事实',1,4,4,'x06_cycles.csv','调用后可能跳过更新，同步与其他设备并行','单循环不能证实稳定节律，单点 NVML 无响应波形','同步连续绝对功率、更长捕获、成功更新标识'),
        ('E6','P05','ML61+S04','周期触发机制','日志节奏与相邻时间关系不能识别实际按步、样本或混合触发','未解决问题',1,4,4,'cadence_summary.csv','批量固定产生共线性','仅看到事后日志与提交配置，不以其他版本的默认值补缺','触发分支、异步操作开始与结束、变批量对照')]:
        names='claim_id task source run_or_group proposition result_kind event_grade period_grade power_grade evidence alternative limits minimum_next'.split()
        a=dict(zip(names,row));a['evidence']='results/ev/'+a['evidence'];io.put('claims_events',**a)
    for row in [
        ('ER1','评估起点间隔','ML61 日志','相邻评估','前评时长+中间训练块+未标时间','s','运行键、应用时标与计数','无','时间互斥，块内并发不拆','identity','独立对照起点差',f"最大绝对残差 {m['max_abs_closure_s']:.2e} s",m['intervals'],'使用当期实测时长，只证闭合','cadence.csv'),
        ('ER2','后一次评估起点','ML61 日志','当次评估结束后','沿用前一块耗时，假设下一块工作量不变','s','上一块起止、当前评估终了','未知后续吞吐','不重复加内部通信','同运行历史保持','与下一起点差比较',f"MAE {m['lag_MAE_s']:.3f} s",m['intervals'],'启程前无前块，不能用于新作业','cadence_summary.csv'),
        ('ER3','后一次评估起点','S04 GPT-3 日志','当次评估结束后','沿用前一块耗时，假设下一块工作量不变','s','上一块起止、当前评估终了','未知后续吞吐','不重复加内部通信','同运行历史保持','与下一起点差比较',f"MAE {k['lag_MAE_s']:.3f} s",k['intervals'],'恢复点与日志位置不能移作其他模型的步数','cadence_summary.csv'),
        ('ER4','累积调用周期','X06 活动','完整 training_accum','活动并集+未标时间','s','单捕获阶段时标','无','并集消除重算','identity','零梯度、四微批、调用与余隙独立核对','检查见 audit/check_events.csv',micro['whole_n'],'绝对瓦数未观测','x06_cycles.csv'),
        ('ER5','累积调用周期','X06 活动','完整 training_accum','微批数×本周期微批中位+清零+优化器','s','同循环各实测时长','微批近似等时','不加通信','同窗压缩','与完整周期端点比对',f"MAE {micro['median_micro_MAE_s']:.6f} s",micro['whole_n'],'仍需要本周期实测，未确证成功更新','x06_summary.csv')]:
        names='relation_id target domain scope rule units required_fields assumed_coefficients overlap basis independent_check residual support counterevidence evidence'.split()
        a=dict(zip(names,row));a['evidence']='results/ev/'+a['evidence'];io.put('relations_events',**a)
    return ml,gpt,m,k,inter,fin,ac,dc,micro,x

def render(io):
    os.environ['MPLCONFIGDIR']=str(io.out/'.runtime/mpl_ev')
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    from matplotlib.font_manager import FontProperties
    from matplotlib.ticker import StrMethodFormatter
    face=FontProperties(fname=os.environ.get('STEP3_FONT','C:/Windows/Fonts/msyh.ttc'))
    plt.rcParams.update({'axes.unicode_minus':False,'font.size':10,'axes.edgecolor':'#b0c1c6',
                         'xtick.color':'#496170','ytick.color':'#496170','axes.labelcolor':'#132f43'})
    fig,axs=plt.subplots(1,2,figsize=(13,6.3),dpi=170)
    fig.subplots_adjust(left=.077,right=.97,top=.73,bottom=.265,wspace=.28)
    C='#103c54'
    def label(x,y,s,size=11,color=C):
        fig.text(x,y,s,color=color,fontproperties=face,fontsize=size)
    label(.073,.91,'评估末尾与起点的功率响应',21)
    label(.075,.851,'评估附近的实测均功率减去紧前整块均值，按尝试等权。两项任务的硬件、测点和事件锚点分别解释。',12)
    for ax,source,sets,title,xlabel in [
            (axs[0],'ML61',['中途','末次'],'ML61   /   每次运行的原报节点','相对评估结束的时间（秒）'),
            (axs[1],'S04',['AC','DC'],'S04 GPT-3   /   分端口','相对评估开始的时间（秒）')]:
        ax.spines[['top','right']].set_visible(False)
        ax.axhline(0,color='#879ca1',lw=.8,zorder=1)
        ax.grid(axis='y',color='#c5d6d9',alpha=.55,linewidth=.6)
        if source=='S04':ax.axvline(0,color='#677d87',ls='--',lw=.9)
        else:ax.axvspan(-15,0,color='#f5e2cf',alpha=.6)
        for j,g in enumerate(sets):
            points=sorted([r for r in io.tables['alignment'] if r['source']==source and r['group']==g],key=lambda r:r['left_s'])
            edges=[p['left_s'] for p in points]+[points[-1]['right_s']]
            color=('#136d88','#c75130')[j]
            ax.stairs([p['delta_W'] for p in points],edges,color=color,baseline=None,lw=2.2,label=g)
            ax.set_xlim(edges[0],edges[-1])
        ax.yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
        ax.set_title(title,loc='left',fontproperties=face,color=C,pad=15,fontsize=13)
        ax.set_xlabel(xlabel,fontproperties=face,labelpad=7)
        ax.set_ylabel('功率差（W）',fontproperties=face)
        ax.legend(loc='lower left' if source=='ML61' else 'lower left',frameon=False,ncol=1,prop=face)
    label(.077,.135,'10 次尝试，4 张 H100 NVL。采样中位 1 秒，每箱 2 秒。',10)
    label(.077,.086,'淡色为末 15 秒。末次负向变化集中于结束之前。',10)
    label(.565,.135,'3 次尝试，64 节点各 8 卡。采样约 2 秒，每箱 5 秒。',10)
    label(.565,.086,'端口各自计算。5 秒箱可含相邻训练活动。',10)
    label(.077,.027,'同名时钟条件对应，跨长缺测不积分，每箱覆盖至少 95%。图源为 results/ev/alignment.csv，非 GPU 分项。',9,'#476779')
    fig.savefig(io.out/'figures/F04.png',facecolor='white')
    plt.close(fig)

def report(io,values):
    ml,gpt,m,k,inter,fin,ac,dc,micro,x=values
    t=io.tables
    e=t['response']
    agg=[r for r in e if r['group']=='all']
    def row(config,domain,group='all'):return next(r for r in e if (r['config'],r['domain'],r['group'])==(config,domain,group))
    def v(r,key):return '—' if r[key] is None else format(r[key],'+.2f')
    def tbl(group):
        return '\n'.join(f"| {r['config'].replace('S04-llama2_70b_lora-','LoRA-')} / {r['domain']} | {r['attempts']} / {r['unique_activities']} | {r['events_accepted']} / {r['runs_accepted']} | {r['qualified']} / {r['event_meter_pairs']} | {r['strict']} / {r['overlap_only']} / {r['miss']} | {r['extra']} / {r['dips']} | {v(r,'event_W')} / {v(r,'run_W')} |" for r in group)
    d=row(ml,'raw')
    ac0=row(gpt,'ac','interim')
    zx=[r for r in t['run'] if r['source']=='ML61']
    xx=t['x06_summary']
    ml_ex=next(r for r in t['events'] if r['source']=='ML61' and not r['is_final'] and r['delta_W']<0)
    lo=[r for r in t['events'] if 'lora-64' in r['config'] and r['delta_W'] is not None]
    weak=', '.join(sorted({x['event_id'] for x in lo}))
    z=next(r for r in t['dips'] if r['config']==ml and not r['eval_overlap_ids'])
    fixed=next(r for r in t['cadence_summary'] if r['config']=='S04-llama2_70b_lora-1-GB8')
    example=next(r for r in t['cadence'] if r['eval_id']=='S04-021-eval2')
    txt=f"""# P04–P05　活动定时与节点测点响应

**同样有评估节奏，方向和强度可以不同。** TTA 的中途评估较前块略高，末次负差对结束前 15 秒敏感。SMC GPT-3 的交流、直流标签分别显示降幅。两组均没有同机逐 GPU 标签，不能把节点差值用于训练 GPU 方波。

![事件对齐与边界](../figures/F04.png)

## 1　原始证据与时钟

[MLCommons Training v6.1](https://github.com/mlcommons/training_results_v6.1/tree/d5458b9f8c3c4a767e6f2c894b008cb95200e6f7/TTA/results/TTA_4xH100NVL_NVLink/llama31_8b) 采用 TTA Llama 3.1 8B，4 张 H100 NVL，原报 node_0，AC/DC 未确认，不作效率换算。[Training v4.0](https://github.com/mlcommons/training_results_v4.0/tree/6fe954378efe4a1a1bd665550b18ff8f26018def) 限 Step2 事件表所列 SMC GPT-3 和 Llama 2 LoRA。设备按每节点 8 卡，端口分录，原窗口表已按同次同端口对象去重。未加互连或引入镜像样本。只在本地读取应用记录和授权对象，[输入清单](../audit/up_events.csv)提供相对路径、字节和 SHA-256。原件沿用各提交的 MLCommons 条款及许可，未再分发。

[运行](../results/ev/run.csv)共 {len(t['run'])} 次，按 run_id 查 [原活动](../results/ev/activity.csv)的起止行与原始毫秒原点。应用对象由 Step2 node/application.csv 的 ref 到 node/files.csv 或 revision/results/z04/sources.csv 定位。每次按源行读 block_start / block_stop 与 eval_start / eval_stop，核先后和计数。[端口](../results/ev/meter.csv)共 {len(t['meter'])} 条，按 window_id 关联 Step2 node/windows.csv，按摘要核本地原件。[逐对事件](../results/events.csv)含原文件夹点行、重复计数、紧前块、同宽对照与偏移。应用与电表均减 run_start，左闭右开，源日志为毫秒，跨设备外部时钟偏差、仪表刷新和滞后均未知，未通过搜索平移校时。

保持正功率、正间隔。倒序或重时所在区间失效，间隔大于正间隔中位数 3 倍时断开。读数间线性裁边梯形积分。单事件比较需运行覆盖及紧前块和当前评估的各自覆盖均达到 95%，两窗时长均不少于两倍间距。偏移对照将两窗同时前移或后移一个中位间距，仍裁到原运行范围，按有效秒计算。比较差值一律为评估减紧前块，同宽对照改减块末端与评估等长窗。估计适用时间只取已有窗口，不补零。

## 2　节奏及边界

ML61 的 {d['attempts']} 次计时尝试共有 {d['unique_activities']} 次评估。相邻起点 {m['intervals']} 对，排除各次首评。中途 {inter['unique_activities']} 次，排除各次末评。前者按同一运行先把 step 与 samples_count 差分，全部为 {m['step_or_position']} 日志步与 {m['sample_increments']} 累计样本增量。原报全局批量为 {zx[0]['global_batch']}，两种计数成比例。时距中位 {m['median_s']:.3f} s（{m['median_s']/60:.3f} min），四分位范围 {m['q25_s']:.3f}–{m['q75_s']:.3f} s，范围 {m['min_s']:.3f}–{m['max_s']:.3f} s。时间等式的最大残差 {m['max_abs_closure_s']:.2e} s。{sum(q['gap_n'] for q in zx)} 个非零未标空隙合计 {sum(q['uncategorized_s'] for q in zx):.3f} s（含首尾），活动窗间无重叠，内部并发未拆。日志计数不能证明每次更新成功。

中途逐事件均差 {inter['pair_W']:+.3f} W，尝试等权 {inter['run_W']:+.3f} W。{inter['neg_events']} 个中途事件为负，包括 {ml_ex['event_id']} 的 {ml_ex['delta_W']:+.3f} W。改用等长前窗为 {inter['eval_minus_control_W']:+.3f} W，前、后移分别 {inter['shift_minus_W']:+.3f} 与 {inter['shift_plus_W']:+.3f} W。末评 {fin['unique_activities']} 次均差 {fin['pair_W']:+.3f} W，前、后移为 {fin['shift_minus_W']:+.3f} 与 {fin['shift_plus_W']:+.3f} W，仅裁末评尾 15 秒、前块不变后为 {fin['trimmed_delta_W']:+.3f} W。收尾退出、等待及传感器滞后均未剥离，不能将整段负差归因于评估算法。

S04 GPT-3 共 {k['runs']} 次尝试、{k['intervals']} 个相邻间隔，日志位置增量 {k['step_or_position']}，间距中位 {k['median_s']:.3f} s。[历史分母](../results/ev/phase_summary.csv)先按同端口每条记录内同类阶段有效时长加权，取尝试内各记录均值，再对尝试等权。整窗和类别覆盖各需 95%，最短片段不少于两倍间距。共同记录下 AC {ac['block_n']} 条由 {ac['block_W']:.2f} W 到 {ac['eval_W']:.2f} W，差 {ac['delta_W']:+.2f} W。DC {dc['block_n']} 条相应为 {dc['block_W']:.2f}、{dc['eval_W']:.2f}、{dc['delta_W']:+.2f} W。按合格中途事件与端口记录直接平均，AC {ac0['pair_W']:+.2f} W，同宽对照 {ac0['eval_minus_control_W']:+.2f} W，前移 {ac0['shift_minus_W']:+.2f}、后移 {ac0['shift_plus_W']:+.2f} W。评估窗口较短，幅值对时标敏感。历史分母与逐对分母不混用。

## 3　活动与功率起点独立对齐

按[低谷](../results/ev/dips.csv)独立提取低于原运行区间均值的时间加权中位数之 90%、连续至少 5 秒的段。时间锚点取第一段左端，每个评估按先后取尚未占用且绝对起点差最小、差值不大于一中位间距的谷，只有合格对才可命中。lag_s 为功率起点减活动起点。仅重叠表示有交集但起点未严格匹配。漏配包括仅重叠和完全未命中。多余为运行合格但未严格配给合格事件的起点，含仅重叠、活动未解析和其他时段，不能全认作误报。额外且不重叠的计数见 [response.csv](../results/ev/response.csv) 的 extra_no_overlap，例如 {z['dip_id']}。未分类活动时间见 run.csv，不能当成无计算。

|配置 / 端口|尝试 / 评估|合格评估 / 涉及尝试|合格对 / 事件×端口|严格 / 仅重叠 / 全失配|多余 / 合格流起点|事件 / 尝试等权差 W|
|---|---:|---:|---:|---:|---:|---:|
{tbl(agg)}

先按每活动合格端口平均，再分别对活动等权和尝试内活动平均后尝试等权。64 节点 LoRA 仅 {weak} 有部分端口通过，不能代表其他短评估或完整类别。端口不能当独立硬件，试次也未证硬件独立。两边样本数相同的场合也要按 window_id 求交。S04 的降幅与严格命中不等价，低于 90% 是操作性定义，微小下降及提前下降均可能未命中。图按与前块之差对齐，ML61 每 2 秒、S04 每 5 秒平均，仅计通过单窗门槛的时间，每次尝试等权，[数值](../results/ev/alignment.csv)及[逐次](../results/ev/alignment_runs.csv)保留有效分母。深色曲线的跃变来自分箱，不代表瞬时读数。

## 4　微批、调用与可推导范围

[Gargiulo 与 Kulp 的 X06](https://huggingface.co/datasets/simgar/h200-power-workload-traces-10MHz_5s/tree/bcd3f8dd7873e481d0467cccfb09fb8e6ce89568) 按 CC BY 4.0 引用。实际使用 H200 NVL 训练组每配置 0 号捕获，重新求活动交集、并集、调用及近似。时标按原记录，微批和优化器为索引活动，未证与硬件同步。来源键在 survey/access.csv 的 key，事件定位到 JSON 成员，NVML 仅一值，无可积分绝对瓦数。X06 不赋严格功率匹配。共 {len(t['x06_capture'])} 个 5 秒窗，记录 {sum(a['whole_n'] for a in xx)} 个完整循环和 {sum(a['optimizer_n'] for a in xx)} 个完整优化器调用，{sum(a['captures']-a['with_whole'] for a in xx)} 窗没有完整循环，见[全体](../results/ev/x06_capture.csv)。

X06_04 的零基 cycle=1 在 [{x['start_s']:.6f}, {x['end_s']:.6f}) s。清零 {x['zero_s']:.6f} s，{x['micro_n']} 个微批合计 {x['micro_sum_s']:.6f} s，优化器 {x['optimizer_s']:.6f} s，并集 {x['union_s']:.6f} s，余隙 {x['unclassified_s']*1e6:.3f} 微秒，端点跨度 {x['visible_s']:.6f} s。该窗只支持一次完整循环。全累积组 {micro['whole_n']} 个完整循环，以各自微批中位乘次数并加清零与调用，MAE {micro['median_micro_MAE_s']:.6f} s，属于同窗压缩。{micro['adjacent_captures']} 窗中 {micro['adjacent']} 对相邻完整循环用上一时长保持的 MAE 为 {micro['hold_MAE_s']:.6f} s，不能迁移到另一捕获或功率。见[分解](../results/ev/x06_cycles.csv)、[组别](../results/ev/x06_summary.csv)。

[起点时距](../results/ev/cadence.csv)由前评时长、中间训练块和未分类时间组成。此为恒等式。另以当次评估结束为信息时点，假设下个块工作量不变、忽略空隙，保持上一训练块实测时长。估算下一评估起点的 MAE 分别为 ML61 {m['lag_MAE_s']:.3f} s 与 S04 GPT-3 {k['lag_MAE_s']:.3f} s。这是同运行内的顺序检查，需要前块实测时长和评估时间戳。[机制核对](../results/relations_events.csv)没有以功率低态反算通信或等待。没有未掩盖等待的活动计时，不能证明计算占比等于高态占比。

**反例见 [S04-021 的第二次评估](../results/ev/cadence.csv)。** 前块有 {example['prior_count']} 个日志样本，后块仅 {example['sample_delta']} 个，保持前块时长将起点间距从真实的 {example['interval_s']:.3f} s 估成 {example['lagged_estimate_s']:.3f} s。单节点 LoRA 的 {fixed['intervals']} 个间隔全部保留时 MAE 为 {fixed['lag_MAE_s']:.3f} s。事后仅看计数增量相同的 {fixed['equal_count_n']} 个间隔为 {fixed['lag_MAE_equal_count_s']:.3f} s。后一子集依赖后续计数，仅解释工作量变化，不能拿来替换全体结果。相同数字 384 在此是样本数，在 TTA 才是日志步数。

[证据分级](../results/claims_events.csv)中一级仅指同次可在原报时轴对应的活动、计数规律或条件功率差。真实触发代码、因果和设备级方向分开保留未知。后续最小补件为同一时钟的评估、退出、成功更新与通信阻塞事件，以及分卡和节点同步测点。

## 5　追溯、字段与独立检查

- activity 按 event_id 唯一。origin_ms 是计时原点，start_s、end_s 相对此原点。line_start、line_end 为原始应用行号。ordinal 从 1 起，counter0、native_counter 为原生区间计数，计数单位见 unit。ML61 的 block.samples 为单块样本，eval.samples 为累计样本。cadence 的 prior_count 属于前块，count_delta 是相邻评估的原生日志增量，lagged_error_s 为估值减观测。P05 留存未标时段与闭合残差。
- events 按窗口、活动键定位，一条活动对应多表时不重复计活动。pre_W 是紧前完整块，during_W 是评估，control_W 是紧前同宽对照。有效覆盖不足或时长不足时 delta_W 缺失，见 counterexample。eval_meter_first/last、block_meter_first/last 是覆盖区间有效采样的最外夹点行号。不能由首尾两行推断中间无缺测。低谷的 left_cut、right_cut 表示邻接缺口或观测边界，严格匹配按观测锚点计，不能外推真实起始时刻。
- response 的 all、interim、final 为全部、中途及末评。pair_W 是合格事件和端口记录逐对等权，event_W 与 run_W 如上表。偏移、裁尾、同宽对照分别附有 _n 和 _paired_base，表示该对照可用的配对数及同支持的未改动均差。历史 phase_summary 的 historical 允许两类分别有不同测点集合，仅 joint 比差，原始资格见 phase。
- X06 以 run_id 和 cycle 追溯，编号从 0 起。事件的 start_s/end_s 为剪裁到观察窗内的时间，x06_cycles 表给出原循环起止，未完整观测时 whole=0。未见的活动不填零。原源标识与活动路径见 evidence，x06_adjacent 限同一捕获连续完整循环。
- [独立复算](../audit/check_events.csv)另读 ML61 全部应用与功率对象、S04 每次 GPT-3 尝试各端口首个有合格对的对象，按毫秒插入裁边并直接积分。S04 另一条路径对照历史逐端口阶段值，X06 用事件端点扫描重算活动并集。先执行 `python -B src/events3.py --repo ../.. --out .`，再执行 `python -B tests/events3.py --repo ../.. --out .`，以本阶段为工作目录。
"""
    (io.out/'reports/events.md').write_text(txt,encoding='utf-8')

def main():
    a=args()
    io=IO(a.repo,a.out)
    nodes(io)
    x06(io)
    summarize(io)
    vals=evidence(io)
    report(io,vals)
    io.finish()
    render(io)
    print({k:len(v) for k,v in io.tables.items()})
if __name__=='__main__':main()
