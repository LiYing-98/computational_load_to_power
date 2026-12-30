"""JointPower Step1 1.3.2. Public interfaces. All electrical powers referenced to AC as documented."""
from .schema import (N,ROOT,RULES,digest,read,save,num,stamp,iso,active,frame,limit,ratio,
                     allocation,check_non_gpu,need)
from . import facility,gpu,train
from collections import defaultdict
from math import fsum,isclose
import hashlib

def total(values):
    a=list(values)
    return None if None in a else fsum(a)

def _cpu(q,cp):
    # Job candidates have already been transformed by Step7/1.2. They describe a whole host.
    explicit='Cp_W' in q
    host=q.get('Cp_W')
    if explicit:
        if len(cp)>1:
            rule,basis='explicit_host_merge',q['source']
        elif q.get('override_job_cpu'):
            rule,basis='authorized_host_override',q['override_job_cpu_basis']
        else:
            rule,basis='host_profile',q['source']
        candidate=host
    elif len(cp)==1:
        rule,basis='job',cp[0]['source']
        candidate=cp[0]['Cp_W']
    else:
        rule,basis='unresolved',('no host merge basis' if cp else 'no CPU candidate')
        candidate=None
    applies=q.get('path')=='split'
    audit=[]
    for item in cp:
        value=item['Cp_W']
        if not q.get('path'): reason='no matched host profile'
        elif not applies: reason='non-GPU B only, check component if present'
        elif value is None: reason='candidate unavailable'
        elif not explicit: reason='single job' if len(cp)==1 else 'no host merge basis'
        elif len(cp)>1: reason='host merge replaces individual proxies'
        elif isclose(value,host,rel_tol=1e-9,abs_tol=1e-6): reason='same value counted on host once'
        else: reason='authorized override' if q.get('override_job_cpu') else 'host replaces model proxy'
        audit.append(dict(item,adopted=applies and not explicit and len(cp)==1 and value is not None,
                          disposition=reason))
    return candidate,dict(jobs=audit,host_Cp_W=host,host_source=q.get('source') if explicit else None,
                          rule=rule,basis=basis,comparison_Cp_W=candidate,
                          adopted_Cp_W=candidate if applies else None,
                          metering='split' if applies else ('direct B only' if q.get('path') else 'no profile'))

def _host(h,st,hw,q,runs,bare,cp):
    # Physical facts and component evidence only. No AC computation here.
    result=dict(host_id=h,state=st,profile=q,allocation=runs,bare_slots=bare,installed=hw['cards'])
    if st in ('idle','off','standby'):
        w=hw.get('states_W',{}).get(st)
        return dict(result,whole_W=w,path='whole',issue=None if w is not None else 'missing '+st)
    rg=total(r['W'] for r in runs)
    bg=total(hw.get('states_W',{}).get(mode) for i,mode in bare)
    path=q.get('path')
    if st=='training':
        c,result['cpu_resolution']=_cpu(q,cp)
        r=q.get('Rp_W')
    else:
        c,r=q.get('C_W'),q.get('R_W')
    b=q.get('B_W')
    # A model proxy not selected for a direct-B host is not an explicit CPU value.
    # Keep the pre-existing full-decomposition equality when both terms are known.
    origin=None
    check_c=c
    if st=='training' and len(cp)==1 and 'Cp_W' not in q:
        item=cp[0]
        origin=f"job {item['job_id']} {item['cpu_policy']} {item['source']}"
        if path=='direct' and item['cpu_policy']!='direct' and r is None:
            check_c=None
    check_non_gpu(h,st,q,check_c,origin)
    if path=='direct':
        c=r=None
    elif path=='split':
        b=total([c,r])
    else:
        c=r=b=None  # unmatched active host, even a job's CPU candidate is insufficient
    issues=[x for x,v in [('active GPUs',rg),('bare GPUs',bg),('non-GPU',b)] if v is None]
    return dict(result,active_W=rg,bare_W=bg,C_W=c,R_W=r,B_W=b,path=path,issue=issues or None)

