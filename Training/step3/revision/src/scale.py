"""R03/R07 offline checks. Run scale.py, then tests/scale.py. No training."""
from pathlib import Path
import argparse,os,sys,hashlib,csv,math,statistics as st,datetime as dt
from collections import defaultdict,Counter
from itertools import product
from types import SimpleNamespace
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import numpy as np
def parse():
    ap=argparse.ArgumentParser()
    ap.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[4])
    ap.add_argument('--out',type=Path,default=Path(__file__).resolve().parents[1])
    ap.add_argument('--part',choices=['all','03','07'],default='all')
    return ap.parse_args()
def setup(a):
    global R,O,S,U,H,C,W,K
    R=a.repo.resolve()
    O=a.out.resolve()
    S=R/'Training/step3'
    U=S.parent/'step2'
    H=S.parent/'step1'
    C=O/'results/scale'
    W=O/'figures'
    K=O/'.runtime/scale'
    for p in (C,W,K,O/'reports',O/'audit'):p.mkdir(exist_ok=True,parents=True)
    sys.path.insert(0,str(S/'src'))
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as fp:return list(csv.DictReader(fp))
def byid(p):
    a=read(p)
    rows={q['run_id']:q for q in a}
    assert len(rows)==len(a)
    return rows
def emit(name,rows):
    file=C/(name+'.csv') if '/' not in name else O/(name+'.csv')
    assert rows
    cols=list(dict.fromkeys(k for r in rows for k in r))
    with file.open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,cols,lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k:(format(v,'.17g') if math.isfinite(v) else '') if isinstance(v,(float,np.floating)) else v for k,v in row.items()})
def group(rows,fun):
    d=defaultdict(list)
    for r in rows:d[fun(r)].append(r)
    return d
def items(rows,key):return [float(r[key]) for r in rows if r.get(key) not in (None,'')]
def avg(rows,key):
    v=items(rows,key)
    return st.mean(v) if v else None
def quart(x,p):return float(np.quantile(x,p)) if len(x) else None
def iqr(x):return quart(x,.75)-quart(x,.25) if len(x) else None
def summ(x):
    return {'n':len(x),'mean':st.mean(x),'median':st.median(x),'min':min(x),'max':max(x),'q25':quart(x,.25),'q75':quart(x,.75),'sd':st.stdev(x) if len(x)>1 else None}
def f(r,k):return float(r[k])
def median(x):return st.median(x) if x else None
def js(ss):return '|'.join(map(str,ss))
def normal(v):return None if str(v).strip().lower() in ('unknown','not reported','no','未知','') else v
def number(v):return int(v) if normal(v) is not None else None
def textfile(p,body):p.write_text(body.strip()+'\n',encoding='utf-8',newline='\n')
def rawdata(record):
    import traces
    if (O/'.runtime/mesh'/(record['run_id']+'.npz')).is_file():
        import raw
        return raw.load(O,record['run_id'],R)
    streams=traces.rawdata(record,R)
    return traces.Trace(record,streams,max(s[0][-1] for s in streams))
def intersect(x,intervals):
    """Keep the original clock. Integrate only eligible segments, without filling gaps."""
    length=energy=peak=0.
    for a,b in intervals:
        if b<=a:continue
        i=slice(max(0,x.e.searchsorted(a,'right')-1),x.e.searchsorted(b))
        left=np.maximum(x.e[:-1][i],a)
        right=np.minimum(x.e[1:][i],b)
        ok=(left<right)&x.ok[i]
        if not ok.any():continue
        v1=x.p[i]+(left-x.mid[i])*x.slope[i]
        v2=x.p[i]+(right-x.mid[i])*x.slope[i]
        length+=float((right-left)[ok].sum())
        energy+=float((((v1+v2)/2)*(right-left))[ok].sum())
        peak=max(peak,float(np.maximum(v1[ok],v2[ok]).max()))
    return length,energy,peak if length else None
def complement(blocks,end):
    prev=0.
    for a,b in blocks:
        assert b>=a>=prev-1e-7
        if a>prev:yield prev,a
        prev=b
    if prev<end:yield prev,end
