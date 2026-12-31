"""Reference and 1,000 W cap counterfactual for the two short windows.
Uses model precap receipts, fixed workload and a fresh call to the frozen facility chain per segment.
python -B cap_scenarios.py /path/to/repository
"""
import argparse,sys,math,gzip,json,csv
from pathlib import Path
from collections import Counter
from datetime import datetime
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('repo',type=Path)
ap.add_argument('--step2',type=Path)
arg=ap.parse_args()
if not __debug__:raise RuntimeError('assertions required')
sys.path.insert(0,str(arg.repo.resolve()))
from JointPower.step1.revision_1_3_2.src import facility as f
jp=arg.step2 or arg.repo/'JointPower/step2'
def rows(p):
    with gzip.open(p,'rt',encoding='utf-8-sig',newline='') as h:
        yield from csv.DictReader(h)
def run(k):
    p=jp/'results'/k/'base'
    site=json.loads((jp/'configs'/('site_'+k+'.json')).read_bytes())
    s=json.loads((p/'summary.json').read_bytes())
    w=[dict(T_out_C=float(q['T_out_C']),solar_W_m2=float(q['solar_W_m2']),source=q['source'])for q in rows(p/'weather.csv.gz')]
    m1=max(float(z['precap_W'])/int(z['cards'])for z in rows(p/'inference.csv.gz'))
    m2=max(z['scenario_pre_W']for z in json.loads((p/'training.json').read_bytes())['table'].values())
    assert max(m1,m2)<=1000 and len(w)==72
    both={}
    for lim in (750,1000):
        state=f.initial(site,s['start'])
        t=datetime.fromisoformat(s['start'])
        summary=Counter();quarter=Counter();qsecs=Counter()
        for z in rows(p/'segments.csv.gz'):
            dur=int(z['duration_s'])
            t0=int((datetime.fromisoformat(z['start'])-t).total_seconds())
            assert t0//900==(t0+dur-1)//900
            v=lambda name:float(z[name+'_kW'])
            inf=v('infer_gpu' if lim==750 else 'infer_pre')
            tr=v('train_gpu' if lim==750 else 'train_pre')
            server=v('server')+(inf-v('infer_gpu'))+(tr-v('train_gpu'))
            y=f.point(site,z['start'],dur,server,w[int(z['weather_hour'])],{},state)
            if lim==750:assert abs(y['center_kW']-v('center'))<1e-8
            assert dur==y['center_valid_s']
            state=y['next_state']
            for name,val in [('infer_gpu',inf),('train_gpu',tr),('server',server),('it',y['it_kW']),('cooling',y['cooling_kW']),('center',y['center_kW'])]:
                summary[name+'_kWh']+=val*dur/3600
            for name in ['unmet_s','out_band_s']:summary[name]+=y[name]
            quarter[t0//900]+=y['center_kW']*dur/900
            qsecs[t0//900]+=dur
        assert len(quarter)==288 and set(qsecs.values())=={900}
        summary['peak_15m_kW']=max(quarter.values())
        summary['pue']=summary['center_kWh']/summary['it_kWh']
        if lim==750: assert all(math.isclose(v,s[n],rel_tol=1e-9,abs_tol=1e-6)for n,v in summary.items())
        both[lim]=dict(summary)
    return dict(infer_max_pre_W=m1,train_max_pre_W=m2,values=both,delta_center_pct=100*(both[1000]['center_kWh']/both[750]['center_kWh']-1))
print(json.dumps(dict(scope='Planning sensitivity only. Reuse precap model outputs, change only cap, hold schedule fixed. Not a throughput model.',C=run('C'),D=run('D')),indent=2))
