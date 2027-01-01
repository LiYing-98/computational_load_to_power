"""python -B stress_replay.py REPO/JointPower/step2 > stress_replay.json
Read-only. Isolated unmodified annual stress-selection statements and original
train_profile, annual job card-seconds. GPU-only arithmetic. No L, no facilities."""
from pathlib import Path
import csv,gzip,json,sys,ast,math
from copy import deepcopy
if not __debug__:raise RuntimeError('assertions required')
p=Path(sys.argv[1])
def get(f): return json.loads(f.read_bytes())
def need(x,m):
    if not x:raise ValueError(m)
def isolate(fn,name):
    return next(x for x in ast.parse((p/'src'/fn).read_bytes()).body if isinstance(x,ast.FunctionDef) and x.name==name)
def compile_nodes(nodes):return compile(ast.Module(body=nodes,type_ignores=[]),'pinned-JP2','exec')
code=isolate('engine.py','simulate_annual')
nodes=[x for x in code.body if 60<=x.lineno<=63]
assert len(nodes)==4 and 'stress.get' in ast.unparse(nodes[2])
f=compile_nodes(nodes)
exec(compile_nodes([isolate('profiles.py','train_profile')]))
original=get(p/'configs/stress.json')
def select(run,trial):
    def read(path):
        assert path==p/'configs/stress.json'
        return dict(trial)
    ns={'N':p,'run':run,'need':need,'read':read}
    exec(f,ns)
    return ns['factor']
out={}
for c in 'AB':
    d=p/'results'/c
    tab=get(d/'base/training.json')['table']
    with gzip.open(d/'base/training.csv.gz','rt',encoding='utf-8-sig')as z:
        jobs=[(r['N'],int(r['card_s'])) for r in csv.DictReader(z)]
    result={}
    for run,change,ref,name in [('base',{},'base','current'),('base',{'base':0.90},'low','base_key_added'),('restart',{'base':0.90},'restart','restart_key_unchanged'),('low',{},'base','low_key_missing'),('high',{'method':'disabled'},'high','disabled_label')]:
        choice={**original,**change}
        if name=='low_key_missing':del choice['low']
        factor=select(run,choice)
        t=deepcopy(tab);train_profile(t,factor,choice['only_above'])
        sample=get(d/ref/'training.json')['table']
        err=max(abs(t[N]['scenario_W']-sample[N]['scenario_W'])for N in t)
        e=math.fsum(t[n]['scenario_W']*s/3600000 for n,s in jobs)
        base=get(d/'base/summary.json')['train_gpu_kWh']
        diff=e-get(d/ref/'summary.json')['train_gpu_kWh']
        assert err==0 and abs(diff)<1e-6
        result[name]=dict(run=run,factor=factor,table_bands=len(tab),annual_jobs=len(jobs),train_gpu_kWh=e,delta_vs_base_kWh=e-base,archived_run_for_check=ref,abs_kWh_error=abs(diff),max_W_error=err)
    out[c]=result
print(json.dumps(out,indent=2))
