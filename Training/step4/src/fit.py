"""Pre-registered grouped pre-job comparisons. No current-run labels in fit()."""
from pathlib import Path
import argparse, csv, hashlib, json, sys, collections, math, os, statistics as st, re, gzip, io
import numpy as np
def read(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def idx(p):
    a=read(p);assert len(a)==len(set(r['run_id'] for r in a))
    return {r['run_id']:r for r in a}
def put(p,rows,head=None):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        if head is None:head=list(rows[0])
        w=csv.DictWriter(f,fieldnames=head,lineterminator='\n')
        w.writeheader();w.writerows(rows)
def digest(a):
    return hashlib.sha256(json.dumps(a,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def args():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--lock',action='store_true')
    return p.parse_args()
def lock(t,o):
    g=idx(t/'step3/revision/results/jobs.csv')
    x=idx(t/'step2/survey/x04_runs.csv')
    n=idx(t/'step1/nlr/runs.csv')
    assert set(g)==set(x)|set(n) and not set(x)&set(n)
    keys=[(n,'original_job_id'),(n,'session_id'),(x,'source_run_sha256'),(x,'trace_sha256'),(x,'watts_sha256')]
    for table,key in keys:
        uu=[r[key] for r in table.values()]
        assert len(uu)==len(set(uu)) and all(uu),'Identity collision. Stop and regroup before fitting.'
    assert all(not r['duplicate_of'] for r in x.values())
    ok=lambda z:z['quality'] in ('full','PASS_MAIN')
    group={k:'NLR-'+n[k]['original_job_id'] if k in n else 'X-'+x[k]['source_run_sha256'][:12] for k in g}
    assert len(set(group.values()))==len(g)
    folds={}
    for k,i in g.items():
        if not ok(i):continue
        for p in ['same','pool','block']+(['prior'] if i['start'] else []):
            fid=p+'-'+(i['source']+'-'+i['hardware']+'-'+i['active_cards'] if p=='block' else k)
            if fid in folds:continue
            cutoff=i['start'] if p=='prior' else ''
            a=[]
            for j,d in g.items():
                if d['source']!=i['source']:continue
                match=d['active_cards']==i['active_cards']
                why=('quality' if not ok(d) else 'gpu' if i['hardware']!=d['hardware'] else 'held' if (match if p=='block' else group[k]==group[j]) else
                     'cards' if p in ('same','prior') and not match else 'unknown_or_late_end' if p=='prior' and not (d['end'] and d['end']<cutoff) else 'within_pool')
                role={'within_pool':'train','held':'test'}.get(why,'exclude')
                a.append(dict(split_id=fid,protocol=p,group_id=group[j],source=i['source'],run_id=j,role=role,decision_at=cutoff,observed_end_at=d['end'],readable_at='',cutoff_basis='strict_record_end_upper_bound' if p=='prior' else 'internal_no_time_filter',seed='',membership_digest='',reason=why,clock='local_TZ_unknown' if d['end'] else 'relative'))
            h=digest(sorted((z['group_id'],z['role'],z['reason']) for z in a))
            for z in a:z['membership_digest']=h
            folds[fid]=a
    target=o/'audit/splits.csv'
    rows=[z for a in folds.values() for z in a]
    if target.exists():assert rows==read(target),'Split manifest differs from signed membership'
    else:put(target,rows)
    print('splits',len(folds),len(rows),hashlib.sha256(target.read_bytes()).hexdigest(),flush=True)
    return g,x,n,group,folds
def main():
    a=args();t=a.repo.resolve()/'Training';o=a.out.resolve()
    data=lock(t,o)
    if a.lock:return
    run(t,o,*data)
if __name__=='__main__' and '--lock' in sys.argv:main();sys.exit(0)

# Business vocabulary is public and fixed before the folds. Blank is unknown.
FIELDS={
 'gpu':('B0','型号','用户填写','GPU 型号'),
 'active_cards':('B0','卡','计划','单组运行卡数'),
 'business':('B1','类','用户填写','扩散 / 语言全参 / 语言高效微调'),
 'method':('B2','类','用户填写','全参、LoRA、QLoRA 或扩散'),
 'size_B':('B2','十亿','查表','明确型号名义规模首个数值 B，E、乘积及无值留空'),
 'model':('B2','型号','用户填写','完整型号，相同规模并不等同'),
 'precision':('B2','类型','用户填写','明确的训练精度，不以量化推断'),
 'batch':('B3','样本/步','用户填写','名义全局批量'),
 'microbatch':('B3','样本','用户填写','名义微批大小'),
 'accum':('B3','微批/步','用户填写','名义累积次数'),
 'seq_or_resolution':('B3','令牌或像素','用户填写','计划序列长度或分辨率'),
 'dp':('B3','路','用户填写','数据并行'),
 'tp':('B3','路','用户填写','张量并行'),
 'pp':('B3','路','用户填写','流水并行'),
 'save_rule':('B3','步','用户填写','名义保存间隔，未报不作关闭'),
 'eval_step':('B3','步','用户填写','可绑定的计划验证间隔'),
 'full_W':('CAL','W','历史估计','独立作业全窗均值，四卡域'),
 'body_W':('CAL','W','历史估计','独立作业仅去首谷后，四卡域'),
 'e_Wh':('CAL','Wh','历史估计','独立作业首谷四卡亏电'),
 'd_s':('CAL','s','历史估计','独立作业首谷有效时长'),
 'start':('CLOCK','原时标','假设','记录首点，非生产入场承诺'),
 'span_s':('POST','s','仅限评价','观测跨度'), 'valid_s':('POST','s','仅限评价','有效秒'),
 'readable_at':('CLOCK','时刻','历史估计','历史结果可读时刻'),
 'observed_end':('POST','原时标','仅限评价','观测末时刻，仅历史供体可筛前推'),
 'work_qty':('A','任务量','仅限评价','已完成训练工作量，保留接口'),
 'throughput':('A','任务量/s','仅限评价','实际吞吐，保留接口'),
 'quality_reached':('A','布尔','仅限评价','达到目标质量，保留接口')}
L2=[k for k,v in FIELDS.items() if v[0]=='B2']
L3=[k for k,v in FIELDS.items() if v[0]=='B3']
levels={'B0':[],'B1':['business'],'B2':['business']+L2,'B3':['business']+L2+L3}
for i,k in enumerate(L2+L3):
    levels['add_'+k]=['business',k]
    levels['seq_'+k]=['business']+(L2+L3)[:i+1]
def describe(t,o,g,x,n,group):
    m=idx(t/'step3/results/runs.csv')
    jobs=[]; fields=[]; data={}
    for k,r in g.items():
        z=m[k]
        assert z['quality']==r['quality'] and z['hardware']==r['hardware'] and z['cards']==r['active_cards']
        known=lambda f:float(r[f]) if r[f] else None
        b='diffusion' if r['task']=='SD' else ('language_full' if r['task']=='full' else 'language_peft')
        size=re.search(r'(?i)(?:^|[- ])(\d+(?:\.\d+)?)([bm])(?:$|-)',r['model'])
        size=str(float(size[1])*(.001 if size[2].lower()=='m' else 1.)) if size else ''
        ok=r['quality']!='PASS_LIMITED'
        d={f:r.get(f,'') for f in FIELDS}
        d.update(gpu=r['hardware'],business=b,method=r['method'].lower(),size_B=size,
             save_rule=r['save_rule'] if r['save_rule'].isnumeric() else '',
             full_W=known('per_card_full_W')*4 if ok else None, body_W=known('per_card_headless_W')*4 if ok else None,
             d_s=known('head_valley_s'),e_Wh=known('head_deficit_Wh4'),observed_end=r['end'])
        dt=float(z['sample_median_s']); raw='NVML+RAPL mask' if k in n else 'compact export only'
        jobs.append(dict(source=r['source'],run_id=k,group_id=group[k],quality=r['quality'],domain=z['domain'],gpu=r['hardware'],
                    active_cards=r['active_cards'],nodes=r['nodes'],business=b,method=r['method'],span_s=r['span_s'],valid_s=r['valid_s'],
                    dt_s=dt,refresh_s='',finest_supported_scale_s=dt,raw_available=raw,time_anchor='local_TZ_unknown' if k in n else 'relative',
                    exclusion='' if ok else r['limits'],evidence=r['evidence'],task=r['task'],gaps_s=z['gaps_s'],coverage=z['coverage'],
                    dt95_s=z['sample_p95_s'],refresh_status=z['native_refresh_s'],sampling_basis='median sampled support only',
                    id_basis='unique original job + session' if k in n else 'unique run + trace + W hash',
                    start_local=r['start'],end_local=r['end'],readable_at='',thin_dip_sampling_gate=int(ok and dt<=2.5),
                    **{f:d[f] for f in L2+L3 if f!='method'},head_observation=r['head_status']))
        if ok:data[k]=d
    for pop in [lambda r:(r['source'],'*','*','*'),lambda r:(r['source'],r['task'],'*','*'),lambda r:(r['source'],r['task'],r['hardware'],r['active_cards'])]:
        buckets=collections.defaultdict(list)
        for k in data:buckets[pop(g[k])].append(k)
        for (src,b,gpu,c),targets in buckets.items():
            for f,(tier,unit,role,meaning) in FIELDS.items():
                vals=[data[k][f] for k in targets if data[k][f] not in (None,'')]
                known_at={'CAL':'独立历史测量后，可读时点未证','CLOCK':'记录或外部给出','POST':'事后','A':'未绑定'}.get(tier,'若事前声明')
                use={'CAL':'仅训练折估计','CLOCK':'前推可用上界','POST':'不作目标输入','A':'不作目标输入'}.get(tier,'条件可用')
                fields.append(dict(source=src,field=f,tier=tier,unit=unit,role=role,known_at=known_at,definition=meaning,n_total=len(targets),n_known=len(vals),
                       provenance='Training/step3/revision/results/jobs.csv',use_allowed=use,fallback='无同型则弃算' if tier=='B0' else '跳过此条件' if tier in levels else '保留未知',
                       note='名义值不证明实际执行。历史出现不保证上线可用',task=b,gpu=gpu,cards=c,n_values=len(set(vals)),known_fraction=len(vals)/len(targets)))
    put(o/'results/jobs.csv',jobs);put(o/'results/fields.csv',fields)
    return data
HORIZON=168*3600
def estimate(pool,plan,fields,reg):
    # Candidate eligibility is fixed outside the model and keyed only by the frozen split.
    selected=list(pool);fallback=[];unused={};matched=[];trail=[]
    for f in fields:
        match=[j for j in selected if plan[f] and pool[j][f]==plan[f]]
        if not match:
            fallback.append(f+('=missing' if not plan[f] else '=empty'))
            trail.append(f+'=0')
        else:
            for j in selected:
                if j not in match:unused[j]=f
            matched.append(f);selected=match
            trail.append(f+'='+str(len(match)))
    out=dict(actual_keys='|'.join(matched),path='|'.join(trail),n=len(selected),ids=selected,excluded=unused,curve='mean',fallback='|'.join(fallback))
    if not selected:return dict(out,curve='abstain',full_W=None,body_W=None,d_s=None,e_Wh=None,weights=[],interpolation='no_support')
    cuts=sorted(set(int(pool[j]['active_cards']) for j in selected))
    c=int(plan['active_cards'])
    out['interpolation']='same_support' if c in cuts else 'interpolate' if min(cuts)<c<max(cuts) else 'extrapolate'
    def vec(f):return [pool[j][f] for j in selected]
    def mean(f):
        z=vec(f)
        return st.fmean(z) if None not in z else None
    w=[1/len(selected)]*len(selected)
    raw=mu=mean('full_W')
    if reg:
        if len(cuts)>1:
            # W4 = 4 Wcard, exact linear rescaling. Weights retained before bounding.
            z=[math.log2(float(v)) for v in vec('active_cards')]
            cx=st.fmean(z);xx=math.fsum((x-cx)**2 for x in z)
            w=[1/len(z)+(math.log2(c)-cx)*(x-cx)/xx for x in z]
            raw=math.fsum(a*b for a,b in zip(w,vec('full_W')))
            mu=max(min(raw,max(vec('full_W'))),min(vec('full_W')))
            out['curve']='log2_ols' if mu==raw else 'log2_ols_bounded'
        else:
            out['fallback']='|'.join(fallback+['cards=one_level'])
    return dict(out,full_W=mu,body_W=mean('body_W'),d_s=mean('d_s'),e_Wh=mean('e_Wh'),raw_fit_W=raw,
                weights=w,train_low_W=min(vec('full_W')),train_high_W=max(vec('full_W')))
def project(p,method):
    m=method;reason=p['fallback'];W=p['full_W'];d=drop=0.
    if W is None:return dict(branch='abstain',reason=reason,W=None,d=0,drop=0,plan_kWh4=None)
    if m in ('S','H'):
        if p['body_W'] is None: m='F';reason+='|no_body'
        else: W=p['body_W']
    if m=='S':
        e,D=p['e_Wh'],p['d_s']
        if e==0 and D==0: m='H';reason+='|no_head'
        elif e is None or D is None or D<=0 or not 0<=3600*e/D<=W:
            m='H';reason+='|head_missing_or_invalid'
        else:d,drop=D,3600*e/D
    return dict(branch=m+'_'+p['curve'],reason=reason.strip('|'),W=W,d=d,drop=drop,plan_kWh4=(W*HORIZON-min(d,HORIZON)*drop)/3.6e6)
def isolate(pool,plan,keys,reg,methods,cutoff):
    def once(history,query):
        # This is the only projection into the model interface.
        if cutoff:history={j:r for j,r in history.items() if r['observed_end'] and r['observed_end']<cutoff}
        p=estimate(history,{f:query[f] for f in ['gpu','active_cards']+keys},keys,reg)
        curves={m:project(p,m) for m in methods}
        return p,curves
    p,c=once(pool,plan)
    clean={f:plan[f] for f in ['gpu','active_cards']+keys}
    altered={**plan,**{k:'future-sentinel' for k in set(plan)-set(clean)},'power':-9,'mask':'none','phase':19,'valleys':0,'shape':'other','task':'other','end':'2099','source':'other'}
    if not keys:altered.update(method='other',business='other',model='other')
    a=digest([p,c]);b=digest(once(pool,clean));u=digest(once(pool,altered))
    future=digest(once({**pool,'future':{'observed_end':'2999-01-01'}},clean)) if cutoff else ''
    assert a==b==u and (not cutoff or future==a)
    return p,c,(a,b,u,future)


def predict(o,group,folds,data):
    pred=[];refs=[];cases=[];isol=[];registry=[];seen={};pmap={};keymap={}
    for fid,a in folds.items():
        src=a[0]['source'];prot=a[0]['protocol'];cutoff=a[0]['decision_at']
        hardware={data[z['run_id']]['gpu'] for z in a if z['role']!='exclude'}
        assert len(hardware)==1
        pool={z['run_id']:data[z['run_id']] for z in a if z['role']=='train'}
        for test in a:
            if test['role']!='test':continue
            k=test['run_id'];label=data[k]
            assert all(group[j]!=group[k] for j in pool)
            for level,keys in levels.items():
                primary=level.startswith('B')
                if not primary and prot!='same':continue
                for reg in ([False,True] if primary and prot in ('pool','block') else [False]):
                    methods=['R'] if reg else ['F','H','S'] if primary else ['F']
                    p,curves,hh=isolate(pool,label,keys,reg,methods,cutoff)
                    ident='-'.join([prot,k,level,methods[0]])
                    isol.append(dict(registry_id=ident,split_id=fid,n_predictions=len(methods),original=hh[0],deleted=hh[1],replaced=hh[2],future=hh[3],B0_swapped=int(not keys),status='PASS'))
                    if level=='B1' and prot=='same' and not reg:
                        cases.append(dict(run_id=k,**{f:p[f] for f in ['full_W','body_W','e_Wh','d_s']},donor_ids='|'.join(p['ids']),registry_id=ident,fallback=p['fallback']))
                    selkey=(fid,k,p['curve'],tuple(p['ids']),tuple(p['weights']),tuple(p['excluded'].items()))
                    if selkey not in seen:
                        seen[selkey]=ident
                        weights=dict(zip(p['ids'],p['weights']))
                        for j,r in pool.items():
                            refs.append(dict(prediction_id=ident,source=src,run_id=j,group_id=group[j],ended_at=r['observed_end'],readable_at='',eligible=int(j in weights),
                                reason='used' if j in weights else 'different_or_unknown_'+p['excluded'][j],fit_role='prebound coefficient' if reg and p['curve'].startswith('log2_ols') else 'mean',weight=weights.get(j,0),
                                evidence='Training/step3/revision/results/jobs.csv',split_id=fid,target_key=k))
                    link=seen[selkey]
                    registry.append(dict(registry_id=ident,donors_key=link,split_id=fid,target_key=k,tier=level,
                        **{name:p.get(name) for name in ('actual_keys','path','n','curve','fallback','interpolation','full_W','body_W','e_Wh','d_s','raw_fit_W','train_low_W','train_high_W')},
                        donor_ids='|'.join(p['ids']),observed_cutoff=cutoff,scope='fold',unit='W4, Wh4, s',universe_n=len(pool),
                        known_all=int(all(label[f] for f in keys)),matched_all=int(bool(pool) and not p['fallback'])))
                    for m,curve in curves.items():
                        id='-'.join([prot,k,level,m])
                        eligible=curve['W'] is not None
                        out=digest([p,curve,HORIZON])
                        ckey=(k,curve['W'],curve['d'],curve['drop'])
                        canonical=keymap.setdefault(ckey,id)
                        rec=dict(prediction_id=id,split_id=fid,target_key=k,protocol=prot,tier=level,requested_method=m,actual_branch=curve['branch'],fallback_reason=curve['reason'],
                           history_count=p['n'],registry_id=ident,plan_id='external_168h',scenario_id='entry_at_record_origin' if m=='S' else 'level_only',seed='',
                           phase_basis='record_zero_proxy' if m=='S' else 'none',eligible=int(eligible),abstain_reason='' if eligible else 'empty_historical_pool',
                           output_digest=out,donors_key=link,windows_key=canonical,level_W=curve['W'],initial_W=curve['W']-curve['drop'] if eligible else None,
                           startup_s=curve['d'],plan_s=HORIZON,plan_group_kWh=curve['plan_kWh4']*int(label['active_cards'])/4 if eligible else None,
                           interpolation=p['interpolation'],known_all=int(all(label[f] for f in keys)),matched_all=int(bool(pool) and not p['fallback']))
                        pred.append(rec);pmap[id]=rec
    assert len(pmap)==len(pred)
    for name,rows in [('audit/isolation',isol),('results/donors',refs),('results/predictions',pred),('results/fit/registry',registry),('results/fit/case_params',cases)]:
        put(o/(name+'.csv'),rows)
    print('generated predictions',len(pred),'unique curves',len(keymap),'donor rows',len(refs),flush=True)
    return pmap

def grid(x):
    def bins(scale,origin):
        if scale==0:left=np.array([0.]);right=np.array([x.end])
        else:
            left=np.arange(origin,x.end-1e-8,scale,dtype=float)
            right=np.minimum(left+scale,x.end)
        v,j=x.sums(left,right)
        tail=right-left<scale-1e-7
        z=np.ones(len(left))*60
        if scale:
            base=left[:,None]+np.arange(0,scale,60)
            sec,jj=x.sums(base,base+60)
            assert np.allclose(sec.sum(axis=1),v,atol=1e-7,rtol=0)
            assert np.allclose(jj.sum(axis=1),j,atol=1e-5,rtol=0)
            z=sec.min(axis=1)
        return left,right,v,j,tail,z
    for scale,origin in ((0,0),(60,0),(900,0),(900,30),(3600,0)):
        l,r,v,j,tail,mins=bins(scale,origin)
        keep=~tail & (mins>=57-1e-7)
        slices={'full' if not scale else 'shift30' if origin else 'primary':keep}
        if scale and not origin:slices['tail']=tail & (v>0)
        if scale==900 and not origin:slices['cov99']=~tail & (mins>=59.4-1e-7)
        yield scale,origin,l,r,v,j,tail,mins,slices
def compact(v):
    return '%.12g'%v if math.isfinite(v) else ''
def dist_power(av,w):
    o=np.argsort(av);z=w[o].cumsum()
    return av[o[np.searchsorted(z,z[-1]*np.array([.05,.5,.95]))]]
def compute_windows(x,id,k,domain,row,grids,writer):
    records=[]
    totals=[]
    n=x.n
    d=row['startup_s'];W=row['level_W'];delta=W-row['initial_W']
    clock='relative'
    atd=x.integ(d)[0]
    for scale,origin,l,r,v,j,tail,mins,slices in grids:
        s=x.sums(np.minimum(l,d),np.minimum(r,d))[0] if d else np.zeros_like(v)
        pred=W*v-delta*s
        if not origin:
            assert abs(sum(s)-atd)<1e-6
            assert abs(sum(pred)-(W*x.sec-delta*atd))<1e-4
        actual=np.divide(j,v,out=np.full_like(v,np.nan),where=v>1e-9)
        forecast=np.divide(pred,v,out=np.full_like(v,np.nan),where=v>1e-9)
        ae=np.abs(actual-forecast)
        Eact=j*n/3.6e6;Epred=pred*n/3.6e6
        dif=Epred-Eact
        ids=[f'{id}@{origin}/{scale}/{compact(b)}-{compact(e)}' for b,e in zip(l,r)]
        for i,name in enumerate(ids):
            tags='|'.join(sect for sect,ok in slices.items() if ok[i])
            reason='' if tags else 'missing' if v[i]<=0 else 'partial' if tail[i] else 'minute_below_95'
            writer.writerow([id,k,domain,clock,origin,scale,compact(l[i]),compact(r[i]),tags,compact(v[i]),int(bool(tags)),int(tail[i]),
                    compact(actual[i]),compact(forecast[i]),compact(Eact[i]) if v[i]>0 else '',compact(Epred[i]) if v[i]>0 else '',compact(ae[i]),compact(dif[i]) if v[i]>0 else '',
                    reason,name,compact(mins[i]) if scale else '',compact(s[i])])
        for sl,ok in slices.items():
            v0=v[ok].sum()
            item=dict(prediction_id=id,target_key=k,domain=domain,scale_s=scale,slice=sl,n_windows=int(ok.sum()),valid_s=v0,card_h=v0*n/900,
                 metric='MAE',value='',unit='W4',status='empty',limits='no_eligible_window',worst_window_id='',origin_s=origin)
            if ok.any():
                i=np.flatnonzero(ok)[np.argmax(ae[ok])]
                signed=dif[ok].sum()
                actualE=Eact[ok].sum()
                adjacent=ok[1:]&ok[:-1]
                ramps=lambda a:np.abs(np.diff(a)[adjacent])
                qa=dist_power(actual[ok],v[ok]);qb=dist_power(forecast[ok],v[ok])
                item.update(value=(ae[ok]*v[ok]).sum()/v0,status='ok',limits='relative_origin_export' if domain=='export4' else 'relative_origin_internal',
                       worst_window_id=ids[i],bias_W=signed*3.6e6/n/v0,worst_W=ae[i],signed_kWh=signed,abs_kWh=abs(signed),
                       sum_abs_kWh=np.abs(dif[ok]).sum(),actual_kWh=actualE,relative_pct=signed*100/actualE if actualE>1e-9 else '',
                       actual_peak_W=actual[ok].max(),predicted_peak_W=forecast[ok].max(),peak_error_W=abs(actual[ok].max()-forecast[ok].max()),
                       actual_ramp_W=ramps(actual).max() if adjacent.any() else '',predicted_ramp_W=ramps(forecast).max() if adjacent.any() else '',
                       ramp_error_W=abs(ramps(actual).max()-ramps(forecast).max()) if adjacent.any() else '',
                       q05_error_W=abs(qa[0]-qb[0]),q50_error_W=abs(qa[1]-qb[1]),q95_error_W=abs(qa[2]-qb[2]))
            records.append(item)
    return records
WH='prediction_id,target_key,domain,clock,origin_s,scale_s,start_s,end_s,slice,valid_s,eligible,tail,actual_W,predicted_W,actual_kWh,predicted_kWh,abs_error_W,signed_error_kWh,reason,window_id,min_minute_s,head_overlap_s'.split(',')
def evaluate(t,o,g,pmap):
    sys.path.insert(0,str(t/'step3/revision/src'))
    import raw
    scores=[];byrun=collections.defaultdict(list)
    for id,r in pmap.items():byrun[r['target_key']].append(id)
    for source in ('S01','X04'):
        path=o/f'results/fit/windows_{source}.csv.gz'
        with path.open('wb') as f,gzip.GzipFile(filename='',mode='wb',fileobj=f,compresslevel=3,mtime=0) as gz,io.TextIOWrapper(gz,encoding='utf-8-sig',newline='') as stream:
            writer=csv.writer(stream,lineterminator='\n'); writer.writerow(WH)
            for k,ids in byrun.items():
                if g[k]['source']!=source:continue
                x=raw.load(o,k,t.parent);assert x.end<HORIZON and x.n*4==int(g[k]['active_cards'])
                domain='node4_mean' if source=='S01' else 'export4'
                grids=list(grid(x));cache={}
                for id in ids:
                    row=pmap[id];akey=row['windows_key']
                    if not row['eligible']:
                        scores.extend(dict(prediction_id=id,target_key=k,domain=domain,scale_s=sc,slice=sect,n_windows=0,valid_s=0,card_h=0,
                            metric='MAE',value='',unit='W4',status='abstain',limits=row['abstain_reason'],origin_s=org,worst_window_id='') for sc,org,*_,ss in grids for sect in ss)
                        continue
                    if akey not in cache:cache[akey]=compute_windows(x,akey,k,domain,row,grids,writer)
                    scores.extend(dict(rec,prediction_id=id) for rec in cache[akey])
    head=list(next(z for z in scores if z['status']=='ok'))
    put(o/'results/scores.csv',scores,head)
    # Plain CSV for quick review of all primary quarter-hour windows (other scales in gzip partitions).
    with (o/'results/windows.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f,lineterminator='\n');writer.writerow(WH)
        for source in ('S01','X04'):
            with gzip.open(o/f'results/fit/windows_{source}.csv.gz','rt',encoding='utf-8-sig',newline='') as stream:
                for z in csv.reader(stream):
                    if z[5]=='900' and z[4]=='0':writer.writerow(z)
    print('scores',len(scores),flush=True)
    return scores

def bygroup(g,data):
    a=collections.defaultdict(list)
    for k in data:
        r=g[k];s,b,h,c=r['source'],r['task'],r['hardware'],r['active_cards']
        for key in [(s,b,h,c),(s,b,'*','*'),(s,'*','*','*')]:a[key].append(k)
        if s=='S01' and int(c)>4:
            a[s,b,h,'8-64'].append(k)
            a[s,'*',h,'8-64'].append(k)
    return a
def mx(rows,name):
    return max((r[name] for r in rows if r.get(name,'')!=''),default='')
def mean(rows,name):
    q=[r[name] for r in rows if r.get(name,'')!='']
    return st.fmean(q) if q else ''
def weighted(rows,name):
    q=[(r[name],r['card_h']) for r in rows if r.get(name,'')!='']
    return math.fsum(x*w for x,w in q)/math.fsum(w for x,w in q) if q else ''
def quant(v,p):
    if not v:return ''
    r=sorted(v);z=(len(r)-1)*p;i=int(z)
    return r[i]+(r[min(i+1,len(r)-1)]-r[i])*(z-i)
def summarize(o,g,data,pmap,scores):
    folders=bygroup(g,data)
    table={(r['prediction_id'],r['scale_s'],r['slice']):r for r in scores}
    signals=[(0,'full'),(60,'primary'),(900,'primary'),(900,'tail'),(900,'cov99'),(900,'shift30'),(3600,'primary')]
    def find(proto,tier,m,k):
        return '-'.join([proto,k,tier,m])
    def material(arm,ids,sc,sl):
        p={k:pmap[find(*arm,k)] for k in ids}
        z={k:table[r['prediction_id'],sc,sl] for k,r in p.items()}
        valid={k:r for k,r in z.items() if r['status']=='ok'}
        n=sum(r['eligible'] for r in p.values())
        fail=sum(bool(r['fallback_reason']) for r in p.values() if r['eligible'])
        return p,valid,n,fail
    coverage=[];comparisons=[];details=[];thresholds=[]
    for (src,task,gpu,card),ids in folders.items():
        base=dict(source=src,business=task,gpu=gpu,cards=card,domain='node4_mean' if src=='S01' else 'export4',n_total=len(ids))
        for sc,sl in signals:
            memo={}
            for prot in ['same','pool','block']+(['prior'] if src=='S01' else []):
                for tier in ['B0','B1','B2','B3']:
                    for m in (['F','H','S','R'] if prot in ('pool','block') else ['F','H','S']):
                        arm=(prot,tier,m)
                        p,v,n,fail=material(arm,ids,sc,sl);memo[arm]=p,v,n,fail
                        good=list(v.values());mm=mx(good,'worst_W')
                        worst=next((r['worst_window_id'] for r in good if r['worst_W']==mm),'')
                        covered=[v[k] for k in v if p[k]['matched_all']]
                        row=dict(**base,protocol=prot,tier=tier,method=m,scale_s=sc,slice=sl,n_reference=n,n_fallback=fail,n_abstain=len(p)-n,
                            n_config_known=sum(z['known_all'] for z in p.values()),n_config_match=sum(z['matched_all'] for z in p.values()),
                            n_scored=len(v),n_scored_match=len(covered),n_input_known_scored=sum(p[k]['known_all'] for k in v),known_mae_W=mean([v[k] for k in v if p[k]['known_all']],'value'),mae_W=mean(good,'value'),matched_mae_W=mean(covered,'value'),card_h_mae_W=weighted(good,'value'),
                            bias_W=mean(good,'bias_W'),max_W=mm,worst_window_id=worst,abs_kWh=mean(good,'abs_kWh'),signed_kWh=mean(good,'signed_kWh'),
                            peak_abs_W=mean(good,'peak_error_W'),ramp_abs_W=mean(good,'ramp_error_W'),n_windows=sum(r['n_windows'] for r in good),card_h=sum(r['card_h'] for r in good),
                            n_interpolate=sum(r['interpolation']=='interpolate' for r in p.values()),n_extrapolate=sum(r['interpolation']=='extrapolate' for r in p.values()))
                        coverage.append(row)
                        if prot in ('same','prior') and (sc,sl) in [(60,'primary'),(900,'primary')]:
                            thresholds.append(dict(**row,**{'all_windows_within_'+str(T)+'W':sum(r['worst_W']<=T for r in good) for T in [10,50,100,200]}))
            def pair(a,b,name,metric='value',keep=False):
                pa,va,na,fa=memo[a]
                pb,vb,nb,fb=memo[b]
                keys=[k for k in va if k in vb and va[k][metric]!='' and vb[k][metric]!='']
                sign=1e-9 if metric=='abs_kWh' else 1e-5
                gain={k:va[k][metric]-vb[k][metric] for k in keys}
                x=list(gain.values())
                worst=min(gain,key=gain.get) if x else ''
                cand=[vb[k] for k in keys]
                ref=[va[k] for k in keys]
                avail=[k for k in keys if pb[k]['matched_all']]
                row=dict(comparison_id='F%06d'%(len(comparisons)+1),protocol=b[0],tier=b[1],reference='.'.join(a),candidate='.'.join(b),
                    **base,scale_s=sc,slice=sl,metric='MAE' if metric=='value' else metric,unit='kWh_group' if metric=='abs_kWh' else 'W4',
                    n_eligible=nb,n_common=len(keys),n_fallback=fb,n_abstain=len(ids)-nb,wins=sum(v>sign for v in x),ties=sum(abs(v)<=sign for v in x),
                    losses=sum(v< -sign for v in x),mean_gain=st.fmean(x) if x else '',median_gain=quant(x,.5),q25_gain=quant(x,.25),q75_gain=quant(x,.75),
                    worst_case=worst,evidence='results/scores.csv',comparison=name,n_baseline=na,n_reference_scored=len(va),n_candidate_scored=len(vb),
                    n_new=len(vb.keys()-va.keys()),n_lost=len(va.keys()-vb.keys()),n_matched=len(avail),matched_gain=st.fmean(gain[k] for k in avail) if avail else '',
                    n_input_known=sum(q['known_all'] for q in pb.values()),n_known_common=sum(pb[k]['known_all'] for k in keys),known_gain=mean([dict(delta=gain[k]) for k in keys if pb[k]['known_all']],'delta'),
                    mean_reference=mean(ref,metric),mean_candidate=mean(cand,metric),max_reference=mx(ref,metric),max_candidate=mx(cand,metric),
                    card_h_gain=weighted(ref,metric)-weighted(cand,metric) if keys else '',worst_gain=min(x) if x else '',
                    n_common_windows=sum(v['n_windows'] for v in cand),worst_window_id=vb[worst]['worst_window_id'] if worst else '')
                if keep:details.append(row)
                else:comparisons.append(row)
            metrics=['value']
            if not sc:metrics+=['abs_kWh']
            if sc in (60,900) and sl=='primary':metrics+=['worst_W']
            for metric in metrics:
                for prot in ['same','pool','block']+(['prior'] if src=='S01' else []):
                    for i,level in enumerate(('B0','B1','B2','B3')):
                        arm=(prot,level)
                        for a,b in [('F','H'),('H','S'),('F','S')]:
                            pair(arm+(a,),arm+(b,),'expression',metric)
                        if i:
                            for m in ['F','H','S']:pair((prot,f'B{i-1}',m),arm+(m,),'tier',metric)
                        if prot in ('pool','block'):
                            pair(arm+('F',),arm+('R',),'card_ablation',metric)
                            for m in ['F','H','S']:pair(('same',level,m),arm+(m,),'history',metric)
                        if prot=='block':
                            for m in ['F','H','S']:pair(('pool',level,m),arm+(m,),'remove_scale',metric)
            if (sc,sl) in [(900,'primary'),(0,'full')]:
                last=('same','B1','F')
                for field in L2+L3:
                    for kind in ['add_','seq_']:
                        now=('same',kind+field,'F')
                        memo[now]=material(now,ids,sc,sl)
                        pair(last if kind=='seq_' else ('same','B1','F'),now,kind+field,'value' if sc else 'abs_kWh',True)
                        details[-1]['comparison_id']='I%05d'%len(details)
                        if kind=='seq_':last=now
    put(o/'results/fit/coverage.csv',coverage);put(o/'results/fit/thresholds.csv',thresholds)
    put(o/'results/fit/field_effects.csv',details);put(o/'results/comparisons.csv',comparisons)
    print('comparisons',len(comparisons),'field_effects',len(details),flush=True)
    return coverage,comparisons
def run(t,o,g,x,n,group,folds):
    data=describe(t,o,g,x,n,group)
    pmap=predict(o,group,folds,data)
    scores=evaluate(t,o,g,pmap)
    coverage,delta=summarize(o,g,data,pmap,scores)
    plot(o,g,data,pmap,scores,delta,coverage)
# End of assessment functions.

def plot(o,g,data,pmap,scores,delta,coverage):
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt,font_manager
    font=Path('C:/Windows/Fonts/msyh.ttc')
    if font.exists():
        font_manager.fontManager.addfont(str(font))
        plt.rcParams['font.family']=font_manager.FontProperties(fname=str(font)).get_name()
    plt.rcParams.update({'axes.spines.right':False,'axes.spines.top':False,'axes.edgecolor':'#b8c6ce',
                         'font.size':10,'axes.unicode_minus':False,'text.color':'#172e45','axes.labelcolor':'#2b4050','axes.titleweight':'bold'})
    figs=o/'figures';figs.mkdir(exist_ok=True)
    def save(fig,name):
        fig.savefig(figs/name,dpi=155,facecolor='white');plt.close(fig)
    sc={(r['prediction_id'],r['scale_s'],r['slice']):r for r in scores}
    def get(key,arm,scale=900):
        return sc[arm[0]+'-'+key+'-'+arm[1]+'-'+arm[2],scale,'primary' if scale else 'full']
    choices=[];scale=[]
    cs={(r['source'],r['business'],r['gpu'],r['cards'],r['tier'],r['method'],r['scale_s']):r for r in coverage
        if r['protocol']=='same' and r['slice'] in ('primary','full') and r['cards'] not in ('*','8-64')}
    for (source,task,gpu,c,tier,m,w),base in cs.items():
        if m!='F':continue
        h=cs[source,task,gpu,c,tier,'H',w];s=cs[source,task,gpu,c,tier,'S',w]
        zero=cs[source,task,gpu,c,'B0','F',w]
        diff=lambda a,b,x:a[x]-b[x] if a[x]!='' and b[x]!='' else ''
        desc='无共同合格窗，保留情景' if not base['n_scored'] else (
              '同型号分档情景，业务未知并列多个水平' if tier=='B0' else
              ('明确起点用 B1/S。持续在运用 H 作代表。另给 F' if w in (60,900) else '整窗均值 F 与入场 S 并列，外给时域') if task=='LoRA' else
              '分档 F，在运 H，入场 S 仅敏感性' if task=='SD' else
              'F 常值情景，导出首项 S 不作真实入场。B1 仅作业务条件' if tier=='B1' else
              '优先询问方法，B2/F 作条件参照，B3/F 并列，S 仅导出起点')
        scope={'B0':'硬件和分组卡数，外指定计量目标','B1':'增加业务','B2':'增加方式、名义规模、型号与精度','B3':'再加批量、累计、形状、并行和活动计划'}[tier]
        choices.append(dict(source=source,task=task,gpu=gpu,cards=c,tier=tier,scale_s=w,domain=base['domain'],
             n_total=base['n_total'],n_scored=base['n_scored'],n_known=base['n_config_known'],n_layer_matched=base['n_config_match'],
             n_fallback=base['n_fallback'],n_abstain=base['n_abstain'],first_inputs=scope,simplest='F',alternative='H/S',guidance=desc,
             fallback_rule='无同型号同档弃算，缺字段或无匹配跳过，主体缺回F，首项不合法回H',
             b0_F_W=zero['mae_W'],F_W=base['mae_W'],H_W=h['mae_W'],S_W=s['mae_W'],
             gain_B0F_to_F_W=diff(zero,base,'mae_W'),gain_F_to_S_W=diff(base,s,'mae_W'),gain_H_to_S_W=diff(h,s,'mae_W'),
             F_abs_kWh=base['abs_kWh'],S_abs_kWh=s['abs_kWh'],F_worst_W=base['max_W'],S_worst_W=s['max_W'],
             F_worst_window=base['worst_window_id'],S_worst_window=s['worst_window_id'],evidence='results/fit/coverage.csv'))
    put(o/'results/fit/choices.csv',choices)
    for k in data:
        if g[k]['source']!='S01':continue
        for tier in ('B0','B1','B2','B3'):
            for protocol in ('pool','block'):
                for w in (0,60,900,3600):
                    u=get(k,(protocol,tier,'F'),w);v=get(k,(protocol,tier,'R'),w)
                    if u['status']=='ok':
                        pr=pmap[v['prediction_id']]
                        scale.append(dict(run_id=k,task=g[k]['task'],cards=g[k]['active_cards'],protocol=protocol,tier=tier,scale_s=w,
                              support=pr['interpolation'],method=pr['actual_branch'],n_history=pr['history_count'],F_W=u['value'],R_W=v['value'],
                              gain_W=u['value']-v['value'],card_h=u['card_h'],F_abs_kWh=u['abs_kWh'],R_abs_kWh=v['abs_kWh'],
                              F_id=u['prediction_id'],R_id=v['prediction_id']))
    put(o/'results/fit/card_pairs.csv',scale)
    cohorts=collections.defaultdict(list)
    for r in scale:cohorts[r['task'],r['tier'],r['protocol'],r['scale_s'],r['support']].append(r)
    sums=[]
    for (task,tier,protocol,w,support),a in cohorts.items():
        sums.append(dict(task=task,tier=tier,protocol=protocol,scale_s=w,support=support,n=len(a),F_W=mean(a,'F_W'),R_W=mean(a,'R_W'),
                        gain_W=mean(a,'gain_W'),weighted_gain_W=weighted(a,'gain_W'),median_gain_W=st.median(r['gain_W'] for r in a),
                        bound_count=sum(r['method'].endswith('bounded') for r in a),worst_gain_W=min(r['gain_W'] for r in a),
                        worst_run=min(a,key=lambda r:r['gain_W'])['run_id']))
    put(o/'results/fit/card_summary.csv',sums)
    # Contrasting calibration domains are separately chosen by the external meter. No task gating.
    ambiguity=[]
    for q in (4,8,16,32,64):
        for src in ('S01','X04'):
            for gpu in sorted(set(g[k]['hardware'] for k in data)):
                hist=[k for k in data if g[k]['hardware']==gpu and g[k]['source']==src and int(data[k]['active_cards'])==q]
                if not hist:continue
                for category in ['*']+sorted(set(data[k]['business'] for k in hist)):
                    keys=[k for k in hist if category in ('*',data[k]['business'])]
                    v=[data[k]['full_W']/4 for k in keys]
                    ambiguity.append(dict(source=src,domain='node4_mean' if src=='S01' else 'export4',gpu=gpu,cards=q,business=category,n=len(v),
                         history_min_W_card=min(v),history_mean_W_card=st.fmean(v),history_max_W_card=max(v),groups='|'.join(keys),
                         role='全部历史分布，非验证或未来概率'))
    put(o/'results/fit/levels.csv',ambiguity)
    colors=['#556c83','#127c72','#be602f','#62499b']
    fig,ax=plt.subplots(1,2,figsize=(13.6,5.7));fig.subplots_adjust(top=.76,bottom=.20,wspace=.27)
    fig.text(.075,.918,'业务信息在已知入场与未知入场时的价值不同',fontsize=17,fontweight='bold')
    fig.text(.075,.85,'同型号同档整作业留一  ·  合格刻钟作业等权 MAE  ·  左右两图的计量域不同',fontsize=11,color='#506777')
    for a,source,labels,ticks,meth,tiers in [
        (ax[0],'S01',['LoRA','SD'],['LoRA · 21','扩散 · 25'],['F','F','S','S'],['B0','B1','B0','B1']),
        (ax[1],'X04',['full','lora','qlora'],['全参 · 34','LoRA · 41','QLoRA · 47'],['F']*4,['B0','B1','B2','B3'])]:
        a.set_axisbelow(True);a.grid(axis='y',alpha=.25)
        for i,(m,tier) in enumerate(zip(meth,tiers)):
            vals=[st.fmean(get(k,('same',tier,m))['value'] for k in data if g[k]['source']==source and g[k]['task']==task) for task in labels]
            rect=a.bar(np.arange(len(labels))+(i-1.5)*.206,vals,width=.188,label=tier+' '+m,color=colors[i])
            a.bar_label(rect,fmt='%.0f',padding=2,fontsize=8.5)
        a.set_xticks(np.arange(len(labels)),ticks);a.set_ylim(0,295 if source=='S01' else 220)
        a.set_title('S01 · 每节点平均四卡（W）' if source=='S01' else 'X04 · 导出四卡合计（W）',loc='left',pad=10)
        a.legend(loc='upper center',bbox_to_anchor=(.5,-.10),ncol=4,frameon=False,fontsize=9)
    fig.text(.075,.025,'F 为历史全窗常值，S 为去首主体加一次启动。B2、B3 可跳过缺失或无匹配字段，结果含回退。',fontsize=9,color='#506777')
    save(fig,'fit_levels.png')
    fig,ax=plt.subplots(1,2,figsize=(13.6,7.5));fig.subplots_adjust(top=.82,bottom=.14,wspace=.36,left=.125,right=.93)
    fig.text(.06,.926,'已结束记录作为历史上限，启动修正的收益随业务反转',fontsize=17,fontweight='bold')
    fig.text(.06,.865,'同业务、同硬件、同档支持  ·  每行一次记录  ·  主刻钟 MAE（每节点平均四卡 W），越小越好',fontsize=10.5,color='#506777')
    for a,task in zip(ax,('LoRA','SD')):
        ids=[k for k in data if g[k]['task']==task and pmap[f'prior-{k}-B1-F']['matched_all']]
        ids=sorted(ids,key=lambda k:(int(g[k]['active_cards']),k))
        for i,k in enumerate(ids):
            v=[get(k,('prior','B1',m))['value'] for m in 'HS']
            a.plot(v,[i,i],lw=1.8,color='#afbec5',zorder=1)
            for j,s in enumerate(v):
                a.scatter(s,i,s=45,color=colors[0] if not j else colors[1] if s<v[0] else colors[2],zorder=2)
        a.set_yticks(range(len(ids)),[k+' · '+g[k]['active_cards']+'卡' for k in ids],fontsize=8.3)
        a.invert_yaxis();a.set_xlim(0,490);a.grid(axis='x',alpha=.25);a.set_title(('LoRA · 11 / 21' if task=='LoRA' else '扩散 · 11 / 25'),loc='left',pad=13)
    fig.text(.06,.055,'灰蓝为仅去首主体。绿色为启动修正后改善，橙色为恶化。扩散 32 卡 4 次共用 N10742992，记录已结束并不证明结果当时可读。',fontsize=10,color='#506777')
    save(fig,'fit_prior.png')
if __name__=='__main__':main()
