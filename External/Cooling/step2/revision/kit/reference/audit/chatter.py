"""Independent short synthetic sensitivity test, fixed IT power, oscillating outdoor temperature."""
from pathlib import Path
from datetime import timedelta
import sys,json
base=Path(sys.argv[1]);sys.path.insert(0,str(base.resolve()))
from cooling2 import Config,step,initial
spec=json.loads((base/'data/year_2026_01/annual_case.json').read_text(encoding='utf-8-sig'))
for strategy in ['fixed','capacity']:
 for it,center,delta in [(450,17,.02),(620,15.8,.02),(620,15.8,0),(681.65,15,.02)]:
  c=Config(spec,strategy)
  T=center-delta;load=it+4+1.185*(T-24)
  s=initial(c,spec['start'],24,load,'DX',False)
  log=[]
  for i in range(60):
   x=dict(site_id=c.site,start=(c.t0+timedelta(minutes=i)).isoformat(),duration_s=60,boundary=spec['it_boundary'],it_kW=it,T_out_C=center+delta*(2*(i%2)-1),solar_W_m2=0,source='synthetic_threshold')
   y=step(s,x,{},60,c);assert y['complete']
   s=y['next_state'];r=y['segments'][0]
   log.append(dict(t=i,T_out=x['T_out_C'],mode=y['mode_end'],T1=y['T1_C'],Q_req=r['Q_req_kW'],FC_max=r['Q_FC_max_kW'],switches=y['switches'],protect=y['protections'],power=y['P_cool_kW']))
  print(json.dumps(dict(strategy=strategy,IT=it,center=center,amplitude=delta,interval_s=60,duration_h=1,switches=sum(d['switches'] for d in log),protect=sum(d['protect'] for d in log),sample=log[:2])))