def _host_detail(records,server_W):
    """Optional AC export, downstream of the cluster calculation. Never infer a missing AC."""
    for r in records:
        r['AC_W']=r['whole_W'] if r['path']=='whole' else total([r['active_W'],r['bare_W'],r['B_W']])
    if server_W is not None:
        check=total(h['AC_W'] for h in records)
        need(check is not None and isclose(check,server_W,rel_tol=1e-9,abs_tol=1e-6),
             'diagnostic host AC does not reconcile with component sum')
    return fsum(h['AC_W'] for h in records if h['AC_W'] is not None)

def _cluster(records,receipts,trained,hardware):
    """Compute in W.  Host AC is neither an input nor an intermediate quantity."""
    def known(values):
        return fsum(v for v in values if v is not None)
    def path_info(path,fields):
        rows=[r for r in records if r['path']==path]
        missing={}
        for r in rows:
            if path is None: missing[r['host_id']]=['no matched profile']
            else:
                lost=[f for f in fields if r[f] is None]
                if lost: missing[r['host_id']]=lost
        return dict(hosts=len(rows),known_hosts=len(rows)-len(missing),missing=missing,
                    known_W={f:known(r[f] for r in rows) for f in fields})
    cover={name:path_info(name,fields) for name,fields in (
        ('split',['C_W','R_W']),('direct',['B_W']),('whole',['whole_W']))}
    cover['unmatched']=path_info(None,[])
    def card_sum(key,values):
        entries=list(values)
        missing=[dict(host_id=h,slot=i,reason=reason) for h,i,w,reason in entries if w is None]
        cover[key]=dict(hosts=len({h for h,i,w,reason in entries}),cards=len(entries),
                        known_cards=len(entries)-len(missing),missing=missing,
                        known_W=known(w for h,i,w,reason in entries))
        return total(w for h,i,w,reason in entries)
    inf=card_sum('infer_gpu',((a['host_id'],a['slot'],a['used_W'],
                       r.get('error') or 'missing physical limit') for r in receipts for a in r['card_meter']))
    tr=card_sum('train_gpu',((h,a['slot'],a['used_W'],part['warnings'] or ['missing training GPU'])
                   for j in trained for h,part in j['hosts'].items() for a in part['cards']))
    bare=card_sum('bare',((r['host_id'],i,hardware[r['host_id']].get('states_W',{}).get(mode),
                            'missing '+mode+' W') for r in records for i,mode in r['bare_slots']))
    # An unmatched active machine contributes unknown to *both* split terms.
    split=[r for r in records if r['path'] in ('split',None)]
    c=total(r['C_W'] for r in split)
    rr=total(r['R_W'] for r in split)
    direct=total(r['B_W'] for r in records if r['path']=='direct')
    whole=total(r['whole_W'] for r in records if r['path']=='whole')
    gpu_total=total([inf,tr,bare])
    non_gpu=total([c,rr,direct])
    watts=dict(infer_gpu=inf,train_gpu=tr,bare=bare,gpu_total=gpu_total,
               cpu_split=c,residual_split=rr,direct=direct,whole=whole,non_gpu=non_gpu,
               server=total([gpu_total,non_gpu,whole]))
    # Legacy per-state decomposition remains unknown if a direct-B path is used.
    for state_name,prefix in [('training','train'),('inference','infer')]:
        for field,name in [('C_W','cpu'),('R_W','residual')]:
            watts[prefix+'_'+name]=total(r[field] for r in records if r['state']==state_name)
    watts['resolved_instances']=known(r['used_W'] for r in receipts)
    return watts,cover

