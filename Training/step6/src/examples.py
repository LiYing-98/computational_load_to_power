"""Run real functions first. A separate process owns the official answer check."""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction as Q
import json
import subprocess
import sys

from base import B,K,O,save,sha,table,load
from meter import M_FIELDS,measure
from planner import (P_FIELDS,plan,sensitivity,packing,PLATFORM,PROXY,BUSINESS,
                     GPU,CPU)

CASES=K/'fixtures/cases.json'
CHECKS=[]


def invoke(group,request):
    """Only the request body is sent. Case IDs have no bearing on either engine."""
    if group=='meter':
        result=measure(request)
        [view]=result['windows']
        fields=M_FIELDS
    else:
        result=plan(request)
        view=result
        fields=P_FIELDS
    return result,{k:view[k] for k in fields}


def adapter(data):
    raw={}
    answers={}
    for group in ('meter','plan'):
        for label,request in data[group].items():
            response,answers[label]=invoke(group,request)
            raw[label]=dict(engine=group,request=request,response=response)
    return raw,answers


def external_check():
    proc=subprocess.run([sys.executable,'-B','fixtures/check.py',str(O/'tests/answers.json')],
                        cwd=K,capture_output=True)
    rec=dict(command='python -B fixtures/check.py <output>/tests/answers.json',cwd='kit',
             exit=proc.returncode,stdout=proc.stdout.decode(),stderr=proc.stderr.decode())
    save('tests/fixture_check.json',rec)
    assert proc.returncode==0,rec
    return json.loads(rec['stdout'])


def check(case,field,actual,expected,tol=0):
    delta=None
    if isinstance(expected,(Q,float,int)) and not isinstance(expected,bool):
        expected=float(expected)
        assert type(actual) in (int,float),(case,field,actual,expected)
        delta=abs(actual-expected)
        good=delta<=tol
    else:
        good=actual==expected and type(actual)==type(expected)
    CHECKS.append(dict(case=case,field=field,actual=actual,reference=expected,abs_delta=delta,
                       tolerance=tol,status='PASS' if good else 'FAIL'))
    assert good,CHECKS[-1]


def slow_meter_reference(case,request,response):
    """Independent 1-second expansion on integral synthetic inputs only."""
    if request['port']!='ac':
        check(case,'boundary',response['windows'][0]['status'],'reject')
        return
    if 'segments' in request:
        samples=[(n,g,c) for t,n,g,c in request['segments'] for _ in range(t)]
    else:
        names=['N',*['G'+str(i) for i in request['slots']],'C']
        def at(i,name):
            return next((w for a,b,w in request['channels'].get(name,[]) if a<=i<b),None)
        samples=[(at(i,'N'),[at(i,k) for k in names[1:-1]],at(i,'C'))
                 for i in range(request['duration_s'])]
    for j,window in enumerate(response['windows']):
        i=int(window['start_s'])
        end=int(window['end_s'])
        items=samples[i:end]
        for scope in ('NG','NGC'):
            ref=[(n,sum(gs),c) for n,gs,c in items if n is not None and None not in gs and
                 (scope=='NG' or c is not None)]
            label=f'{case}.{j}.{scope}'
            check(label,'seconds',window[scope+'_s'],len(ref))
            energy=sum(n-g for n,g,c in ref)
            check(label,'effective_B_kWh',window['masks'][scope]['observed_kWh'].get('B'),
                  Q(energy,3600000) if ref else None,1e-13)
            full=(len(items)==response['grid_s'] and len(ref)*20>=len(items)*19)
            check(label,'B_W',window['B_'+scope+'_W'],Q(energy,len(ref)) if full else None,1e-10)
            if scope=='NGC':
                e=sum(n-g-c for n,g,c in ref)
                for field,domain in [('R_W','package'),('R_proxy_W',PROXY)]:
                    check(label,field,window[field],Q(e,len(ref)) if full and request['cpu']==domain else None,
                          1e-10)


