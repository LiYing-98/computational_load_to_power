"""Cold scenarios independent from repository examples. Argument: path to step2."""
from pathlib import Path
import sys, json
root=Path(sys.argv[1])
sys.path.insert(0,str(root.resolve()))
from cooling2 import Config,step,initial
spec=json.loads((root/'data/year_2026_01/annual_case.json').read_text(encoding='utf-8-sig'))
for strategy in ['fixed','capacity']:
 c=Config(spec,strategy)
 for temp,ti,load,target in [(-10.01,24,500,24),(-10,24,500,24),(-10,24,500,22),(-10,24,505,22),(-10,26,550,24),(-10,24,550,24),(14,24,760,24),(15,24,760,24)]:
  s=initial(c,spec['start'],ti,450,'FC',True)
  x=dict(start=spec['start'],duration_s=5,site_id=c.site,boundary=spec['it_boundary'],source='unmeasured_stress',it_kW=load,T_out_C=temp,solar_W_m2=0)
  y=step(s,x,dict(control_mode='C' if target<24 else 'A',set_C=target),5,c)
  d=y['segments'][0] if y['complete'] else y['failure']
  print(json.dumps(dict(strategy=strategy,Outdoor=temp,T0=ti,it_kW=load,target=target,Q_load=d['Q_load_kW'],Q_req=d['Q_req_kW'],Q_FC_max=d['Q_FC_max_kW'],reason=d['reason'],complete=y['complete'],power=y['P_cool_kW'])))
