"""Extra checks of mixed coverage, malformed rows, unidentified cards and group-wide vetoes."""
import copy,math
from concurrent.futures import ThreadPoolExecutor
from ib_cases import V,read,dump,save,modules,exercise
def extras(repo,o):
    src=V/'src';gen,ev=modules(src)
    allcases=read(o/'audit/inputs.json')
    tasks=[]
    def case(k,x,plan,expect,mut=None,state=None):
        tasks.append((k,x,plan,expect,mut,state))
    # Test both sides and partial coverage with original line numbers still visible.
    for k,fields,reason in [
        ('zero',{'cards':0},'invalid_positive_card_count'),
        ('negative',{'cards':-1},'invalid_positive_card_count'),
        ('fraction',{'cards':16.5},'invalid_positive_card_count'),
        ('bool',{'cards':True},'invalid_positive_card_count'),
        ('missing_term',{'card_ids':'0-15,'},'invalid_card_ids'),
        ('negative_id',{'card_ids':'-1,1-15'},'invalid_card_ids'),
        ('large',{'card_ids':'0-1000000000'},'count_vs_ids'),
        ('masked_late',{'card_ids':'3-18','valid':0},'card_ids_conflict'),
        ('partial_count',{'card_ids':''},'count_only'),
        ('partial_unknown',{'card_ids':'','cards':''},'unverified'),
        ('mixed_anchored',{'card_ids':'8-15, 0 - 7'},'verified'),
        ('plan',{'plan_id':'conflict'},'reject_plan'),
        ('domain',{'domain':'export4'},'reject_domain'),
        ('zone',{'timezone':'+09:00'},'reject_clock'),
        ('epoch',{'clock_origin':'2027-01-01T00:01:00+08:00'},'reject_clock'),
        ('legacy',{'clock_origin':'','timezone':'','plan_id':''},'missing_clock_or_plan')]:
        x=copy.deepcopy(allcases['I14_calendar'])
        x['observations'][1].update(dict(card_ids='0-15'))
        x['observations'][1].update(fields)
        p=read(repo/x['catalog']/x['plan'])
        case('obs_'+k,x,p,reason)
        if k in ('legacy','masked_late','partial_unknown'):
            x=copy.deepcopy(x);x['clock']='relative'
            case('obs_'+k+'_relative',x,p,'verified' if k=='legacy' else reason)
    for k,mut,reason in [
        ('number',lambda p,q:p[1].update(cards=12),'count_vs_ids'),
        ('later',lambda p,q:p[1].update(card_ids='8-23'),'card_ids_conflict'),
        ('pred_partial',lambda p,q:p[1].update(card_ids=''),'count_only'),
        ('pred_missing',lambda p,q:p[0].update(card_ids='',cards=''),'unverified'),
        ('pred_series_only',lambda p,q:[r.update(card_ids='') for r in p],'count_only'),
        ('wrong_group',lambda p,q:q[0].update(group_key='h'),'reject_group'),
        ('no_intersection',lambda p,q:q[0].update(start_s=3600,end_s=7200,card_ids='1-16'),'card_ids_conflict'),
        ('earlier_unknown',lambda p,q:(q[0].update(card_ids='',cards=''),q[1].update(card_ids='16-31')),'card_ids_conflict'),
        ('other_group',lambda p,q:q.append(dict(q[0],group_key='h',card_ids='18')),'verified')]:
        x=copy.deepcopy(allcases['I14_relative' if k=='earlier_unknown' else 'I01_relative'])
        case('side_'+k,x,read(repo/x['catalog']/x['plan']),reason,mut)
    x=copy.deepcopy(allcases['B01']);base=read(repo/x['catalog']/x['plan'])
    for k,value,expect in [
        ('space',' \t  ','known'),('spaced_sd',' SD ','business_conflict'),('null',None,'business_not_string'),
        ('bool',False,'business_not_string'),('num',0,'business_not_string'),('list',[],'business_not_string'),('mapping',{},'business_not_string')]:
        p=copy.deepcopy(base);p['groups'][0]['business']=value
        case('B0_'+k,x,p,expect)
    env=gen.registry(repo/x['registry'])
    _,_,st=gen.generate(copy.deepcopy(base),env,x['seed'],until_s=900)
    case('resume_ok',x,copy.deepcopy(base),'known',state=st)
    p=copy.deepcopy(base);p['groups'][0]['business']='SD'
    case('resume_bad',x,p,'business_conflict',state=st)
    for k,tier,reg,outcome in [('no_parameter','B1','not_calibrated','known'),('bad_unknown','B0','not_calibrated','business_conflict'),
            ('bad_match','B0','S01_B0_4_full','business_conflict')]:
        p=copy.deepcopy(base);p['installed']=8
        p['groups'].append(dict(p['groups'][0],id='h',cards=[4,5,6,7],business='LoRA',tier=tier,registry_id=reg))
        case('multi_'+k,x,p,outcome)
    def run(t):
        k,x,p,expect,mut,state=t
        dest=o/'results/ib/extra'/k
        z=exercise(k,x,p,src,repo,o,dest,gen,ev,state,mut)
        why=z.get('reason','');code=why.split('reason=')[-1] if why else z.get('identity',z['status'])
        assert expect==code,(k,code,expect)
        if z['status']=='scored':
            assert z['n']==4 and abs(z['valid_s']-3600)<1e-6
            q=read(dest/'function.json')['scores'][1]
            if 'partial_unknown' in k:assert q['identity_observation_missing']==1
            if 'partial_count' in k:assert q['identity_observation_count_only']==1
            if 'pred_partial' in k:assert q['identity_prediction_count_only']==1
            if 'pred_missing' in k:assert q['identity_prediction_missing']==1
        if k=='multi_no_parameter':
            q=read(dest/'function.json')
            a,b=q['groups'];unknown=q['quarters']
            assert a['group_kWh']>0 and b['group_kWh'] is None and b['group_W'] is None
            assert math.isclose(sum(z['known_kWh'] for z in unknown),a['group_kWh'],rel_tol=0,abs_tol=1e-9)
            assert sum(z['active_unknown_h'] for z in unknown)==4 and all(z['total_kWh'] is None and z['mean_W'] is None for z in unknown)
        if k=='resume_ok':assert abs(z['group_kWh']-.75*z['group_W']/1000)<1e-9
        return dict(case=k,clock=x.get('clock',''),target='group g' if 'observations' in x else 'plan',expected=expect,actual=code,status=z['status'],reason=why,result='PASS',
                    evidence=(dest/'receipt.json').relative_to(o).as_posix())
    with ThreadPoolExecutor(max_workers=4) as pool:checks=list(pool.map(run,tasks))
    save(o/'audit/ib_extra.csv',checks)
    print('Additional IB checks (not part of 44):',len(checks),flush=True)