def slow_plan_reference(case,request,response):
    """Independent per-host rational sum on the exercise's one-span input schema."""
    entries={}
    for row in request['rows']:
        if ('B_W' in row and ('C_W' in row or 'R_W' in row)) or entries.setdefault(row['host'],row)!=row:
            check(case,'conflict',response['status'],'reject')
            return
    watts=[]
    for item in entries.values():
        p=[item['all_gpu_W'],item['B_W']] if 'B_W' in item else [item['all_gpu_W'],item['C_W'],item['R_W']]
        if None not in p:
            watts.append(sum(p))
    n=len(entries)-len(watts)
    check(case,'unknown_hosts',response['unknown_hosts'],n)
    check(case,'complete_hosts',response['complete_hosts'],len(watts))
    check(case,'subtotal_kW',response['subtotal_kW'],Q(sum(watts),1000),1e-12)
    check(case,'total_kW',response['total_kW'],None if n else Q(sum(watts),1000),1e-12)
    t=request['duration_s']
    check(case,'total_kWh',response['total_kWh'],Q(t*sum(watts),3_600_000) if t and not n else None,1e-12)


def probes(raw,answers):
    experiments=[]
    for i,(name,call) in enumerate(reversed(list(raw.items()))):
        origin=call['request']
        kind=call['engine']
        data=deepcopy(origin)
        if kind=='meter':
            slow_meter_reference(name,origin,call['response'])
            data['active'].reverse()
            data['slots'].reverse()
            for s in data['segments']:
                s[2].reverse()
            data['segments'].reverse()
        else:
            slow_plan_reference(name,origin,call['response'])
            data['rows'].reverse()
        scrambled={k:v for k,v in reversed(list(data.items()))}
        seq,_view=invoke(kind,scrambled)
        assert _view==answers[name]
        # Change a valid physical quantity or repair an invalid boundary. Never dispatch by ID.
        changed=deepcopy(origin)
        if kind=='meter':
            changed['port']='ac'
            for s in changed['segments']:
                s[1]+=31+i
                s[2]=[17 if p is None else p for p in s[2]]
        else:
            changed['rows']=changed['rows'][:1]
            r=changed['rows'][0]
            r['all_gpu_W']+=53+i
            if 'B_W' in r:
                r.pop('C_W',None)
                r.pop('R_W',None)
            elif r.get('R_W') is None:
                r['R_W']=144+i
            changed['duration_s']=1801+i
        alt,new=invoke(kind,changed)
        assert new!=answers[name],name
        if kind=='meter':
            slow_meter_reference('mutation.'+name,changed,alt)
        else:
            slow_plan_reference('mutation.'+name,changed,alt)
        experiments.append(dict(probe=i,source=name,order_invariant=True,changed_result=True,
            reordered_request=scrambled,reordered_response=seq,changed_request=changed,changed_response=alt))
    save('tests/perturbations.json',experiments)
    return len(experiments)


def extra_meter():
    # Unsynchronized boundaries, an internal missing card and a CPU gap in different windows.
    x=dict(port='ac',slots=[0,1],active=[0],cpu='package',duration_s=3671,
           channels={'N':[[0,902,700],[902,3671,600]],
                     'G0':[[0,830,200],[830,3671,220]],
                     'G1':[[930,3671,20],[0,890,20]],
                     'C':[[0,820,150],[849,3671,175]]})
    runs={}
    for width in (60,900,3600):
        resp=measure(x,width)
        assert resp['windows'][-1]['kind']=='tail'
        slow_meter_reference('independent_spans.'+str(width),x,resp)
        runs[str(width)]=dict(request=x,response=resp)
    y=dict(port='ac',slots=[0],active=[0],cpu='package',segments=[[51.5,700,[200],180]])
    short=measure(y)
    check('short','kind',short['windows'][0]['kind'],'short')
    check('short','seen',short['windows'][0]['NGC_s'],51.5)
    check('short','eligible_R',short['windows'][0]['R_W'],None)
    check('short','effective_R_kWh',short['windows'][0]['masks']['NGC']['observed_kWh']['R'],
          Q(320*103,2*3600000),1e-14)
    runs['short']=dict(request=y,response=short)
    bad={'shared_meter':dict(x,port='rack'),'inferred':dict(x,port='predicted'),
         'nested_cpu':dict(x,cpu='package+core'),'cross_host':dict(x,other_host='y'),
         'absent_cpu_with_value':dict(x,cpu='absent'),
         'duplicate_card':dict(x,slots=[0,0]),
         'overlap':dict(x,channels=dict(x['channels'],C=[[0,900,110],[899,1000,120]]))}
    for label,req in bad.items():
        resp=measure(req)
        check('meter.'+label,'route',resp['windows'][0]['status'],'reject')
        runs[label]=dict(request=req,response=resp)
    save('tests/meter_spans.json',runs)


