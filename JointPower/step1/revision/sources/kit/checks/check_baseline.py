"""Compare old E1 input with live frozen and published results in a fresh process.
The two roots must point to the matching checked-out project and Step1 respectively.
"""
import sys,csv,json,math,argparse,tempfile
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--root',type=Path,required=True)
p.add_argument('--step',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
p.add_argument('--lib',type=Path)
a=p.parse_args()
if a.lib:sys.path.insert(0,str(a.lib.resolve()))
sys.path.insert(0,str(a.root.resolve()/'cluster/step1'))
from src import engine,live
import sklearn
if sklearn.__version__!='1.7.2':raise ValueError('use scikit-learn 1.7.2')
tmp=tempfile.TemporaryDirectory()
live.WORK=Path(tmp.name)
ll=live.Live()
assert not ll.error,ll.error
reqs=[json.loads(r) for r in (a.step/'audit/live/frozen_01/frozen/requests.jsonl').read_text(encoding='utf-8').splitlines()]
with (a.step/'results/run_01/evidence.csv').open(encoding='utf-8-sig') as f:
    refs=[r for r in csv.DictReader(f) if r['case_id']=='E1']
assert len(reqs)==len(refs)==96
diff=[]
for req,r in zip(reqs,refs,strict=True):
    assert req['mode']=='frozen' and req['start']==r['start']
    ans=engine.solve(req,ll)
    assert ans['server_kW'] is not None
    diff.append(abs(ans['server_kW']-float(r['infer_kW'])))
assert max(diff)<1e-9
summary=dict(scenario='E1',mode='frozen',windows=96,unique_requests=len(ll.trace),
             max_abs_delta_server_kW=max(diff),scope='inference pool only')
print(summary)
with a.out.open('x',encoding='utf-8') as f:json.dump(summary,f,indent=2)
