"""Additional JointPower checks only. G and J still run their full original checks."""
from decimal import Decimal, localcontext
from pathlib import Path
import csv, math, re, shutil, json
from inventory import N,J,G,ROOT,VER,sha,js,write,rows,table,digest
from make_cases import hashes

BASE='60c6e2eb415e77dfa30369062eb649cb47e84c1e7ce7a299e856901112051948'
MODEL='bb6c430dfa6b5aab7c5a31e14508e5ff4b27212f287250f84e66ed70013323d1'
COMMIT='9945bdfded764e3910944d83623a4272ef364c8f'
RULE='JP-rho-2/'+VER
INPUT=dict(schema_version='JP-annual-1.0',mode='planning',policy_version='JP-rho-1')
ATTR='hardware_id gpu_model installed_gpus cpu_model sockets cooling'.split()
RHO=['rho_online_exec','rho_batch_exec','rho_exec']
def require(ok,msg):
    if not ok:raise ValueError(msg)
def text(x):return isinstance(x,str) and bool(x.strip())
def state_records(b,c,sid):
    hosts={r['host_id']:r for r in rows(b/'hosts.csv')}
    records=[]
    for r in rows(b/'host_states.csv'):
        state=r['state']
        if state not in ('idle','standby','off'):continue
        h=hosts[r['host_id']]
        key=h['power_profile_id']
        p=c.get('profiles',{}).get(key)
        label=f"scenario={sid} host={r['host_id']} interval=[{r['start']},{r['end']}) profile={key} state={state} field="
        unchecked=[]
        if state!='off':
            field=state+'_kW'
            require(isinstance(p,dict),label+field+' missing profile')
            kw=p.get(field)
            require(type(kw) in (int,float) and kw>0 and kw<=1.7976931348623157e308,label+field+' positive finite number required')
            basis=p.get(state+'_source')
            require(text(basis),label+state+'_source nonblank text required')
            for a in ATTR:
                if a not in p:
                    unchecked.append(a)
                    continue
                val=p[a]
                if a in ('installed_gpus','sockets'):
                    same=(type(val)==int or (type(val)==str and re.fullmatch('[0-9]+',val))) and int(val)==int(h[a])
                else:same=text(val) and val==h[a]
                require(same,label+a+f' differs from host {h[a]}')
                if h[a]=='unspecified':unchecked.append(a)
        else:
            kw=0
            basis=r['source']
        records.append(dict(scenario_id=sid,host_id=r['host_id'],start=r['start'],end=r['end'],profile=key,state=state,kW=kw,source=basis,
                            match='off' if state=='off' else 'unverified' if unchecked else 'matched',unverified='|'.join(unchecked)))
    return records
def normalize(path,groups,sid):
    conversions=[]
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f,strict=True)
        require(reader.fieldnames and len(set(reader.fieldnames))==len(reader.fieldnames),'rho duplicate header')
        loads=list(reader)
    for i,r in enumerate(loads,2):
        require(None not in r and None not in r.values(),'rho ragged row')
        pos=f"scenario={sid} group={r['group_id']} start={r['start']} row={i} rho"
        d=[]
        for k in RHO:
            s=r[k]
            require(re.fullmatch(r'[+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?',s),pos+' invalid '+k)
            x=Decimal(s)
            require(x.is_finite() and 0<=x<=1,pos+' range '+k)
            require((x==0)==(float(x)==0) and (x==1)==(float(x)==1),pos+' precision changes endpoint '+k)
            if not re.fullmatch(r'(?:0|1)(?:\.[0-9]+)?|\.[0-9]+',s):
                new=format(x,'f') if x else '0'
                require(Decimal(new)==x,pos+' conversion')
                conversions.append(dict(row=i,group_id=r['group_id'],start=r['start'],field=k,original=s,effective=new))
                r[k]=new
            d.append(x)
        with localcontext() as ctx:
            ctx.prec=max(64,sum(len(r[k]) for k in RHO)+4)
            a,b,z=d
            total=a+b
            require(total<=1 and abs(total-z)<=Decimal('1e-12') and (total==0)==(z==0) and (total==1)==(z==1),pos+' sum')
            mode=groups[r['group_id']]['pool_mode']
            require((mode!='online_only' or b==0) and (mode!='batch_only' or a==0),pos+' pool conflict')
    return loads,conversions
