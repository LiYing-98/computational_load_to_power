"""Change values and falsify inputs, through actual command-line interfaces in new processes."""
from plans import *
def mutated():
    result=[]
    def add(label,req,status='reject',**exp):result.append((label,deepcopy(req),status,exp))
    v=dict(op='sum',cards_W=[602,597,65,61],C_W=251,C_domain='package',R_W=194,R_domain='package')
    add('sum_changed',v,'ok',G_W=1325,N_W=1770)
    for r,x in [('wrong_scope',dict(R_domain='proxy_X')),('second_loss',dict(efficiency=.92)),('plus_B',dict(B_W=40)),('unknown_card',dict(cards_W=[500,True])),('negative_card',dict(cards_W=[500,-1])),('empty_slots',dict(cards_W=[])),('empty_domain',dict(R_domain='',C_domain='')),('one_domain_missing',dict(C_domain=None))]:
        add(r,dict(v,**x))
    add('null_idle',dict(v,cards_W=[300,300,None,51]),'partial',N_W=None,G_W=None)
    add('unit_B',dict(op='sum',cards_W=[5,20,0],B_W=7),'ok',N_W=32,G_W=25)
    add('proxy_Y',dict(v,C_domain='proxy_Y',R_domain='proxy_Y'),'ok',G_W=1325,N_W=1770)
    dc=dict(op='dc',cards_W=[500,500,20,40],C_W=220,other_dc_W=160,efficiency=.96)
    add('dc_changed',dc,'ok',loss_W=60,R_W=220,N_W=1500)
    add('dc_no_curve',dict(dc,efficiency=None),'partial',N_W=None,loss_W=None)
    for i,x in enumerate([0,1.02,True,'0.96',-.9]):add('efficiency_'+str(i),dict(dc,efficiency=x))
    e=dict(op='energy',hosts=1,N=[860,'Wh',11.25,1811.25],G=[.61,'kWh',11.25,1811.25],C=[180000,'J',11.25,1811.25])
    add('energy_changed',e,'ok',mean_B_W=500,mean_R_W=400,host_R_W=400)
    add('energy_shift',dict(e,G=[.61,'kWh',11.26,1811.26]))
    add('energy_unit',dict(e,N=[860,'W',11.25,1811.25]))
    add('energy_reset',dict(e,N=[-2,'J',11.25,1811.25]))
    add('energy_reverse',dict(e,N=[12,'J',1811.25,11.25]))
    add('energy_group',dict(e,hosts=3),'ok',mean_R_W=400,host_R_W=None)
    add('energy_B_only',{k:r for k,r in e.items()if k!='C'},'partial',mean_B_W=500,mean_R_W=None)
    add('energy_negative',dict(e,N=[600,'Wh',11.25,1811.25]),'ok',mean_B_W=-20,mean_R_W=-120)
    add('energy_proxy',dict(e,C_domain='proxy_A'),'ok',mean_R_proxy_W=400)
    cp=dict(op='capacity',planned_hosts=6,limit_W=12000,known_per_host_W=1700,trial_R_W=[299.99,300,300.01])
    add('capacity_equality',cp,'ok',max_hosts=[6,6,5],limit_R_W=300)
    add('whole_job',dict(cp,hosts_per_job=2),'ok',max_hosts=[6,6,4],max_jobs=[3,3,2])
    add('partial_block',dict(cp,hosts_per_job=4))
    add('negative_critical',dict(cp,known_per_host_W=2100),'ok',limit_R_W=-100)
    add('boolean_count',dict(cp,planned_hosts=True))
    bd=dict(op='budget',hosts=101,duration_h=8,reference_per_host_W=2000,tolerance_fraction=.02,overestimate_per_host_W=dict(G=15,C=5,R=22))
    add('budget_changed',bd,'ok',allow_R_W=20,delta_kWh=33.936,within_budget=False)
    add('no_headroom',dict(bd,overestimate_per_host_W=dict(G=38,C=2,R=0)),'ok',allow_R_W=0,remaining_positive=False,within_budget=True,guaranteed_given_absolute_bounds=False)
    add('opposite_signs',dict(bd,overestimate_per_host_W=dict(G=50,C=-10,R=-20)),'ok',allow_R_W=0,within_budget=True,shortfall_W=20,guaranteed_given_absolute_bounds=False)
    add('missing_time',dict(bd,duration_h=None),'partial',delta_kWh=None)
    add('legacy_injection',dict(old('SD'),R_W=1))
    y=old('SD');y['rows'][0]['gpu_W']=[140]*4;add('legacy_row_watts',y)
    y=old('SD');y['rows']*=2;add('duplicate_identical',y,'partial',known_kW=2.7111915450016313)
    y=old('SD');y['rows'].append(dict(y['rows'][0],job='overlap'));add('overlap',y)
    y=old('SD');y['rows'][0]['slots']=[0,1,1,3];add('duplicate_slot',y)
    y=old('SD');y['rows'][0]['active']=[0,1,2,4];add('unknown_slot',y)
    y=old('SD');y['rows'][0]['exclusive']=False;add('not_exclusive',y,'partial',known_kW=None)
    y=old('SD');y['rows'][0]['state']='standby';add('state_unknown',y,'partial',known_kW=None)
    y=old('LoRA');y['rows'][0]['model']='incorrect';add('group_metadata_conflict',y)
    add('card_split',old('four_spread'),'partial',known_kW=None,unknown_node_h=4)
    add('missing_member',old('LoRA_one_named'),'partial',known_kW=None,unknown_node_h=.25)
    add('partial_overlap',old('LoRA_staggered'),'partial',known_kW=2.6271353738450403,unknown_node_h=.5)
    add('snapshot',base(10),'partial',known_kWh=None,unknown_node_h=None,known_kW=27.11191545001631)
    add('no_group',base(3,'LoRA',2));add('not_integer',dict(base(),hosts=1.5))
    add('foo',dict(base(),R_W=900));add('unknown_type',dict(base(),platform='elsewhere'),'partial',known_kW=None)
    add('invalid_power_plan',dict(base(),duration_s=0))
    add('missing_occupancy',dict(platform=J,hosts=12),'partial',full_kW=None,unit_kW_per_W=.012)
    add('incomplete_size',examples()['no_deployment_size'],'partial',known_kW=None)
    add('no_duration_from_work',examples()['work'],'partial',duration_s=None,known_kWh=None)
    x=examples()['work_rate'];x['workload']['rate']['includes_overheads']=False;add('rate_mismatch',x)
    x=examples()['work_rate'];x['workload']['rate']['unit']='batches';add('rate_unit',x)
    add('work_plus_time',dict(examples()['work_rate'],duration_s=100))
    add('design_high_voltage',dict(examples()['one_sided'],input_V=277))
    add('design_other_machine',dict(examples()['one_sided'],platform=J))
    add('design_no_match',dict(examples()['one_sided'],matched_spec=False))
    add('trial_lora',dict(examples()['case9'],request=base(2,'LoRA',2)))
    add('trial_name',dict(examples()['case9'],trials=['invented']))
    add('heterogeneous',mix(),'ok',scenario_kW=8.955462292691712,within_budget=True)
    x=mix();x['groups'][1]['members'][1]['host']='h1';add('double_count_portfolio',x)
    x=mix();x['groups'][1]['members'].pop();add('portfolio_partial',x)
    x=mix();x['groups'][1]['members'][0]['R_domain']='package';add('portfolio_mix',x)
    x=component();x['rails'][0]['load_keys'].append('C');add('duplicate_DC',x)
    x=component();x['items']['cooling']['id']='item_fabric';add('component_overlap',x)
    x=component();x['rails'][0]['count']=1;add('overloaded_supply',x)
    x=component();x['rails'][0]['equal_share']=False;add('unreported_sharing',x)
    x=component();x['rails'][1]['curve'][0][0]=300;add('out_of_curve',x,'partial',scenario_kW=None)
    x=component();x['items']['storage']=None;add('component_missing',x,'partial',scenario_kW=None,covered_dc_W_per_host=932)
    x=component();x['items']['storage']['state']='absent';add('fake_absence',x)
    x=component();x['declared_complete']=False;add('insufficient_inventory',x,'partial',scenario_kW=None)
    x=component();x['rails'][1]['curve'][1][1]=1.01;add('curve_above_unity',x)
    for k in ['all_inlets','all_cards','time_aligned','exclusive','meter_reset_absent','physical_meter','same_state']:
        x=metercase();x['proof'][k]=False;add('meter_'+k,x)
    x=metercase(2);x['proof']['assets']=['a','a'];add('duplicate_asset',x)
    x=metercase(3);x['energy']['C_domain']='package';add('declared_domain_conflict',x)
    add('covered_single',metercase(),'ok',mean_B_W=560,mean_R_proxy_W=320,host_R_proxy_W=320)
    add('covered_group',metercase(2),'ok',mean_B_W=1120,mean_R_proxy_W=640,host_R_proxy_W=None)
    x=metercase();del x['energy']['C'];del x['energy']['C_domain'];x['proof']['counter_domain']=None
    add('verified_NG_only',x,'partial',mean_B_W=560,mean_R_W=None)
    add('unsupported_op',dict(op='false'))
    add('duplicate_key',b'{"op":"sum","cards_W":[1],"B_W":10,"B_W":100}')
    add('bad_nan',b'{"op":"sum","cards_W":[NaN],"B_W":10}')
    return result
