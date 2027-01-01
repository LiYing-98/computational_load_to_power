"""Offline audit of query_window using the submitted C run (with no Step8 L binaries).
Run from the repository root with "python3 -B /path/to/trace_guard.py .".
The annual query, input reader, clock, key and SHA routines are taken directly from the sources.
The sealed C effective configuration and one-hour weather records replace fresh data() binding and plant.weather().
This is a readback consistency test only. No professional predictions, real or simulated, are generated.
Temporary copies only; original files are read-only.
"""
import ast,csv,io,sys,gzip,hashlib,json,shutil,tempfile,types
from pathlib import Path
from hashlib import sha256
from types import SimpleNamespace
if __name__=='__main__':
 repo=Path(sys.argv[1]).resolve()
 D=repo/'JointPower/step2'
 k=repo/'JointPower/step1/revision_1_3_2/src'
 S=repo/'Workload/step2/results/C_crossday'
 R=D/'results/C/base'
 V=D/'audit/cross/input.json'
 if len(sys.argv)>2 and sys.argv[2]=='local':
    D=repo;k=repo/'up/step1/revision_1_3_2/src';S=repo/'origin';R=repo/'C';V=repo/'view.json'
 def source(p,env=None,funcs=None):
    ns={'__file__':str(p),'__name__':'study_reader',**(env or {})}
    code=ast.parse(p.read_bytes())
    if funcs is not None:
       code.body=[n for n in code.body if isinstance(n,ast.FunctionDef) and n.name in funcs]
    else:
       code.body=[n for n in code.body if not isinstance(n,ast.ImportFrom) or n.level==0 and not n.module.startswith('JointPower')]
    exec(compile(code,str(p),'exec'),ns)
    return SimpleNamespace(**ns)
 schema=source(k/'schema.py')
 gpu=source(k/'gpu.py',globals(),{'signature'})
 bus=source(D/'src/business.py',vars(schema))
 bridge=source(D/'src/bridge.py',globals(),{'read','sig','sha'})
 read,sig,sha=bridge.read,bridge.sig,bridge.sha
 b=bus.load(S);bind=read(R/'binding.json');v=read(V)
 config=v['config'];del config['bindings']
 assert b.fingerprint==bind['lock']['history']
 assert sig([bind['explicit'],config,bind['profile']])==bind['lock']['config']
 def data(*_):return b,config,bind['profile'],bind['explicit']
 def weather(site,a,e):return [r for r in v['weather'] if r['start']==a and r['end']==e]
 jp=schema;need=schema.need;plant=SimpleNamespace(weather=weather)
 q=source(D/'src/trace.py',globals()).query_window
 hazards={}
 with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp);root=tmp/'trial'; root.mkdir()
    seal=read(R/'seal.json')
    for name in ('binding.json','summary.json','checkpoints/259200.json','inference.csv.gz','deployments.json.gz','training.json','segments.csv.gz'):
       assert sha(R/name)==seal[name],name
       p=root/name;p.parent.mkdir(exist_ok=True);shutil.copy2(R/name,p)
    job=lambda t=b.start:q(S,'C',root,t,600,job='C1')['segments'][0]
    inf=lambda:q(S,'C',root,b.start,600,instance='Live_000001')['segments'][0]
    segment=job()
    expected=segment['training']['receipt']['scenario_W']
    seg=float(segment['record']['train_gpu_kW'])*1000
    assert expected*5==seg
    p=root/'training.json'
    x=read(p);x['table']['5']['scenario_W']=700
    p.write_text(json.dumps(x))
    assert sha(p)!=seal[p.name]
    same=job()
    hazards['training']={'original_W':expected,'modified_W_returned':same['training']['receipt']['scenario_W'],'unchanged_segment_W':float(same['record']['train_gpu_kW'])*1000,'cards':5,'segment_unchanged':same['record']==segment['record']}
    shutil.copy2(R/'training.json',p)
    live=inf();p=root/'inference.csv.gz'
    with gzip.open(p,'rt') as file:
       reader=csv.DictReader(file);all_rows=list(reader);names=reader.fieldnames
    row=next(o for o in all_rows if o['group']=='Live' and o['start']==b.start)
    old=row['used_W'];row['used_W']='1234'
    with gzip.open(p,'wt',newline='') as file:
       writer=csv.DictWriter(file,names);writer.writeheader();writer.writerows(all_rows)
    assert sha(p)!=seal[p.name]
    fresh=inf()
    hazards['inference']={'original_W':old,'modified_W_returned':fresh['inference'][0]['receipt']['used_W'],'segment_unchanged':fresh['record']==live['record']}
    shutil.copy2(R/'inference.csv.gz',p)
    p=root/'segments.csv.gz'
    with p.open("r+b") as fd:fd.write(b'00')
    try:job()
    except ValueError as e:hazards['segment_protected']=str(e)
    else:raise AssertionError('segment control')
 print(json.dumps(hazards,indent=2))
