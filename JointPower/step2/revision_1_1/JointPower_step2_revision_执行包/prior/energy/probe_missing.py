"""Facility-to-window probe on the first four archived C intervals. No inference model execution.
Run python -B probe_missing.py <repository-root>. The tested window functions are taken from the pinned source, with the unrelated bridge/file-writer import omitted.
"""
from pathlib import Path
from datetime import datetime
import ast,sys,json,gzip,csv,math
if not __debug__:raise RuntimeError('Do not use -O')
root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root))
from JointPower.step2.src import plant
jp=root/'JointPower/step2'
path=jp/'src/windows.py'
source=ast.parse(path.read_text(encoding='utf-8-sig'))
source.body=[n for n in source.body if not (isinstance(n,ast.ImportFrom) and n.module=='bridge')]
w={}
exec(compile(source,str(path),'exec'),w)
with gzip.open(jp/'results/C/base/segments.csv.gz','rt',encoding='utf-8-sig') as g:
    a=csv.DictReader(g)
    rows=[next(a) for _ in range(4)]
def probe(name):
    s=plant.site('C')
    if name!='control':
        s['plan']['groups']['network'][0]['count']=None if name=='unknown_count' else 0
    origin=rows[0]['start']
    prior=plant.initial(s,origin)
    wx=plant.weather(s,origin,rows[-1]['end'])
    fn=plant.bind(s,origin)
    quarters=[]; records=[]
    for row in rows:
        dt=int(row['duration_s'])
        y=fn(s,row['start'],dt,float(row['server_kW']),wx[0],{},prior)
        prior=y['next_state']
        # Same facility -> metering projection as src/engine.py dispatch lines 42-47.
        item=dict(duration_s=dt)
        item.update({k:int(row[k]) for k in w['COUNTS']})
        item.update({k+'_kW':float(row[k+'_kW']) for k in w['COMP'][:8]+w['EXTRA']})
        item.update({k+'_kW':y[k+'_kW'] for k in w['COMP'][8:]})
        item.update({k:y[k] for k in ('valid_s','center_valid_s','unmet_s','out_band_s','DX_s','FC_s','switches','known_center_kWh','known_cooling_kWh','known_loss_kWh')})
        item.update({k:y['thermal'][k] for k in ('shortfall_kWh','heat_deficit_kWh')})
        t=w['window'](row['start'],row['end'],w['integrate'](item))
        quarters.append(t)
        records.append(dict(segment={k:y[k] for k in ['it_kW','shared_kW','center_kW','reason','center_valid_s']},
                            external={k:y['external'][k] for k in ['known_shared_kW','status','reason']},
                            quarter={k:t.get(k) for k in ('server_kWh','shared_kWh','it_kWh','cooling_kWh','center_kWh','center_valid_s')}))
    total=w['combine'](quarters)
    first=records[0]
    if name=='unknown_count':
        assert first['segment']['shared_kW'] is None and first['segment']['it_kW'] is None
        assert first['quarter']['it_kWh']==first['quarter']['shared_kWh']==total['it_kWh']==total['shared_kWh']==0
        assert first['quarter']['center_kWh'] is None and total['center_kWh'] is None
    else:
        assert first['quarter']['center_kWh'] is not None
        assert math.isclose(total['it_kWh'],total['server_kWh']+total['shared_kWh'])
    return dict(first=first,hour={k:total[k] for k in first['quarter']})
print(json.dumps(dict(scope='C first hour, real JP132 facility via JP2 plant.bind and original JP2 window functions, no GPU prediction',
                      cases={k:probe(k) for k in ['control','unknown_count','explicit_zero_count']}),indent=2,ensure_ascii=False))