def run03():
    import traces
    runs=byid(S/'results/runs.csv')
    nmap=byid(H/'nlr/runs.csv')
    settings=byid(S/'results/cost/x04_match.csv')
    ext=byid(S/'results/mech/x04_semantics.csv')
    reference={r['config_id']:r for r in read(S/'results/mech/s01_scale.csv')}
    d=group(read(S/'results/dips.csv'),lambda v:v['run_id'])
    local={r['run_id']:r for r in read(S/'results/parameters.csv') if r['protocol']=='A' and r['method']=='M2L'}
    records=[dict(run_id=k) for k in runs] if all((O/'.runtime/mesh'/(k+'.npz')).exists() for k,r in runs.items() if r['quality']!='PASS_LIMITED') else traces.catalogue(R)
    jobs=[];data=[]
    for rec in sorted(records,key=lambda r:r['run_id']):
        k=rec['run_id'];r=runs[k]
        gpu=int(r['cards'])
        n=gpu//4 if k in nmap else 1
        full=r['quality']!='PASS_LIMITED'
        nlr=k in nmap
        if nlr:
            b=nmap[k]
            assert int(b['gpus_active'])==gpu and gpu==4*int(b['num_nodes'])
            lora=r['task']=='LoRA'
            batch=number(b['global_batch'])
            if batch:assert batch==int(b['microbatch'])*int(b['grad_accum'])*int(b['dp'])
            target='MLPerf v4.0 质量目标，逐作业达标未证' if lora else 'v4.0 参考 FID≤90 且 CLIP≥0.15，逐作业达标未证'
            extras=dict(model=b['model_id'],method=b['training_method'],dataset=b['dataset_id'],node_basis='每节点4卡',microbatch=normal(b['microbatch']),accum=normal(b['grad_accum']),tp=normal(b['tp']),pp=normal(b['pp']),seq_or_resolution=None,
                eval_rule='论文48步与48样本冲突，未绑日志' if lora else '论文50样本与同一步数冲突，未绑日志',save_rule='未取得',paper_eval_mean=reference[b['config_id']]['paper_eval_mean'],
                paper_runtime_s=reference[b['config_id']]['paper_runtime_s'],start=b['local_start'],end=b['local_end'],platform=b['cluster_id'],shape_hint='长度未绑定' if lora else '实际分辨率未绑定')
            item=dict(run_id=k,source='S01',task=r['task'],hardware=b['gpu_sku'],nodes=n,active_cards=gpu,work_unit='有效训练令牌或样本' if lora else '训练图像',work_qty=None,quality_target=target,batch=batch,dp=normal(b['dp']),precision=None,match_class='同一基准目标，工作量及实际达标未知')
        else:
            b=settings[k]
            item=dict(run_id=k,source='X04',task=r['task'],hardware=b['sku'],nodes=None,active_cards=gpu,work_unit='有效训练令牌或样本',work_qty=None,quality_target='未核',batch=normal(b['derived_gb']),dp=normal(b['dp']),precision=normal(b['prec']),match_class='工作量与完整起止未知')
            extras=dict(model=b['model'],method=b['method'],dataset=None,node_basis='仅四卡导出，主机数不推定',microbatch=b['mb'],accum=b['acc'],tp=normal(b['tp']),pp=normal(b['pp']),seq_or_resolution=normal(b['seq']),
                eval_rule='无执行时标',save_rule=b['save'] or '未报',paper_eval_mean=None,paper_runtime_s=None,start=None,end=None,platform='导出',shape_hint=ext[k]['meaning'])
        item.update(span_s=f(r,'span_s'),valid_s=f(r,'valid_s'),active_s=None,train_s=None,resource_s=None,per_card_body_W=None,group_mean_W=f(r,'group_W'),group_peak_W=f(r,'peak_W')*n,group_kWh=f(r,'group_kWh'),
            evidence='Training/step3/results/runs.csv | '+('Training/step1/nlr/runs.csv' if nlr else 'Training/step3/results/cost/x04_match.csv'),
            **extras,quality=r['quality'],quality_reached=None,throughput=None,successful_updates=None,eval_qty=None,init_s=None,save_s=None,eval_s=None,goal_time_s=None,independent_Q=False,scaling_metrics=None,
            limits='无绑定日志，留空者未知，额外活动并集不可分' if full else '受限单列，仅既有导出覆盖，未参与主体或参考比较')
        if not full:
            jobs.append(item)
            continue
        x=rawdata(rec)
        assert x.n==n
        # Use the original detected valleys. No new threshold selection.
        def clip(l,h):
            return [(max(l,f(z,'start_s')),min(h,f(z,'end_s'))) for z in d[k] if f(z,'end_s')>l and f(z,'start_s')<h]
        head=clip(0,min(x.end,300.))
        tail=clip(max(300.,x.end-60),x.end)
        for name,blocks in [('full',[]),('head',head),('both',head+tail)]:
            sec,energy,peak=intersect(x,complement(blocks,x.end))
            assert sec>0
            row=dict(run_id=k,source=r['source'],task=r['task'],hardware=r['hardware'],active_cards=gpu,scope=name,span_s=x.end,valid_s=sec,missing_s=x.end-x.sec,
                omitted_s=x.sec-sec,per_card_W=energy/sec/4,per_card_peak_share_W=peak/4,domain_W=energy/sec,
                group_W=energy/sec*n,group_peak_W=peak*n,group_kWh=energy*n/3600000,valid_GPU_h=gpu*sec/3600,
                T_local_A_s=normal(local[k]['T_s']),domain=r['domain'],config_key=r['config_key'],basis='有效线性片段两端极值，按卡计算均摊')
            data.append(row)
            if name=='full':
                item.update(group_mean_W=row['group_W'],group_peak_W=row['group_peak_W'],group_kWh=row['group_kWh'],per_card_full_W=row['per_card_W'])
            if name=='head':
                hs,he,hp=intersect(x,head)
                item.update(per_card_headless_W=row['per_card_W'],head_valley_s=hs,head_deficit_Wh4=(hs*row['domain_W']-he)/3600,head_status='观测到合格首谷' if hs else '有效段内无合格谷')
            if name=='both':
                item.update(per_card_body_W=row['per_card_W'],body_support_s=sec,body_group_kWh=row['group_kWh'])
        jobs.append(item)
    assert len(jobs)==len(runs)
    emit('results/jobs',jobs)
    emit('levels',data)
    strata=[]
    for (src,t,h,g,w),z in sorted(group(data,lambda v:tuple(v[k] for k in ('source','task','hardware','active_cards','scope'))).items()):
        for metric in ('span_s','valid_s','valid_GPU_h','per_card_W','group_W','group_peak_W','group_kWh'):
            strata.append(dict(source=src,task=t,hardware=h,active_cards=g,scope=w,metric=metric,**summ(items(z,metric)),runs=js(q['run_id'] for q in z),basis='作业等权，分位数线性插值'))
    emit('summary',strata)
    rhythms=[]
    for (task,g,rule),z in sorted(group([q for q in data if q['task']=='SD' and q['scope']=='both'],
        lambda q:(q['task'],q['active_cards'],'未达链长' if q['T_local_A_s'] is None else '12–14s' if 12<=f(q,'T_local_A_s')<=14 else '18–22s' if 18<=f(q,'T_local_A_s')<=22 else '其余')).items()):
        rhythms.append(dict(task=task,active_cards=g,T_range=rule,**summ(items(z,'per_card_W')),runs=js(q['run_id'] for q in z),basis='原 M2L 全窗最长链分层，阈值仅探索，禁入 C'))
    emit('rhythm_context',rhythms)
    changes=[]
    for task in ('LoRA','SD'):
        panel=group([q for q in data if q['source']=='S01' and q['task']==task and q['scope']=='full'],lambda q:q['active_cards'])
        for a,b in product(sorted(panel),repeat=2):
            if b<=a:continue
            left,right=panel[a],panel[b]
            # E group = N * (Pbar*tbar + cov_population(P,t)) / 3.6e6
            def ratios(z):
                u=avg(z,'per_card_W');t=avg(z,'valid_s')
                return st.mean((r['per_card_W']-u)*(r['valid_s']-t) for r in z)/(u*t)+1
            power=avg(right,'per_card_W')/avg(left,'per_card_W')
            time=avg(right,'valid_s')/avg(left,'valid_s')
            corr=ratios(right)/ratios(left)
            changes.append(dict(task=task,from_cards=a,to_cards=b,left_n=len(left),right_n=len(right),N_ratio=b/a,
                mean_per_card_ratio=power,mean_valid_s_ratio=time,mean_span_ratio=avg(right,'span_s')/avg(left,'span_s'),
                power_time_cov_factor_ratio=corr,reconstructed_ratio=b/a*power*time*corr,mean_group_kWh_ratio=avg(right,'group_kWh')/avg(left,'group_kWh'),
                alternative='同目标描述，不能解释为固定量加速比、并行效率或因果贡献'))
    emit('contrasts',changes)
    return jobs,data


# Frozen calculation signatures keep target labels, masks and the recorded end out of the generated function.
def profile(donors):
    if not donors:return None
    c0=avg(donors,'per_card_full_W')*4
    c1=avg(donors,'per_card_headless_W')*4
    if len(items(donors,'head_valley_s'))!=len(donors) or len(items(donors,'head_deficit_Wh4'))!=len(donors):
        raise ValueError('Reference shape not known, retain missing under a separate set')
    d=avg(donors,'head_valley_s')
    e=avg(donors,'head_deficit_Wh4')
    if not (0<=d<=300.000001 and (d>0 or abs(e)<1e-8)):raise ValueError('首谷覆盖不支持分钟修正')
    drop=e*3600/d if d>0 else 0.
    if not 0<=drop<=c1:raise ValueError('独立首项越出物理范围')
    return dict(C0_W=c0,C1_W=c1,d_s=d,e_Wh=e,drop_W=drop,initial_W=c1-drop,ideal_first_W=c1-e/.25)
def signature(z):
    return hashlib.sha256(js(format(v,'.17g') for v in z.values()).encode('ascii')).hexdigest() if z else ''
def curve(z,method,t):
    if method=='C0':return z['C0_W']
    return z['initial_W'] if method=='C2' and t<z['d_s'] else z['C1_W']
