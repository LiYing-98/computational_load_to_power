"""Independent arithmetic and interval accounting. Read production results, never import a solver."""
from pathlib import Path
from math import isclose,fsum
import csv,gzip,json,hashlib,sys,os,collections
from datetime import datetime,timedelta
root=Path(__file__).resolve().parents[1]
os.chdir(root)
out=Path(sys.argv[1]);out.mkdir(parents=True)
suffix=sys.argv[2] if len(sys.argv)>2 else ''
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def write(k,x):
 with (out/k).open('x',encoding='utf8') as f:json.dump(x,f,indent=2,allow_nan=False)
def rows(p):
 with (gzip.open if p.suffix=='.gz' else open)(p,'rt',encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)
def save(k,x):
 with (out/k).open('x',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(x[0]));w.writeheader();w.writerows(x)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def equal(a,b):return isclose(float(a),float(b),rel_tol=1e-9,abs_tol=1e-6)
logs=Path('runs/annual_logs'+suffix)
data=Path('../revision/runs/03/qa_year')
inputs=read(logs/'inputs.json')
source=read(logs/'completed.json')['source']
assert inputs['source']==source
assert all(sha(Path(k))==h for k,h in (source|inputs['inputs']).items())
cmds=[read(p) for p in logs.glob('*.json') if p.name.endswith(('_annual.json','_restart.json'))]
assert len(cmds)==10 and all(x['exit']==0 and x['source_unchanged'] for x in cmds)
drivers=list(rows(data/'site/weather.csv'))
loads=list(rows(data/'it_hourly.csv'))
assert len(drivers)==len(loads)==8760
prior=Path('../revision_2/runs/02/year')
year=Path('runs/year'+suffix)
winter=Path('runs/winter'+suffix)
stats={};bands=[];diffs={};pairs={};source_rows={}
low=['<10','[10,12]','(12,14)','[14,15)','>=15']
for g in ('B','C','winter'):
 for policy in ('fixed','capacity'):
  k=g+'/'+policy;p=(winter if g=='winter' else year/g)/policy
  cfg=read(p/'input_config.json')
  match={'B':data/'annual_case.json','C':Path('../revision/data/C.json'),'winter':Path('configs/C_winter.json')}[g]
  assert cfg==read(match)
  b=read(p/'summary.json')
  assert b['version']=='cooling21/2.1.2' and b['actions']=='empty' and not b['formal'] and b['complete'] and b['hours']==8760
  assert b['strategy']==policy and read(p/'ambient.json')['outside_enabled_ranges_h']==0
  if g!='winter':
   for route,n in [('daily',364),('monthly',11)]:
    a=read(year/g/'restarts'/policy/route/'comparison.json')
    assert a['matched']==35040 and a['ok'] and not a['failed'] and len(set(a['times']))==a['restarts']==n
  # Reconstruct each decision on the original clock, including segments with compressed repeat counts.
  periods=collections.Counter();elapsed=0;E=[];events=0;step_count=0;resids=[];sum_q=[];max_e=0;max_load=0;prev=24.
  for j,x in enumerate(rows(p/'segments.csv.gz')):
   dt=float(x['duration_s']);n=int(x['repeat']);to=float(x['T_out_C']);h=int(elapsed//3600)
   assert float(x['start_s'])==elapsed and n*5==dt and dt>0 and elapsed+dt<=(h+1)*3600
   assert x['control_mode']=='A' and not x['cap_kW'] and x['strategy']==policy
   assert to==float(drivers[h]['T_out_C'])
   t=float(x['T0_C']);end=float(x['T1_C'])
   assert prev==t and t==end==24
   prev=end
   q=float(loads[h]['it_kW'])+4+1.185*(to-t)+.02*float(drivers[h]['solar_W_m2'])
   act=float(x['Q_act_kW']);power=float(x['P_cool_kW']);e=power*dt/3600
   assert equal(q,x['Q_load_kW']) and equal(q,act) and x['mode']==x['selected']
   max_load=max(max_load,abs(q-float(x['Q_load_kW'])))
   # Physical arithmetic uses independent SI conversions, not the simulated COP.
   if x['mode']=='FC':
    f=cfg['fc']
    flow=act*1000/(f['epsilon_net']*f['rho_kg_m3']*f['cp_J_kgK']*(t-to))
    expected=flow*f['dp_eq_Pa']/f['eta_eq']/1000
    assert not x['T_out_eff_C'] and equal(flow,x['V_req_m3_s'])
   else:
    assert x['mode']=='DX'
    eff=max(to,10 if g=='winter' else 15)
    expected=act*(eff-2)/132
    assert float(x['T_out_eff_C'])==eff
   assert equal(expected,power)
   max_e=max(max_e,abs(power-expected))
   residual=30150*(end-t)-(q-act)*dt
   assert abs(residual)<=max(1e-6,1e-9*(abs(q)+abs(act))*dt)
   resids.append(residual);sum_q.append((abs(q)+abs(act))*dt)
   periods[x['reason']]+=dt/3600;elapsed+=dt;step_count+=n;events+=int(x['switched']);E.append(e)
  assert abs(fsum(resids))<=max(1e-6,1e-9*fsum(sum_q)) and elapsed==31536000 and equal(fsum(E),b['E_cool_kWh']) and events==b['switches']
  hlist=list(rows(p/'hourly.csv'));assert len(hlist)==8760
  buckets={label:[] for label in low}
  change=[];old=list(rows(prior/('C' if g=='winter' else g)/policy/'hourly.csv'))
  for j,(v,z,met,it) in enumerate(zip(hlist,old,drivers,loads,strict=True)):
   assert v['start']==z['start']==met['start']==it['start']==(datetime.fromisoformat(cfg['start'])+timedelta(hours=j)).isoformat()
   assert v['it_kW']==z['it_kW'] and float(v['it_kW'])==float(it['it_kW'])
   assert all(float(v[u])==float(met[u]) for u in ['T_out_C','solar_W_m2'])
   assert v['P_cool_kW']==v['cooling_kW'] and v['E_cool_kWh']==v['cooling_kWh']
   T=float(v['T_out_C']);label=low[0 if T<10 else 1 if T<=12 else 2 if T<14 else 3 if T<15 else 4]
   buckets[label].append(v)
   if z['mode_end']!=v['mode_end'] or not equal(z['E_cool_kWh'],v['E_cool_kWh']):
    change.append(dict(start=v['start'],T=T,it_kW=float(v['it_kW']),old=z['mode_end'],new=v['mode_end'],before=float(z['E_cool_kWh']),after=float(v['E_cool_kWh'])))
  if change:save(g+'_'+policy+'_changes.csv',change)
  for label,seq in buckets.items():
   bands.append(dict(run=k,band=label,hours=len(seq),FC_h=fsum(float(z['FC_s'])/3600 for z in seq),
       DX_h=fsum(float(z['DX_s'])/3600 for z in seq),E_kWh=fsum(float(z['E_cool_kWh']) for z in seq),
       unmet_s=fsum(float(z['unmet_s']) for z in seq),min_C=min((float(z['T_min_C']) for z in seq),default=None),
       max_C=max((float(z['T_max_C']) for z in seq),default=None)))
  delta=b['E_cool_kWh']-read(prior/('C' if g=='winter' else g)/policy/'summary.json')['E_cool_kWh']
  assert equal(delta,fsum(v['after']-v['before'] for v in change))
  stats[k]=dict(energy=b['E_cool_kWh'],FC_h=b['FC_s']/3600,DX_h=b['DX_s']/3600,
          switches=events,protections=b['protections'],delta=delta,changed_hours=len(change),first=change[0] if change else None,
          periods_h=periods,thermal_residual_kJ=fsum(resids),max_segment_kJ=max(map(abs,resids)),
          max_P_kW=max_e,max_load_kW=max_load,segments=len(E),steps=step_count,
          unmet_s=b['unmet_s'],out_band_s=b['out_band_s'],shortfall=b['shortfall_kWh'],Tmin=b['T_min_C'],Tmax=b['T_max_C'])
  print(k,step_count,len(change),delta,flush=True)
save('bands.csv',bands)
# Independent distribution plus unmodified package oracles
kit=next(Path('kit').glob('*/checks'))
sys.path.insert(0,str(kit.resolve()))
import annual
import winter as winter_oracle
write('legacy_tables.json',annual.audit(prior,year))
write('hourly_oracle.json',winter_oracle.audit(prior,winter))
write('summary.json',dict(ok=True,stats=stats,source=source))
