"""Adapter for the official synthetic questions. No expected results loaded here."""
from pathlib import Path
import sys,subprocess,copy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common import *
from datetime import datetime,timedelta
from legacy_score import arithmetic,macro,hosts
from groups import select
from planner import call,plan_cpu
START=datetime(2026,1,1)
def request(label,seconds,hs,rows,par=None,a=START,**options):
    p=dict(plan_id=label,servers=[dict(id=x) if isinstance(x,str) else x for x in hs],periods=rows,**options)
    if par is not None:p.setdefault('platform','TEST')
    if seconds is not None:p.update(start=a.isoformat(),end=(a+timedelta(seconds=seconds)).isoformat())
    r={'plan':p}
    if par is not None:r['fixture_parameters']=par
    return r
def running(h,k,**fields):return dict(entity=h,task=k,state='running',**fields)
def cli_check(qs):
    cmd=[sys.executable,'-B','-X','utf8',str(S/'src/planner.py'),'-']
    c=subprocess.run(cmd,input=json.dumps(qs,ensure_ascii=False).encode('utf8'),capture_output=True,cwd=S)
    assert c.returncode==0 and not c.stderr,c.stderr
    out=[call(q) for q in qs];alt=json.loads(c.stdout)
    assert stamp(out)==stamp(alt)
    save('tests/interface/contracts_'+str(len(qs))+'.json',dict(command=cmd,cwd=str(S),
        requests=len(qs),returncode=c.returncode,stderr=c.stderr.decode(),sha256=stamp(out)))
    return out
def answers():
    cases=load(K/'examples/cases.json');answers={};log={};requests=[];ticket=[]
    for name,z in cases.items():
        k=z['kind']
        if k=='score':
            ans=arithmetic([p-y for p,y in zip(z['pred_mean_W'],z['truth_mean_W'])],z['valid_s'],z['hosts'])
        elif k=='macro':ans=macro(z['job_MAE_W'],z['job_times_s'])
        elif k=='host_sum':
            ans={key:v for key,v in hosts([p-y for p,y in zip(z['pred_W'],z['true_W'])],z['seconds']).items()
                    if key in ('host_MAE_W','group_error_W','group_net_kWh')}
        elif k=='history':
            # H01 tests time and host isolation. Its missing platform/domain are synthetic here only.
            def adapted(row):return dict(row,platform='TEST',domain='synthetic')
            target=adapted(z['target']);history=list(map(adapted,z['history']))
            ans={scheme:select(target,history,scheme) for scheme in ('prior','disjoint','prior_disjoint','readable_prior_disjoint')}
        else:
            if k=='active':
                hs=z['hosts']
                U=[request(name,z['seconds'],hs,[running(h,'same') for h in hs],dict(running=z['power_W']))]
            elif k in ('mixed','conflict'):
                rows=[running(h,t,cards=c) for h,t,c in z['tasks']]
                U=[request(name,z['seconds'],sorted(set(r['entity'] for r in rows)),rows,dict(mixed=z.get('mix_W'),running=z.get('single_W')))]
            elif k=='startup':
                a=datetime.fromisoformat('2026-01-01T'+z['time']);mid=datetime.fromisoformat('2026-01-02T'+z['split'])
                d,e=z['segment_s'];assert a+timedelta(seconds=d)==mid
                U=[request(name+'-'+part,sec,['test'],[running('test','t',start_at=a.isoformat())],dict(head=z['start_W'],running=z['run_W'],boundary_s=z['startup_s']),a=t)
                    for part,sec,t in [('all',d+e,a),('left',d,a),('right',e,mid)]]
            elif k in ('zero','missing'):
                hs=z['hosts']
                U=[request(name,z['seconds'],hs,[dict(entity=h,state='off') if k=='zero' else running(h,'x') for h in hs],
                   dict(off=z.get('known_off_W'),running=z.get('model_W')))]
            elif k=='bad_business':
                U=[request(name,z['seconds'],['test'],[running('test','x',business=z['business'],business_known=z['business_known'])],{})]
            elif k=='host_conflict':
                U=[request(name,z['seconds'],[dict(id=z['same_physical_id'],platform=p) for p in z['platforms']],[])]
            else:raise ValueError(name)
            ticket.append((name,k,len(requests),len(U)));requests.extend(U)
            continue
        answers[name]=ans;log[name]=dict(input=z,result=ans)
        if k=='history':log[name].update(adapted_target=target,adapted_history=history)
    out=cli_check(requests)
    for name,k,i,n in ticket:
        r=out[i];fields=['status']
        if k in ('active','mixed','zero','missing'):fields+=['total_kWh']
        if k in ('zero','missing') or (k=='mixed' and cases[name]['mix_W'] is None):fields+=['unknown_node_h']
        if k=='mixed' and cases[name]['mix_W'] is None:fields+=['known_kWh']
        ans={field:r[field] for field in fields}
        if k=='startup':
            ans=dict(before_kWh=out[i+1]['total_kWh'],after_kWh=out[i+2]['total_kWh'],total_kWh=r['total_kWh'],mean_W=r['power_kW']*1000)
            close(ans['before_kWh']+ans['after_kWh'],ans['total_kWh'],1.e-10)
        answers[name]=ans;log[name]=dict(requests=requests[i:i+n],observed=out[i:i+n],cli_returncode=0,cli_equal=True,result=ans)
    save('tests/actual.json',answers);save('tests/synthetic_calls.json',log)
    print('Synthetic adapter',len(answers),'cases',len(out),'planner calls CLI and API identical')
