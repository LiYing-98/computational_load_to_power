from common import *
from copy import deepcopy
J='Kestrel_EPYC9554x2_H100x4'
def old(k):return read(Q/f'plans/requests/{k}.json')
def base(n=1,biz='SD',m=1):
    d=old(biz)['rows'][0]
    return dict(platform=J,hosts=n,deployment=dict({k:v for k,v in d.items() if k not in ('host','job','platform','job_nodes')},job_nodes=m,independent_jobs=True))
def component():
    return dict(mode='components',source='declared artificial rack test C0',hosts=3,duration_s=1250,
        cards_W=[300,280,40,41],C_W=160,
        items={k:dict(id='item_'+k,state='included',source='artificial C0',dc_W=p) for k,p in zip(['memory','fabric','storage','board','cooling'],[36,24,7,33,18])},
        declared_complete=True,rails=[
            dict(id='cards',count=2,equal_share=True,load_keys=['G'],curve=[[100,.9],[500,.94]],rating_W=500,source='artificial C0'),
            dict(id='host',count=1,equal_share=True,load_keys=['C','memory','fabric','storage','board','cooling'],curve=[[50,.89],[450,.95]],rating_W=450,source='artificial C0')])
def metercase(n=1):
    return dict(op='meter_check',proof=dict(source='synthetic M',assets=['u'+str(i)for i in range(n)],all_inlets=True,all_cards=True,exclusive=True,time_aligned=True,
         same_state=True,meter_reset_absent=True,physical_meter=True,counter_domain='RAPL_top0+2_proxy'),
         energy=dict(op='energy',hosts=n,N=[1.02*n,'kWh',10,1210],G=[3000000*n,'J',10,1210],C=[80*n,'Wh',10,1210],C_domain='RAPL_top0+2_proxy'))
def mix():
    def unit(h,k,r):
        return dict(host=h,known_W=k,R_W=r,cpu_domain='RAPL_top0+2_proxy',R_domain='RAPL_top0+2_proxy')
    return dict(mode='portfolio',limit_W=9000,purpose='scenario',groups=[
        dict(job='A',job_nodes=1,members=[unit('h1',2711.1915450016313,270)],source='frozen SD + explicit what-if 270'),
        dict(job='B',job_nodes=2,members=[unit('h2',2627.1353738450402,310),unit('h3',2627.1353738450402,410)],source='frozen LoRA + explicit 310 and 410')])
def examples():
    x={'count10':dict(platform=J,hosts=10),'branch':dict(platform=J,hosts=1000,configuration='K768',duration_s=31536000),
       'sd10':base(10),'two_LoRA_jobs':dict(base(4,'LoRA',2),duration_s=900),'work':dict(base(),workload=dict(quantity_per_job=25000,unit='examples')),
       'mixed_budget':mix(),'board_complete':component(),'one_sided':dict(mode='specification',platform='DGX_H100',configuration='DGX_8',hosts=3,input_V=230,matched_spec=True,duration_s=900,limit_W=30000),
       'partial_slots':base(1),'no_deployment_size':base(2,'LoRA',2),'type_unknown':dict(platform='unmapped',hosts=2)}
    x['partial_slots']['deployment']['active']=[0,1]
    del x['no_deployment_size']['deployment']['job_nodes']
    x['work_rate']=deepcopy(x['work'])
    x['work_rate']['workload']['rate']=dict(per_second=20,unit='examples',source='demonstration only, whole-job rate',matched_job=True,includes_overheads=True)
    x['board_missing']=component();x['board_missing']['items']['fabric']=None
    x['empty_device']=component()
    x['empty_device']['items']['storage']=dict(id='empty',state='absent',source='inventory confirms no disk')
    x['empty_device']['rails'][1]['load_keys'].remove('storage')
    for n in [9,10,11]:
        x['case'+str(n)]=dict(mode='trial',request=dict(base(n),duration_s=900),limit_W=30000,trials=['min_10','min_20','min_same','redundant_same','redundant_outside'])
    for case in ['min_10','min_20','min_same','redundant_same','redundant_outside']:
        x[case]=dict(mode='trial',request=dict(base(10),duration_s=900),limit_W=30000,trials=[case])
    # Include real time intersections, changes from an independent job to a two-node job and a restart.
    u=old('SD')['rows'][0];v,w=old('LoRA')['rows']
    x['transition']=dict(mode='S01',origin_s=86100,duration_s=2130.25,grid_s=900,rows=[
        dict(u,job='j1',host='a',start_s=86100,end_s=86555.5),
        dict(v,job='j2',host='a',start_s=86555.5,end_s=87930.25),
        dict(w,job='j2',host='b',start_s=86555.5,end_s=87930.25),
        dict(u,job='j3',host='b',start_s=87930.25,end_s=88230.25)])
    return x
