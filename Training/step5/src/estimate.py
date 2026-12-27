"""Step5 simple conditional CPU proxy forecasts. No target telemetry or actual end read.
Folds are fixed before calling forecast. Individual forecasts are piecewise constants.
"""
from common import *
BASE_METHODS=('C0','C1','C2N','C3P300','C3B300','C3P60','C3B60','C3P900','C3B900')
OFFSETS={'C3P300_m30':-30,'C3P300_p30':30,'C3B300_m30':-30,'C3B300_p30':30}
METHODS=BASE_METHODS+tuple(OFFSETS)
ALLOW=('run_id','platform','domain','state','business','nodes','planned_cards_per_host','horizon_s','origin_s','start_anchor')
def stage(m):return int(m[3:]) if m.startswith('C3') else 0
def specific(m):return m in ('C1','C2N') or m.startswith('C3B')
def train(model,r,allowed,scheme,fold,use_stage='fold'):
    H=[z for z in allowed if (not specific(model) or z['business']==r['business']) and (model!='C2N' or int(z['nodes'])==int(r['nodes']))]
    if not H:return []
    cond=r['business'] if specific(model) else 'pooled'
    cnt=int(r['nodes']) if model=='C2N' else ''
    split=stage(model)
    par=['start'+str(split)+'_W','body'+str(split)+'_W'] if split else ['full_W']
    pid='.'.join([fold,model,cond,str(cnt or 'all')])
    params=[]
    for key in par:
        sub=[z for z in H if z.get(key) not in (None,'')]
        if not sub:return []
        weights=[float(a[key]) for a in sub]
        assert all(math.isfinite(w) and w>=0 for w in weights)
        param=dict(params_id=pid,use_stage=use_stage,scheme=scheme,fold=fold,cpu_scope=r['domain'],platform=r['platform'],state=r['state'],
            business=cond,conditions='four-card observed configuration; '+('same node count' if cnt else 'pooled node counts')+('; conditional start' if split else ''),
            model=model,parameter=key,value=avg(weights),unit='W/node',jobs=len(sub),
            support_limit='one job only' if len(sub)==1 else 'platform reference, retrospective; allocation unverified',
            evidence='registry/history.csv',nodes=cnt,split_s=split,LoRA=sum(z['business']=='LoRA' for z in sub),SD=sum(z['business']=='SD' for z in sub),
            used='|'.join(z['run_id'] for z in sub),statistic='arithmetic mean of valid-time means',input_sha256=stamp([(a['run_id'],float(a[key])) for a in sub]))
        params.append(param)
    return params
def forecast(request,fold,donors):
    """Pure forecast for one predeclared fold. No selection from outcomes.
    Donors are records for this fold only, checked before any parameter is computed.
    """
    r={k:request[k] for k in ALLOW}
    rid=r['run_id']
    if fold['run_id']!=rid or rid in donors:raise ValueError('fold contamination')
    if sorted(donors)!=sorted(filter(None,fold['history'].split('|'))):raise ValueError('history membership')
    H=[donors[h] for h in sorted(donors)]
    if any(z['run_id']!=j for j,z in donors.items()):raise ValueError('historical key')
    sch=fold['scheme'];f=fold['fold']
    if (r['domain'],r['platform'],r['state'])!=(DOMAIN,PLATFORM,'running') or int(r['planned_cards_per_host'])!=4:raise ValueError('outside backtest protocol')
    if (int(r['origin_s']),int(r['horizon_s']))!=(0,86400):raise ValueError('external schedule')
    params={m:train(m,r,H,sch,f) for m in BASE_METHODS}
    nh=len(H);nb=sum(z['business']==r['business'] for z in H)
    nz=sum(z['business']==r['business'] and int(z['nodes'])==int(r['nodes']) for z in H)
    out=[]
    for method in METHODS:
        m=method.split('_')[0];order=[m]
        if specific(m) and m!='C1':order.append('C1')
        if m!='C0':order.append('C0')
        reasons=[];k=None
        for key in order:
            if stage(key) and r['start_anchor']!='conditional_zero':
                reasons.append('anchor_unavailable');continue
            if not params[key]:
                why='no_history' if not nh else ('size_missing' if key=='C2N' else ('business_missing' if specific(key) and not nb else 'stage_missing'))
                if why not in reasons:reasons.append(why)
                continue
            k=key;break
        a=params.get(k,[])
        val=[p['value'] for p in a]
        cutoff=stage(k)+OFFSETS.get(method,0) if k and stage(k) else 0
        status='unknown' if not k else 'direct' if k==m else 'fallback'
        row=dict(scheme=sch,fold=f,run_id=rid,method=method,executed_method=k or 'unknown',branch=status,
            fallback_reason='|'.join(reasons),params_id=a[0]['params_id'] if a else '',start_s=0,end_s=86400,
            boundary_s=cutoff or None,head_W=val[0] if cutoff else None,run_W=val[-1] if a else None,
            history_n=nh,same_business_n=nb,same_business_nodes_n=nz,jobs=min([p['jobs'] for p in a],default=0),
            formula='unknown' if not k else ('[start,boundary) head then run' if cutoff else 'constant'),
            parameter_sha256=stamp(a),native=int(status=='direct'),service=int(bool(a)))
        out.append(row)
    return out,[v for ls in params.values() for v in ls]