def overlap(a,b,l,h):return max(0.,min(b,h)-max(a,l))
def candidates(plans,measurements):
    params={};pairs=[];history=[];registered=[]
    for k in sorted(plans):
        p=plans[k]
        for split in ('loo','prior'):
            for mode in ('same','other'):
                pool=[]
                for j in sorted(plans):
                    q=plans[j]
                    if k==j or p['task']!=q['task'] or p['hardware']!=q['hardware'] or (q['active_cards']==p['active_cards'])!=(mode=='same'):continue
                    eligible=split=='loo' or (q['end'] and p['start'] and dt.datetime.fromisoformat(q['end'])<dt.datetime.fromisoformat(p['start']))
                    if eligible:pool.append(j)
                    history.append((k,j,split,mode,bool(eligible),'' if eligible else '非严格先结束'))
                if not pool:
                    history.append((k,'',split,mode,False,'无可用历史'))
                donors=[measurements[j] for j in pool]
                if mode=='same':
                    z=profile(donors)
                    params[k,split]=z
                    registered.append(dict(run_id=k,task=p['task'],active_cards=p['active_cards'],split=split,donor_n=len(pool),donor_ids=js(pool),**(z or {}),parameter_hash=signature(z),reason='无可用历史' if not pool else '仅相对时标，无终点；记录结束早于目标仅作可得上限' if split=='prior' else '留一允许未来参考'))
                else:
                    per=avg(donors,'per_card_headless_W')
                    params[k,split,'other']=per
    for k,j,split,mode,use,ex in history:
        p=plans[k]
        q=plans[j] if j else {}
        pairs.append(dict(target_id=k,route='C0+C1+C2' if mode=='same' else 'cross_body',split=split,hardware=p['hardware'],cards=p['active_cards'],
            matching_rule='同任务同卡型'+('同卡数' if mode=='same' else '其他卡数'),donor_id=j,donor_end=q.get('end'),target_start=p['start'],available_at='未证',
            allowed=int(use),exclusion=ex,known_at='历史留一，非先验' if split=='loo' else '仅按同源本地记录先结束，结果可得性未证',
            origin='Training/step1/nlr/runs.csv',task=p['task'],donor_cards=q.get('active_cards'),scope=mode))
    return params,pairs,registered

def metrics(rows):
    du=items(rows,'valid_s')
    seconds=sum(du)
    if seconds<=1e-10:return {}
    obs=items(rows,'actual_W')
    gen=items(rows,'candidate_W')
    diffs=items(rows,'delta_Wh')
    assert len(obs)==len(gen)==len(du)==len(diffs)
    observed=math.fsum(x*w for x,w in zip(obs,du))/3600000
    mae=math.fsum(map(abs,diffs))*3600/seconds
    peak=max(gen)-max(obs)
    spread=max(obs)-min(obs) if len(obs)>1 else None
    predicted=max(gen)-min(gen) if len(obs)>1 else None
    worst=max(range(len(rows)),key=lambda i:abs(gen[i]-obs[i]))
    return dict(bins=len(obs),valid_s=seconds,mae_W=mae,signed_kWh=math.fsum(diffs)/1000,abs_kWh=math.fsum(map(abs,diffs))/1000,
        obs_swing_W=spread,est_swing_W=predicted,swing_ratio=predicted/spread if spread and spread>1e-5 else None,
        peak_bias_W=peak,observed_kWh=observed,relative_E_pct=math.fsum(diffs)/10/observed if abs(observed)>1e-9 else None,
        worst_abs_W=abs(gen[worst]-obs[worst]),worst_start_s=rows[worst]['start_s'])
def score_main(k,r,z,split,observed,mask,head,windows,scores):
    scopes=defaultdict(list)
    def element(scale,origin,l,h,v,w,tail,names,actual_mask,corrected_seconds):
        for method in ('C0','C1','C2'):
            p=z['C0_W'] if method=='C0' else z['C1_W']
            if method=='C2' and v>1e-8:p-=z['drop_W']*corrected_seconds/v
            row=dict(run_id=k,domain='node4_mean',protocol='C',method=method,split=split,mask=actual_mask,scale_s=scale,origin_s=origin,start_s=l,end_s=h,valid_s=v,tail=int(tail),first=int(l==0),
                used=js(names),actual_W=w,candidate_W=p if v>1e-8 else None,delta_Wh=(p-w)*v/3600 if v>1e-8 else None,exclusion='无正有效时长' if v<=1e-8 else '' if names else '未进入该门槛',
                task=r['task'],active_cards=r['active_cards'],d_overlap_s=corrected_seconds if method=='C2' else 0.)
            windows.append(row)
            if v>1e-8:
                for name in names:scopes[method,scale,name].append(row)
    def cut(l,h):return math.fsum(overlap(l,min(h,z['d_s']),a,b) for a,b in mask)
    for q in observed:
        scale=int(q['scale_s']);origin=int(q['origin_s'])
        l=f(q,'start_s');h=f(q,'end_s');v=f(q,'valid_s')
        tail=q['tail']=='True'
        names=q['used'].split('|') if q['used'] else []
        if not origin:
            if scale==900 and l==0 and 'common' in names:names.append('first900')
            if 'common' in names and l>=300 and h<=r['span_s']-60:names.append('inner')
            if 'common' in names and l>=900:names.append('after900')
        if origin and 'tail' in names:names.remove('tail')
        element(scale,origin,l,h,v,float(q['actual_W']) if q['actual_W'] else None,tail,names,'valid',cut(l,h))
    element(0,0,0,r['span_s'],r['valid_s'],r['group_mean_W']*4/r['active_cards'],False,['full'],'valid',cut(0,r['span_s']))
    body_span=r['valid_s']-r['head_valley_s']
    headcut=math.fsum(overlap(a,b,0,z['d_s']) for a,b in head)
    element(0,0,0,r['span_s'],body_span,r['per_card_headless_W']*4,False,['body'],'valid_no_head_valleys',max(0.,cut(0,r['span_s'])-headcut))
    for method,scale,name in sorted(scopes):
        y=metrics(scopes[method,scale,name])
        base=metrics(scopes['C0',scale,name])
        prev=metrics(scopes['C1',scale,name])
        scores.append(dict(run_id=k,domain='node4_mean',protocol='C',method=method,branch='reference',split=split,scope=name,support=f'{k}-{split}-{name}-{scale}',scale_s=scale,**y,
            improvement_W=base['mae_W']-y['mae_W'],gain_vs_C1_W=prev['mae_W']-y['mae_W'],limits='结束上限代理' if split=='prior' else '可含后序作业',
            task=r['task'],active_cards=r['active_cards'],origin_s=30 if name=='shift30' else 0))
def pack(v):
    return dict(mean_gain_W=st.mean(v),median_gain_W=st.median(v),q25_W=quart(v,.25),q75_W=quart(v,.75),iqr_W=iqr(v),better=sum(a>1e-5 for a in v),tie=sum(abs(a)<=1e-5 for a in v),worse=sum(a< -1e-5 for a in v)) if v else {}
def mix(z):return js(str(k)+'x'+str(n) for k,n in sorted(Counter(r['active_cards'] for r in z).items()))
def compare_scores(ss,cohort,params):
    summary=[]
    keyed={(r['run_id'],r['split'],r['scope'],r['scale_s'],r['method']):r for r in ss}
    jobs=list(cohort.values())
    for task in ('LoRA','SD'):
        eligible=[r for r in jobs if r['task']==task]
        for g in [0]+sorted(set(r['active_cards'] for r in eligible)):
            pop=[r for r in eligible if g==0 or r['active_cards']==g]
            for split in ('loo','prior'):
                material=[r for r in pop if params[r['run_id'],split]]
                for scope,scale in [('body',0),('full',0),('first900',900)]+list(product(['common','native','tail','cov99','shift30','inner','after900'],[60,900])):
                    ids=[r['run_id'] for r in material if all((r['run_id'],split,scope,scale,m) in keyed for m in ('C0','C1','C2'))]
                    for base,method in [('C0','C1'),('C1','C2'),('C0','C2')]:
                        x=[keyed[k,split,scope,scale,base] for k in ids]
                        y=[keyed[k,split,scope,scale,method] for k in ids]
                        gain=[a['mae_W']-b['mae_W'] for a,b in zip(x,y)]
                        worst=max(y,key=lambda r:r['worst_abs_W']) if y else {}
                        summary.append(dict(task=task,cards=g or 'ALL',split=split,scope=scope,scale_s=scale,baseline=base,candidate=method,
                            total=len(pop),with_reference=len(material),common_n=len(ids),no_ref=len(pop)-len(material),no_bins=len(material)-len(ids),
                            bins=sum(v['bins'] for v in y),single=sum(v['bins']==1 for v in y),all_cards=mix(pop),common_cards=mix(y),
                            no_ref_ids=js(r['run_id'] for r in pop if r not in material),no_bin_ids=js(r['run_id'] for r in material if r['run_id'] not in ids),
                            base_mean_W=avg(x,'mae_W'),candidate_mean_W=avg(y,'mae_W'),base_median_W=median(items(x,'mae_W')),candidate_median_W=median(items(y,'mae_W')),
                            **pack(gain),worst_id=worst.get('run_id'),worst_W=worst.get('worst_abs_W'),worst_s=worst.get('worst_start_s'),
                            mean_signed_kWh=avg(y,'signed_kWh'),mean_absolute_kWh=avg(y,'abs_kWh'),run_ids=js(ids)))
    return summary

