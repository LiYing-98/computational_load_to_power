"""Offline parameter-role replay on 36 observed inputs, not new model forecasts.
Runs the submitted hosts.ledger, paramledger.context_role, paramledger.refine and
guard.effective function bodies as written. Loads no estimator, weather or jobs.
Surrounding C values, site receipt, host rates, paper-row originals, selected
features and L/B column names come from archived outputs. Only feature provenance
is checked. The 36 professional samples are not new annual C deployments.
"""
import sys,ast,gzip,hashlib,json,csv
from pathlib import Path
from types import ModuleType,SimpleNamespace
from collections import Counter
root=Path(sys.argv[1]); mf=json.loads((root/'manifest.json').read_bytes())['files']
def path(rel):
    p=root/rel
    assert hashlib.sha256(p.read_bytes()).hexdigest()==mf[rel]['sha256'],rel
    return p
def read(p):
    return json.loads(gzip.decompress(p.read_bytes()) if p.suffix=='.gz' else p.read_bytes())
def archive(k):return read(path('results/C/compat750/'+k))
base=ModuleType('_ledger_readback');base.__path__=[];sys.modules[base.__name__]=base
def module(key,fn):
    name=base.__name__+'.'+key
    m=ModuleType(name);m.__package__=base.__name__;sys.modules[name]=m;setattr(base,key,m)
    p=path('src/'+key+'.py')
    code=ast.parse(p.read_bytes())
    code.body=[v for v in code.body if isinstance(v,ast.FunctionDef) and v.name in fn]
    assert set(fn)=={v.name for v in code.body}
    exec(compile(code,str(p),'exec'),m.__dict__)
    return m
h=module('hosts',{'leaves','ledger'})
r=module('paramledger',{'context_role','refine'})
g=module('guard',{'effective'})
r.hosts=h; g.hosts=h
raw=archive('binding.json'); prof=raw['profile'];cfg=raw['explicit'];ref=archive('effective.json')
T=archive('training.json')['table']
sel=archive('selection.json.gz'); dep=archive('deployments.json.gz')
orig={x['path'].split('.')[-1]:x['original'] for x in ref['rows'] if x.get('group')=='Mixed' and '.features.' in x['path']}
h.rates=lambda _:raw['rates'];h.REF=cfg['source'];h.REF_SHA=cfg['sha256']
h.source_row=lambda c,z:(z,orig)
h.gpu=SimpleNamespace(PREC='x_model_benchmark_weight_precision',TDP='x_hardware_rated_power_w',DICT={},COLS={})
h.UPPER=64
def need(condition,msg):
    if not condition:raise ValueError(msg)
g.need=need;g.read=read;g.opt=lambda c:(root/'configs/C.json',c)
g.plant=SimpleNamespace(ledger=lambda _:[dict(x,path=x['path'][5:]) for x in ref['rows'] if x['path'].startswith('site.')])
def events():
    t=0
    with gzip.open(path('results/C/compat750/segments.csv.gz'),'rt') as f:
        for row in csv.DictReader(f):
            dt=int(row['duration_s'])
            yield t,None,None,{k:int(row[k+'_s'])//dt for k in prof['states_W']}
            t+=dt
b=SimpleNamespace(start=ref['rows'][0]['start'],iso=lambda t:ref['rows'][0]['end'],events=events)
def run(conf,selections,deployments):
    c=dict(hosts=range(raw['site']['n_hosts']),site=raw['site'],deployments=deployments)
    return g.effective(b,c,prof,conf,selections,raw['lock']['end'],raw['lock'],T,None,conf)['rows']
deploy={}
for group,x in dep.items():
    p=cfg['profiles'][cfg['groups'][group]['profile']]
    deploy[group]=dict(p,L=x['L'],B=x['B'],version=x['version'],instances=x['instances'])
    for k in ('L','B'):h.gpu.COLS[x[k]]=set(x['inputs_'+k])
def profile_rows(rows):return [x for x in rows if x['path'].startswith('profiles.')]
control=profile_rows(run(cfg,sel,deploy))
assert control==profile_rows(ref['rows']), 'C control mismatch'
a=read(path('audit/choices/layers.json.gz'));d0=a['fixture']['config']['deployments']['G']
one={k:d0[k] for k in ('features','gpu_profile_id','cards','context')}
out=[]
for q,p in zip(a['checks'],a['receipts'],strict=True):
    assert (q['L'],q['B'])==(p['L'],p['B'])
    for k in ('L','B'):h.gpu.COLS[p[k]]=set(p['input_'+k])
    d=dict(d0,L=p['L'],B=p['B'],version='professional_sample')
    conf=dict(cfg,groups={'G':dict(profile='P0399',L=p['L'],B=p['B'])},profiles={'P0399':one})
    z=profile_rows(run(conf,{'G':q},{'G':d}))
    dtype=next(y for y in z if y['path'].endswith('.deployment_dtype.dtype'))
    kv={y['path'].split('.')[-1]:y['effective'] for y in z if '.x_p5_kv_' in y['path'] and y['model_used']}
    assert kv=={k:v for k,v in p['input_L'].items() if k.startswith('x_p5_kv_')}
    assert all('context.deployment_dtype' in q['ledger'][k]['dependencies'] for k in kv)
    for k,v in kv.items():
        x=q['values']
        expected=2*x['x_model_num_layers']*x['x_model_num_key_value_heads']*x['x_model_head_dim']*dtype['kv_bytes']*x['x_workload_benchmark_input_tokens_'+k.split('_')[3]]
        assert abs(v-expected)<1e-6
    out.append(dict(pair=p['L']+'+'+p['B'],selected_KV=kv,dtype={k:dtype[k] for k in ['raw','effective','status','model_used','kv_bytes','kv_source','consumers']}))
miss=[x['pair'] for x in out if x['selected_KV'] and not x['dtype']['model_used']]
print(json.dumps(dict(scope='archived feature replay, no forecasts',C_profile_rows_reproduced=len(control),tested=len(out),inconsistent=miss,negative_control=next(x for x in out if x['pair']=='L1+B3'),example=out[-1]),indent=2))
