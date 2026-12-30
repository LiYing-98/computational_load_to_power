"""S09 content-level controls. Re-run the shipped checkers on isolated in-memory copies.
No inventory comparison or mutation of the original files is used as a rejection criterion.
"""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from types import FunctionType
import json,runpy

N=Path(__file__).resolve().parents[1]

def need(ok,why):
    if not ok: raise ValueError(why)

def review(out):
    out=Path(out)
    compare=runpy.run_path(str(N/'task/checks/compare_98.py'))
    probe=runpy.run_path(str(N/'task/checks/check_probes.py'))['check']
    boundary=runpy.run_path(str(N/'tests/boundary_check.py'))
    history=runpy.run_path(str(N/'tests/history_extra.py'))
    get=lambda f: compare['read'](out/f)
    rows=[]
    def check(label,source,change,checker,execute,reason=''):
        try:
            execute()
        except ValueError as e:
            need(reason and reason in str(e),f'{label} wrong diagnosis: {e}')
            status='rejected'
            actual=str(e)
        else:
            need(not reason,label+' missed alteration')
            status='returned'
            actual='pass'
        rows.append(dict(id=label,input=source,mutation=change,checker=checker,status=status,
                         expected_reason=reason or None,actual=actual))

    def pair(label,source,original,candidate,change,reason=''):
        kind=Path(source).stem
        if kind=='J24': kind='segments'
        def compare_pair():
            # compare_98 normalizes entity collections in place. Protect both inputs.
            compare['check_case'](kind,deepcopy(original),deepcopy(candidate),source)
        check(label,source,change,'compare_98.check_case',compare_pair,reason)

    summary='results/simple/summary.json'
    base=get(summary)
    cli=get('evidence/cli/simulate.json')
    pair('valid-control',summary,cli['summary'],base,'unchanged CLI control')
    wrong=dict(base,center_kWh=base['center_kWh']+0.03125)
    pair('valid-number',summary,cli['summary'],wrong,'center_kWh += 0.03125','center_kWh expected')
    raw='{"center_kWh":5,'+json.dumps(base)[1:]
    check('duplicate-json-key',summary,'insert a second center_kWh before original','compare_98.unique',
          lambda:json.loads(raw,object_pairs_hook=compare['unique']),'duplicate key center_kWh')
    qfile='results/interval/quarter.json'
    windows=get(qfile)
    need(len(windows)>2,'interval control')
    pair('missing-record',qfile,windows,windows[1:],'delete the first quarter','missing or extra interval')
    pair('duplicate-record',qfile,windows,windows+[windows[0]],'repeat the first quarter','duplicate quarter')
    pair('order-windows',qfile,windows,windows[::-1],'reverse traversal while retaining interval keys')
    nullfile='results/no_limit/summary.json'
    absent=get(nullfile)
    need(absent['center_kWh'] is None,'missing limit control')
    pair('null-to-zero',nullfile,absent,dict(absent,center_kWh=0),'center_kWh null to 0','center_kWh expected')

    jfile='evidence/boundary/observed/J24.json'
    samples=get(jfile)['result']['segments']
    jinput=get('evidence/boundary/inputs/J24.json')
    def target(segments):
        item,=[z for z in segments[0]['inference'] if z['instance_id']=='i2']
        return item
    need(target(samples)['weights']==[.4,.3,.2,.1],'non-uniform J24 control')
    boundary['physical'](jinput,samples[0])
    for key in ('weights','slots'):
        faulty=deepcopy(samples)
        target(faulty)[key].reverse()
        pair('swap-'+key,jfile,samples,faulty,'reverse only i2 '+key,'/weight expected')
    faulty=deepcopy(samples)
    h1,h2=sorted(faulty[0]['hosts'],key=lambda r:r['host_id'])
    def share(host):
        a,=[r for r in host['allocation'] if r['instance_id']=='i2']
        return a
    a,b=share(h1),share(h2)
    need(a['W']!=b['W'],'unequal host share control')
    for field in ('W','fraction'):
        a[field],b[field]=b[field],a[field]
    pair('swap-host-shares',jfile,samples,faulty,'exchange H1 and H2 power and fractions, preserving total','/fraction expected')
    faulty=deepcopy(samples)
    i1,i2=sorted(faulty[0]['inference'],key=lambda r:r['instance_id'])[:2]
    i1['slots'][0],i2['slots'][0]=i2['slots'][0],i1['slots'][0]
    check('misplaced-card',jfile,'exchange one slot between i1 and i2','boundary_check.physical',
          lambda:boundary['physical'](jinput,faulty[0]),'registration/execution/model/host mismatch')
    valid=deepcopy(samples)
    for field in ('weights','slots','limits'): target(valid)[field].reverse()
    valid[0]['hosts'].reverse()
    valid[0]['inference'].reverse()
    for h in valid[0]['hosts']: h['allocation'].reverse()
    pair('order-objects',jfile,samples,valid,'permute hosts, allocations and instances, reverse all associated slot tuples')
    faulty=deepcopy(samples)
    faulty[0]['hosts'].append(deepcopy(faulty[0]['hosts'][0]))
    pair('duplicate-host',jfile,samples,faulty,'duplicate host ID','duplicate host')

    cpfile='results/simple/checkpoint.json'
    checkpoint=get(cpfile)
    inputs=get('cases/simple.json')
    segments=get('results/simple/segments.json')
    def state(label,candidate,change,reason=''):
        check(label,cpfile,change,'history_extra.review_state',
              lambda:history['review_state'](inputs,candidate,segments),reason)
    state('state-control',checkpoint,'original checkpoint')
    faulty=deepcopy(checkpoint)
    faulty['history'][0]['power_kW']['center']+=1
    state('corrupt-checksum',faulty,'change integrated center power by 1 kW','state checksum or lock')
    state('rehashed-power',history['changed_cp'](faulty),'same change, renew checksum','checkpoint segment power_kW')
    faulty=deepcopy(checkpoint)
    faulty['thermal']['T_C']+=1
    state('rehashed-temperature',history['changed_cp'](faulty),'thermal T_C += 1 and renew checksum','thermal boundary')
    faulty=deepcopy(checkpoint)
    faulty['history'][0]['proof']['weather']['site']='0'*64
    state('rehashed-proof',history['changed_cp'](faulty),'replace weather proof and renew checksum','resubmitted inputs')

    # Exercise the real judge, substituting only its in-memory criteria input.
    expected='boundary/expectations.json'
    rules=get(expected)
    def assess(table):
        fn=boundary['check']
        def read(path):
            return deepcopy(table) if path==out/expected else boundary['read'](path)
        isolated=FunctionType(fn.__code__,dict(fn.__globals__,read=read))
        with redirect_stdout(StringIO()):
            run=isolated(out,True)
        failed=[r for r in run['tests'] if r['status']!='PASS']
        if failed:
            need([r['test'] for r in failed]==['C04'],'unrelated boundary failure')
            raise ValueError(failed[0]['error'])
    check('order-criteria',expected,'reverse criteria input order','boundary_check.check',lambda:assess(rules[::-1]))
    altered=deepcopy(rules)
    criterion,=[r for r in altered if r['id']=='C04']
    criterion['non_gpu_kWh']+=.01
    check('alter-criteria',expected,'C04 expected non_gpu_kWh += 0.01','boundary_check.check',
          lambda:assess(altered),'non_gpu_kWh')
    probe_file='evidence/after/observed.json'
    observations=get(probe_file)
    need(probe(observations,'1.3.1')['pass'],'original probe status')
    observations['events']['B02'].update(status='returned',result={})
    def judge():
        result=probe(observations,'1.3.1')
        need(not result['pass'] and set(result['errors'])=={'B02'},'unexpected diagnostic set')
        raise ValueError(result['errors']['B02'])
    check('alter-probe-status',probe_file,'B02 rejected to returned','check_probes.check',judge,'expected explicit rejection')
    need(len({r['id'] for r in rows})==len(rows),'duplicate test')
    return dict(tested=len(rows),passed=len(rows),expected_rejections=sum(r['status']=='rejected' for r in rows),rows=rows)

