"""PAR-01..06. Run original C binding and frozen site solvers. Numerical verdict in par_check.py."""
from pathlib import Path
from copy import deepcopy
import json,sys,tempfile,time,hashlib,traceback
from runner import N,R,read,sha,save
sys.path.insert(0,str(R))
from JointPower.step2.revision_1_1_1.src import bridge as br,hosts as h,plant,guard
from JointPower.step2.revision_1_1_1 import resolve_bindings
from JointPower.step1.revision_1_3_2.src import catalog

W=N/'audit/par'
cfg=N/'configs'
base=read(cfg/'C.json')
host=read(cfg/'hosts_C.json')
site=read(cfg/'site_C.json')
plan=read(W/'plan.json')
assert read(W/'lock.json')['sha256']==sha(W/'plan.json')
M=[plan['PAR-06.pair.'+k+'.model_id']['request'] for k in ('14B','8B')]
def profile(z,i):
    p=z['profiles']['P0399']
    p['features']={k:v for k,v in p['features'].items() if k.startswith(('x_deployment_','x_workload_'))}
    p['context']={'model_profile':dict(model_id=M[i][0],config_revision=M[i][1],adopt_benchmark=True,
                              basis='pre-execution synthetic registered lookup')}
    return p['context']['model_profile']
def solver(s):
    d=plant.normalize(s)
    start=d['spec']['start']
    coeff=plant.validate(d,start)
    from datetime import datetime,timedelta
    end=(datetime.fromisoformat(start)+timedelta(seconds=900)).isoformat()
    weather=plant.weather(d,start,end)[0]
    server=11.600229788408623
    y=plant.bind(d,start)(d,start,900,server,weather,{},plant.initial(d,start))
    items={k:y[k] for k in ('T0_C','T1_C','it_kW','shared_kW','aux_kW','cooling_kW','center_kW','loss_kW','center_valid_s','mode_end')}
    return dict(room=d['spec']['room'],mass=d['spec']['mass'],capacity=coeff.C,server=server,output=items,
        external=plant.ext_probe(d),ledger=[r for r in plant.ledger(d) if r['path'].startswith(('spec.mass.','plan.'))])
def run(p,tmp):
    n=p['criterion']
    k=p['id'].rsplit('.',1)[-1]
    v=p['request']
    z=deepcopy(base)
    P=deepcopy(host)
    s=deepcopy(site)
    a=z['profiles']['P0399']
    if n=='PAR-04':
        s['spec']['mass']=v
        return solver(s)
    if n=='PAR-05':
        if k!='residual':
            s['plan']['groups'][k][0]['id']+='-relabel'
            return dict(baseline=solver(site),changed=solver(s))
        P['residual']['difference']+=' (explanation changed only)'
    if n in ('PAR-01','PAR-02'):
        if v.get('registered'):profile(z,0)
        if v['deployment_dtype'] is not None:a.setdefault('context',{})['deployment_dtype']=v['deployment_dtype']
    if n in ('PAR-03','PAR-06'):
        pr=profile(z,int('.8B.' in p['id']))
        if n=='PAR-03':
            for key,value in v.items():
                if value=='DROP':pr.pop(key)
                else:pr[key]=value
        elif '.bad.' in p['id']:
            if k=='name':pr['model_id']+='-unknown'
            elif k=='version':pr['config_revision']='000'
            elif k=='mismatch':pr['model_id']=M[1][0]
            elif k=='conflict':a['features'][h.gpu.PREC]='FP16'
            elif k=='nobasis':del pr['basis']
            elif k=='unauthorized':pr['adopt_benchmark']=False
            else:raise KeyError(k)
    fp=tmp/'C.json'
    br.save(fp,z);br.save(tmp/'hosts_C.json',P);br.save(tmp/'site_C.json',s)
    sel=resolve_bindings(None,fp)
    b,C,P,c=br.data(fp)
    lock={k:'probe' for k in ('id','end','cuts','run','detail','scenario','weather','history','dependencies')}
    rows=guard.effective(b,C,P,c,sel,900,lock,{},None,fp)['rows']
    if n=='PAR-05':
        return dict(baseline=h.rates(h.read('C')),changed=h.rates(P),rows=[r for r in rows if r['path'].startswith('hardware.residual.')])
    q=sel['Mixed']
    aux=q['auxiliary']
    cols=[h.gpu.PREC,h.gpu.T,'x_model_num_layers']
    return dict(input=a,static=q['available'],missing=q['missing'],auxiliary=aux,
           values={k:q['values'][k] for k in cols if k in q['values']},sources={k:q['ledger'][k] for k in cols if k in q['ledger']},
           scope='C Mixed L1+B3, 900 s',rows=[r for r in rows if r.get('group')=='Mixed' and ('.context.' in r['path'] or r['path'].rsplit('.',1)[-1] in cols)])
def main():
    start=time.time_ns()
    cases={}
    source=[p for p in (N/'src').glob('*.py')]+[cfg/k for k in ('C.json','hosts_C.json','site_C.json','precision.json')]+[Path(__file__).resolve(),N/'tests/runner.py']
    pins={p.relative_to(N).as_posix():sha(p) for p in source}
    models={}
    for m,r,*_ in M:
        d=catalog.CONFIG[(m,r)]
        data=catalog.snapshot(d)
        snap=json.loads(data)
        models[m]=dict(version=r,digest=hashlib.sha256(data).hexdigest(),layers=snap['num_hidden_layers'],dtype=snap['torch_dtype'])
    with tempfile.TemporaryDirectory(dir=N/'local') as t:
        for key,p in plan.items():
            if p['criterion']=='PAR-07' or p['stage']=='compare_ledger':continue
            before=time.time_ns()
            try:obs=run(p,Path(t))
            except ValueError as e:
                stack=[x.name for x in traceback.extract_tb(e.__traceback__)]
                cases[key]=dict(start=before,end=time.time_ns(),rejected=True,failure=type(e).__name__,error=str(e),stack=stack)
            else:cases[key]=dict(start=before,end=time.time_ns(),rejected=False,result=obs)
    assert pins=={p.relative_to(N).as_posix():sha(p) for p in source}
    save(W/'probes.json',dict(start=start,end=time.time_ns(),files=pins,plan=sha(W/'plan.json'),models=models,cases=cases))
    print('raw probes',len(cases),'rejections',sum(c['rejected'] for c in cases.values()))
    for key,p in cases.items():
        if p['rejected']!=plan[key]['negative']:print(key,'unexpected',p.get('error'))
if __name__=='__main__':main()
