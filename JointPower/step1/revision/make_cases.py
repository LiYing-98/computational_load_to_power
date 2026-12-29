"""Deterministic, hand-specified within-day test cases only. Does not schedule business."""
from jp_io import *
from copy import deepcopy
import sys
def day(full):
    src=K/'fixtures/mini_2h'
    biz,c,site,w,_=read(src,branch=True)
    m=biz['manifest']
    for k in COLUMNS:
        for r in biz[k]:
            for col in ['start','end','submit']:
                if col in r:r[col]=(date(r[col])-timedelta(hours=12)).isoformat()
    for r in w:r['start']=(date(r['start'])-timedelta(hours=12)).isoformat()
    m.update(start='2026-01-01T11:00:00+08:00',end='2026-01-01T13:00:00+08:00')
    if full:
        data=K/'fixtures/continuous_72h'
        a,z=m['start'],m['end']
        m.update(start='2026-01-01T00:00:00+08:00',end='2026-01-02T00:00:00+08:00')
        for r in biz['host_states']+biz['inference_groups']:
            if r['start']==a:r['start']=m['start']
            if r['end']==z:r['end']=m['end']
        biz['inference_load']=[x for x in table(data/'business/inference_load.csv') if x['start']<m['end']]
        w=[x for x in table(data/'site/weather.csv') if x['start']<m['end']]
    for g in biz['inference_groups']:g.pop('gpu_model')
    m.update(business_version='R1b_fixed_inputs_v1',resolution_note='hourly_hold_with_job_events')
    c['profiles']['P_T'].update(rp_grade='sensitivity',rp_boundary='host_AC_minus_G_Cp',rp_state='active')
    return biz,c,site,w
def save(out,name,case):
    biz,cat,site,w=case
    b=out/name/'business';s=out/name/'site'
    b.mkdir(parents=True);s.mkdir()
    m=biz['manifest'];m['scenario_id']=name
    dump(b/'manifest.json',m)
    for k in COLUMNS:write(b/(k+'.csv'),biz[k],COLUMNS[k])
    dump(s/'site.json',site);dump(s/'power_catalog.json',cat)
    write(s/'weather.csv',w)
def nojob(case,mode='off'):
    b,c,_,_=case
    b['training_slots']=[];b['training_jobs']=[]
    b['host_states']=[r for r in b['host_states'] if r['host_id'].startswith('I')]
    for h in b['hosts']:
        if h['host_id'].startswith('T'):
            b['host_states'].append(dict(host_id=h['host_id'],start=b['manifest']['start'],end=b['manifest']['end'],state=mode,source='scenario'))
def make(out):
    out.mkdir(parents=True)
    d=day(True)
    save(out,'mixed',d)
    for mode in ('idle','off'):
        x=deepcopy(d);nojob(x,mode);save(out,'no_job_'+mode,x)
    x=deepcopy(d);x[3][8]['T_out_C']='14.99';save(out,'weather_gap',x)
    small=day(False)
    save(out,'within_day',small)
    x=deepcopy(small);b,c,_,_=x
    f=obj(ROOT/'cluster/step1/examples/live_new.json')['groups'][0]['gpu'][0]
    c['features']['DEP_NEW_L1']=f['features']
    b['inference_groups'][0].update(model_path='artifact',features_key='DEP_NEW_L1',ref_id=f['ref_id'],deployment_id='depNew')
    save(out,'artifact',x)
    x=deepcopy(small);b,c,_,_=x
    b['inference_groups'][0].update(ref_id='P999999');save(out,'missing_key',x)
    x=deepcopy(small);b,c,_,_=x
    b['inference_groups'][0].update(model_path='artifact',features_key='DEP_NEW_L1',ref_id='DEP_NEW')
    c.update(obj(K/'templates/new_deployment_L1.template.json'));save(out,'empty_features',x)
    x=deepcopy(small);b,c,_,_=x
    # Two distinct deployments on I1. I2 is in whole-host standby after explicit unloading.
    a,z=b['manifest']['start'],b['manifest']['end']
    cut='2026-01-01T12:00:00+08:00'
    g,dg=b['inference_groups']
    g['instances']='1';dg['end']=cut
    b['inference_slots']=[r for r in b['inference_slots'] if r['instance_id']!='A2']
    b['inference_groups'].append(dict(dg,group_id='B',service_id='svcB',deployment_id='dedicatedB',pool_mode='batch_only',instances='1',end=z))
    b['inference_slots'].append(dict(group_id='B',instance_id='B1',host_id='I1',slot='4'))
    b['inference_load']=[r for r in b['inference_load'] if r['group_id']!='D' or r['start']<cut]
    b['inference_load'].append(dict(group_id='B',start=a,duration_s='7200',rho_online_exec='0',rho_batch_exec='0.20',rho_exec='0.20'))
    c['batch_transfer']={'dedicatedB':'P0123 online curve on identical one-card B200 group, unvalidated batch scenario'}
    c['profiles']['P_H3'].update(standby_kW=0.17,standby_source='scenario')
    for r in b['host_states']:
        if r['host_id']=='I2':r['end']=cut
    b['host_states'].append(dict(host_id='I2',start=cut,end=z,state='standby',source='scenario'))
    for i,(state,W) in enumerate([('resident',200),('inactive',120),('bare',100)],5):
        b['card_states'].append(dict(host_id='I1',slot=str(i),start=a,end=z,state=state,power_key=state))
        c['card_profiles'][state]=dict(state=state,W=W,basis='Step1 scenario',gpu_model='B200')
    save(out,'unloaded',x)
    x=deepcopy(small);b,c,_,_=x
    for r in b['inference_load']:
        r.update(rho_online_exec='0.03' if r['start']==a else '0.16',
                 rho_batch_exec='0.20' if r['start']==a else '0.07',rho_exec='0.23')
    save(out,'equal_execution',x)
    x=deepcopy(small);b,c,_,_=x
    c['profiles']['P_T'].pop('Rp_W')
    c['profiles']['P_T'].update(borrow_profile='R_H100',rp_grade='matched_scenario',rp_source='synthetic donor for replacement test')
    c['profiles']['R_H100']=dict(R_W=250,basis='synthetic inference proxy',hardware_id='Kestrel',gpu_model='H100_SXM_80GB',
        installed_gpus=4,cpu_model='EPYC9554',sockets=2,cooling='air',boundary='host_AC_minus_G_Cp',state='active')
    save(out,'borrowed',x)
if __name__=='__main__':make(Path(sys.argv[1]))