def subset(H,fold):
    return {h:H[h] for h in sorted(filter(None,fold['history'].split('|')))}
def lock():
    previous=load(O/'audit/split_lock.json')
    for f,h in previous.items():assert digest(O/'audit'/f)==h
    H=keyed(O/'registry/history.csv')
    Q=keyed(O/'audit/requests.csv');folds=read(O/'audit/folds.csv')
    host=keyed(O/'audit/host_sets.csv')
    def decorate(listing):
        # Host identifiers are not part of the prediction. Counts are attached for support reporting only.
        for z in listing:
            z['hosts']=len({h for j in z['used'].split('|') for h in host[j]['host_set'].split('|')})
        return listing
    assert set(H)==set(Q)
    preds=[];pfit=[]
    for fold in folds:
        q=Q[fold['run_id']]
        x,p=forecast(q,fold,subset(H,fold))
        preds.extend(x);pfit.extend(p)
    assert len(preds)==len(folds)*len(METHODS)
    put('results/locked.csv',preds)
    decorate(pfit)
    put('registry/folds.csv',pfit)
    checksum={n:digest(O/n) for n in ['results/locked.csv','registry/folds.csv','registry/history.csv','audit/split_lock.json','audit/requests.csv','audit/folds.csv']}
    save('audit/forecast_lock.json',dict(time=now(),external_horizon_s=86400,sha256=checksum,methods=list(METHODS),requests=len(preds),
        note='One possible boundary per request. No scoring outcomes or masks included.'))
    # All-sample reference strictly downstream of the lock. Never fill an unsupported fold from here.
    final=[];pool=[H[h] for h in sorted(H)]
    visited=set()
    for m in BASE_METHODS:
        for q in Q.values():
            a=train(m,q,pool,'all','candidate','candidate')
            if not a or a[0]['params_id'] in visited:continue
            visited.add(a[0]['params_id']);final+=a
    decorate(final)
    put('registry/candidates.csv',final);put('registry/parameters.csv',pfit+final)
    def lookup(k,b):return next(z['value'] for z in final if z['model']==k and z['business']==b)
    c0=lookup('C0','pooled');l=lookup('C1','LoRA');s=lookup('C1','SD')
    x=sum(r['business']=='LoRA' for r in H.values())/len(H)
    close(c0,l*x+s*(1-x))
    put('registry/mixture.csv',[dict(label=name,LoRA_share=v,SD_share=1-v,LoRA_W=l,SD_W=s,mixed_W=l*v+s*(1-v),minus_C0_W=l*v+s*(1-v)-c0,
        basis='scenario share of occupied nodes at each instant' if name!='archive' else 'job share, not time share')
        for name,v in [('archive',x),('SD',0),('25pct',.25),('50pct',.5),('75pct',.75),('LoRA',1)]])
    print('forecast locked',len(preds),'fit records',len(pfit),'candidate records',len(final),'C0 / LoRA / SD',c0,l,s)
if __name__=='__main__':lock()