def extras():
    U=[];labels=[];expected=[]
    def add(id,want,req):
        labels.append(id);expected.append(want);U.append(req)
    def std(label,rows=None,hs=None,sec=900,platform=PLATFORM,**kw):
        return request(label,sec,hs if hs is not None else ['A'],rows if rows is not None else [running('A','t')],platform=platform,**kw)
    add('no_horizon','ok',std('power',sec=None))
    add('partial_card','unknown',std('partial',[running('A','t',active_cards=2)]))
    add('unknown_offload','unknown',std('offload',[running('A','t',offload='disabled')]))
    add('unsupported_workers','unknown',std('workers',[running('A','t',loader_workers=0)]))
    add('new_platform','unknown',std('other',platform='other'))
    add('new_domain','unknown',std('other_domain',domain='whole_package'))
    add('missing_platform','unknown',std('none',platform=None))
    add('unknown_model_family','unknown',std('unknownbiz',[running('A','t',business='QLoRA')]))
    add('unknown_state','unknown',std('unknown',[dict(entity='A',state='unknown')]))
    add('ready_not_idle','unknown',std('ready',[dict(entity='A',state='ready')]))
    add('idle_not_zero','unknown',std('idle',[dict(entity='A',state='idle')]))
    add('off_not_zero','unknown',std('off',[dict(entity='A',state='off')]))
    add('gaps','partial',std('gap',[running('A','t',start=START.isoformat(),end=(START+timedelta(seconds=300)).isoformat())]))
    add('duplicate','ok',std('same',[running('A','t',cards=[0,1,2,3]),running('A','t',cards=[3,2,1,0])]))
    add('pool','ok',std('pool',[running('A','t')],[dict(id='A',pool_size=10,independent=True)]))
    add('bad_pool','reject',std('pool',[running('A','t')],[dict(id='A',pool_size=10)]))
    add('cross_pool','reject',std('pool',[running('A','t',cards=[0]),running('A','t2',cards=[1])],[dict(id='A',pool_size=2,independent=True)]))
    add('bad_card','reject',std('bad_cards',[running('A','t',cards=[4])]))
    add('duplicate_card','reject',std('duplicate_card',[running('A','t',cards=[0,0])]))
    add('mutually_exclusive','reject',std('bad_cards',[running('A','t',cards=[0],active_cards=2)]))
    add('too_few_nodes','reject',std('size',[running(h,'t',job_nodes=1) for h in ['A','B']],['A','B']))
    add('exclusive_states','reject',std('states',[running('A','x'),dict(entity='A',state='idle')]))
    add('unknown_allocation','reject',std('unclear',[running('A','x'),running('A','y')]))
    add('no_telemetry','reject',std('telemetry',[running('A','t',GPU_W=0)]))
    add('invalid_horizon','reject',std('bad',sec=0))
    add('future_anchor','reject',std('future',[running('A','t',start_at=(START+timedelta(seconds=1)).isoformat())]))
    add('no_anchor','ok',std('noanchor',[running('A','t',business='LoRA')],model='C3B300'))
    add('unknown_business','ok',std('nobiz',model='C1'))
    add('holdout_size','ok',std('unknownsize',[running('A','t',business='SD')],model='C2N'))
    add('total_cards','allocation_required',dict(packing=7))
    add('bad_count','reject',dict(packing=False))
    add('no_test_override','reject',dict(std('bad'),fixture_parameters={'running':0}))
    add('no_negative','reject',request('invalid',900,['A'],[running('A','x')],{'running':-1}))
    add('no_nan','reject',std('nonfinite',[running('A','t',active_cards='NaN')]))
    U0=START.isoformat();U1=(START+timedelta(seconds=500)).isoformat();U2=(START+timedelta(seconds=900)).isoformat()
    add('touching','ok',std('touch',[running('A','x',start=U0,end=U1),running('A','y',start=U1,end=U2)]))
    add('false_restart','reject',std('touch',[running('A','x',start=U0,end=U1,start_at=U0),running('A','x',start=U1,end=U2,start_at=U1)]))
    add('unassigned_plan','unknown',std('blank',[]))
    add('idle_row_with_task','reject',std('idlebad',[dict(entity='A',task='x',state='idle')]))
    add('unequal_domains','partial',std('mixdomain',[running(h,'t') for h in ['A','B']],['A',dict(id='B',domain='whole_package')]))
    R=cli_check(U);L=[]
    for label,u,want,r in zip(labels,U,expected,R):
        assert r['status']==want,(label,r)
        L.append(dict(case=label,status='PASS',wanted=want,observed=r['status'],reason=r.get('error') or r.get('balance',[{}])[0].get('reason'),
            api_cli_equal=True,known=r.get('known_kWh'),missing=r.get('unknown_node_h'),total=r.get('total_kWh')))
        if want=='unknown':assert r['power_kW'] is None and r['total_kWh'] is None and r['unknown_node_h']>0
    d=dict(zip(labels,R));close(d['gaps']['unknown_node_h'],600/3600)
    assert d['no_horizon']['power_kW']>0 and d['no_horizon']['total_kWh'] is None and d['no_horizon']['unknown_node_h'] is None
    close(d['no_horizon']['power_kW'],d['duplicate']['power_kW']);close(10*d['duplicate']['total_kWh'],d['pool']['total_kWh'])
    for label,m in [('no_anchor','C1'),('holdout_size','C1'),('unknown_business','C0')]:assert d[label]['balance'][0]['method']==m
    close(d['duplicate']['total_kWh'],d['touching']['total_kWh'])
    put('tests/boundary_cases.csv',L);save('tests/interface_log.json',dict(requests=U,results=R))
    print('Additional API and CLI tests',len(L))
if __name__=='__main__':answers();extras()
