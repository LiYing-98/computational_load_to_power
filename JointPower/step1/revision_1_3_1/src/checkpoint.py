"""Evidence of immutable inputs for a bounded, left-closed time window.

No facility solver, training or predictor replay is required to verify a prefix.
The snapshot checksum and the comparison against resubmitted inputs are distinct.
"""
from collections import defaultdict
from itertools import pairwise
from decimal import Decimal
from .schema import active,digest,stamp,need,intervals

def _lock_bindings(c):
    # A weight's position refers to the registration order, never execution order.
    weights={}
    for g,d in c['deployments'].items():
        selected=d.get('slot_weights',{})
        need(isinstance(selected,dict),'invalid slot_weights for '+g)
        weights.update(selected)
    result={}
    for key,rows in c['bindings'].items():
        normalized=[]
        w=weights.get(key[9:]) if key.startswith('instance/') else None
        for row in rows:
            slots=row['slots']
            if w is not None and isinstance(w,list) and isinstance(slots,list) and len(w)==len(slots):
                slots=sorted(zip(slots,w),key=digest)
            elif isinstance(slots,list) and w is None:
                slots=sorted(slots,key=digest)
            normalized.append(dict(row,slots=slots))
        result[key]=digest(sorted(normalized,key=digest))
    return result

def lock(c,meta,models):
    """Preserve complete fixed configuration. Only remove meaningless container order."""
    parts={'meta':digest(meta),'models':models}
    for k,v in c.items():
        if k=='bindings':
            parts[k]=_lock_bindings(c)
        elif k=='deployments':
            parts[k]={}
            for g,d in v.items():
                fixed=dict(d,instances=sorted(d['instances']))
                if type(d.get('slot_weights')) is dict:
                    # The actual pairing is protected separately for every registration row.
                    fixed['slot_weights']={key:sorted(w,key=digest) if type(w) is list else w
                                          for key,w in d['slot_weights'].items()}
                parts[k][g]=digest(fixed)
        elif k in ('hosts','donors'):
            parts[k]={key:digest(q) for key,q in v.items()}
        elif k=='catalog':
            parts[k]=digest(sorted(v,key=digest))
        else:
            parts[k]=digest(v)
    return parts

def difference(a,b):
    """Return the first different object and both fingerprints (or absence)."""
    if not isinstance(a,dict) or not isinstance(b,dict):
        return 'missing or malformed proof'
    for group in sorted(a.keys()|b.keys()):
        x,y=a.get(group),b.get(group)
        if x==y:continue
        key=group
        if isinstance(x,dict) and isinstance(y,dict):
            obj=next(i for i in sorted(x.keys()|y.keys()) if x.get(i)!=y.get(i))
            x,y=x.get(obj),y.get(obj)
            key+='/'+obj
        return f'{key} old={x} supplied={y}'
    return ''

def table(s,weather,actions):
    return dict(jobs=s['jobs'],loads=s['loads'],states=s['states'],bare=s['bare'],
                weather=weather,actions=actions)

def _ratio_text(x):
    # Preserve exact supplied decimals across both the Python and decimal-aware CLI.
    # Avoid normalize(), whose rounding depends on the process decimal context.
    value=Decimal(str(x))
    need(value.is_finite(),'history loads non-finite execution ratio')
    d=value.as_tuple()
    a=list(d.digits)
    e=d.exponent
    while a and not a[-1]:
        a.pop()
        e+=1
    return (d.sign,a,e) if a else (0,[],0)

def proof(data,t):
    """Digest of each active identity, preserving multiplicity, raw facts and sources."""
    out={}
    for kind,rows in data.items():
        record=defaultdict(list)
        for row in active(rows,t):
            q={k:v for k,v in row.items() if k not in ('start','end','duration_s')}
            if kind=='jobs':
                obj=q['job_id']
                q.update(start=row['start'],end=row['end'],slots=sorted(q['slots']))
            elif kind=='loads':
                obj=q['group']
                q['instances']={i:sorted(slots) for i,slots in q['instances'].items()}
                for k in ('rho_exec','rho_batch_exec','rho_online_exec'):
                    q[k]=_ratio_text(q[k])
            elif kind=='states':
                obj=q['host_id']
            elif kind=='bare':
                obj=q['host_id']+'/'+str(q['slot'])
            else:
                obj='site'
            record[obj].append(digest(q))
        out[kind]={k:digest(sorted(v)) for k,v in sorted(record.items())}
    return out

def boundaries(data,c,s):
    rows=list(data.values())+[c.get('catalog',[])]+list(c['bindings'].values())
    return {v for seq in rows for r in seq for v in (r['start'],r['end'])}|set(s.get('cuts',[]))

def annotate(r,data,edges):
    t=r['start']
    return dict(r,natural_start=(t in edges or stamp(t)%900==0),proof=proof(data,t))

def conflict(origin,cut,t,u,reason):
    return ValueError(f'checkpoint history [{t},{u}) {reason}. '
                      f'补传并核对 [{origin},{cut})，回退到 {t} 之前可验证断点重放，'
                      f'否则从 {origin} 重算')

def verify(prior,s,c,weather,actions,data,edges,running_issue):
    """Examine every atomic interval induced by both old and newly supplied boundaries."""
    origin,cut=prior[0]['start'],s['start']
    window=dict(s,start=origin,end=cut)
    try:
        plan=intervals(c,window,weather,actions)
    except (KeyError,ValueError,TypeError) as e:
        raise conflict(origin,cut,origin,cut,f'input intervals {e}') from e
    points={r['start'] for r in prior}|{t for t,_,_ in plan}|{cut}
    i=0
    for t,u in pairwise(sorted(points)):
        if t==prior[i]['end']: i+=1
        old=prior[i]
        try:
            diff=difference(old.get('proof'),proof(data,t))
        except (KeyError,TypeError,ValueError,ArithmeticError) as e:
            raise conflict(origin,cut,t,u,f'invalid input {e}') from e
        if diff:
            raise conflict(origin,cut,t,u,diff+running_issue)
        if t!=old['start']:
            raise conflict(origin,cut,t,u,'integration boundary inserted at '+t)
        if t!=origin and old.get('natural_start') and t not in edges and stamp(t)%900!=0:
            raise conflict(origin,cut,t,u,'integration boundary removed at '+t)

def check_weights(prior,s,check):
    groups={g for r in prior for g in r['proof']['loads']}
    groups.update(r['group'] for r in s['loads'] if r['end']>s['start'] and r['start']<s['end'])
    for g in sorted(groups):
        row=check['models'][g]
        need(row['weights_ready'] is True,
             f"checkpoint model artifacts unavailable {g} {row['L']}/{row['B']} {row['weight_issues']}. "
             "恢复原工件并核验，版本变化须从起点重新计算")

