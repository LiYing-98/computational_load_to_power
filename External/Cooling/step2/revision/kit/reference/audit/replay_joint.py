"""Replay published JointPower R1b artifacts through the public Cooling 2 interface. Run: python -B replay_joint.py <Cooling step2 directory> <JointPower step1 revision directory>."""
import sys
from pathlib import Path
from math import fsum
import json
cool=Path(sys.argv[1]).resolve()
jp=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(cool))
from run import readrows,read
from cooling2 import Config, initial
from bridge import batch
for name in ['artifact','mixed','weather_gap']:
    case=jp/'cases'/name/'site'
    site=read(case/'site.json')
    w=readrows(case/'weather.csv')
    ref=readrows(jp/'results'/'batch_A'/name/'segments.csv')
    exp_it=[dict(site_id=r['site_id'],start=r['start'],duration_s=r['duration_s'],it_kW=r['it_kW'],boundary='site_IT_AC_input',evidence=site['evidence']) for r in ref]
    spec=read(cool/'data/year_2026_01/annual_case.json')
    spec.update(site_id=site['site_id'],start=ref[0]['start'],end_exclusive=ref[-1]['end'])
    for policy in ('fixed','capacity'):
        c=Config(spec,policy)
        seed=site['initial']
        s=initial(c,spec['start'],seed['T_C'],seed['Q_prev_kW'],'DX',True)
        result=list(batch(site,w,exp_it,c,spec['end_exclusive'],state=s))
        assert len(result)==len(ref)
        assert all(x['start']==r['start'] and x['duration_s']==float(r['duration_s']) for (x,_),r in zip(result,ref))
        n=len(result)
        valid=[(x,r) for (x,_),r in zip(result,ref) if x['complete'] and r['cooling_kW']!='']
        gap=[(x['start'],r['thermal_status'],x['reason']) for (x,_),r in zip(result,ref) if not x['complete'] or not r['cooling_kW']]
        record=dict(case=name,policy=policy,segments=n,valid=len(valid),
            valid_s=fsum(x['duration_s'] for x,r in valid),
            old_new_noncomparable=len(gap),first_difference_status=gap[0] if gap else None,
            new_n_ok=sum(x["complete"] for x,_ in result),new_FC_s=fsum(x["FC_s"] for x,_ in result),new_DX_s=fsum(x["DX_s"] for x,_ in result),
            new_switches=sum(x["switches"] for x,_ in result),new_protections=sum(x["protections"] for x,_ in result),
            old_new_overlap_kWh=fsum(x["known_cool_kWh"] for x,r in valid),
            known_kWh=fsum(x['known_cool_kWh'] for x,_ in result),old_known_kWh=fsum(float(r['known_cooling_kWh'] or 0) for r in ref),
            power_err=max(abs(x['cooling_kW']-float(r['cooling_kW'])) for x,r in valid),
            room_err=max(abs(x['T1_C']-float(r['T_end_C'])) for x,r in valid),
            thermal_err=max(abs(x['Q_cool_kW']-float(r['Q_cool_kWth'])) for x,r in valid))
        if name=='artifact':
            archived=[r for r in readrows(cool/'review'/'r1b.csv') if r['strategy']==policy]
            record['archived_fields_match']=all(ar['start']==r['start'] and float(ar['archived_kW'])==float(r['cooling_kW']) and float(ar['it_kW'])==float(r['it_kW']) and float(ar['T_out_C'])==float(r['T_out_C']) for ar,r in zip(archived,ref))
            assert record['archived_fields_match'] and len(archived)==n
        print(json.dumps(record,ensure_ascii=False))
