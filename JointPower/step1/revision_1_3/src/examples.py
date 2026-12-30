"""Scenario inputs and an explicit, narrow reader of the archived JP1.1 fixtures."""
from .schema import *
from .facility import make_site
from copy import deepcopy
import csv

OLD=N.parent/'revision_1_1'
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def slot(x): return [x['host_id'],int(x['slot'])]
def period(r): return dict(start=r['start'],end=iso(stamp(r['start'])+int(r['duration_s'])))
def direct(**kw): return dict(path='split',boundary='host_AC',source='JP12 synthetic controlled example',**kw)
def host(train=False,cards=8):
    return dict(hardware_id='Kestrel' if train else 'T8',cards=cards,gpu_model='H100' if train else 'B200',
        gpu_tdp_W=700 if train else 1000,cpu_model='EPYC9554' if train else 'unspecified',
        cpu_tdps_W=[360,360] if train else [None,None],states_W=dict(off=0,standby=170,idle=300,bare=60),
        states_source='JP12 explicit synthetic AC states, bare per GPU',
        platform='Kestrel_EPYC9554x2_H100x4' if train and cards==4 else 'scenario',
        power=direct(Rp_W=150) if train else direct(C_W=200,R_W=150))
def bind(c,key,slots,a,b):
    c['bindings'].setdefault(key,[]).append(dict(start=a,end=b,slots=deepcopy(slots)))
def site_change(case,site):
    case['config']['site']=site
    case['schedule']['meta'].update({k:site[k] for k in KEYS})
    return case
def base(hosts,t='2026-02-01T10:00:00+08:00',dt=900):
    u=iso(stamp(t)+dt)
    site=make_site(len(hosts),sum(x['cards'] for x in hosts.values()))
    meta=dict(schema_version='JP-annual-1.0',mode='planning',policy_version='JP-rho-1',business_version='JP12-manual-v1',
              timezone='Asia/Shanghai',source='synthetic')
    return site_change(dict(config=dict(hosts=hosts,bindings={},deployments={},catalog=[],donors={}),
        schedule=dict(meta=meta,start=t,end=u,states=[],jobs=[],loads=[],bare=[]),
        weather=[dict(start=t,end=u,T_out_C=27,solar_W_m2=100,source='synthetic')],actions=[]),site)
def legacy(name):
    import pandas as pd
    d=OLD/'cases'/name
    b=d/'business'
    meta=read(b/'manifest.json')
    a,u=meta['start'],meta['end']
    catalog=read(d/'site/power_catalog.json')
    hosts={}
    profiles=[]
    donors={}
    for r in rows(b/'hosts.csv'):
        h=r['host_id']
        ist=r['hardware_id']=='Kestrel'
        v=host(ist,int(r['installed_gpus']))
        need(r['gpu_model']==('H100_SXM_80GB' if ist else 'B200') and r['cpu_model']==v['cpu_model'] and int(r['sockets'])==2,'legacy hardware')
        v.pop('power')
        key=v['profile']=r['power_profile_id']
        p=catalog['profiles'][key]
        v['states_W']={'off':0,**{k:1000*p[k+'_kW'] for k in ('idle','standby') if k+'_kW' in p},
            **{k:x['W'] for k,x in catalog['card_profiles'].items() if x['gpu_model']==v['gpu_model']}}
        v['states_source']='JP1.1 '+name+' explicit state catalog; off=0 by scenario'
        hosts[h]=v
        if not any(x['key']==key for x in profiles):
            q=dict(key=key,hardware=signature(v),state='training' if ist else 'inference',start=a,end=u,
                   boundary='host_AC',source='JP1.1 cases/'+name+'/site/power_catalog.json#'+key,
                   path='split',**{k:p[k] for k in ('C_W','R_W','Rp_W') if k in p})
            if 'borrow_profile' in p:
                k=q['borrow']=p['borrow_profile']
                donor=catalog['profiles'][k]
                need(donor['gpu_model']==r['gpu_model'] and donor['cpu_model']==r['cpu_model'] and
                     donor['sockets']==2 and donor['installed_gpus']==v['cards'],'legacy donor')
                donors[k]=dict(hardware=signature(v),state=donor['state'],source=donor['basis'],
                               boundary=donor['boundary'],R_W=donor['R_W'],donor_host=k)
            profiles.append(q)
    case=base(hosts,a,stamp(u)-stamp(a))
    c,s=case['config'],case['schedule']
    s.update(meta=meta,states=rows(b/'host_states.csv'),bare=[dict(r,slot=int(r['slot'])) for r in rows(b/'card_states.csv')])
    c.update(catalog=profiles,donors=donors)
    site_change(case,make_site(len(hosts),sum(x['cards'] for x in hosts.values()),legacy=True))
    features=pd.read_parquet(ROOT/'step8/01_data/04_model_inputs/confirmatory/L1/X_L1.parquet').set_index('paper_row_id',verify_integrity=True)
    instances={}
    for r in rows(b/'inference_slots.csv'):
        instances.setdefault(r['group_id'],{}).setdefault(r['instance_id'],[]).append(slot(r))
    for g in rows(b/'inference_groups.csv'):
        key=g['group_id']
        ref=g['ref_id']
        if g['model_path']=='artifact':
            x=catalog['features'][g['features_key']]
            need(any(v is not None for v in x.values()) and x.get('x_hardware_num_gpus') is not None,'legacy unresolved features '+ref)
        else:
            need(ref in features.index,'unknown legacy reference '+ref)
            x=features.loc[ref].drop(['diag_model_id','run_key']).to_dict()
            x={k:None if pd.isna(v) else v for k,v in x.items()}
        need(len(instances[key])==int(g['instances']),'legacy instance count')
        c['deployments'][key]=dict(L='L1',B='B3',features=x,cards=int(g['cards_per_instance']),
            instances=list(instances[key]),deployment_id=g['deployment_id'],service_id=g['service_id'],origin=g)
        for k,v in instances[key].items(): bind(c,'instance/'+k,v,g['start'],g['end'])
    for r in rows(b/'inference_load.csv'):
        s['loads'].append(dict(**period(r),group=r['group_id'],instances=instances[r['group_id']],unit='fraction',
            **{k:r[k] for k in ('rho_exec','rho_online_exec','rho_batch_exec')}))
    for j in rows(b/'training_jobs.csv'):
        k=j['job_id']
        slots=[slot(r) for r in rows(b/'training_slots.csv') if r['job_id']==k and (r['start'],r['end'])==(j['start'],j['end'])]
        need(j['template_id']=='SD-16-H100','legacy template')
        s['jobs'].append(dict(j,N=int(j['allocated_gpus']),template='SD',slots=slots))
        bind(c,'job/'+k,slots,j['start'],j['end'])
    case['weather']=[dict(**period(x),T_out_C=float(x['T_out_C']),solar_W_m2=float(x['solar_W_m2']),source=x['source'])
                     for x in rows(d/'site/weather.csv')]
    return case