def s01(business,hosts):
    return dict(mode='S01',duration_s=900,rows=[
        dict(host='K'+str(i),job='same_job',platform=PLATFORM,business=business,
             model=BUSINESS[business],state='active',exclusive=True,
             slots=[0,1,2,3],active=[0,1,2,3],job_nodes=hosts) for i in range(hosts)])


def requests():
    def sample(*entries,**extras):
        return dict(mode='synthetic',rows=list(entries),**extras)
    base=dict(host='A',state='training',slots=[0,1,2,3],active=[0,1],
              gpu_W=[220,220,20,20],B_W=320,assumption_id='demo_partial')
    single=dict(host='S',all_gpu_W=640,C_W=150,R_W=210,assumption_id='demo_full')
    proxy=dict(host='D',all_gpu_W=600,C_proxy_W=180,R_proxy_W=220,C_domain=PROXY,
               R_domain=PROXY,assumption_id='demo_proxy')
    pool=dict({k:v for k,v in base.items() if k!='host'},pool='A',members=['A1','A2'],
              independent=True,homogeneous=True)
    yield 'snapshot',sample(single)
    yield 'partial_cards',sample(base,duration_s=630)
    yield 'missing_idle',sample(dict(base,gpu_W=[220,220,None,20]),duration_s=630)
    yield 'mixed_unknown',sample(single,dict(base,B_W=None),duration_s=1250)
    yield 'unreported',sample(single,dict(base,end_s=450,start_s=0),duration_s=900)
    # One host-level hypothesis for a simultaneous mixed workload.
    yield 'co_resident',sample(dict(base,state='co_resident',job='joint',active=[0,1,2],
                                    gpu_W=[170,170,140,20],assumption_id='demo_joint'),duration_s=900)
    yield 'duplicate',sample(single,single,duration_s=900)
    yield 'proxy_ok',sample(proxy,duration_s=900)
    yield 'S01_SD',s01('SD',1)
    yield 'S01_LoRA',s01('LoRA',2)
    for width in (60,900,3600):
        yield 'midnight_'+str(width),sample(pool,
            dict(proxy,start_s=86360,end_s=87370.25),
            dict(proxy,start_s=87370.25,end_s=90031.5,all_gpu_W=900,assumption_id='demo_proxy_late'),
            duration_s=3671.5,origin_s=86360,grid_s=width)
    for key,counts in packing(4,4).items():
        group=[dict(host='H'+str(i),slots=[0,1,2,3],active=list(range(k)),
                    gpu_W=[None]*4,B_W=None,assumption_id='occupancy_only') for i,k in enumerate(counts)]
        yield 'packing_'+key,sample(*group,duration_s=3600)