def scarcity(jobs):
    request=[]
    strict=byid(S/'results/cost/strict_donors.csv')
    # M1 anchored on job start. The no-tail form needs no assumed end to form a pointwise relative-time response.
    for r in jobs:
        k=r['run_id']
        if r['quality']=='PASS_LIMITED':continue
        evidence=strict[k]
        n=int(evidence['other_n'])
        for route in ('直接','机理辅助'):
            for goal in ('M1头部','M1含尾'):
                reasons=[]
                if not n:reasons.append('无同配独立作业')
                if evidence['incomplete_keys']:reasons.append('缺组合字段')
                if route=='机理辅助':reasons.append('无同配事件、能量、步时和重叠标定')
                if goal=='M1含尾':reasons.append('缺独立终止计划和尾部计划')
                request.append(dict(run_id=k,source=r['source'],task=r['task'],active_cards=r['active_cards'],route=route,goal=goal,
                       original_other_n=n,required=evidence['match_keys'],missing_config=evidence['incomplete_keys'],eligible=int(not reasons),
                       reason='|'.join(reasons),shared='同一业务、硬件、计量域和原严配键，不加载宽松参照'))
    emit('strict',request)
    assert all(not r['eligible'] for r in request)
    decl=[]
    def field(route,goal,code,unit,role,visible,earliest,dependency,evidence,fallback):
        decl.append(dict(route=route,goal=goal,field=code,units=unit,role=role,planned_or_observed=visible,available_at=earliest,dependencies=dependency,evidence=evidence,fallback=fallback))
    # Reuse the original fine-grained dependencies from the exact same hardware and workload classes.
    prior=read(S/'results/inputs.csv')
    costs=[]
    for scenario in sorted({z['scope'] for z in prior if z['tier']=='严格条件'}):
        for tag in ('直接','机理辅助'):
            for tail in (False,True):
                goal='M1含尾' if tail else 'M1头部'
                keys={}
                for e in prior:
                    if e['scope']!=scenario or e['route']!=tag or e['parent_key']!='M0_900' or e['kind']=='optional' or e['input_key']=='one':continue
                    q=e['input_key'];keys[q]=e['kind']
                    field(tag,goal,q,e['unit'],e['kind'],e['timing'],'计划冻结或外部库可得后' if e['kind']!='condition' else '仅在外部证据成立时',
                          e['definition']+'，'+e['derivation'],'Training/step3/results/inputs.csv  '+scenario+' / M0_900',e['fallback'])
                    decl[-1].update(scenario=scenario,role_detail='日历与截断才需' if q in ('zone','anchor','start','plan') and not (q=='plan' and tail) else e['required_when'])
                for side in (['head','tail'] if tail else ['head']):
                    for q,u,d in [('duration','s','同配有效时长'),('deficit','Wh','同配相对主体亏电')]:
                        name=side+'_'+q
                        if tag=='机理辅助' and q=='deficit':
                            name=side+'_phase_energy'
                            d='同边界额外活动电量，按主体功率与持续秒数推导差额'
                        if tag=='机理辅助' and q=='duration':d='独立各活动墙钟并集，不重复累加重叠'
                        field(tag,goal,name,u,'cal','独立标定','目标开始前已知才可用',d,'results/scale/strict.csv','缺时长只做完整包含时的总量条件估计，缺电量则不修正')
                        decl[-1].update(scenario=scenario,role_detail='独立标定')
                        keys[name]='cal'
                costs.append(dict(scenario=scenario,goal=goal,route=tag,user=sum(t=='user' for t in keys.values()),lookup=sum(t=='lookup' for t in keys.values()),
                        calibrated=sum(t=='cal' for t in keys.values()),conditions=sum(t=='condition' for t in keys.values()),dependencies=js(sorted(keys)),extra_terms='每端2个等效参数。未证活动账本不是免费输入',
                        timing='同一组字段适用60与900秒。含日历启动和计划时长，单独的相对头部不要求已知终点'))
    emit('m1_cost',costs)
    for tag in ('C0','C1','C2','cross_body'):
        for code,unit,definition in [('task','类别','训练业务'),('hardware','型号','计划 GPU 型号'),('active_cards','卡','计划参与卡数'),('meter','类别','本题为每节点均摊四卡')]:
            field(tag,'历史互查',code,unit,'user','计划','研究时按已知配置条件化',definition,'results/donors.csv','不做同档互查')
        for code,unit,d,when in [('target_start','本地时标','前推筛选与日历时间定位','前推时才需'),('planned_duration','s','独立截断点','完整电量或尾段才需')]:
            field(tag,'历史互查',code,unit,'conditional','计划',when,d,'results/donors.csv','留一或相对时间描述')
        for code,unit,d in [('donor_end','本地时标','参考作业记录的终点'),('available_at','时刻','参考资料真实可读取的时点')]:
            field(tag,'历史互查',code,unit,'lookup','其他实测','前推筛选',d,'results/donors.csv','未证可得，降为按记录结束上限')
        field(tag,'历史互查','full_W' if tag=='C0' else 'headless_W','W/卡','cal','其他作业参考','先于目标才可作计划依据','积分与有效掩码'+('' if tag=='C0' else '、合格首谷及其时长与电量'),'results/jobs.csv','无同层历史则留空')
        if tag=='C2':
            field(tag,'历史互查','d_s','s','cal','其他作业参考','先于目标才可作计划依据','每作业首300秒内合格谷有效秒的等权均值','results/scale/profile.csv','时长不明不算分钟')
            field(tag,'历史互查','e_Wh','Wh/节点四卡','cal','其他作业参考','先于目标才可作计划依据','先各作业算差再平均，绝非均时乘均功率','results/scale/profile.csv','电量不足不给定位')
            field(tag,'历史互查','drop_W','W/节点四卡','derived','独立推导','参考锁定','3600e/d，d=e=0退回C1','results/scale/profile.csv','不得按目标削顶')
        for code in ('实际端点','实测功率','缺测掩码','实测谷位','节律标签'):
            field(tag,'评分与诊断',code,'见原表','excluded','事后量','目标观测之后','不得参与参数生成','results/scale/windows.csv','无实际支持不评分')
    emit('results/inputs',decl)
    return costs
