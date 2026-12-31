"""Performance and daily comparisons; inference-free."""
import sys,os,json,csv,gzip
from pathlib import Path
H=Path(__file__).resolve().parent;N=H.parent
def get(p):return json.loads(p.read_bytes())
def write(path,rows):
    with (H/'tables'/path).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def rows(p):
    with p.open(encoding='utf8') as f:return list(csv.DictReader(f))
perf=[];days=[];monthly=[];deviations=[]
for d in (N/'results').glob('*/*'):
    if not (d/'seal.json').exists():continue
    c=d.parent.name
    rec=get(d/'summary.json')
    for f in sorted(d.glob('timing_*.json')):
        z=get(f);t=z['phases']
        for q in z['progress']:
            perf.append(dict(case=c,run=d.name,process_start_s=z['start'],**t,**q,host_dispatch_and_integration_s=q['compute_s']-q['plant_s']-q['io_s'],run_total_s=z.get('total_s'),iteration_peak_RSS=z.get('peak_RSS'),disk_B=z.get('disk_bytes'),**z['calls']))
    err=get(N/'audit'/f'independent_{c}_{d.name}.json')
    for k,v in err['max_abs'].items():
        deviations.append(dict(case=c,run=d.name,unit=k,**v,checks=err['checks'][k]))
    if c in 'AB' and d.name in ('low','high'):
        for a,b in zip(rows(d.parent/'base'/'day.csv'),rows(d/'day.csv'),strict=True):
            assert a['start']==b['start']
            days.append(dict(case=c,run=d.name,start=a['start'],base_kWh=a['center_kWh'],scenario_kWh=b['center_kWh'],delta_kWh=float(b['center_kWh'])-float(a['center_kWh'])))
    if c in 'AB' and d.name=='base':
        for v in rows(d/'month.csv'):monthly.append(dict(case=c,**v,pue=float(v['center_kWh'])/float(v['it_kWh'])))
write('timing.csv',perf);write('daily_delta.csv',days);write('monthly.csv',monthly);write('absolute_errors.csv',deviations)
print(len(perf),len(days),len(monthly),len(deviations))
