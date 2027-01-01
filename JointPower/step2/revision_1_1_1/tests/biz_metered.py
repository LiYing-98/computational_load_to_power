"""Reconcile job IDs, intervals and exposure for every simulation. D covers three days."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
import json,sys,csv
from pathlib import Path
N=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(N/'tests'))
from biz_scope import scope,sha,rows,need
def reconcile(code):
    names=[i['track'] for i in rows(N/'JointPower_step2_revision_执行包/reference/tracks.csv') if i['case']==code]
    got={}
    root=N/'audit/biz'
    for name in names:
        loc=N/'results'/code/name
        z=json.loads((loc/'summary.json').read_bytes())
        need(z['run']==name and z['run_id']==json.loads((loc/'complete.json').read_bytes())['run_id'],'run identity')
        entry=scope(root,loc)
        need(entry['duration_s']==int(z['duration_s']) and entry['excluded_card_s']==0,'job scope')
        got[name]=entry
    source={v['scenario_id'] for v in got.values()}; need(len(source)==1,'business identity conflict')
    out=root/source.pop()/'metered_scope.json'
    stable111.save_text(out,json.dumps(got,ensure_ascii=False,allow_nan=False,indent=1),encoding='utf8')
    print(code,len(got),'tracks',entry['period_jobs'],'metered and',entry['rejected_before_allocation'],'rejected',flush=True)
if __name__=='__main__':
    import time
    until=time.monotonic()+2400
    while len(list((N/'audit/processes').glob('results_*.json')))<16:
        if time.monotonic()>until:raise ValueError('waiting for 16 production receipts timed out')
        time.sleep(10)
    for code in 'CDBA':reconcile(code)

