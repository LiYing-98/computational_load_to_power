"""Supplementary 15-minute changes and no-training windows. python -B changes.py /path/to/JointPower/step2"""
import math,sys,csv,json,statistics as st
from pathlib import Path
from itertools import pairwise
from collections import defaultdict
p=Path(sys.argv[1])/'results'
def audit(c):
    x=defaultdict(list);times=[];z=[];train_days=defaultdict(float);pues=[];hours=defaultdict(list)
    with (p/c/'base/quarter.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            kw=lambda k:4*float(r[k+'_kWh'])
            times.append(r['start']);z.append(kw('center'))
            train_days[r['start'][:10]]+=float(r['active_gpu_s'])
            if not float(r['active_gpu_s']):hours['no_training'].append(z[-1])
            pues.append(kw('center')/kw('it'))
            for k,v in dict(inference=kw('infer_gpu'),training=kw('train_gpu'),cooling=kw('cooling'),other_it=kw('it')-kw('train_gpu')-kw('infer_gpu'),aux_loss=kw('aux')+kw('loss')).items(): x[k].append(v)
    def diff(s):return [b-a for a,b in pairwise(s)]
    d=diff(z)
    def at(v):
        i=d.index(v)
        return dict(kW=v,time=times[i+1],prev_kW=z[i],next_kW=z[i+1],parts={k:q[i+1]-q[i] for k,q in x.items()})
    ratio={k:st.covariance(diff(v),d)/st.variance(d)for k,v in x.items()}
    assert abs(sum(ratio.values())-1)<1e-9
    return dict(cov_change=ratio,up=at(max(d)),down=at(min(d)),max_pue=max(pues),max_pue_at=times[pues.index(max(pues))],no_training_dates=[day for day,q in train_days.items() if not q],no_training_q=len(hours['no_training']),no_training_kw_mean=st.mean(hours['no_training'])if hours['no_training'] else None)
print(json.dumps({c:audit(c)for c in 'AB'},indent=2))
