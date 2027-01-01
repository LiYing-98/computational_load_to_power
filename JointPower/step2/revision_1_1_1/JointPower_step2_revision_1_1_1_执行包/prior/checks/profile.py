"""Read-only profile and year-over-year scenario contrasts for fixed synthetic cases."""
import json,csv,gzip,math,sys,hashlib
from pathlib import Path
from collections import Counter
root=Path(sys.argv[1])
assert hashlib.sha256((root/'manifest.json').read_bytes()).hexdigest()=='ebb00daebd29ebd8e1ff056b89b221b8f5b4bbfb1c70a96589d55fb47ac51e3e'
manifest=json.loads((root/'manifest.json').read_bytes())['files']
def read(x):
    t=x.read_bytes()
    assert hashlib.sha256(t).hexdigest()==manifest[x.relative_to(root).as_posix()]['sha256']
    return json.loads(gzip.decompress(t) if x.suffix=='.gz' else t)
profiles={}
for case in 'ABCD':
    p=root/'results'/case
    def first(k):return read(p/k/'summary.json')
    b=first('compat750')
    alt=first('rated')
    q=read(p/'compat750/binding.json')
    sel=read(p/'compat750/deployments.json.gz')
    assert b['limit_origin']=='explicit' and alt['limit_origin']=='omitted'
    assert b['limit_W']==750 and alt['limit_W']==1000
    assert b['inference_gpu_s']==alt['inference_gpu_s'] and b['active_gpu_s']==alt['active_gpu_s']
    delta={k:alt[k]-b[k] for k in ('center_kWh','infer_gpu_kWh','train_gpu_kWh','cooling_kWh','loss_kWh','peak_15m_kW')}
    assert math.isclose(delta['center_kWh'],sum(v for k,v in delta.items() if k.endswith('kWh') and k!='center_kWh'),abs_tol=1e-6)
    d=dict(hosts=q['site']['n_hosts'],cards_per_host=q['profile']['cards'],gpu=q['profile']['gpu_model'],
          deployment_pairs=sorted(set(x['L']+'+'+x['B'] for x in sel.values())),
          rated_delta=delta,percent_change=delta['center_kWh']/b['center_kWh']*100)
    for business,meter in [('train','active_gpu_s'),('infer','inference_gpu_s')]:
        h=b[meter]/3600
        d[business]=dict(card_hours=h,capped_card_hours=b[business+'_capped_s']/3600,
                         capped_fraction=b[business+'_capped_s']/b[meter],gpu_mean_W=b[business+'_gpu_kWh']*1000/h)
    d['inference_train_cardhour_ratio']=d['infer']['card_hours']/d['train']['card_hours']
    if case in 'AB':
        d['stress_pct']={k:100*(first('stress_'+k+'750')['center_kWh']/b['center_kWh']-1) for k in ('low','high')}
    profiles[case]=d
short=read(root/'audit/site/shortage/compat750/summary.json')
m=short['maximum']
assert m['ramp_limited'] and not m['cap_active'] and not m['thermal_short']
assert math.isclose(m['initial_Q_prev_kWth']+m['remaining_step_s']*m['ramp_kWth_s'],m['delivered_kWth'])
assert math.isclose(m['request_kWth']-m['delivered_kWth'],m['short_kWth'])
profiles['B']['peak_shortage']=m
print(json.dumps(profiles,indent=2))