def _compute(c,s,t,u,dt,weather,action,state,cache):
    st,loads,jobs,profiles,owner=frame(c,s,t,u)
    receipts=[]
    trained=[]
    alloc=defaultdict(list)
    cp=defaultdict(list)
    hosts=c['hosts']
    for row in loads:
        group=row['group']
        dep=c['deployments'][group]
        rho=ratio(row)
        for key,slots in row['instances'].items():
            limits=allocation(c,dep,key,slots,t)
            effective=total(v for v,_ in limits)  # diagnostic only
            request,z=gpu.metered(dep,rho,limits,effective,cache,slots)
            receipts.append(dict(group=group,instance_id=key,slots=slots,limits=limits,
                            request=request,inputs={k:v for k,v in row.items() if k!='instances'},**z))
            buckets=defaultdict(list)
            for (h,i),a in zip(slots,z['card_meter'],strict=True):
                need((a['host_id'],a['slot'])==(h,i),f'[{t},{u}) instance {key} card receipt address')
                buckets[h].append(a)
            placed=[]
            for h in sorted(buckets):
                cards=buckets[h]
                value=total(x['used_W'] for x in cards)
                alloc[h].append(dict(instance_id=key,slots=[a['slot'] for a in cards],W=value))
                placed.append(value)
            check=total(placed)
            need((z['used_W'] is None and check is None) or
                 (z['used_W'] is not None and check is not None and
                  isclose(check,z['used_W'],rel_tol=1e-9,abs_tol=1e-6)),
                 f'[{t},{u}) instance {key} card sum does not conserve GPU power')
    for j in jobs:
        age=stamp(t)-stamp(j.get('actual_start',j['start']))
        out=train.predict(dict(j,age_s=age,duration_s=dt),hosts)
        trained.append(dict(out,age_s=age,actual_start=j.get('actual_start',j['start']),actual_end=j.get('actual_end',j['end'])))
        for h,z in out['hosts'].items():
            direct=out['cpu_policy']=='direct'
            cp[h].append(dict(job_id=out['job_id'],Cp_W=z['Cp_W'],cpu_policy=out['cpu_policy'],
                              source=out['basis'] if direct else out['cpu_source'].get('ref'),
                              domain='explicit host candidate' if direct else out['cpu_domain'],
                              ratio=z['cpu_ratio'],route=out['route']))
            alloc[h].append(dict(job_id=j['job_id'],slots=[x['slot'] for x in z['cards']],W=z['G_W']))
    try:
        records=[_host(h,st[h],hw,profiles[h],alloc[h],[[i,owner[h,i][1]] for i in range(hw['cards']) if owner.get((h,i),[None])[0]=='bare'],cp[h])
             for h,hw in hosts.items()]
    except ValueError as exc:
        raise ValueError(f'[{t},{u}) {exc}') from exc
    watts,coverage=_cluster(records,receipts,trained,hosts)
    if c['emit_host_power']:
        watts['resolved_hosts']=_host_detail(records,watts['server'])
    power={k:v/1000 if v is not None else None for k,v in watts.items()}
    y=facility.point(c['site'],t,dt,power['server'],weather,action,state)
    # Retain the solver diagnostics, state transition, totals and a digest of internal substeps.
    sub=y['thermal'].pop('segments')
    y['substeps']=len(sub)
    y['substeps_sha256']=digest(sub)
    for k in ('shared','it','cooling','aux','loss','center'): power[k]=y[k+'_kW']
    by_group={}
    for g in sorted({x['group'] for x in receipts}):
        members=[x for x in receipts if x['group']==g]
        by_group[g]=dict(group_W=total(x['used_W'] for x in members),
            known_group_W=fsum(x['used_W'] for x in members if x['used_W'] is not None),
            known_instances=sum(x['used_W'] is not None for x in members),instances=len(members))
    registered={k:sorted(row['slots']) for k,rows in c['bindings'].items() for row in active(rows,t)}
    executed=defaultdict(list)
    for (h,i),(role,identity) in owner.items():
        if role!='bare':
            key=('job/' if role=='training' else 'instance/')+identity
            executed[key].append([h,i])
    exact={k:sorted(v) for k,v in executed.items()}
    need(registered==exact,'post-metering layout binding')
    layout=dict(registered_sha256=digest(registered),executed_sha256=digest(exact),
                objects=len(registered),active_slots=sum(map(len,exact.values())),conflicts=0)
    return dict(start=t,end=u,duration_s=dt,power_kW=power,groups=by_group,hosts=records,inference=receipts,
                training=trained,facility=y,layout=layout,coverage_by_path=coverage)

