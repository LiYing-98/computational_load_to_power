"""JointPower Step1 1.3.1. Public interfaces. All electrical powers referenced to AC as documented."""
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
    applies=q.get('path')!='direct'
    audit=[]
    for item in cp:
        value=item['Cp_W']
        if not applies: reason='non-GPU B only, check component if present'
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
                          metering='split' if applies else 'direct B only')

def _host(h,st,hw,q,runs,bare,cp):
    result=dict(host_id=h,state=st,profile=q,allocation=runs,bare_slots=bare,installed=hw['cards'])
    if st in ('idle','off','standby'):
        w=hw.get('states_W',{}).get(st)
        return dict(result,whole_W=w,AC_W=w,path='whole',issue=None if w is not None else 'missing '+st)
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
    else:
        b=total([c,r])
    w=total([rg,bg,b])
    issues=[x for x,v in [('active GPUs',rg),('bare GPUs',bg),('non-GPU',b)] if v is None]
    return dict(result,active_W=rg,bare_W=bg,C_W=c,R_W=r,B_W=b,AC_W=w,path=path,issue=issues or None)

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
            factors,basis,limits=allocation(c,dep,key,slots,t)
            effective=total(v for v,_ in limits)
            request,z=gpu.metered(dep,rho,limits,effective,cache)
            receipts.append(dict(group=group,instance_id=key,slots=slots,limits=limits,weights=factors,
                            basis=basis,request=request,inputs={k:v for k,v in row.items() if k!='instances'},**z))
            assigned=[]
            for h in sorted({h for h,i in slots}):
                card_ids=[i for a,i in slots if a==h]
                part=fsum(x for (a,i),x in zip(slots,factors) if a==h)
                value=None if z['used_W'] is None else z['used_W']*part
                alloc[h].append(dict(instance_id=key,slots=card_ids,fraction=part,W=value))
                assigned.append(value)
            if z['used_W'] is not None:
                need(isclose(fsum(assigned),z['used_W'],rel_tol=1e-9,abs_tol=1e-6),
                     f'[{t},{u}) instance {key} host allocation does not conserve GPU power')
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
    def kw(k,state=None,path=None):
        p=total(r[k] for r in records if k in r and (state is None or state==r['state']) and (path is None or r['path']==path))
        return p/1000 if p is not None else None
    power=dict(infer_gpu=kw('active_W','inference'),train_gpu=kw('active_W','training'),
               bare=kw('bare_W'),whole=kw('whole_W'),non_gpu=kw('B_W'),direct=kw('B_W',path='direct'),server=kw('AC_W'))
    for state_name,prefix in [('training','train'),('inference','infer')]:
        for field,name in [('C_W','cpu'),('R_W','residual')]:
            power[prefix+'_'+name]=kw(field,state_name)
    # Partial subtotals contain only resolved devices. Never feed a subtotal into cooling or PSD.
    power['resolved_hosts']=fsum(h['AC_W'] for h in records if h['AC_W'] is not None)/1000
    power['resolved_instances']=fsum(g['used_W'] for g in receipts if g['used_W'] is not None)/1000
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
                training=trained,facility=y,layout=layout)