def run07(jobs):
    s={r['run_id']:r for r in jobs if r['source']=='S01'}
    strict=scarcity(jobs)
    p={k:{field:r[field] for field in ('task','hardware','active_cards','start','end')} for k,r in s.items()}
    params,donors,registered=candidates(p,s)
    emit('results/donors',donors);emit('profile',registered)
    cross=[]
    hist=group([r for r in donors if r['allowed'] and r['scope']=='other'],lambda q:(q['target_id'],q['split']))
    for k,r in s.items():
        for split in ('loo','prior'):
            z=params[k,split]; y=params[k,split,'other'];actual=r['per_card_headless_W']
            base=z['C1_W']/4 if z else None
            nx=len(hist[k,split])
            cross.append(dict(run_id=k,task=r['task'],cards=r['active_cards'],split=split,same_n=sum(q['allowed'] and q['scope']=='same' and q['target_id']==k and q['split']==split for q in donors),
               cross_n=nx,cross_donors=js(q['donor_id'] for q in hist[k,split]),actual_W_card=actual,same_W_card=base,cross_W_card=y,cross_group_W=y*r['active_cards'] if y else None,
               same_abs_W_card=abs(actual-base) if base else None,cross_abs_W_card=abs(actual-y) if y else None,gain_W_card=abs(actual-base)-abs(actual-y) if y and base else None,
               reason='两路可算' if y and base else ('无同档参考' if y else ('无跨档参考' if base else '两路均无参考'))))
    emit('cross',cross)
    compare=[]
    for (task,split),rs in sorted(group(cross,lambda z:(z['task'],z['split'])).items()):
        for g in [0]+sorted({r['cards'] for r in rs}):
            pop=[r for r in rs if not g or r['cards']==g]
            common=[r for r in pop if r['gain_W_card'] is not None]
            cards=lambda q:js(str(k)+'x'+str(n) for k,n in sorted(Counter(v['cards'] for v in q).items()))
            worst=max(common,key=lambda q:q['cross_abs_W_card']) if common else {}
            compare.append(dict(task=task,split=split,cards=g or 'ALL',total=len(pop),same_n=sum(bool(q['same_n']) for q in pop),cross_n=sum(bool(q['cross_n']) for q in pop),paired=len(common),
                   n_bins=len(common),all_cards=cards(pop),paired_cards=cards(common),same_MAE_W_card=avg(common,'same_abs_W_card'),cross_MAE_W_card=avg(common,'cross_abs_W_card'),
                   **pack(items(common,'gain_W_card')),worst_id=worst.get('run_id'),worst_abs_W_card=worst.get('cross_abs_W_card'),missing_ids=js(q['run_id'] for q in pop if q not in common)))
    emit('cross_summary',compare)
    # The generation loop is complete. Only scoring below receives the actual windows and mask.
    observed=group([r for r in read(S/'results/observed.csv') if r['source']=='S01' and r['protocol']=='A'],lambda r:r['run_id'])
    masks=group(read(S/'results/support.csv'),lambda r:r['run_id'])
    dips=group(read(S/'results/dips.csv'),lambda r:r['run_id'])
    win=[];ss=[]
    for k,r in sorted(s.items()):
        mask=[(f(z,'start_s'),f(z,'end_s')) for z in masks[k]]
        head=[(f(z,'start_s'),min(300.,f(z,'end_s'))) for z in dips[k] if f(z,'start_s')<300]
        for split in ('loo','prior'):
            z=params[k,split]
            if z:score_main(k,r,z,split,observed[k],mask,head,win,ss)
    skip=[]
    for item in registered:
        if item['donor_n']:continue
        for name in ('C0','C1','C2'):
            skip.append(dict(run_id=item['run_id'],domain='node4_mean',protocol='C',method=name,branch='unavailable',split=item['split'],scope='missing',bins=0,
                             limits=item['reason'],task=item['task'],active_cards=item['active_cards']))
    emit('windows',win);emit('scores',ss+skip)
    result=compare_scores(ss,s,params)
    emit('comparison',result)
    return params,ss,result,compare,strict,cross


def drawing():
    global plt
    os.environ['MPLCONFIGDIR']=str(K)
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt, font_manager as fm
    font=Path(os.environ.get('SCALE_FONT','C:/Windows/Fonts/msyh.ttc'))
    if font.exists():
        fm.fontManager.addfont(str(font))
        plt.rcParams.update({'font.family':fm.FontProperties(fname=str(font)).get_name()})
    plt.rcParams.update({'axes.spines.right':False,'axes.spines.top':False,'axes.unicode_minus':False,'font.size':11,
        'axes.edgecolor':'#bcccd8','text.color':'#173548','ytick.color':'#456273','xtick.color':'#456273','axes.labelcolor':'#173548','axes.titlecolor':'#173548'})
def fig03(data):
    drawing()
    navy='#0D5C79';teal='#00857D';rust='#BA5021'
    fig,axes=plt.subplots(2,3,figsize=(15.2,9.1))
    fig.subplots_adjust(top=.81,left=.06,right=.98,hspace=.44,wspace=.21,bottom=.16)
    fig.text(.052,.929,'S01   |   卡数增加时，单卡水平、记录时长和整组电量如何变化？',fontsize=20,weight='bold')
    fig.text(.053,.87,'圆点表示一次作业，折线连接同档作业的等权均值。功率按卡均摊。整组电量先逐作业积分，再等权汇总。',fontsize=12)
    for ia,(task,label) in enumerate([('LoRA','大模型 LoRA'),('SD','扩散训练')]):
        src=[r for r in data if r['task']==task and r['source']=='S01']
        cards=sorted({r['active_cards'] for r in src})
        cnt=[sum(s['scope']=='full' and s['active_cards']==g for s in src) for g in cards]
        xx=np.arange(len(cards))
        for ib,(metric,title) in enumerate([('span_s','记录跨度（分钟）'),('per_card_W','均摊单卡功率（W）'),('group_kWh','整组覆盖电量（kWh）')]):
            ax=axes[ia,ib]
            ax.set_title(label+'   ·   '+title,loc='left',pad=11,fontsize=12)
            ax.set_axisbelow(True);ax.grid(axis='y',color='#dee7ea',lw=.8)
            ax.set_xticks(xx,[f'{g}卡\n{c}次' for g,c in zip(cards,cnt)])
            ax.tick_params(length=0,pad=7)
            ax.set_xlim(-.45,len(xx)-.55)
            options=[('full',navy,'全程',0)]
            if ib==1:options=[('full',navy,'全程',-.12),('head',teal,'去首',0),('both',rust,'去两端',.12)]
            for w,col,l,dx in options:
                means=[]
                for pos,g in enumerate(cards):
                    v=items([r for r in src if r['scope']==w and r['active_cards']==g],metric)
                    if ib==0:v=[a/60 for a in v]
                    means.append(st.mean(v))
                    ax.scatter(pos+dx+np.linspace(-.043,.043,len(v)),v,s=17,color=col,alpha=.52)
                ax.plot(xx+dx,means,color=col,lw=1.7,marker='D',markersize=4,label=l)
            if ib!=1:ax.set_ylim(bottom=0)
            else:
                ax.set_ylim(360,700)
                if ia==0:ax.legend(frameon=False,ncol=3,loc='lower left',fontsize=9,columnspacing=1.2)
    fig.text(.052,.068,'以各运行共同起点计。H100 每节点四卡，NVML 约 0.2 秒采样，按有效交集积分，不填缺口。首 300 秒与末 60 秒仅剔合格长谷交集。',fontsize=10.5)
    fig.text(.052,.033,'据 DOE/NLR/ALLIANCE 312 实测资料派生。首尾处理不改变原时间轴。记录起止与达到质量目标的时长未逐次对齐。',fontsize=10.5,color='#496474')
    fig.savefig(W/'scale03.png',dpi=155);plt.close(fig)
