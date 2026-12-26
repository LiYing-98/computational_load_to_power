"""Generate from plan + candidate registry only. No measurements or model refitting."""
from __future__ import annotations
import argparse, csv, hashlib, json, math
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
import numpy as np

J = 3_600_000
states = ('active','allocated_idle','other')
def require(ok,msg):
    if not ok:
        raise ValueError(msg)

def read(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def write(p,rows):
    p=Path(p)
    p.parent.mkdir(parents=True,exist_ok=True)
    it=iter(rows)
    first=next(it)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,list(first),lineterminator='\n')
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(it)

def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def dump(p,obj):
    p=Path(p)
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def digest(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()

def valid(x):
    return type(x) in (int,float) and math.isfinite(x) and x>=0

def integer(x):
    return type(x) is int and x>=0

def registry(p):
    models={}
    for r in read(p):
        k=r['registry_id']
        meta=dict(gpu=r['gpu'],cards=int(r['cards']),business=r['business'],tier=r['tier'],domain=r['domain'])
        require(meta['domain'] in ('card_share','group'),'domain')
        m=models.setdefault(k,dict(**meta,p={}))
        require(all(m[i]==v for i,v in meta.items()) and r['parameter'] not in m['p'],'registry')
        m['p'][r['parameter']]=float(r['value'])
    return models

def span(a,b):
    return {'start_s':a,'end_s':b}

def num(x):
    return f'{x:.12g}'

def label(cards):
    if not cards:
        return ''
    cards=sorted(cards)
    ranges=[[cards[0],cards[0]]]
    for x in cards[1:]:
        if x==ranges[-1][1]+1:
            ranges[-1][1]=x
        else:
            ranges.append([x,x])
    return ','.join(str(a) if a==b else f'{a}-{b}' for a,b in ranges)

def validate(plan,models):
    n,t=plan['installed'],plan['duration_s']
    require(integer(n) and n>0 and valid(t) and t>0,'horizon')
    require(datetime.fromisoformat(plan['origin']).tzinfo is not None,'timezone')
    for k in ['other_W_card','allocated_idle_W_card']:
        require(plan.get(k) is None or valid(plan[k]),'idle_power')
    ids=set()
    changes=defaultdict(list)
    changes[0]=[]
    changes[t]=[]
    for g in plan['groups']:
        k=g['id']
        require(k not in ids and not k.startswith('_'),'group_id')
        ids.add(k)
        a,b=g['start_s'],g.get('end_s',t)
        require(valid(a) and a<t,'start')
        require(valid(b) and a<b<=t,'end')
        cards=g['cards']
        require(cards and all(integer(c) and c<n for c in cards),'card_id')
        require(len(set(cards))==len(cards),'duplicate')
        require(g['mode'] in ('ongoing','enter','cold','warm','proxy','reserved'),'mode')
        require(g.get('age_s') is None or (valid(g['age_s']) and g['mode']=='ongoing'),'age')
        changes[a].append((1,k,cards))
        changes[b].append((-1,k,cards))
        model=models.get(g.get('registry_id'))
        if model:
            require(g['tier']!='B0' or not model['business'],'hidden_B0_scope')
            require(model['gpu']==plan['gpu'] and model['cards']==len(cards),'hardware_scope')
            require(model['tier']==g['tier'],'tier')
            require(g['tier']=='B0' or model['business']==g.get('business',''),'business')
        if g['mode']=='reserved':
            require(not g.get('registry_id'),'reserved_registry')
    occupied=set()
    unused=[]
    times=sorted(changes)
    for i,start in enumerate(times[:-1]):
        for sign,k,cards in sorted(changes[start]):
            if sign<0:
                occupied.difference_update(cards)
            else:
                require(occupied.isdisjoint(cards),'duplicate')
                occupied.update(cards)
        complement=set(range(n))-occupied
        if complement:
            if unused and unused[-1]['cards']==complement and unused[-1]['end_s']==start:
                unused[-1]['end_s']=times[i+1]
            else:
                unused.append(dict(id=f'_other{len(unused)}',cards=complement,mode='other',**span(start,times[i+1])))
    return plan['groups']+unused

def parameters(model,mode):
    p=model['p']
    require(all(valid(x) for x in p.values()),'power_or_time')
    require('base_W' in p,'base')
    d=e=0.
    if mode in ('enter','cold','warm'):
        require('start_s' in p and 'loss_Wh' in p,'no_start_params_use_proxy_explicitly')
        d,e=p['start_s'],p['loss_Wh']
        require(d>0 or e==0,'zero_d')
        require(d==0 or p['base_W']>=3600*e/d,'startup_negative')
    period=0.
    if 'high_s' in p:
        h,l=p['high_s'],p['low_s']
        period=h+l
        require(h>0 and l>0 and p['high_W']>=p['low_W'],'pulse')
        require(math.isclose(h*p['high_W']+l*p['low_W'],p['stage_W']*period,rel_tol=1e-10),'cycle_energy')
        require(p.get('stage_length_s',1)>0,'stage_length')
    return d,e,period

def phase_table(groups,models,seed):
    """One random draw per distinct batch. All draws occur once at plan compilation."""
    rng=np.random.Generator(np.random.PCG64(seed))
    draws={}
    phases={}
    for g in sorted(groups,key=lambda g:g['id']):
        model=models.get(g.get('registry_id'))
        if not model:
            continue
        d,e,period=parameters(model,g['mode'])
        if period:
            basis=g.get('phase_s')
            if basis=='random':
                batch=g.get('sync_group') or g['id']
                if batch not in draws:
                    draws[batch]=float(rng.random())
                basis=period*draws[batch]
            require(valid(basis) and basis<period,'phase')
            phases[g['id']]=basis
        else:
            require(g.get('phase_s') is None,'phase')
    return phases

def pieces(p,a,b,lo,hi,d,e,period,phase,age,ongoing):
    # All boundaries are absolute plan seconds, independent of the requested slice.
    def blocks():
        if not period:
            yield lo,hi,'base',p['base_W']
            return
        stage=a+p.get('stage_at_s',0)-(age or 0)
        finish=stage+p.get('stage_length_s',math.inf)
        if lo<stage:
            yield lo,min(stage,hi),'before',p['base_W']
        first=max(lo,stage)
        last=min(hi,finish)
        offset=max(a,stage)-phase
        if first<last:
            i=math.floor((first-offset)/period)-1
            while offset+i*period<last:
                u=offset+i*period
                v=offset+(i+1)*period
                for x,y,name in [(u,u+p['high_s'],'high'),(u+p['high_s'],v,'low')]:
                    left,right=max(x,first),min(y,last)
                    if left<right:
                        yield left,right,name,p[name+'_W']
                i+=1
        if hi>finish:
            yield max(lo,finish),hi,'after',p['base_W']
    for x,y,name,w in blocks():
        if d and x<a+d:
            z=min(y,a+d)
            adjusted=w-3600*e/d
            require(adjusted>=0,'joint_startup_negative')
            yield x,z,'startup+'+name,adjusted
            x=z
        if x<y:
            yield x,y,name,w

def generate(plan,models,seed=2412,state_in=None,until_s=None):
    """Half-open events. Serialized continuation needs the same external plan, library and seed."""
    groups=validate(plan,models)
    t=plan['duration_s']
    hi=t if until_s is None else until_s
    # CLI seeds supersede the optional default stored in the plan, including for identity.
    canonical=dict(plan,seed=seed) if 'seed' in plan else plan
    seal=digest([canonical,models,seed])
    if state_in is None:
        lo=0
        phases=phase_table(groups,models,seed)
    else:
        require(state_in['identity']==seal,'resume_mismatch')
        lo=state_in['next_s']
        phases=state_in['phase_at_entry_s']
        require(state_in['cursor_digest']==digest([seal,lo,phases]),'resume_corrupt')
    require(valid(lo) and valid(hi) and lo<hi<=t,'chunk')
    ref=dict(plan_id=plan['id'],scenario_id=plan['scenario'],seed=seed)
    status=[]
    events=[]
    live=[]
    for g in groups:
        a,b=g['start_s'],g.get('end_s',t)
        l,r=max(a,lo),min(b,hi)
        if l>=r:
            continue
        mode=g['mode']
        kind={'reserved':'allocated_idle','other':'other'}.get(mode,'active')
        count=len(g['cards'])
        reg=g.get('registry_id','')
        model=models.get(reg)
        phase=phases.get(g['id'])
        age=g.get('age_s')
        note=''
        period=d=0
        if kind!='active':
            watts=plan.get(kind+'_W_card')
            parts=[(l,r,kind,None if watts is None else count*watts)]
            if watts is None:
                note='no_'+kind+'_power'
        elif not model:
            note='unavailable_registry'
            parts=[(l,r,'unknown',None)]
        else:
            p=model['p']
            d,e,period=parameters(model,mode)
            multiplier=1 if model['domain']=='group' else count
            parts=[(x,y,s,w*multiplier) for x,y,s,w in pieces(p,a,b,l,r,d,e,period,phase,age,mode=='ongoing')]
        require(parts and parts[0][0]==l and parts[-1][1]==r and all(i[1]==j[0] for i,j in zip(parts,parts[1:])),'coverage')
        for x,y,name,w in parts:
            events.append(dict(**ref,group_key=g['id'],**span(x,y),state=kind,stage=name,cards=count,
                               domain='group',group_W=w,group_kWh=None if w is None else (y-x)*w/J,registry_id=reg,reason=note))
        kwh=None if note else math.fsum((y-x)*w/J for x,y,s,w in parts)
        status.append(dict(**ref,group_key=g['id'],**span(l,r),timezone=plan['origin'][-6:],clock_origin=plan['origin'],
                       installed_cards=plan['installed'],allocated_cards=0 if kind=='other' else count,running_cards=count if kind=='active' else 0,
                       state=kind,phase_basis=g.get('phase_s',''),start_mode=mode,sync_group=g.get('sync_group',''),gpu=plan['gpu'],
                       tier=g.get('tier',''),business='' if g.get('tier')=='B0' else g.get('business',''),registry_id=reg,
                       assumption=plan['assumption'],card_ids=label(g['cards']),phase_at_entry_s=phase,
                       age_s=age,group_W=None if note else kwh*J/(r-l),group_kWh=kwh,reason=note))
        if a<hi<b:
            after=dict(group_key=g['id'],elapsed_s=hi-a,remaining_schedule_s=b-hi,start_remaining_s=max(0,a+d-hi))
            if period:
                left=a+p.get('stage_at_s',0)-(age or 0)
                right=left+p.get('stage_length_s',math.inf)
                after['phase_s']=(hi-max(a,left)+phase)%period if left<=hi<right else None
                after['stage_remaining_s']=max(0,min(right,b)-max(hi,left))
            live.append(after)
    state=dict(identity=seal,next_s=hi,phase_at_entry_s=phases,cursor_digest=digest([seal,hi,phases]),live=live)
    return status,events,state

def aggregate(events,n):
    changes=defaultdict(list)
    for e in events:
        changes[e['start_s']].append((1,e))
        changes[e['end_s']].append((-1,e))
    times=sorted(changes)
    live={}
    out=[]
    for i,x in enumerate(times[:-1]):
        for sign,e in sorted(changes[x],key=lambda c:c[0]):
            k=e['group_key']
            if sign<0:
                del live[k]
            else:
                require(k not in live,'overlap')
                live[k]=e
        values=list(live.values())
        count=[sum(e['cards'] for e in values if e['state']==s) for s in states]
        missing=[sum(e['cards'] for e in values if e['state']==s and e['group_W'] is None) for s in states]
        watts=[math.fsum(e['group_W'] for e in values if e['state']==s and e['group_W'] is not None) for s in states]
        require(sum(count)==n and 0<=count[0]<=count[0]+count[1]<=n,'balance')
        out.append([x,times[i+1],*count,*missing,*watts])
    return np.asarray(out,float)

def curve(arr,step,offset=0.):
    """At window boundaries integrate affine cumulative card-seconds and joules."""
    a,b=arr[0,0],arr[-1,1]
    times=np.r_[arr[:,0],b]
    if step:
        first=offset+step*(math.floor((a-offset)/step)+1)
        edges=np.r_[a,np.arange(first,b,step),b]
    else:
        edges=np.array([a,b])
    excess=np.diff(times)[:,None]*arr[:,2:]
    cumulative=np.vstack([np.zeros(9),np.cumsum(excess,axis=0)])
    idx=np.clip(np.searchsorted(times,edges,'right')-1,0,len(arr)-1)
    values=np.diff(cumulative[idx]+(edges-times[idx])[:,None]*arr[idx,2:],axis=0)
    # Evaluate within-piece windows directly, avoiding cancellation on long horizons.
    same=np.searchsorted(times,edges[1:],side='left')-1==idx[:-1]
    values[same]=arr[idx[:-1][same],2:]*np.diff(edges)[same,None]
    # Unknown components must stay unknown even for very short gaps.
    unknown=np.zeros((len(edges)-1,3),bool)
    for j in range(3):
        cuts=arr[arr[:,5+j]>0,:2]
        if cuts.size:
            starts=np.searchsorted(edges,cuts[:,0],side='right')-1
            ends=np.searchsorted(edges,cuts[:,1],side='left')
            unknown[:,j]=np.cumsum(np.bincount(starts,minlength=len(edges))-np.bincount(ends,minlength=len(edges)))[:-1]>0
    return edges,values,unknown

def rows_of_curve(arr,step,plan,offset=0):
    edges,v,un=curve(arr,step,offset)
    epoch=datetime.fromisoformat(plan['origin'])
    for i,(x,y) in enumerate(zip(edges,edges[1:])):
        h=v[i,:3]/3600
        miss=v[i,3:6]/3600
        kwh=v[i,6:]/J
        known=sum(kwh) if sum(h)>sum(miss) else None
        total=None if un[i].any() else sum(kwh)
        yield dict(**span(x,y),local_start=(epoch+timedelta(seconds=x)).isoformat(),scale_s=step,partial=bool(step and y-x<step-1e-9),
                   installed_card_h=sum(h),allocated_card_h=h[0]+h[1],running_card_h=h[0],unknown_card_h=sum(miss),
                   active_unknown_h=miss[0],allocated_idle_unknown_h=miss[1],other_unknown_h=miss[2],
                   active_kWh=None if un[i,0] else kwh[0],allocated_idle_kWh=None if un[i,1] else kwh[1],other_kWh=None if un[i,2] else kwh[2],
                   known_kWh=known,total_kWh=total,mean_W=None if total is None else total*J/(y-x),
                   known_W=None if known is None else known*J/(y-x),running_fraction=h[0]/sum(h))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',required=True)
    parser.add_argument('--registry',required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--seed',type=int)
    parser.add_argument('--resume')
    parser.add_argument('--until',type=float)
    a=parser.parse_args()
    p=load(a.plan)
    seed=p.get('seed',2412) if a.seed is None else a.seed
    sched,events,state=generate(p,registry(a.registry),seed,load(a.resume) if a.resume else None,a.until)
    arr=aggregate(events,p['installed'])
    write(a.out/'groups.csv',sched)
    write(a.out/'intervals.csv',events)
    dump(a.out/'state.json',state)
    for step in p.get('scales_s',[60,900,3600]):
        require(step>0,'scale')
        epoch=datetime.fromisoformat(p['origin'])
        offset=-(epoch-epoch.replace(hour=0,minute=0,second=0,microsecond=0)).total_seconds()
        write(a.out/f'pool_{step}.csv',rows_of_curve(arr,step,p,offset))
    print('OK',p['id'],p['scenario'],'events',len(events),'unknown intervals',sum(e['group_W'] is None for e in events))
if __name__=='__main__':
    main()

