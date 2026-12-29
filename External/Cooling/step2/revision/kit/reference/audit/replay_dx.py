"""Step 2 vs v1.0.2 run_04. Arguments: paths to step2 and Step1 revision."""
from pathlib import Path
import sys,csv,json,math
base,old=map(Path,sys.argv[1:3])
sys.path.insert(0,str(base.resolve()))
from cooling2 import step, Config
def data(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def table(p):return list(csv.DictReader(p.read_text(encoding='utf-8-sig').splitlines()))
met,it=map(lambda n:table(old/'data'/n),['weather.csv','it_day.csv'])
sched=data(old/'examples/modes.json')
prior=table(old/'results/run_04/windows.csv')
spec=data(base/'data/year_2026_01/annual_case.json')
spec.update(site_id=it[0]['site'],start=it[0]['start'],fc={'enabled':False})
for strategy in ('fixed','capacity'):
 c=Config(spec,strategy)
 norms=[]
 for mode in 'ABC':
  s=None; got=[]; expected=[i for i in prior if i['mode']==mode]
  for n,(m,r) in enumerate(zip(met,it,strict=True)):
   assert r['start']==m['start']==expected[n]['start']
   x=dict(start=r['start'],site_id=spec['site_id'],duration_s=900,boundary=spec['it_boundary'],source='step1_replay',
          T_out_C=float(m['T_out_C']),solar_W_m2=float(m['solar_W_m2']),it_kW=float(r['it_kW']))
   action=dict(control_mode=mode)
   if mode=='C' and sched['pre_s'][0]<=900*n<sched['pre_s'][1]:
    action['set_C']=sched['modes'][mode]['pre_target_C']
   if mode!='A' and sched['event_s'][0]<=900*n<sched['event_s'][1]:
    action['cap_kW']=norms[n]*(1-sched['modes'][mode]['reduce_fraction'])
   y=step(s,x,action,900,c)
   assert y['complete'] and y['DX_s']==900
   if mode=='A':norms.append(y['segments'][0]['P_cool_kW'])
   s=y['next_state'];got.append(y)
  assert len(got)==len(expected)==96
  checks={a:max(abs(g[a]-float(e[b])) for g,e in zip(got,expected)) for a,b in [('P_cool_kW','P_cool_kW'),('T1_C','T_end_C'),('E_cool_kWh','E_cool_kWh')]}
  assert max(checks.values())<1e-6
  print(json.dumps(dict(strategy=strategy,mode=mode,n=len(got),E_cool_kWh=math.fsum(r['E_cool_kWh'] for r in got),max_abs=checks)))