def fig07(comparison,cross):
    drawing()
    fig,axs=plt.subplots(1,3,figsize=(15.8,7.4))
    fig.subplots_adjust(top=.785,left=.085,right=.974,bottom=.21,wspace=.33)
    fig.text(.045,.918,'独立参考能否同时描述主体和首段？',fontsize=20,weight='bold')
    fig.text(.046,.855,'S01 逐作业留一。左侧比较单卡主体误差，右侧比较三种独立参照在相同目标上的分时误差。',fontsize=12)
    ax=axs[0]
    for i,(task,lab,col) in enumerate([('LoRA','LoRA','#126982'),('SD','扩散','#B9471E')]):
        z=[r for r in cross if r['split']=='loo' and r['task']==task]
        for j,r in enumerate(z):
            ax.plot([0,1],[r['same_abs_W_card'],r['cross_abs_W_card']],color=col,lw=.86,alpha=.4)
        ax.plot([0,1],[avg(z,'same_abs_W_card'),avg(z,'cross_abs_W_card')],lw=2.6,color=col,marker='o',label=lab+'  '+str(len(z))+' 次')
    ax.set_xticks([0,1],['同档参考','其他档参考'])
    ax.set_xlim(-.25,1.25);ax.set_ylim(bottom=0)
    ax.set_ylim(top=ax.get_ylim()[1]*1.17);ax.legend(loc='upper left',fontsize=9,frameon=False)
    ax.set_title('去首段主体   ·   绝对差（W/卡）',loc='left',fontsize=12,pad=14)
    for ia,task in enumerate(['LoRA','SD']):
        ax=axs[ia+1]
        tick=['首刻钟','全刻钟','分钟']
        y=[(900,'first900'),(900,'common'),(60,'common')]
        sub=[r for r in comparison if r['task']==task and r['split']=='loo' and r['cards']=='ALL']
        for j,(name,col) in enumerate([('C0 全程','#879BAC'),('C1 主体','#14647B'),('C2 主体加首段','#C75C29')]):
            pos=np.arange(3)+.26*(j-1)
            vals=[]
            for scale,scope in y:
                r=next(r for r in sub if r['scale_s']==scale and r['scope']==scope and r['baseline']=='C0' and r['candidate']==('C2' if j==2 else 'C1'))
                vals.append(r['candidate_mean_W' if j else 'base_mean_W'])
            b=ax.bar(pos,vals,.24,label=name,color=col)
            ax.bar_label(b,fmt='%.0f',fontsize=9,padding=3)
        ax.set_xticks(np.arange(3),tick)
        ax.set_title(('LoRA' if ia==0 else '扩散')+'   ·   作业平均 MAE（W/节点四卡）',fontsize=12,loc='left',pad=14)
        ax.set_ylim(0,ax.get_ylim()[1]*1.26)
        ax.legend(frameon=False,fontsize=9,loc='upper right')
    for ax in axs:
        ax.set_axisbelow(True);ax.grid(axis='y',color='#DFE9EE');ax.tick_params(length=0,pad=6)
    fig.text(.044,.1,'实测 H100 4–64 卡，约 0.2 秒采样。每分钟覆盖至少 95%，完整刻钟与对应分钟共用有效秒。细线逐作业，粗线作业等权。',fontsize=10.5)
    fig.text(.044,.052,'据 DOE/NLR/ALLIANCE 312 资料核算。相对起点与终止边界仅供评分。参考作业可晚于目标作业，时间前推另表。',fontsize=10.5,color='#486274')
    fig.savefig(W/'scale07.png',dpi=155);plt.close(fig)
def execute():
    a=parse();setup(a)
    if a.part in ('all','03'):
        jobs,data=run03()
        fig03(data)
        print('R03',len(jobs),len(data),flush=True)
    else:
        jobs=read(O/'results/jobs.csv');data=read(C/'levels.csv')
        for r in jobs:
            for field in ('active_cards','span_s','valid_s','group_mean_W','group_peak_W','group_kWh','per_card_body_W','per_card_full_W','per_card_headless_W','head_valley_s','head_deficit_Wh4','body_support_s','body_group_kWh'):
                r[field]=(int(r[field]) if field=='active_cards' else float(r[field])) if r.get(field) else None
        for r in data:r['active_cards']=int(r['active_cards'])
    if a.part in ('all','07'):
        params,ss,result,comp,cost,cross=run07(jobs)
        fig07(result,cross)
        report(jobs,data,result,comp,cost,cross,params)
        print('R07',len(ss),'scores',len(result),'comparison rows')

