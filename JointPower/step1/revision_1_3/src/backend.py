"""JointPower Step1 1.3. Public interfaces. All electrical powers referenced to AC as documented."""
from .schema import (N,ROOT,RULES,digest,read,save,num,stamp,iso,active,frame,limit,ratio,
                     intervals,prepare,validate_config,resolve_models,need)
from . import facility,gpu,train
from collections import defaultdict
from math import fsum,isclose
import hashlib

def total(values):
    a=list(values)
    return None if None in a else fsum(a)

def models():
    files=['Training/step4/revision/registry/parameters.csv','Training/step5/revision/registry/candidates.csv',
           'Training/step7/revision/parameters/frozen.csv','Training/step7/revision/prototype/run.py',
           'step8/revision_2/pins.json','step8_exp_1_2/03_modeling/candidate_lock.json',
           'step8/revision_2/predict.py','step8_exp_1_2/revision_2/raw_ratio_v2.py',
           'step8/scripts/features.py','step8/scripts/master.py','step8/revision_2/validation.py',
           'step8/02_feature_engineering/feature_contract.json',
           'step8/01_data/06_manifests/source_manifest.json','step8/01_data/06_manifests/method_evidence_manifest.json',
           'step8/01_data/01_source_snapshot/step5/config/gpu_hardware_specs.json',
           'step8/01_data/01_source_snapshot/step3/analysis/model_architecture_features.parquet',
           'step3/scripts/reconstruct_planned_workload.py','step8_exp_1_2/00_protocol/model_protocol.json',
           'step8_exp_1_2/revision_2/standard.py','Training/step5/revision/registry/applicability.csv']
    files+=list(facility.ENTRIES)+[p.relative_to(ROOT).as_posix() for p in sorted((N/'src').glob('*.py'))]
    return digest([RULES,{f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files}])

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
    if b is not None and c is not None and r is not None:
        need(isclose(b,c+r,rel_tol=1e-9,abs_tol=1e-6),'B conflicts with split '+h)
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
            limits=[limit(hosts[h],i) for h,i in slots]
            effective=total(v for v,_ in limits)
            factors=dep.get('slot_weights',{}).get(key)
            cross=len({h for h,i in slots})>1
            if factors is None:
                types={hosts[h]['gpu_model'] for h,_ in slots}
                need(not cross or (len(set(x[0] for x in limits))==1 and limits[0][0] is not None
                     and len(types)==1 and all(types)),'cross-host needs weights '+key)
                factors=[1/len(slots)]*len(slots)
                basis='same type/limit, card share estimate' if cross else 'single host'
            else:
                need(dep.get('weight_source') and len(factors)==len(slots) and
                     abs(fsum(num(x,'weight') for x in factors)-1)<1e-12,'slot_weights')
                ordered=active(c['bindings']['instance/'+key],t)[0]['slots']
                slot_weight={tuple(slot):weight for slot,weight in zip(ordered,factors,strict=True)}
                factors=[slot_weight[tuple(slot)] for slot in slots]
                basis=dep['weight_source']
            # An immutable segment-local request key never outlives the validated physical config.
            request=digest([dep,rho,limits,RULES,gpu.ref.PINS.get(dep.get('L')),gpu.binding(dep['B']) if dep.get('B') in gpu.BS else None])
            if cache is not None and request in cache:
                z=dict(cache[request],cache_hit=True)
            else:
                try:
                    z=gpu.predict(dep,rho,effective)
                except (ValueError,FileNotFoundError) as e:
                    z=dict(used_W=None,L=dep.get('L'),B=dep.get('B'),rho=rho,error=str(e),cache_hit=False)
                if cache is not None and 'error' not in z: cache[request]=z
            receipts.append(dict(group=group,instance_id=key,slots=slots,limits=limits,weights=factors,
                            basis=basis,request=request,inputs={k:v for k,v in row.items() if k!='instances'},**z))
            for h in sorted({h for h,i in slots}):
                card_ids=[i for a,i in slots if a==h]
                part=fsum(x for (a,i),x in zip(slots,factors) if a==h)
                alloc[h].append(dict(instance_id=key,slots=card_ids,fraction=part,W=None if z['used_W'] is None else z['used_W']*part))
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
    records=[_host(h,st[h],hw,profiles[h],alloc[h],[[i,owner[h,i][1]] for i in range(hw['cards']) if owner.get((h,i),[None])[0]=='bare'],cp[h])
             for h,hw in hosts.items()]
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

def _compact(r):
    y=r['facility']
    return dict(start=r['start'],end=r['end'],duration_s=r['duration_s'],power_kW=r['power_kW'],
                train_facts=train.facts(r),thermal_sha256=digest(y['next_state']),facility={k:y.get(k) for k in ('valid_s','center_valid_s','known_cooling_kWh','known_loss_kWh',
                 'known_center_kWh','unmet_s','out_band_s','DX_s','FC_s','switches','cap_missed','reason')})

