"""Streaming additive energy accounting. Persist partial windows in the checkpoint."""
import math,datetime
from collections import Counter
from .bridge import write,save,need
COMP='infer_gpu train_gpu bare cpu_split residual_split direct whole server shared it cooling aux loss center'.split()
EXTRA='infer_pre train_pre infer_model train_cpu train_residual infer_cpu infer_residual'.split()
COUNTS='active_node_s active_gpu_s unused_gpu_s inference_gpu_s whole_gpu_s train_capped_s infer_capped_s standby_s idle_s off_s'.split()
THERM='center_valid_s valid_s unmet_s out_band_s DX_s FC_s switches shortfall_kWh heat_deficit_kWh'.split()
def integrate(x):
    s=x['duration_s']
    a=dict(duration_s=s,**{k:x[k] for k in COUNTS+THERM})
    for k in COMP+EXTRA:
        w=x[k+'_kW']
        a[k+'_kWh']=w*s/3600 if w is not None else x.get('known_'+k+'_kWh') or 0.
    return a
def window(start,end,tot):
    z=dict(start=start,end=end,**tot)
    for k in COMP+EXTRA:
        sec=z['valid_s'] if k=='cooling' else z['center_valid_s'] if k in ('loss','center') else z['duration_s']
        if k=='aux' and not z['center_valid_s'] and not z['aux_kWh']: sec=0
        if k in ('cooling','loss','center','aux'):
            z['known_'+k+'_kWh']=z[k+'_kWh']
            z[k+'_valid_s']=sec
        if sec!=z['duration_s']:z[k+'_kWh']=None
    return z
def combine(batch):
    sums={k:sum(q[k] for q in batch) for k in ('duration_s',*COUNTS,*THERM)}
    for k in COMP+EXTRA:
        sums[k+'_kWh']=math.fsum(q.get('known_'+k+'_kWh',q[k+'_kWh']) for q in batch)
    return window(batch[0]['start'],batch[-1]['end'],sums)
def quant(a,p):
    x=(len(a)-1)*p;i=math.floor(x)
    return a[i]+(a[math.ceil(x)]-a[i])*(x-i)
def generate(out,quarters,b,run):
    from itertools import groupby
    w=quarters
    write(out/'quarter.csv',w)
    for label,m in (('hour',13),('day',10),('month',7)):
        w=[combine(list(z)) for _,z in groupby(w,lambda r:r['start'][:m])]
        write(out/(label+'.csv'),w)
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
    save(out/'summary.json',z)
    return z