def report(jobs,data,result,comp,cost,cross,params):
    s={r['run_id']:r for r in jobs if r['source']=='S01'}
    profiles={(r['run_id'],r['split']):r for r in read(C/'profile.csv')}
    windows={(r['run_id'],r['split'],r['method']):r for r in read(C/'windows.csv') if 'first900' in r['used']}
    desc={'loo':'留一','prior':'前推上限'}
    groups=group([r for r in data if r['source']=='S01'],lambda v:(v['task'],v['active_cards']))
    D={(r['task'],r['split'],r['scope'],r['scale_s'],r['baseline'],r['candidate']):r for r in result if r['cards']=='ALL'}
    panels=list(product(('LoRA','SD'),('loo','prior')))
    def row(*args):return '|'+'|'.join(str(v).replace('|','、') for v in args)+'|'
    def tab(cols,rows):
        return '\n'.join([row(*cols),row(*(['---']*len(cols))),*rows])
    def rng(z,k,denom=1):
        v=items(z,k)
        return f'{st.mean(v)/denom:.2f}（{min(v)/denom:.2f}–{max(v)/denom:.2f}）'
    def diff(q):return f"{q['median_gain_W']:.2f}（{q['iqr_W']:.2f}）"
    def signs(q):return f"{q['better']}/{q['tie']}/{q['worse']}"
    index=[]
    for (t,g),z in sorted(groups.items()):
        a=group(z,lambda v:v['scope'])
        full=a['full']
        index.append(row(t,g,len(full),rng(full,'span_s',60),f"{avg(full,'valid_s')/60:.2f}",'/'.join(f"{avg(a[j],'per_card_W'):.2f}" for j in ('full','head','both')),
            f"{avg(full,'group_W')/1000:.2f}/{avg(full,'group_peak_W')/1000:.2f}",rng(full,'group_kWh')))
    r03=tab(['业务','卡数','作业数','记录分钟（范围）','有效分钟','单卡 W 全窗/去首/去两端','整组平均/峰值 kW','整组 kWh（范围）'],index)
    match=[]
    for q in comp:
        if q['cards']!='ALL':continue
        match.append(row(q['task'],desc[q['split']],f"{q['total']}/{q['same_n']}/{q['cross_n']}/{q['paired']}",q['paired_cards'],f"{q['same_MAE_W_card']:.2f} → {q['cross_MAE_W_card']:.2f}",diff(q),signs(q),f"{q['worst_abs_W_card']:.2f} {q['worst_id']}"))
    cross_table=tab(['业务','参考','全/同档可算/跨档可算/共同','共同卡数×作业','同档 → 跨档 MAE','增益中位（IQR）','好/平/差','跨档最大绝对差及作业'],match)
    def cmp(t,split,w,q):
        a=D[t,split,w,q,'C0','C1'];b=D[t,split,w,q,'C1','C2']
        name={'body':'去首','full':'全窗','first900':'首刻钟','common':'分钟' if q==60 else '刻钟'}[w]
        return row(t,desc[split],name,f"{a['common_n']}/{a['total']}，{a['bins']}",
                   f"{a['base_mean_W']:.2f}/{a['candidate_mean_W']:.2f}/{b['candidate_mean_W']:.2f}",
                   diff(a)+' '+signs(a),diff(b)+' '+signs(b),f"{b['worst_W']:.2f}")
    compared=tab(['业务','参考','评分','共同/全，箱数','C0/C1/C2 均值','0→1 中位（IQR） 好/平/差','1→2 中位（IQR） 好/平/差','C2 最差箱'],
      [cmp(t,split,w,q) for t,split in panels for w,q in [('body',0),('full',0),('first900',900),('common',900),('common',60)]])
    sensitivity=[]
    for t,split in panels:
        for scope,scale,w in [('native',60,'全部可用整分钟'),('tail',900,'不足刻钟的尾箱'),('after900',900,'首刻钟后'),('shift30',900,'平移 30 秒'),('cov99',900,'逐分钟 99%')]:
            p=D[t,split,scope,scale,'C1','C2']
            sensitivity.append(row(t,desc[split],w,p['common_cards'],f"{p['total']}/{p['with_reference']}/{p['common_n']}/{p['bins']}",f"{p['base_mean_W']:.2f}/{p['candidate_mean_W']:.2f}",diff(p),signs(p)))
    aux=tab(['业务','参考','设计','共同卡数×作业','全部/有参/共同/箱','C1/C2 均值','增益中位（IQR）','好/平/差'],sensitivity)
    cases=[]
    for k,split in [('N10742795','loo'),('N10742981','loo'),('N10742995','prior')]:
        q=s[k];z=params[k,split];r=profiles[k,split];a=windows[k,split,'C1'];b=windows[k,split,'C2']
        cases.append(f"**{q['task']} {k}，H100 × {q['active_cards']}，每节点四卡。** {desc[split]}取 {r['donor_n']} 次参考（{r['donor_ids'].replace('|','、')}）。"
            f"全窗常值 {z['C0_W']:.2f} W，去首主体 {z['C1_W']:.2f} W，历史 d={z['d_s']:.2f} s，e={z['e_Wh']:.2f} Wh。"
            f"给定共同起点，C2 从 {z['initial_W']:.2f} W 起，d 秒后回到主体，完整首刻钟理论均值 {z['ideal_first_W']:.2f} W。"
            f"实测掩码下首箱有效 {f(b,'valid_s'):.2f} 秒，C2 为 {f(b,'candidate_W'):.2f} W，实测 {f(b,'actual_W'):.2f} W，"
            f"C1、C2 的绝对差依次为 {abs(f(a,'candidate_W')-f(a,'actual_W')):.2f}、{abs(f(b,'candidate_W')-f(b,'actual_W')):.2f} W。"
            +("该目标没有可用的同档前序记录，留一结果无法直接用于其启动决策。" if split=='loo' else "仅有的较早作业主体偏低，首段扣减进一步放大低估。"))
    cases='\n\n'.join(cases)
    textfile(O/'reports/scale.md',f"""
# 训练规模、持续时间与首段电量的独立核验

**R03 与 R07 专项分报告，供审查。** 结论限 GPU 计量边界。S01 为 Kestrel H100 每节点四卡的共同有效观测，整组按同期参与节点转换。X04 为压缩导出的四卡合计，保留导出时钟上的曲线，不恢复抽点前细节。两者均不能代表服务器输入、机房或设施侧功率。

![S01 各档逐作业分布与等权均值](../figures/scale03.png)

## 一、已核事实与工作量边界

图中 LoRA 记录越短，低首段占比越大，整组电量随卡数反而上升。扩散训练（SD）的单卡功率在去两端后仍有明显档间差，同档也出现分群。**现有数据能分解记录电量，不能识别固定工作量下的加速比或单位训练量电耗。**

1. [逐作业表](../results/jobs.csv)逐条回查 297 份记录。S01 的 21 次 Llama-2 70B LoRA 使用 SCROLLS GovReport，25 次 Stable Diffusion v2 使用 LAION-400M-filtered。基准目标相同限各业务内部，数据集身份无法确定单次消费的有效令牌、图像数或验证样本数。模型修订、精度、实际序长或分辨率、达标和终止均无逐次完整凭据。论文组均时长、评估次数仅重复列作配置级参考，不能按行累加或当作该作业真值。
2. LoRA 名义微批与累积均为 1，TP、PP 均为 1，数据并行度随卡数改变。等批且无跳步时，微批×累积×数据并行度给出 8、16、32、64。假设每 48 步评估，对应 384、768、1536、3072 样本，不能据论文另一处的 48 样本解释。SD 缺同次全局批量，文中 50 样本、固定步数与参考实现的采样步及评估触发单位不同。FID 与 CLIP 指标是版本参考。详见[原始语义证据](../../reports/mechanism.md)和[配置对读](../../results/mech/s01_scale.csv)。
3. X04 主层 122 条（全参 34、LoRA 41、QLoRA 47）均为四卡。可按已报配置推名义批量，精度仅 9 条有值。配置注明保存间隔仍缺逐次执行时标。另 129 条受限记录保留原登记及覆盖统计，单独列明，均不参与主层计算。见[配置核对](../../results/cost/x04_match.csv)和[保存及导出语义](../../results/mech/x04_semantics.csv)。其他公开标签、单板重复、其他运行的日志均不足以补齐本次记录。
4. 记录跨度 `span_s`、共同有效时长 `valid_s`、剔除首末合格谷后的有效秒 `body_support_s` 各有不同含义。资源占用、实际活动、主体训练、达到目标的时长须由分配和应用日志另证。固定量同边界的可核组合为 0。若取得有效工作量 Q 及独立的整组吞吐 V，才能核对主体时间 Q/V，另计启动、评估、保存、等待超出主体的时间并集，分母已含的开销不重计。本次留空独立吞吐和加速指标，未以记录时长反算。

### 高度、长度、面积分别核算

{r03}

每档作业等权，峰值列为各次曲线峰值的均值。S01 先按各卡共同覆盖的线性片段积分，每节点四卡平均值除以四得到按卡均摊，乘节点数得到整组。峰值先在同步组曲线上取有效片段端点极大值。X04 沿用导出四卡边界。去首仅剔首 300 秒内合格长谷交集，去两端再剔最后 60 秒内合格长谷交集，时间轴不平移。各层电量只计保留的有效秒。覆盖卡时数不能作调度分配卡时数。

[逐作业三种口径](../results/scale/levels.csv)共 504 行，含 168 次主层作业的有效秒、整组均值、峰值和电量。[等权汇总](../results/scale/summary.csv)保留各业务、型号和档位的均值、样本标准差、中位数、上下四分位、极值及作业清单。作业重复不足以代表独立硬件抽样，范围只反映当前记录离散性。

同档卡数 N 固定时，整组平均电量为 N ×（单卡均值 × 有效秒均值 + 二者的总体协方差）/ 3600000 kWh。8 卡到 64 卡，LoRA 各因子之比依次为 8、0.9064、0.3771 和协方差修正 0.9998，电量比 2.7343。SD 对应 8、0.7545、0.1248、0.9930，电量比 0.7482。详见 [16 组两两核对](../results/scale/contrasts.csv)。这项恒等式不识别并行效率。SD 电量均值在 16 到 32 卡间回升，不能笼统按规模递减处理。

**可证反例。** 按原全窗最长局部链事后分层，SD 16 卡去两端的 12–14 秒组 4 次均值 576.44 W/卡，18–22 秒组仅 N10742981 一次，为 465.56 W/卡。32 卡两组分别为 3 次 555.18 和 2 次 470.25 W/卡。64 卡 4 次中有 3 次未达原链长门槛。见[描述分组](../results/scale/rhythm_context.csv)。波形分组仅定位异质性，不证明全程稳定、活动身份或因果，更不能拿目标的节律标签筛选其参考作业。

## 二、独立历史参考与输入代价

![主体跨档与同档留一比较](../figures/scale07.png)

### 严格方案 M1

[逐目标可算性](../results/scale/strict.csv)按原严格同配键核 168 次主层作业。直接与机理辅助、只含头部和同时含尾部各 0/168，任一目标两路线共同均为 0。原作业表缺关键组合字段或没有其他严格同配运行，不能用后面的宽松互查填补。[输入明细](../results/inputs.csv)和[计数](../results/scale/m1_cost.csv)从原严格 M0 分解继承硬件、计量域和配置，移除单一状态假设，增加各端持续时间与电量信息。

按完整日历需求、含条件字段计算，五个业务场景的用户字段分别为 S01 每场景 15、X04 每场景 16，直接路线另有查表 2 项、标定 3 项、适用条件 1 项，机理辅助依次为 3、4、1。加入尾段两路线各加 2 项标定，还需独立终点。直接法需同配主体功率、历史首段持续秒和亏电，机理辅助需同边界的单位能量及耗时、额外活动时间并集和电量。仅求相对头部时可去计划时长、启动时刻、时区、日历锚点。只核首刻钟且全部影响必被包含时可仅给亏电。缺少形状或时长时不提供分钟分配。

### 宽松检验 C

条件输入为计划业务、GPU 型号、参与卡数、计量域。S01 的作业标识只用于排除自身。两种检验各自固定同任务、同型号、同卡数的其他独立作业。留一允许后来的参考作业。前推上限只留 Step1 同源本地记录终点严格早于目标起点者，排除并发及同刻结束。缺时区核准和结果真实可得时刻，无法确认实际部署时已有结果。无参考单列缺项。见[参考集与排除原因](../results/donors.csv)及[参数和签名](../results/scale/profile.csv)。同档留一 LoRA 21 次、SD 25 次均有参考，前推各 11 次，缺 10、14 次。两设计目标集合不同，不能把误差差值当作时间漂移量。

- **C0** 等权平均参考作业全窗四卡功率。**C1** 用同批作业仅去首谷后四卡功率等权平均，尾部保持原状。
- **C2** 每个参考作业先按自身仅去首谷主体均功率乘首谷有效秒，减谷内积分，再除 3600 得亏电 Wh。分别求等权均值 e（Wh）与 d（秒）。46 次均有有效合格首谷，无缺口插补。已确认无谷时两项为零，资料未知不得填零。起点至 d 秒用 C1 减 3600e/d，以后用 C1。d 与 e 同为零时回退 C1。矩形仅代表等效电量和时间，未识别谷内波形。
- 完整包含首段且没有缺测的首刻钟均值为 C1 − e/0.25。评分时只按固定相对曲线与有效秒交集积分，不能把完整亏电直接扣在残缺箱或第一分钟。目标实测、终点、谷位、节律和有效掩码均不决定曲线参数。相对起点取零，日历起点若未给出，不落自然刻钟。缺独立计划终点时无法事前给出完整电量和尾段。

### 取消卡数分档会损失多少精度

只在 C1 主体层更换参考作业池，限同任务、同型号、其他卡数。先对其他运行的单卡均摊功率等权平均，再乘目标计划参与卡数得到组值。两路各自有参考且目标相同才配对。每次一个主体均值，单位 W/卡。增益为同档绝对差减跨档绝对差，正值表示跨档改善。

{cross_table}

见[逐次跨档](../results/scale/cross.csv)和[分档比较](../results/scale/cross_summary.csv)。只要求覆盖这些留一目标的最大误差时，容差至少放到 16.82 W/卡才能对 LoRA 使用跨档固定参考，SD 至少 113.81 W/卡。前推上限下两者相应要 15.38、116.70 W/卡，LoRA 的共同目标只剩 16、64 卡。卡数通常可随业务计划取得，故优先保留分档。即便同档，扩散训练仍需辨识配置和活动差异。

## 三、按作业配对的误差与例外

[逐箱](../results/scale/windows.csv)与[逐作业评分](../results/scale/scores.csv)限每节点四卡。主刻钟要求 15 个完整分钟各有效覆盖至少 95%，分钟和刻钟比较用同一有效掩码。去首和全窗分别按保留时段的一个均值评分。作业内按秒加权绝对差，作业间等权求均值。下表单位 W，增益为前者减后者，列中位数、括号内四分位距、改善/持平/变差作业数，绝对差不超过 0.00001 W 当作数值持平。每行独立，不能跨口径相加。

{compared}

[完整分档表](../results/scale/comparison.csv)保留各业务和档位的三组两两比较、共同卡数分布、无参考和无箱清单、单箱数、最坏箱及电量。`signed_kWh` 是有符号总差（方案减实测），`abs_kWh` 是逐箱绝对电量差之和。单箱只核水平，峰谷差与变化比留空。实测峰谷差不超过 0.00001 W 或实测电量不超过 10⁻⁹ kWh 时不算相关比值。以下敏感性单独重算，平移以起点后 30 秒重新划分，尾箱按观测末端截取。99% 门槛下同时发生作业和窗口流失。

{aux}

### 计划字段到结果的两例与一例反证

{cases}

上述起始功率和理论刻钟只需要给定计划与独立参照即可计算。有效秒和实测差仅用于事后核对。三例均无已核的计划结束点、同次成功更新或执行日志，不能推得真实训练总电量和达标时刻。

## 四、阶段性判断、假设与补件

**阶段性判断。** LoRA 只更换常值时，留一主刻钟典型增益约 0.02 W。加历史首段后 21 次和记录前推 11 次均改善。若只做完整首刻钟，可保留历史亏电和启动锚点，分钟再给历史等效时长。留一 C1 的最差主刻钟达到 636.87 W，C2 仍有 171.87 W，最差主分钟为 1566.94 W。若要求所有历史主刻钟均达标，省去首段且只用 C1 至少需容许约 637 W 四卡偏差，不能据平均误差声称短时深跌已解决。

**扩散的反例。** SD 留一主刻钟 C2 较 C1 平均改善不足 5 W，平移后方向反转。前推首刻钟 3 次改善、8 次变差，C2 最坏主刻钟达 602.66 W。SD 前推 C1 最坏主刻钟约 435.18 W，使用更复杂首段规则不能保证更低风险。只给业务、型号、卡数与计量域时保留分档主体作为情景，历史首段另列敏感性。首刻钟后 C1 和 C2 相等来自规则定义，不能据此省去真实的后续波动和尾部风险。

**科学假设。** 首段相对权重、实际批量、验证工作量、同步等待与训练活动比例均可能改变档间负荷和累计电量。局部节律分组与低主体功率同现，尚不能区分阶段占比变化和阶段内执行差异，需对照同次活动记录。

**未解决问题。** 最少需每次任务配置版本、精度、批次形状、并行与累积、成功更新和有效样本或令牌、评估与保存的计数及墙钟、质量轨迹、资源分配起止与统一时钟。规模因果比较另需控制工作量及边界的重复对照和独立吞吐。可部署历史对照还需参照真实可读时点、先验计划起点及必要时的占用时长。不能用放宽参考、缺测补零或任务外标签补齐。

在修订目录依次运行 `python -B src/scale.py --repo ../../.. --out .` 与 `python -B tests/scale.py --repo ../../.. --out .`。前者先做 R03，再做 R07，读取授权实测或同一目录的重建网格，重绘两图。后者从原 Step3 运行、边界、未筛分钟，Step2 有效性缺口与 Step1 时标独立核对，校验见[复核回执](../audit/check_scale.csv)。功率容差 10⁻⁵ W、时间 10⁻⁶ s、电量 10⁻⁷ kWh 用于吸收历史表有效位和单位换算，标识与数量逐项相等。这些是算术容差，业务容差仍待指定。
""")
if __name__=="__main__":execute()
