"""Isolate four outcomes at the same public boundary. Only observe real entry calls."""
from pathlib import Path
from unittest.mock import patch
import argparse, json
N=Path(__file__).absolute().parents[1]
def run(out):
    from .guard import protect
    protect()
    from ..src import backend as b
    from ..src.schema import read,save
    prior=N.with_name('revision_1_3_1')
    a=read(prior/'boundary/inputs/C04.json')
    q=a['config']['hosts']['0']['power']
    q.pop('Rp_W')
    q['B_W']=100
    c=read(prior/'boundary/inputs/C07.json')
    c['schedule']['jobs'][0]['cpu_policy']='keep'
    c['config']['hosts']['0']['power'].update(B_W=100,path='split')
    d=read(prior/'cases/no_limit.json')
    e=read(prior/'cases/cross.json')
    e['config']['deployments']['G'].update(slot_weights={'i2':[1,1]},weight_source='')
    logs=[]
    for x in [a,c,d,e]:
        row=dict(input=x)
        with patch.object(b,'_compute',wraps=b._compute) as step,patch.object(b.train,'predict',wraps=b.train.predict) as train:
            try:
                r=b.validate_config(x['config'],x['schedule'])
                row.update(checked=True,migration=r['migration_warnings'])
            except ValueError as err:row.update(checked=False,preflight=str(err))
            try:
                y=b.simulate_period(**x)
                row.update(result=y['summary'],warnings=y['validation']['migration_warnings'])
            except ValueError as err:row.update(error=str(err))
            row.update(segments=step.call_count,jobs=train.call_count)
        logs.append(row)
    save(out,logs)

def review(path):
    a,c,d,e=json.loads(path.read_bytes())
    assert not a['checked'] and a['segments']==a['jobs']==0 and all('B_W >= Cp_W' in a[k] for k in ('preflight','error'))
    assert c['checked'] and c['segments']==1 and c['jobs']==1 and 'B_W >= Cp_W' in c['error'] and 'job task keep' in c['error']
    assert d['checked'] and d['segments'] and d['result']['center_kWh'] is d['result']['server_kWh'] is None
    assert e['checked'] and e['segments'] and e['result']['center_kWh']>0 and 'slot_weights' in str(e['warnings']) and e['warnings']==e['migration']
    return [r['segments'] for r in (a,c,d,e)]
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args()
    dest=a.out.resolve()
    if not dest.is_relative_to(N/'local') or dest.exists():raise ValueError('new output in local required')
    run(dest)
