"""python -B metrics.py /path/to/JointPower/step2 > metrics.json  (standard library only)"""
import csv, json, sys, math, statistics, hashlib, gzip
from pathlib import Path
from datetime import datetime
from collections import defaultdict
base=Path(sys.argv[1])/'results'
if not __debug__: raise RuntimeError("assertions required")
def digest(path):
    with (gzip.open if path.suffix=='.gz' else open)(path,'rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def group(z):
    return dict(inference=z['infer_gpu'],training=z['train_gpu'],cooling=z['cooling'],other_it=z['it']-z['infer_gpu']-z['train_gpu'],aux_loss=z['aux']+z['loss'])
def profile(c,r):
    p=base/c/r; s=json.loads((p/'summary.json').read_bytes())
    dates=[];energy=defaultdict(list);months=defaultdict(list);end=s['start'];errs=[];stops=[]
    with (p/'quarter.csv').open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            assert end==row['start'] and float(row['duration_s'])==float(row['center_valid_s'])==900
            end=row['end']; dates.append(row['start'])
            assert (datetime.fromisoformat(end)-datetime.fromisoformat(dates[-1])).total_seconds()==900
            z={k[:-4]:float(v) for k,v in row.items() if k.endswith('_kWh') and not k.startswith('known_')}
            for eq in ['infer_gpu train_gpu bare cpu_split residual_split direct whole server','server shared it','it cooling aux loss center']:
                *a,b=eq.split();errs.append(abs(math.fsum(z[k] for k in a)-z[b]))
            for k,v in z.items():energy[k].append(v)
            months[dates[-1][:7]].append((z['center'],z['it'],z['train_gpu']))
            if float(row['active_gpu_s'])==0:stops.append(float(row['center_kWh'])*4)
    assert max(errs)<1e-8 and end==s['end'] and len(dates)==s['quarters']
    sums={k:math.fsum(v) for k,v in energy.items()}
    for k,v in sums.items():assert math.isclose(s[k+'_kWh'],v,abs_tol=1e-6,rel_tol=1e-9)
    q=energy['center'];tot=sums['center'];mean=statistics.mean(q)
    g={k:[] for k in group(sums)}
    for i in range(len(q)):
        for k,v in group({key:a[i] for key,a in energy.items()}).items():g[k].append(v)
    cov={k:statistics.covariance(v,q)/statistics.variance(q) for k,v in g.items()}
    assert abs(sum(cov.values())-1)<1e-10
    i=q.index(max(q))
    data=dict(count=len(q),hours=len(q)/4,energy_kWh=sums,share={k:v/tot for k,v in group(sums).items()},cov_share=cov,mean_kW=mean*4,stdev_kW=statistics.pstdev(q)*4,peak_kW=q[i]*4,peak_at=dates[i],min_kW=min(q)*4,peak_components_kW={k:v[i]*4 for k,v in g.items()},max_it_kW=max(energy['it'])*4,pue=tot/sums['it'],pue_terms={k:sums[k]/sums['it'] for k in ('cooling','aux','loss')},load_factor=mean/q[i],no_training_quarters=len(stops),max_err_kWh=max(errs))
    data['month']={m:dict(average_kW=statistics.mean(v[0] for v in a)*4,peak_kW=max(v[0] for v in a)*4,pue=math.fsum(v[0] for v in a)/math.fsum(v[1] for v in a),training_kWh=math.fsum(v[2] for v in a)) for m,a in months.items()}
    return data
out={}
for c in 'ABCD':
    rec={r:profile(c,r)for r in (['base','low','high','restart'] if c in 'AB' else ['base'])}
    if c in 'AB':
        assert rec['base']==rec['restart']
        rec['matched_hashes']={}
        for n in ('quarter.csv','hour.csv','day.csv','month.csv','segments.csv.gz'):
            a=digest(base/c/'base'/n);b=digest(base/c/'restart'/n)
            rec['matched_hashes'][n]=[a,b,a==b]
    out[c]=rec
print(json.dumps(out,indent=2))
