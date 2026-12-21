"""Drive each deployed instance through the isolated Node adapter, then compare to snapshots."""
from .io1 import E,HOME,lines,load,write,project,digest
from .engine import solve,Grid
from .clock1 import interval
from .live import Live
from copy import deepcopy
from pathlib import Path
from collections import Counter
import argparse

def run(out):
    live=Live()
    grid=Grid(E/'upstream/profile_grid.csv')
    qs=lines(E/'day.jsonl')
    origin=[solve(q,grid) for q in qs]
    records=[];folds=[];summary=[];comparison=[]
    for mode in ('frozen','artifact'):
        reqs=[];steps=[]
        for q,baseline in zip(qs,origin):
            v=deepcopy(q);v['mode']=mode
            if mode=='artifact':
                for g in v['groups']:
                    for u in g['gpu']:
                        if u['kind']=='run':u['features']=load(E/'upstream'/('profile_'+u['ref_id']+'.json'))['anchor']['features']
            x=solve(v,live)
            key=dict(scenario_id=q['case_id'],mode=mode,start=q['start'],input_sha256=digest(v))
            reqs.append(dict(**key,grid_case_id=q['case_id'],binding='full_L1_by_ref' if mode=='artifact' else 'frozen_key'))
            steps.append({**project(v,x),'input_sha256':key['input_sha256']})
            for c in x['calls']:
                records.append({**c,**key})
            d={c['path']:c for c in baseline['calls']}
            joint=[(c,d[c['path']]) for c in x['calls'] if c.get('G_group_W') is not None and c['path'] in d and d[c['path']]['G_group_W'] is not None]
            comparison.append({**key,'status':x['status'],'reason':x['reason'],'shared_groups':len(joint),'total_groups':len(d),
                'max_abs_group_delta_W':max([abs(c['G_group_W']-b['G_group_W']) for c,b in joint],default=None),
                'max_abs_k_delta':max([abs(c['k']-b['k']) for c,b in joint],default=None),
                'same_support':len(d)==len(x['calls']) and all(c['support_status']==d[c['path']]['support_status'] for c in x['calls']),
                'delta_kW':None if x['server_kW'] is None else x['server_kW']-baseline['server_kW']})
        for s in ['day','ref']:
            rows=[r for r in steps if r['series']==s]
            summary.append(dict(mode=mode,series=s,formal=False,**interval(rows)))
        folds.extend(steps)
        write(out/'audit'/('bindings_'+mode+'.csv'),reqs)
    write(out/'results/actual_series.csv',folds)
    write(out/'results/actual_gpu_calls.csv',records)
    write(out/'results/actual_summary.csv',summary)
    write(out/'results/actual_vs_grid.csv',comparison)
    write(out/'audit/day_node_calls.jsonl',live.trace)
    print(len(live.trace),len(records),Counter((i['mode'],i['status']) for i in folds))
    print('first exception',next((r for r in folds if r['status']!='scenario'),None))
    if not live.trace or any(r['status']!='scenario' for r in folds):raise SystemExit(1)
    assert {c['request_sha256'] for c in records}=={row['request_sha256'] for row in live.trace}
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=HOME)
    run(p.parse_args().out)