def negative_controls():
    req=dict(requests())
    proxy=req['proxy_ok']['rows'][0]
    full=req['snapshot']['rows'][0]
    pool=req['midnight_900']['rows'][0]
    lo=s01('LoRA',2)['rows'][0]
    sd=s01('SD',1)['rows'][0]
    def run(label,data,verdict):
        result=plan(data)
        check('boundary.'+label,'status',result['status'],verdict)
        assert result['total_kW'] is None and result['total_kWh'] is None
        return dict(request=data,response=result)
    attacks={'proxy_mismatch':[dict(proxy,R_domain='package')],
             'proxy_unspecified':[dict(proxy,C_domain=None,R_domain=None)],
             'add_B':[dict(full,B_W=360)],
             'cross_route':[dict(full,R_proxy_W=210)],'duplicate_conflict':[full,dict(full,C_W=151)],
             'types':[full,dict(full,C_W=True)],'double_GPU':[dict(full,slots=[0],active=[0],gpu_W=[640])],
             'mixed_jobs':[dict(full,job='t1'),dict(full,job='t2')],
             'pool_shared':[dict(pool,independent=False)],'pool_heterogeneous':[dict(pool,homogeneous=False)],
             'pool_variation':[pool,dict(pool,members=['A3'],B_W=321)],
             'pool_alias':[pool,dict(full,host='A1')],'unapproved_telemetry':[dict(full,temperature=65)],
             'negative_power':[dict(full,R_W=-10)],'duplicate_slots':[dict(full,slots=[0,0],active=[0])]}
    cases={k:run(k,dict(rows=v),'reject') for k,v in attacks.items()}
    for name,row in [('partial_S01',dict(sd,active=[0,1])),('mixed_S01',dict(sd,exclusive=False)),
                     ('platform_S01',dict(sd,platform='other')),('business_S01',dict(sd,model='other')),
                     ('missing_peer',lo),('size_S01',dict(lo,job_nodes=1))]:
        result=run(name,dict(mode='S01',rows=[row]),'unknown')
        assert result['response']['known_component_kW'] is None
        cases[name]=result
    for label,rows in [('inject_R',[dict(sd,R_proxy_W=250)]),('excess_size',[sd,dict(sd,host='K2')])]:
        cases[label]=run(label,dict(mode='S01',rows=rows),'reject')
    cases['timed_conflict']=run('timed_conflict',dict(duration_s=900,rows=[full,
          dict(full,start_s=100,end_s=120,C_W=50)]),'reject')
    save('tests/planner_controls.json',cases)
    return len(cases)


def ledger(key,d):
    return dict(plan_id=key,start=d['start_s'],end=d['end_s'],physical_key=d['host'],node_count=1,
                state=d['state'],gpu_scope=d['gpu_scope'],route=d['route'],
                inputs_ref='plans/requests/'+key+'.json',method='|'.join(d['parameter_ids']),
                included_parts='|'.join(k for k,v in d['parts_W'].items() if v is not None),
                missing='|'.join(d['missing']),status=d['status'],known_component_kW=d['known_component_kW'],
                full_node_subtotal_kW=d['subtotal_kW'],total_kW=d['total_kW'],total_kWh=d['total_kWh'],
                unknown_nodes=int(bool(d['missing'])),unknown_node_h=d['unknown_node_h'],
                reason=' | '.join(d['reasons']),pool=d['pool'],job=d['job'],deduplicated=d['duplicates'],
                parts_W=json.dumps(d['parts_W'],separators=(',',':')),cpu_domain=d['cpu_domain'],
                evidence=d['evidence'],conditions=d['conditions'],
                **{k:json.dumps(d[k]) if d[k] is not None else None for k in ('slots','active','other_cards')})