def check(folder,temp,legacy):
    b=folder/'business'
    s=folder/'site'
    orig=hashes(folder)
    m=js(b/'manifest.json')
    c=js(s/'power_catalog.json')
    sid=m['scenario_id']
    for k,v in INPUT.items():require(m.get(k)==v,'input version conflict '+k)
    require(c.get('model_commit')==COMMIT,'catalog baseline mismatch model_commit')
    declarations={'power_rule':'JP-rho-1' if legacy else RULE,'rule':'JP-rho-1' if legacy else RULE,'model_version':BASE if legacy else MODEL}
    forbidden={'measured_reference_power_w','reference_w','original_group_w','planning_group_w','predicted_power_ratio','predicted_power_w','label','power_label','target_w','measured_power_w','group_gpu_kw'}
    def validate_declarations(obj,loc):
        if isinstance(obj,dict):
            for k,x in obj.items():
                require(k.lower() not in forbidden,loc+' prohibited prediction or label '+k)
                if k in declarations:require(x==declarations[k],loc+' version conflict '+k)
                validate_declarations(x,loc+'.'+k)
        elif isinstance(obj,list):
            for item in obj:validate_declarations(item,loc)
    for obj,file in [(m,'manifest'),(c,'catalog'),(js(s/'site.json'),'site')]:
        validate_declarations(obj,file)
    for f in [*b.glob('*.csv'),s/'weather.csv']:
        for row in rows(f):
            require(None not in row,'ragged '+f.name)
            validate_declarations(row,f.name)
    groups={g['group_id']:g for g in rows(b/'inference_groups.csv')}
    for g in groups.values():
        dep=g['deployment_id']
        if g['pool_mode']=='batch_only':
            transfer=c.get('batch_transfer')
            require(isinstance(transfer,dict) and text(transfer.get(dep)),f'scenario={sid} batch_transfer[{dep}] requires nonempty text')
            require(all(y['pool_mode']=='batch_only' or y['deployment_id']!=dep for y in groups.values()),'batch deployment conflict '+dep)
        if g['model_path']=='artifact':
            require(not re.fullmatch(r'P[0-9]+',g['ref_id']),'artifact historical ref_id')
    states=state_records(b,c,sid)
    loads,conversions=normalize(b/'inference_load.csv',groups,sid)
    effective=folder
    if conversions:
        effective=temp/'effective'
        for key in ('business','site'):shutil.copytree(folder/key,effective/key)
        table(effective/'business/inference_load.csv',loads)
    return effective,states,dict(scenario_id=sid,input_contract=INPUT,catalog_commit=COMMIT,conversions=conversions,
                     original_sha256=orig,effective_sha256=hashes(effective),request_rows=len(loads))
def validate_receipt(out,info,legacy=False):
    rt=js(out/'raw_inference/runtime.json')
    mf=js(out/'run_manifest.json')
    inv=js(out/'model_inventory.json')
    trace=rows(out/'inference_trace.csv')
    model=BASE if legacy else MODEL
    rule='JP-rho-1' if legacy else RULE
    require(not rt.get('startup_error'),'model startup failed '+str(rt.get('startup_error')))
    require(mf['inference']==rt,'runtime/manifest version conflict')
    require(mf['input_sha256']==info['effective_sha256'] and mf['catalog_commit']==COMMIT,'effective input changed')
    require(all(mf['business'].get(k)==v for k,v in INPUT.items()),'manifest input version')
    require(inv['registration']==BASE,'registration conflict')
    require(rt['rule']==rule and rt['model_version']==model,'runtime version conflict')
    if not legacy:
        require(rt['policy_version']==VER and rt['adapter_pins']==js(G/'adapter_pins.json'),'runtime policy conflict')
        require(mf['source_sha256']['planner_v1.py']==rt['adapter_pins']['bindings']['planner_v1.py']['result'],'planner identity conflict')
    require(len(trace)==info['request_rows'],'trace count conflict')
    for i,r in enumerate(trace):
        require(r['power_rule']==rule and r['model_version']==model and (legacy or r.get('policy_version')==VER),f'row {i} version conflict')
        require(r['transfer_validation_status']=='not_yet_validated',f'row {i} transfer claim')
    return dict(executed_rule=rt['rule'],actual_policy=rt.get('policy_version'),model_version=rt['model_version'],
                original_registration=inv['registration'],anomalies=inv['file_anomalies'],receipt_check='PASS',trace_rows=len(trace),
                entry_sha256={p.relative_to(ROOT).as_posix():sha(p) for p in [N/'preflight.py',N/'run_case.py',N/'worker.py',N/'make_cases.py',N/'inventory.py',J/'planning.py' if legacy else G/'joint_planning.py']})