def state(s,h,mode,a=None,b=None):
    s['states'].append(dict(host_id=h,state=mode,start=a or s['start'],end=b or s['end']))
def slots(h,a=0,b=4): return [[h,i] for i in range(a,b)]
def deploy(case,g,items,l='L3',b='B3',on='0.03',batch='0.20',rho='0.23'):
    c,s=case['config'],case['schedule']
    f=read(N/'task12/acceptance/common_features_P0010.json')['features']
    c['deployments'][g]=dict(deployment_id='dep_'+g,service_id='svc_'+g,L=l,B=b,features=f,cards=4,instances=list(items))
    for k,z in items.items(): bind(c,'instance/'+k,z,s['start'],s['end'])
    s['loads'].append(dict(group=g,instances=items,start=s['start'],end=s['end'],unit='fraction',
                            rho_exec=rho,rho_online_exec=on,rho_batch_exec=batch))
def inference(large=False,cross=False):
    x=base({'H1':host(),'H2':host()} if large else {'H1':host(False,4)})
    s=x['schedule']
    for h in x['config']['hosts']: state(s,h,'inference')
    items={'i1':slots('H1')}
    if large:
        items.update(i2=slots('H1',4,8),i3=slots('H2'))
        if cross:
            items.update(i2=slots('H1',4,6)+slots('H2',2,4),i3=slots('H2',0,2)+slots('H1',6,8))
        s['bare']=[dict(host_id='H2',slot=i,start=s['start'],end=s['end']) for i in range(4,8)]
    deploy(x,'G',items)
    return x
def job(x,key,ss,a,b,**kw):
    x['schedule']['jobs'].append(dict(job_id=key,start=a,end=b,N=len(ss),slots=ss,**kw))
    bind(x['config'],'job/'+key,ss,a,b)
def trains(cards,n,nh=None):
    h=nh or math.ceil(n/cards)
    x=base({str(i):host(True,cards) for i in range(h)})
    s=x['schedule']
    allslots=[]
    for i in range(h):
        state(s,str(i),'training')
        allslots+=slots(str(i),0,cards)
    job(x,'task',allslots[:n],s['start'],s['end'],template='B0',business='unknown',basis='S01 pooled training scenario')
    s['bare']=[dict(host_id=k,slot=i,start=s['start'],end=s['end']) for k,i in allslots[n:]]
    return x
def midnight():
    x=base({'T':host(True,4)},'2026-01-31T23:44:52+08:00',2036)
    s=x['schedule']
    t=stamp(s['start'])
    def at(i): return iso(t+i)
    for k,l,r,n in [('started',-221,798,3),('unfinished',1071,2711,4)]:
        job(x,k,slots('T',0,n),at(l),at(r),template='SD')
        state(s,'T','training',at(l),at(r))
        if n==3: s['bare'].append(dict(host_id='T',slot=3,start=at(l),end=at(r)))
    state(s,'T','idle',at(798),at(1071))
    s['cuts']=[at(1256)]
    x['weather']=[dict(start=at(0),end=at(981),T_out_C=-5,solar_W_m2=0,source='synthetic'),
                  dict(start=at(981),end=s['end'],T_out_C=27,solar_W_m2=0,source='synthetic')]
    return x

