"""Deterministic one-change replay recipes. Mutations are confined to isolated copies."""
from cmd111 import *
from stable111 import encode
TRACE='audit/core/trace_cases.json'
def hexbytes(b):return hashlib.sha256(b).hexdigest()
def log(key):return 'logs/'+key+'.json'
def change(spec):
    action=spec['action'];target=spec['target'];v=spec['value'];at=spec['location']
    f=log(target);m=read(N/f)
    a=m['command']
    if action=='arg':a[at]=v.replace('{core}',launch()[1]['root'])
    elif action=='field':m[at]=v
    elif action=='mixed_stamp':
        stamp=launch()[1]['created_ns']
        a[9]=a[9].replace('core_'+str(stamp),'core_'+str(stamp+1))
    elif action=='order':a[6:10]=a[8:10]+a[6:8]
    elif action=='remove_repeat':del a[-2:]
    elif action=='swap':
        alt=log(v)
        return {f:(N/alt).read_bytes(),alt:(N/f).read_bytes()}
    elif action in ('duplicate_case','missing_case'):
        r=read(N/TRACE)
        item=next(row for row in r if row['id']==target)
        if action=='duplicate_case':r.append(item)
        else:r.remove(item)
        return {TRACE:encode(r)}
    elif action in ['wrong_file','wrong_phase','wrong_reason']:
        alt={'wrong_file':'query_cli_1','wrong_phase':'option_cli_0','wrong_reason':'option_cli_1'}[action]
        m['stderr']=read(N/log(alt))['stderr']
        # Keep both evidence streams consistent with one another to exercise the semantic refusal.
        trace=read(N/TRACE);next(r for r in trace if r['id']==target)['actual']=m['stderr']
        return {f:encode(m),TRACE:encode(trace)}
    else:raise ValueError(action)
    return {f:encode(m)}
def diagnosis(key,spec,returncode,stderr):
    first=stderr.strip().splitlines()[-1]
    need(type(returncode) is int and returncode==1 and first.startswith('ValueError: '),key+' unexpected exit '+str(returncode)+' '+first[-320:])
    need(spec['target'] in first and spec['expected_diagnostic'] in first,key+' wrong detection '+first)
    if key=='option_cli_0':
        need('R3.03/core.option_cli_0' in first and "--seconds expected '0', observed '1'" in first,'not a witnessed argument mismatch')
    return first
def implementation():
    return {k:sha(N/k) for k in ['run.py','tests/damage.py','tests/runner.py','tests/semantic.py','tests/corecheck.py',
        'tests/evd_check11.py','tests/stage11.py','tests/judge.py','tests/final11.py','tests/stable111.py',
        'tests/cmd111.py','tests/cmd111_mutations.py','tests/cmd111_run.py','tests/cmd111_primary.py','tests/cmd111_linked.py']}

