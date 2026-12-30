"""Evidence of immutable inputs for a bounded, left-closed time window.

No facility solver, training or predictor replay is required to verify a prefix.
The snapshot checksum and the comparison against resubmitted inputs are distinct.
"""
from collections import defaultdict
from itertools import pairwise
from decimal import Decimal
from .schema import active,digest,stamp,need,intervals

def _lock_bindings(c):
    # Physical slots are sets within each original registered interval. Preserve
    # multiplicity until the physical validator has checked for duplicate cards.
    return {key:digest(sorted((dict(r,slots=sorted(r['slots'],key=digest))
                              for r in rows),key=digest))
            for key,rows in c['bindings'].items()}

def lock(c,meta,models):
    """Preserve complete fixed configuration. Only remove meaningless container order."""
    from .schema import normalize
    c=normalize(c)
    parts={'meta':digest(meta),'models':models,'emit_host_power':c.get('emit_host_power',False)}
    for k,v in c.items():
        if k=='bindings':
            parts[k]=_lock_bindings(c)
        elif k=='deployments':
            parts[k]={}
            for g,d in v.items():
                fixed=dict(d,instances=sorted(d['instances']))
                parts[k][g]=digest(fixed)
        elif k in ('hosts','donors'):
            parts[k]={key:digest(q) for key,q in v.items()}
        elif k=='emit_host_power':
            parts[k]=v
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

def assignment(row):
    """Canonical facts: retain explicit powers and their provenance, including
    source TDPs and original assignment times. duration_s is checked by intervals.
    """
    q={k:v for k,v in row.items() if k!='duration_s'}
    q.update(actual_start=row.get('actual_start',row['start']),
             actual_end=row.get('actual_end',row['end']),
             slots=sorted(list(x) for x in row['slots']))
    return q

def commitments(s,cut):
    """Keep only actually declared pending rows of jobs already running.
    An empty list denotes a pending assignment yet to be provided at a real
    registration boundary. Do not sign the weather or an unrelated future job.
    """
    started={r['job_id'] for r in s['jobs']
             if r['start']<cut and r.get('actual_start',r['start'])<cut<r.get('actual_end',r['end'])}
    table={key:[] for key in sorted(started)}
    for r in s['jobs']:
        if r['job_id'] in table and r['end']>cut:
            table[r['job_id']].append(assignment(r))
    for rows in table.values():rows.sort(key=lambda q:(q['start'],q['end'],digest(q)))
    return table

def verify_commitments(state,s,running_issue):
    """Compare every promised assignment, including rows beyond the new window.
    An extension after a committed prefix remains subject to the ordinary job and
    registration checks. Sorting and multiplicity prevent accidental substitutions.
    """
    old=state['commitments']
    cut=state['time']
    need(state.get('commitment_sha256')==digest(old),
         f'checkpoint {cut} commitment checksum. 补传原始断点或从起点重算')
    try:
        new=commitments(s,cut)
    except (TypeError,KeyError,ValueError,IndexError) as e:
        raise ValueError(f'checkpoint {cut} commitment {sorted(old)} invalid {e}. 补传作业行或重算') from e
    issues=[]
    for job,rows in old.items():
        if job not in new:
            issues.append((cut,rows[0]['end'] if rows else s['end'],job,'missing job'))
            continue
        given=new[job]
        for i,prior in enumerate(rows):
            now=given[i] if i<len(given) else None
            if now is not None and digest(prior)==digest(now):continue
            reason='missing assignment'
            if now is not None:
                fields=[k for k in sorted(prior.keys()|now.keys())
                        if k not in prior or k not in now or digest(prior[k])!=digest(now[k])]
                reason=f'fields={fields}'
            t=max(cut,min(prior['start'],now['start']) if now else prior['start'])
            u=min(prior['end'],now['end']) if now else prior['end']
            issues.append((t,u,job,f'{reason} old={digest(prior)} supplied={digest(now) if now else None}'))
            break
        else:
            # Extra rows that encroach on a locked interval are not extensions.
            if rows and len(given)>len(rows):
                first=given[len(rows)]
                if first['start']<rows[-1]['end']:
                    issues.append((max(cut,first['start']),first['end'],job,
                                   f'duplicate/overlapping assignment {digest(first)}'))
    if issues:
        t,u,job,reason=min(issues)
        raise ValueError(f'checkpoint {cut} commitment jobs/{job} [{t},{u}) {reason}{running_issue}. '
                         '补传原始分配行，变更须回退到首次签发该承诺前的可信断点，必要时从起点重算')

def proof(data,t):
    """Digest of each active identity, preserving multiplicity, raw facts and sources."""
    out={}
    for kind,rows in data.items():
        record=defaultdict(list)
        for row in active(rows,t):
            q={k:v for k,v in row.items() if k not in ('start','end','duration_s')}
            if kind=='jobs':
                obj=q['job_id']
                q.update(start=row['start'],end=row['end'],slots=sorted(list(x) for x in q['slots']))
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