def equal(x,y):
    if type(y)in(int,float):return type(x)in(int,float) and abs(x-y)<1.e-8
    return type(x)==type(y)and x==y
def run():
    checks=[];evidence=[];failed=[]
    for lab,x,status,exp in mutated():
        for entry in (['run.py','qa_adapter.py']if type(x)==dict and x.get('op') in ['sum','dc','energy','capacity','budget'] else ['run.py']):
            v=invoke(x,entry)
            vals=v.get('values',v);e=exp
            if entry=='qa_adapter.py':
                e={k:w for k,w in exp.items()if k not in ('guaranteed_given_absolute_bounds','remaining_positive','shortfall_W','max_jobs')}
            mistakes=[k for k,u in e.items() if k not in vals or not equal(vals[k],u)]
            good=v['status']==status and not mistakes
            if not good:failed.append((lab,entry,v.get('status'),mistakes,v.get('reasons',v.get('missing',[]))))
            checks.append(dict(test=lab,entry=entry,expected_status=status,actual_status=v['status'],checked='|'.join(e),result='PASS'if good else'FAIL'))
            evidence.append(dict(test=lab,entry=entry,request=x.decode()if type(x)==bytes else x,expected_status=status,expected_fields=e,actual=v))
    table('tests/changed.csv',checks);save('tests/changed.json',evidence)
    print(len(checks),'CLI calls',len({x['test'] for x in checks}),'variations',len(failed),'failures',failed[:8])
    assert not failed
if __name__=='__main__':run()
