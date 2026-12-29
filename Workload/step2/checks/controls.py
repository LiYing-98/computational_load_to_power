"""Post-generation test harness. Only tests and independent audits read expected outputs."""
from engine.base import *
from engine.inventory import normalize,budget
from engine.driver import plan
from engine.delivery import ratios
from engine import training,inference
from checks import train_tests,infer_tests
from checks.physical import fixtures,probe
from checks.reconcile import Evidence
from copy import deepcopy
import tempfile

def short(root,audit,bundle):
    c=load(root/'effective.json')
    first=datetime.fromisoformat(load(root/'run.json')['start'])
    check=Evidence()
    tr=c['training'];hours=load(root/'run.json')['hours']
    host_ids=[r['host_id'] for r in read_csv(root/'inventory.csv') if r['pool']=='training']
    state=tr['initial_state_at_first_period']
    orig=list(read_csv(root/'training/ledger.csv'))
    segments=[];g=c['synthetic_layout']['installed_gpus_per_host']
    cohort={r['group_id']:r['initial_batch_cohorts'] for r in c['inference']['groups']}
    base={k:list(read_csv(root/'inference'/k/'hourly.csv')) for k in cohort}
    for i in range(0,hours,24):
        begin=i*3600;end=begin+86400
        # C contains measured-to-second synthetic opening jobs only. No re-draw of demand.
        jobs=training.schedule([],host_ids,g,boundary=begin,initial=state)
        state=training.snapshot(jobs,end)
        node_s=card_s=0
        for j in jobs:
            dt=max(0,min(j['end'],end)-max(j['start'],begin))
            if dt:
                src=next(r for r in orig if r['job_id']==j['job_id'])
                assert all(int(src[k])==j[k] for k in ['start','submit','end','runtime_s','wait_s'])
                assert json.loads(src['hosts'])==j['hosts']
                node_s+=dt*len(j['hosts']);card_s+=dt*j['gpu_num']
        for r in c['inference']['groups']:
            name=r['group_id'];ref=base[name][i:i+24]
            resp,cohort[name],_=inference.batch_series(ref,r['beta'],r['batch_deadline_hours'],r['instances'],r['reserve_fraction'],first+timedelta(hours=i),cohort[name])
            for key in ['queue_start','queue_end','batch_served','batch_expired','rho_online_exec','rho_batch_exec','rho_exec','online_unserved']:
                check.num(f'day{i//24+1}/{name}/{key}',0,max(abs(D(x[key])-D(y[key])) for x,y in zip(resp,ref,strict=True)),'绝对差','daily_state',0)
        save(audit/f'day_{i//24+1}.json',dict(next_start=stamp(first,end),training=state,inference=cohort))
        state=load(audit/f'day_{i//24+1}.json')['training']
        cohort=load(audit/f'day_{i//24+1}.json')['inference']
        segments.append(dict(day=i//24+1,node_s=node_s,gpu_s=card_s,running=len(state['running']),waiting=len(state['queued']),mixed_end=base['Mixed'][i+23]['queue_end']))
    table(audit/'by_day.csv',segments)
    check.yes('cross_day_job_and_queue',all(r['running'] and D(r['mixed_end'])>0 for r in segments[:2]),'by_day.csv')
    for key in ['node_s','gpu_s']:
        check.num('three days '+key,load(root/'training/summary.json')['executed_'+key],sum(r[key] for r in segments),key,'by_day.csv')
    check.yes('end_state',state==load(root/'training/end_state.json'),'day_3.json')
    return check.finish(audit/'daily_checks.csv')

def controls(bundle):
    audit=ROOT/'audit';p=ROOT/'results/C_crossday'
    dt=audit/p.name;dt.mkdir(exist_ok=True)
    daily=short(p,dt,bundle)
    ref=load(ROOT/'source/checks/acceptance_reference.json')
    ck=Evidence()
    case=load(ROOT/'configs/A.json')
    for x in ref['budget_tests_using_A_unit']:
        inv=deepcopy(case['inventory'])
        inv.update({k:x[k] for k in ('training_share','it_capacity_mw')})
        y=budget(inv)
        for k in ['training_hosts','inference_hosts']:
            ck.num(str(x['it_capacity_mw'])+'/'+str(x['training_share'])+'/'+k,x[k],y[k],'台','budget_tests_using_A_unit')
    trial=training.fifo_example()
    z=ref['fifo_micro']
    for field,k in [('start','start_min'),('end','end_min'),('wait_s','wait_min')]:
        for j,a in z[k].items():ck.num(k+'/'+j,a*60,trial[j][field],'s','fifo_micro')
    ck.yes('oversize',trial['D']['status']=='rejected','fifo_micro')
    before=after=0
    for j in 'ABC':
        a,b=trial[j]['start'],trial[j]['end'];n=len(trial[j]['hosts'])
        before+=max(0,min(3600,b)-a)*n
        after+=max(0,b-max(a,3600))*n
    for key,v in zip(['executed_node_seconds','node_seconds_before_midnight','node_seconds_after_midnight'],[before+after,before,after]):
        ck.num(key,z[key],v,'台秒','fifo_micro')
    z=ref['batch_micro']
    micro=inference.batch_micro([1,D('0.9'),D('0.6')],D('0.2'),2,1,0,0)
    for key in ['batch_served','batch_expired','queue_at_end','rho_exec']:
        for i,v in enumerate(micro[key]):ck.num(key+str(i),z[key][i],v,'实例小时或比例','batch_micro','1e-12')
    vals=[('0','0'),('0.03','0'),('0.03','0.20'),('0.473','0'),('0.501','0'),('1','0')]
    raw=[dict(zip(('online','batch','total'),ratios(x,y,D(x)+D(y)))) for x,y in vals]
    table(audit/'continuous.csv',raw)
    for i,row in enumerate(read_csv(audit/'continuous.csv')):
        for k,t in enumerate(row.values()):ck.num('continuous'+str(i)+'/'+str(k),ref['continuous_examples'][i][k],t,'ratio','continuous.csv',0)
    bad=[]
    for route,value in [('year',0),('training.target_fraction',1.2),('inference.groups.0.group_id','__all__'),('training.target_node_hours',1),('training.month_factors',[1]*11),('training.month_factors',[0]*12),
      ('inventory.public_it_peak_kva',-1),('inventory.public_it_run_kva',100),('inventory.public_it_power_factor',D('NaN')),
      ('inventory.training_share',0),('inventory.it_capacity_mw',D('Infinity')),('inventory.node_capacity_kw',0),
      ('inference.groups.0.cards_per_instance',9),('inference.groups.0.instances',9999),('inference.month_factors',None),
      ('inference.groups.0.reserve_fraction',1.1),('inference.groups.0.alpha',None),('inference.groups.0.beta',-1),
      ('inference.groups.0.batch_deadline_hours',0),('inference.groups.0.pool_mode','online_only'),('inference.groups.0.instance_hosts',[])]:
        copy=deepcopy(case);p0=copy;parts=route.split('.')
        for k in parts[:-1]:p0=p0[int(k)] if k.isdigit() else p0[k]
        p0[parts[-1]]=value
        try:normalize(copy)
        except (ValueError,TypeError) as err:bad.append(dict(field=route,reason=str(err)))
        else:raise AssertionError('not rejected '+route)
    table(audit/'invalid.csv',bad)
    for idx,x in enumerate(bad):ck.yes('invalid '+str(idx)+' '+x['field'],bool(x['reason']),'invalid.csv')
    for tag,tests in [('train',train_tests),('infer',infer_tests)]:
        data=tests.run()
        save(audit/(tag+'_micro.json'),data)
        ck.yes(tag+' unit tests completed',bool(data),tag+'_micro.json')
    sample=fixtures(audit/'fixtures',bundle)
    ck.yes('2/24/72h and rejected variants',sample['passed'],'fixtures')
    small=probe(p/'business',bundle)
    save(dt/'jp_reader.json',small)
    ck.yes('generated 72h check_business',small['source_ok'],'jp_reader.json')
    print('sample reader',small.get('reader_ok'),small.get('reason'))
    ck.yes('daily comparison',daily>0,'daily_checks.csv')
    return ck.finish(audit/'controls.csv')
