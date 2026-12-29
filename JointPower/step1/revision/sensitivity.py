"""Post-model stress cases only. JP-rho-1 traces, host states and executed load stay fixed."""
from jp_io import *
from jp_site import Site
from math import fsum
import argparse

def study(dst,base,root):
    dst.mkdir(parents=True)
    rows=[];details=[]
    biz,cat,site,weather,_=read(R/'cases/mixed')
    traces=table(base/'inference_trace.csv');seg=table(base/'segments.csv');ref=obj(base/'summary.json')
    for target,q in [('control',0)]+[(mode,v) for mode in ('low_proxy','zero_proxy','both') for v in (-.1,.1)]:
        st=Site(biz,cat,site,weather,root)
        name=target+('_minus' if q<0 else '_plus' if q>0 else '')
        subset=[r for r in traces if r['planning_method'] in (('zero_proxy','low_proxy') if target=='both' else (target,))]
        vals=[];bucket={}
        for r in seg:
            a,b=span(r);dt=int(r['duration_s'])
            d=q*fsum(float(x['group_gpu_kW']) for x in subset if span(x)[0]<=a<span(x)[1])
            z,errors=st.step(a,b,float(r['server_kW'])+d)
            assert not errors and z['center_kW'] is not None
            if not q:assert abs(z['center_kW']-float(r['center_kW']))<1e-9
            energy={k+'_kWh':z[k+'_kW']*dt/3600 for k in ('it','cooling','other_aux','supply_loss','center')}
            vals.append(energy)
            stamp=a.replace(minute=(a.minute//15)*15,second=0).isoformat()
            bucket[stamp]=bucket.get(stamp,0)+energy['center_kWh']*4
            details.append(dict(case=name,start=a.isoformat(),duration_s=dt,delta_run_gpu_kW=d,center_kW=z['center_kW'],T_end_C=z['T_end_C'],**energy))
        sums={k:fsum(x[k] for x in vals) for k in vals[0]}
        delta={'delta_'+k:sums[k]-ref[k] for k in sums}
        assert abs(delta['delta_it_kWh']-q*fsum(float(x['group_gpu_kWh']) for x in subset))<1e-9
        peak=max(bucket.values())
        rows.append(dict(case=name,scale=1+q,**sums,**delta,peak_kW=peak,peak_delta_kW=peak-ref['max_15min_kW'],
                         peaks='|'.join(k for k,v in bucket.items() if abs(v-peak)<1e-8),formal=False))
    write(dst/'summary.csv',rows);write(dst/'segments.csv',details)
    dump(dst/'source.json',dict(script=sha(Path(__file__)),inputs={k:sha(base/k) for k in ['segments.csv','inference_trace.csv','summary.json']},
         site=st.metadata,scope='Post-model ±10% artificial power perturbations. Not a calibrated error interval.'))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True)
    p.add_argument('--base',type=Path,default=R/'results/batch_A/mixed');p.add_argument('--root',type=Path,default=ROOT)
    args=p.parse_args();study(args.out,args.base,args.root)
