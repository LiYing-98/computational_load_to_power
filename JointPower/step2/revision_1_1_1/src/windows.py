"""Streaming additive energy accounting. Persist partial windows in the checkpoint."""
import math,datetime
from collections import Counter
from .bridge import write,save,need
COMP='infer_gpu train_gpu bare cpu_split residual_split direct whole server shared it cooling aux loss center'.split()
EXTRA='infer_pre train_pre infer_model train_cpu train_residual infer_cpu infer_residual'.split()
COUNTS='active_node_s active_gpu_s unused_gpu_s inference_gpu_s whole_gpu_s train_capped_s infer_capped_s standby_s idle_s off_s'.split()
THERM='center_valid_s valid_s unmet_s out_band_s DX_s FC_s switches shortfall_kWh heat_deficit_kWh'.split()
from .partial import METER,first,describe,add_gaps
import json
def integrate(x):
    n=x['duration_s']
    a=dict(duration_s=n,**{k:x[k] for k in COUNTS+THERM})
    for k in COMP+EXTRA:
        if k in METER:
            a[k+'_valid_s']=x[k+'_valid_s']
            # k_kWh in a private sum means the KNOWN subtotal, not completeness.
            v=x['known_'+k+'_kWh']
            a[k+'_kWh']=0. if v is None else v
        else:
            a[k+'_kWh']=x[k+'_kW']*n/3600
    add_gaps(a,x)
    return a

def window(start,end,tot):
    z=dict(start=start,end=end,**{k:v for k,v in tot.items() if not k.startswith('gap:')})
    for k in METER:
        z['known_'+k+'_kWh']=z[k+'_kWh']
        if z[k+'_valid_s']!=z['duration_s']:z[k+'_kWh']=None
    return describe(z,first(tot))

def combine(batch):
    if not batch or any(l['end']!=r['start'] for l,r in zip(batch,batch[1:])):raise ValueError('window continuity')
    sums={k:sum(q[k] for q in batch) for k in ('duration_s',*COUNTS,*THERM)}
    for k in COMP+EXTRA:
        sums[k+'_kWh']=math.fsum(q.get('known_'+k+'_kWh',q[k+'_kWh']) for q in batch)
    for k in METER:sums[k+'_valid_s']=math.fsum(q[k+'_valid_s'] for q in batch)
    for q in batch:add_gaps(sums,q)
    return window(batch[0]['start'],batch[-1]['end'],sums)
def quant(a,p):
    x=(len(a)-1)*p;i=math.floor(x)
    return a[i]+(a[math.ceil(x)]-a[i])*(x-i)
def generate(out,quarters,b,run,*,checks=None,verify_only=False):
    # Hash the actual CSV serialization of the independently reconstructed rows.
    # Intended bytes are computed before the artifact can be changed on disk.
    import hashlib,csv
    from . import recovery
    def emit(name,rows):
        class Digest:
            def write(self,text):h.update(text.encode('utf8'))
        if checks is not None:
            h=hashlib.sha256();writer=csv.DictWriter(Digest(),fieldnames=list(rows[0]))
            writer.writeheader();writer.writerows(rows);checks[name]=h.hexdigest()
        if not verify_only:write(out/name,rows)

    from itertools import groupby
    w=quarters
    emit('quarter.csv',w)
    if not verify_only:recovery.boundary('after_quarter',out,len(w)*900)
    for label,m in (('hour',13),('day',10),('month',7)):
        w=[combine(list(z)) for _,z in groupby(w,lambda r:r['start'][:m])]
        emit(label+'.csv',w)
        if label=='hour':hours=w
    z=combine(w);complete=z['duration_s']==z['center_valid_s']
    z.update(scenario_id=b.meta['scenario_id'],business_version=b.meta['business_version'],scope='planning',source='synthetic',formal=False,energy_complete=complete,
        run=run,quarters=len(quarters),hours=len(hours),mean_kW=None,peak_15m_kW=None,pue=None,load_factor=None,peak_hour_kW=None)
    if complete:
        z['pue']=z['center_kWh']/z['it_kWh'] if z['it_kWh']>0 else None
        z['mean_kW']=z['center_kWh']*3600/z['duration_s']
        for name,arr,scale in [('15m',quarters,4),('hour',hours,1)]:
            vals=sorted(q['center_kWh']*scale for q in arr)
            peaks=[q['start'] for q in arr if q['center_kWh']*scale==vals[-1]]
            z.update({'peak_'+name+'_kW':vals[-1],'peak_'+name+'_at':peaks[0],'peak_'+name+'_ties':len(peaks),'min_'+name+'_kW':vals[0]})
            for i in (50,95,99):z[f'p{i}_{name}_kW']=quant(vals,i/100)
        z['load_factor']=z['mean_kW']/z['peak_15m_kW'] if z['peak_15m_kW'] else None
    z.update(pue_condition=('incomplete' if not complete else 'zero_IT' if not z['it_kWh'] else 'complete'),
        entry_fraction=z['center_valid_s']/z['duration_s'],thermal_complete=z['valid_s']==z['duration_s'],
        cooling_satisfied=(False if z['unmet_s'] else True if z['valid_s']==z['duration_s'] else None),
        within_band=(False if z['out_band_s'] else True if z['valid_s']==z['duration_s'] else None))
    return z
