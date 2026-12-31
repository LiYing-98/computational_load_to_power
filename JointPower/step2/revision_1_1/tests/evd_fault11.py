"""No archive hashes are used to reject these inputs. Each trial starts from verified pristine bytes."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from runner import *
import shutil,csv,io
S=A/'evd11';PLAN=read(A/'plan11/delta.json')
def recipe(k):
    host='audit/host/check.json';api='audit/core/api_cases.json';c='results/C/compat750/';su=c+'summary.json'
    events={}
    def load(p):
        if p not in events:events[p]=read(N/p)
        return events[p]
    def item(p,i):
        z=load(p)
        return next(x for x in (z if type(z)==list else z['cases']) if x['id']==i)
    def apply():
        if k.startswith('F'):
            d='audit/core/user.json';e='audit/core/user_cases.json'
            old=read(N/d)['reference']
            def flip(x):
                for f in (['infer_cpu','server','it','center'] if k=='F6' else ['infer_cpu','server']):x[f]=old[f]
            if k in ['F1','F5','F6']:flip(load(d)['CPU'])
            if k in ['F2','F5','F6']:flip(item(e,'user.CPU')['actual'])
            if k=='F3':item(e,'user.CPU')['exit']=1
            if k=='F4':item(e,'user.CPU')['actual']=None
            return PLAN['EVD-05/'+k+'.generate.corecheck']['expected']
        if k=='business':item('audit/biz/binding.json','biz.notes.change')['actual'].update(project='test');return 'biz.notes.change'
        if k=='layers':load('audit/choices/check.json')['probes']['layer_selections']=35;return 'choices shape'
        if k=='selection':item(host,'H4.profiles.context.model_profile.config_revision.base')['actual']['receipt']['model_id']='Qwen/Qwen3-8B';return 'model_profile.config_revision.base'
        if k=='cap':item(host,'H4.hardware.limit_W.change')['actual']['normalized']=750;return 'hardware.limit_W.change'
        if k=='training':item(host,'H4.hardware.training.source_gpu_tdp_W.change')['actual']['normalized']=700;return 'hardware.training.source_gpu_tdp_W.change'
        if k=='partial':load('audit/partial_windows.json')['cases']['unknown_count']['hour']['it_kWh']=0;return 'partial unknown'
        if k=='checkpoint':load('audit/state/proof.json')['interior']['phase_us']=0;return 'checkpoint interior'
        if k=='query':load('audit/core/change3.json')['segments'][0]['training']['age_s']-=1;return 'C query change3'
        if k=='annual':load('results/A/compat750/summary.json')['center_kWh']+=1;return 'A annual center'
        if k=='cooling':load('results/A/compat750/summary.json')['cooling_satisfied']=False;return 'A annual cooling'
        if k=='missing':events['audit/core/user_cases.json']=None;return 'user_cases.json'
        if k=='duplicate':x=load(api);x.append(x[0]);return 'duplicate R1.03/core.api.hours.base'
        if k=='version':load('logs/api.json')['script_sha256']='0'*64;return 'api script version'
        if k=='expectation':item(api,'api.hours.base')['expected']='unverified';return 'api.hours.base negative/expectation'
        if k=='exit':load('logs/api.json')['exit']=1;return 'api command exit'
        if k=='rejection':item(api,'api.hours.invalid')['actual']='run: not valid';return 'api.hours.invalid'
        if k=='cache':load('audit/core/order.json')['cache_hit']=True;return 'order proof'
        if k=='window':
            f=c+'quarter.csv';events[f]=b''.join((N/f).read_bytes().splitlines(True)[:-1]);return 'quarter count'
        if k=='peak':load(su)['peak_15m_kW']+=.2;return 'peak value'
        if k=='flag':load(su)['cooling_satisfied']=False;return 'cooling flag'
        if k=='bool':item(api,'api.hours.valid')['actual']=True;return 'api.hours.valid actual type/null'
        if k=='nan':item(api,'api.hours.base')['actual']=float('nan');return 'api.hours.base actual type/null'
        if k=='empty':item(api,'api.run.base')['actual']='';return 'api.run.base'
        if k=='nosample':load(host)['cases']=[];return 'host empty case table'
        if k=='aggregate':load('audit/gate11.json')['cases']+=1;return 'stage aggregate'
        raise ValueError(k)
    expect=apply()
    return expect,{k:(v if v is None or type(v)==bytes else json.dumps(v,ensure_ascii=False,indent=1).encode()) for k,v in events.items()}
def dependencies():
    # Exact closure for these two checker entry points, no mutable links to the candidate.
    files=['tests','audit/core','audit/plan11','audit/plan.csv','audit/test_plan.json','audit/choices','audit/biz/binding.json','audit/state/proof.json','audit/partial_windows.json','audit/gate11.json','audit/host/check.json','results/C/compat750','results/A/compat750/summary.json','run.py','logs/api.json','logs/damage.json','logs/small_trace.json','logs/core_one.json']
    files.extend(read(A/'plan11/lock.json')['files'])
    files.extend(str(p.relative_to(N)) for p in L.glob('*_cli_*.json'))
    for f in files:
        p=N/f
        if p.is_file():yield p
        elif p.is_dir():yield from (v for v in p.rglob('*') if v.is_file() and '__pycache__' not in v.parts)
        else:raise ValueError(f)
def main():
    S.mkdir(exist_ok=True);work=N/'local'/('judge_'+str(time.time_ns()));work.mkdir()
    for p in set(dependencies()):
        d=work/p.relative_to(N);d.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(p,d)
    immutable=['audit/core/check.json','audit/gate11.json']
    def invoke(script,record,tag,reason=None):
        log='evd11/'+tag;path=work/('tests/'+script+'.py')
        args=(['--stage'] if script=='judge' else [])+(['--record'] if record else [])
        m=call(log,path,*args,offline=True,cwd=work,ok=False)
        if reason:
            if m['exit']!=1 or reason not in m['stderr']:raise AssertionError((tag,reason,m['stderr'][-320:],m['stdout']))
        elif m['exit']!=0:raise AssertionError((tag,m['stderr'][-450:]))
        return dict(log='logs/'+log+'.json',sha256=sha(L/(log+'.json')),exit=m['exit'],pid=m['pid'])
    def positive(stage):
        return [invoke(script,rec,stage+'_'+script+'_'+str(int(rec))) for script in ('corecheck','judge') for rec in (True,False)]
    original={f:sha(work/f) for f in immutable}
    pre=positive('before')
    keyset=[i for i in PLAN if i.startswith(('EVD-05/','EVD-07/'))]
    cases={}
    for uid in keyset:
        label=uid.split('/')[1];name,mode,*what=label.split('.');script=what[0] if what else 'judge';gen=mode=='generate'
        expected,changes=recipe(name);restore=set(immutable)|set(changes)
        for f in restore:
            if sha(work/f)!=sha(N/f):raise ValueError('unrestored '+f)
        altered={}
        for k,data in changes.items():
            path=work/k;old=sha(path)
            if data is None:path.unlink()
            else:path.write_bytes(data)
            newsig=sha(path) if path.exists() else None
            assert newsig!=old
            altered[k]=[old,newsig]
        log=invoke(script,gen,label,expected)
        removed=not (work/'audit/gate11.json').exists()
        assert gen==removed
        if gen and script=='corecheck':assert not (work/'audit/core/check.json').exists()
        for k,(_,sig) in altered.items():
            if k=='audit/gate11.json' and gen:continue
            path=work/k;assert (sha(path) if path.exists() else None)==sig
        for f in restore:
            if not gen and f not in changes:assert sha(work/f)==sha(N/f)
            shutil.copyfile(N/f,work/f);assert sha(work/f)==sha(N/f)
        cases[uid]=dict(**log,expected_reason=expected,changes=altered,restored=True,removed=removed)
    post=positive('after')
    assert all(sha(work/f)==sig for f,sig in original.items())
    save(S/'faults.json',dict(before=pre,cases=cases,after=post,restored_sha256=original,runner=sha(Path(__file__)),stage=sha(N/'tests/stage11.py')))
    print('negative',len(cases),'clean generation and reread before and after',flush=True)
if __name__=='__main__':main()