def demonstrations():
    balances=[]
    summary=[]
    grids=[]
    outputs={}
    for key,req in requests():
        save('plans/requests/'+key+'.json',req)
        response=plan(req)
        assert response['status']!='reject',response
        assert response==plan(dict(req,rows=req['rows'][::-1])),key
        outputs[key]=response
        summary.append(dict(plan_id=key,**{k:v for k,v in response.items() if k not in ('ledger','grid','reasons')}))
        grids.extend(dict(plan_id=key,**d) for d in response['grid'])
        balances.extend(ledger(key,d) for d in response['ledger'])
    for width in (60,900,3600):
        key='midnight_'+str(width)
        out=outputs[key]
        # Direct rational integral of two constant plateaux, independent of grid or planner code.
        for j,record in enumerate([*out['grid'],out]):
            a=Q(str(record['start_s']))
            b=Q(str(record['end_s']))
            first=max(0,min(b,Q('87370.25'))-a)
            energy=Q(2600*first+2900*(b-a-first),3_600_000)
            check(key,f'integral_{j}',record['total_kWh'],energy,1e-12)
        check(key,'tail_s',out['grid'][-1]['end_s']-out['grid'][-1]['start_s'],Q('3671.5')%width)
        check(key,'unknown',out['unknown_node_h'],0)
    check('snapshot','time',outputs['snapshot']['total_kWh'],None)
    check('partial_cards','whole',outputs['partial_cards']['total_kW'],Q(4,5))
    check('missing_idle','whole',outputs['missing_idle']['total_kW'],None)
    check('missing_idle','components',outputs['missing_idle']['known_component_kW'],Q(780,1000))
    check('mixed_unknown','unknown_h',outputs['mixed_unknown']['unknown_node_h'],Q(1250,3600))
    check('mixed_unknown','subtotal',outputs['mixed_unknown']['subtotal_kW'],1)
    check('unreported','total',outputs['unreported']['total_kW'],None)
    check('unreported','gap_h',outputs['unreported']['unknown_node_h'],Q(1,8))
    check('unreported','subtotal',outputs['unreported']['subtotal_kW'],Q(7,5))
    check('duplicate','deduplicate',outputs['duplicate']['total_kW'],1)
    check('co_resident','single',outputs['co_resident']['total_kW'],Q(820,1000))
    for key,n in [('packing_concentrated',1),('packing_distributed',4)]:
        check(key,'missing_h',outputs[key]['unknown_node_h'],n)
        check(key,'unknown_W',outputs[key]['known_component_kW'],None)
    for key,hosts,g,c in [('S01_SD',1,'617.4074109131349','241.561901349092'),
                          ('S01_LoRA',2,'591.7095863223196','260.29702855576187')]:
        out=outputs[key]
        check(key,'component_kW',out['known_component_kW'],hosts*(Q(g)*4+Q(c))/1000,1e-12)
        check(key,'total_kW',out['total_kW'],None)
        check(key,'total_kWh',out['total_kWh'],None)
        check(key,'missing_h',out['unknown_node_h'],Q(hosts,4))
    save('plans/responses.json',outputs)
    table('plans/balance.csv',balances)
    table('plans/summary.csv',summary)
    table('plans/grid.csv',grids)
    errors=[sensitivity(d,n,h) for d in (-1,1) for n in (1,4,1000,5000) for h in (0.25,1,8760)]
    for r in errors:
        check('sensitivity',f"{r['unit_bias_W']}_{r['hosts']}_{r['hours']}",r['bias_kWh'],
              Q(r['unit_bias_W']*r['hosts'],1000)*Q(str(r['hours'])),1e-12)
    table('plans/sensitivity.csv',errors)
    cli=[]
    for key in ('S01_LoRA','midnight_900'):
        request='plans/requests/'+key+'.json'
        proc=subprocess.run([sys.executable,'-B',str(B/'src/planner.py'),str(O/request)],
                            cwd=B,capture_output=True)
        assert proc.returncode==0 and json.loads(proc.stdout)==outputs[key],proc.stderr
        cli.append(dict(command='python -B src/planner.py <output>/'+request,exit=proc.returncode,
                        same_as='plans/responses.json#'+key,stderr=proc.stderr.decode()))
    save('tests/planner_cli.json',cli)
    return len(outputs),len(balances),len(grids)


def main():
    data=load(CASES)
    assert data['scope']=='SYNTHETIC_ONLY'
    raw,answers=adapter(data)
    save('tests/raw_calls.json',raw)
    save('tests/answers.json',answers)
    receipt=external_check()
    n=probes(raw,answers)
    extra_meter()
    controls=negative_controls()
    demos,items,grids=demonstrations()
    table('tests/independent.csv',CHECKS)
    receipt.update(ordered_and_altered=n,planner_controls=controls,independent_checks=len(CHECKS),
                   plan_examples=demos,balance_rows=items,grid_rows=grids,
                   inputs={'kit/fixtures/cases.json':sha(CASES),
                           'Training/step4/revision/registry/parameters.csv':sha(GPU),
                           'Training/step5/revision/registry/applicability.csv':sha(CPU)},
                   programs={s:sha(B/'src'/s) for s in ('base.py','meter.py','planner.py','examples.py')})
    save('tests/interfaces.json',receipt)
    print(json.dumps(receipt,ensure_ascii=False))


if __name__=='__main__':
    main()