def invoke(x,entry='run.py',env=None):
    code=B/'prototype'/entry
    packet=x if type(x)==bytes else json.dumps(x,ensure_ascii=False,allow_nan=False).encode('utf-8')
    p=subprocess.run([sys.executable,'-B','-X','utf8',str(code)]+(['-'] if entry=='run.py'else []),input=packet,cwd=B,capture_output=True,
       env=dict(os.environ,EX1_FIXED=str(F),EX1_OUT=str(O),EX1_TRACE='')if env is None else env,timeout=135)
    if p.returncode!=0 or p.stderr:raise ValueError(redact(p.stderr.decode()[:750]),p.returncode)
    return json.loads(p.stdout)
def run():
    hist={}
    for name in ('frozen','minimal','synthetic'):hist.update(read(Q/f'plans/{name}.json'))
    meta={x['plan']:x for x in rows(Q/'plans/summary.csv')}
    assert hist.keys()==meta.keys()and len(hist)==12
    checks=[];out=[];trial=[]
    items={k:old(k)for k in meta};items.update(examples())
    for k,t in items.items():
        name='plans/requests/'+k+'.json';dest='plans/responses/'+k+'.json'
        save(name,t);v=invoke(t);save(dest,v)
        assert v['status'] in ('ok','partial'),(k,v.get('reasons'),v.get('missing'))
        if k in meta:
            eq=(hist[k]['response']==v['original'])
            assert eq and t==hist[k]['request'],k
            oldsummary=meta[k];errors=[]
            for key in ('duration_s','hosts','known_kW','known_kWh','full_kW','full_kWh','unknown_hosts','unknown_node_h','unit_kW_per_W','unit_kWh_per_W','scenario_kW','scenario_kWh'):
                if oldsummary[key]=='':assert v.get(key)is None,(k,key,v.get(key))
                else:
                    assert v.get(key)is not None,(k,key)
                    errors.append(abs(float(oldsummary[key])-v[key]))
            assert max(errors)<1.e-8,(k,errors)
            checks.append(dict(name=k,request_same=True,original_return_same=eq,summary_max_abs=max(errors),source=oldsummary['source'],status='PASS'))
        for c in v.get('trial_cases',[]):trial.append(dict(plan_id=k,**{a:'|'.join(z)if type(z)==list else z for a,z in c.items()}))
        scope=t.get('mode','inventory')
        sample=t.get('request',t)
        config=sample.get('configuration',sample.get('platform',J if scope=='S01'else 'synthetic'))
        z=dict(plan_id=k,grade=v['grade'],configuration=config,scope=scope)
        for key in 'hosts duration_s unknown_node_h known_kW known_kWh engineering_kW engineering_kWh scenario_kW scenario_kWh validated_kW validated_kWh'.split():
            z[key]=v.get(key)
        z['missing']='|'.join(v.get('missing',[]));z['parameter_ids']='|'.join(v.get('parameter_ids',[]))
        z['limitations']=v.get('scope','')+'; '+('actual N unresolved'if v['grade']!='scenario'else 'synthetic/conditional only')
        for key in 'subtotal_kW subtotal_kWh full_kW full_kWh unknown_hosts complete_hosts scenario_known_kW scenario_known_kWh scenario_subtotal_kW scenario_subtotal_kWh unit_kW_per_W unit_kWh_per_W inventory_unit_kW_per_W inventory_unit_kWh_per_W upper_kW upper_kWh covered_dc_W_per_host'.split():
            z[key]=v.get(key)
        z.update(request=name,response=dest,entry='prototype/run.py',status=v['status'],workload_trial_duration_s=v.get('workload_trial',{}).get('duration_s'),workload_trial_known_kWh=v.get('workload_trial',{}).get('scenario_known_kWh'),matched_branches=len(v['branches'])if 'branches'in v else None)
        out.append(z)
    table('results/plans.csv',out);table('results/trials.csv',trial);table('tests/regression.csv',checks)
    print('plans',len(items),'legacy',len(checks),'trials',len(trial))
if __name__=='__main__':run()