def _window(rows):
    seconds=sum(x['duration_s'] for x in rows)
    out=dict(start=rows[0]['start'],end=rows[-1]['end'],duration_s=seconds)
    for k in rows[0]['power_kW']:
        valid=0
        known=[]
        ok=True
        for r in rows:
            w=r['power_kW'][k]
            if w is not None:
                known.append(w*r['duration_s']/3600)
                valid+=r['duration_s']
            else:
                ok=False
                if k in ('cooling','center','loss'):
                    y=r['facility']
                    known.append(y['known_'+k+'_kWh'] or 0.)
                    valid+=y['valid_s' if k=='cooling' else 'center_valid_s']
        out[k+'_kWh']=fsum(known) if ok else None
        out['known_'+k+'_kWh']=fsum(known)
        out[k+'_valid_s']=valid
    for field in ('unmet_s','out_band_s','DX_s','FC_s','switches'):
        out[field]=sum(r['facility'][field] or 0 for r in rows)
    out['cap_missed_segments']=sum(bool(r['facility']['cap_missed']) for r in rows)
    out['coverage']=out['center_valid_s']/seconds
    out['mean_kW']=out['center_kWh']*3600/seconds if out['center_kWh'] is not None else None
    out['pue']=out['center_kWh']/out['it_kWh'] if out['it_kWh'] and out['center_kWh'] is not None else None
    return out

def _report(rows):
    summary=_window(rows)
    windows={}
    for name,size in [('quarter',900),('hour',3600)]:
        g=defaultdict(list)
        for r in rows: g[stamp(r['start'])//size].append(r)
        w=windows[name]=[_window(x) for x in g.values()]
        full=[x for x in w if x['duration_s']==size and x['mean_kW'] is not None]
        peak=max([x['mean_kW'] for x in full],default=None) if summary['center_kWh'] is not None else None
        summary['peak_'+name+'_kW']=peak
        summary['peak_'+name+'_at']=[x['start'] for x in full if x['mean_kW']==peak]
    p=summary['peak_quarter_kW']
    summary['load_factor']=summary['mean_kW']/p if p and all(x['duration_s']==900 for x in windows['quarter']) else None
    return dict(**windows,summary=summary)

def _running(s,t):
    jobs=[]
    for j in active(s['jobs'],t):
        left=j.get('actual_start',j['start'])
        if left<t:
            jobs.append(dict(identity=digest({k:v for k,v in j.items() if k not in ('start','end','slots','duration_s')}),
                             job_id=j['job_id'],N=j['N'],slots=sorted(j['slots']),
                             age_s=stamp(t)-stamp(left),actual_start=left,actual_end=j.get('actual_end',j['end'])))
    instances={r['group']:{i:sorted(slots) for i,slots in r['instances'].items()}
               for r in active(s['loads'],t) if r['start']<t}
    return dict(jobs=sorted(jobs,key=lambda j:j['job_id']),instances=instances)

def _one(rows,t,default):
    x=active(rows,t)
    need(len(x)<=1,'overlapping forcing '+t)
    return x[0] if x else default

def predict_snapshot(inputs,config,state=None):
    s=inputs['schedule']
    config,_=prepare(config,s)
    w,a=inputs.get('weather',[]),inputs.get('actions',[])
    steps=intervals(config,s,w,a,windows=False)
    need(len(steps)==1,'snapshot requires constant drivers')
    t,u,dt=steps[0]
    r=_compute(config,s,t,u,dt,_one(w,t,None),_one(a,t,{}),state,None)
    return dict(segment=r,next_state=r['facility']['next_state'],scope='center' if r['facility']['complete'] else 'partial',rules=RULES)

def simulate_period(schedule,config,weather,actions,state=None):
    s=schedule
    a=s['start']
    c,check=prepare(config,s)
    signature=digest([config,s['meta'],models()])
    if state is None:
        th=facility.initial(c['site'],a)
        prior=[]
    else:
        need(state['checksum']==digest({k:v for k,v in state.items() if k!='checksum'}),'checkpoint checksum')
        need(state.get('version')==RULES['checkpoint'] and state['time']==a and state['signature']==signature,
             'checkpoint time/site/version')
        need(all(d['weights_ready'] is not False for d in check['models'].values()), 'checkpoint model artifacts unavailable')
        need(state['running']==_running(s,a),'checkpoint job/instance identity')
        th=state['thermal']
        prior=state['history']
        need(th is not None and prior and prior[-1]['end']==a,'checkpoint state unavailable')
        need(th['start']==a,'checkpoint clock')
        need(th.get('version')==RULES['cooling'] and digest(th)==prior[-1].get('thermal_sha256'),
             'checkpoint thermal continuity')
        cursor=th['_origin']
        for old in prior:
            need(old['start']==cursor and old['duration_s']==stamp(old['end'])-stamp(cursor)>0 and
                 stamp(cursor)//900==(stamp(old['end'])-1)//900,'checkpoint history')
            cursor=old['end']
        previous=_report(prior)
        need(state['partial']=={w:previous[w][-1] for w,d in [('quarter',900),('hour',3600)] if stamp(a)%d},'checkpoint partial')
    rows=[]
    cache={} if c.get('cache',True) else None
    for t,u,dt in intervals(c,s,weather,actions):
        r=_compute(c,s,t,u,dt,_one(weather,t,None),_one(actions,t,{}),th,cache)
        rows.append(r)
        th=r['facility']['next_state']
    history=prior+[_compact(x) for x in rows]
    report=_report(history)
    report['training_stats']=train.summarize(history)
    cp=None
    if th is not None:
        cp=dict(time=s['end'],version=RULES['checkpoint'],signature=signature,thermal=th,running=_running(s,s['end']),history=history,
                partial={w:report[w][-1] for w,d in [('quarter',900),('hour',3600)] if stamp(s['end'])%d})
        cp['checksum']=digest(cp)
    return dict(**report,segments=rows,checkpoint=cp,rules=RULES,meta=s['meta'],validation=check,previous_segments=len(prior))

def resume_simulation(checkpoint,schedule,config,weather,actions):
    need(checkpoint is not None,'no valid checkpoint')
    return simulate_period(schedule,config,weather,actions,checkpoint)


