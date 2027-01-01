"""Recalculate the single matched October day and February 29 sensitivity with JP132 site functions.
Only the stored server power and original warm February state are used as model inputs.
python -B weather_examples.py <repo> [<alternate-results-directory>]
"""
from pathlib import Path
import sys,math,gzip,csv,json
root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root))
from JointPower.step1.revision_1_3_2.src import facility as f
jp=root/'JointPower/step2'
result_dir=Path(sys.argv[2]) if len(sys.argv)>2 else jp/'results'
with (root/'External/Cooling/step2/data/year_2026_01/site/weather.csv').open(encoding='utf-8-sig') as g:
    raw={r['start'][5:13]:(float(r['T_out_C']),float(r['solar_W_m2'])) for r in csv.DictReader(g)}
def replay(site,rows,strategy,leap_alt=False):
    site=dict(site,strategy=strategy)
    feb29=rows[0]['start'][5:10]=='02-29'
    q=json.loads(rows[0]['thermal_before']) if feb29 else f.initial(site,rows[0]['start'])
    sums=dict.fromkeys(['it_kWh','cooling_kWh','center_kWh','FC_s','DX_s','out_band_s','unmet_s'],0.)
    for r in rows:
        dt=int(r['duration_s']);hour=r['start'][5:13]
        if feb29:
            a=raw['02-28'+hour[5:]]
            b=raw['03-01'+hour[5:]]
            t,h=a if leap_alt else [(u+v)/2 for u,v in zip(a,b)]
        else: t,h=raw[hour]
        y=f.point(site,r['start'],dt,float(r['server_kW']),dict(T_out_C=t,solar_W_m2=h,source='synthetic_hourly_hold'),{},q)
        q=y['next_state']
        for k in sums:sums[k]+=y[k[:-1]]*dt/3600 if k.endswith('_kWh') else y[k]
    return sums
out={}
for code in 'AB':
    s=json.loads((jp/f'configs/site_{code}.json').read_bytes())
    days={'10-01':[]}
    if code=='B':days['02-29']=[]
    with gzip.open(result_dir/code/'base/segments.csv.gz','rt') as g:
        for r in csv.DictReader(g):
            key=r['start'][5:10]
            if key in days:days[key].append(r)
    for day,rows in days.items():
        if sum(int(z['duration_s']) for z in rows)!=86400:raise ValueError('day')
        base=replay(s,rows,'fixed')
        alt=replay(s,rows,'capacity') if day=='10-01' else replay(s,rows,'fixed',True)
        if not math.isclose(base['it_kWh'],alt['it_kWh'],abs_tol=1e-8):raise ValueError('IT mismatch')
        out[code+day]=dict(segments=len(rows),scope='independent design initial states, capacity minus fixed' if day=='10-01' else 'same annual prior state, Feb 28 proxy minus interpolated weather',
            base=base,alternative=alt,center_delta_kWh=alt['center_kWh']-base['center_kWh'])
print(json.dumps(out,indent=2))

