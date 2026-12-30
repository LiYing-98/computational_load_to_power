"""Production-API experiments, one edit per pair, exact decision boundaries."""
from pathlib import Path
import json,sys,math,hashlib,gzip,os,csv
from datetime import timedelta
from copy import deepcopy
from math import nextafter, inf, isclose, fsum
R=Path(__file__).resolve().parents[1]
os.chdir(R)
sys.path.insert(0,str(R/'src'))
import cooling21 as m,settings21 as s
assert Path(m.__file__).parent==R/'src'
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(k,x):
 with (out/k).open('x',encoding='utf8') as f:json.dump(x,f,indent=2,allow_nan=False,ensure_ascii=False)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
out=Path(sys.argv[1])
out.mkdir(parents=True)
C=read('configs/C.json');W=read('configs/C_winter.json')
policies=('fixed','capacity')
configs={};steps=[];sumary={};codes={}
def conf(d,pol='fixed'):
 c=m.Config(d,pol)
 configs[c.uid]=dict(input=deepcopy(d),resolved=c.diagnostics)
 return c
def call(tag,c,x,q=None,*,it=None,act=None,state=None,old='DX',prev=None,sec=5,ti=24,off=False):
 if state is None and old:
  state=m.initial(c,c.t0.isoformat(),ti,prev if prev is not None else q,old,not off)
 a=act or {}
 if it is None:it=q-4-1.185*(x-ti)
 z=dict(site_id=c.site,boundary='site_IT_AC_input',it_kW=it,T_out_C=x,solar_W_m2=0.,
        source='controlled',duration_s=sec,start=state['start'] if state else c.t0.isoformat())
 y=m.step(state,z,a,sec,c)
 steps.append(dict(tag=tag,uid=c.uid,initial=state,x=z,a=a,y=y))
 assert y['cooling_kW']==y['P_cool_kW'] and y['cooling_kWh']==y['E_cool_kWh']
 for v in y['segments']:
  assert v['T_out_C']==x
  assert abs(c.C*(v['T1_C']-v['T0_C'])-(v['Q_load_kW']-v['Q_act_kW'])*v['duration_s'])<=1e-6
 return y
def row(y):
 assert y['complete'] and len(y['segments'])>=1,y.get('reason')
 return y['segments'][0]
def setp(d,key,v):
 t=d;keys=key.split('.')
 for k in keys[:-1]:t=t[k]
 t[keys[-1]]=v
def edit(sample,**kw):
 d=deepcopy(sample)
 for k,v in kw.items():setp(d,k,v)
 return d
def paired():
 # Nine fields. Four device endpoints varied separately; both policies have their own H and b.
 pairs={}
 def one(key,base,value,t,q,expected,pol='fixed',lock=False,ti=24):
  rec=[]
  a=deepcopy(base)
  for d in [a,edit(a,**{key:value})]:
   c=conf(d,pol)
   st=m.initial(c,c.t0.isoformat(),ti,q,'DX',True)
   if lock:
    # Enter the actual locked state using independent FC hardware saturation.
    pre=m.initial(c,c.t0.isoformat(),24,399.,'FC',True)
    st=call('lock.seed',c,t,401.,state=pre)['next_state']
    assert st['fc_cap_lock'] and st['mode']=='DX'
   y=call('pair.'+key,c,t,q,state=st,ti=ti)
   x=row(y)
   rec.append(dict(uid=c.uid,at_s=x['start_s'],result={k:x[k] for k in ('T_out_C','Q_load_kW','Q_req_kW','mode','reason','Q_act_kW','COP','P_cool_kW','DX_valid','FC_valid')},setting=c.audit[key]))
  x,y=[v['result'] for v in rec]
  assert [x['mode'],y['mode']]==expected and x['P_cool_kW']!=y['P_cool_kW'],(key,rec)
  assert all(x[k]==y[k] for k in ('Q_load_kW','Q_req_kW','Q_act_kW','T_out_C'))
  assert rec[0]['uid']!=rec[1]['uid']
  pairs[key+'#'+str(len(pairs))]=dict(expected=expected,records=rec,first_change_s=0,delta_kW=y['P_cool_kW']-x['P_cool_kW'])
 dxfc=['DX','FC'];fcdx=['FC','DX']
 one('dx.outside_domain_C',C,[-10,45],14.75,520,fcdx)
 one('dx.outside_domain_C',W,[-10,12],13.,300,dxfc)
 one('fc.outside_domain_C',W,[4.75,25],4.5,300,fcdx)
 one('fc.outside_domain_C',W,[-10,11],11.5,300,fcdx)
 one('dx.cop_min_outdoor_C',edit(W,**{'fc.enabled':False}),15,-5.,300,['DX','DX'])
 one('strategies.fixed.center_C',W,14.,12.5,300,dxfc)
 one('strategies.fixed.half_band_K',W,.25,12.5,300,dxfc)
 for p in policies:
  one('strategies.'+p+'.entry_margin_K',C,1,15.,500,dxfc,p)
  one('strategies.'+p+'.cap_reentry_fraction',edit(C,**{'fc.Q_limit_kWth':400}),0,15.5,399,dxfc,p,True)
 assert len({i.split('#')[0] for i in pairs})==9
 save('pairs.json',pairs)
 for d in [C,read('configs/B.json')]:
  for policy in policies:
   c=conf(d,policy);a=conf(edit(d,**{'dx.cop_min_outdoor_C':15}),policy)
   assert c.uid!=a.uid and c.audit['dx.cop_min_outdoor_C']['source']=='compatibility.json'
   assert c.cop_min_outdoor_C==a.cop_min_outdoor_C==15
   assert row(call('defaults',c,19,300))==row(call('explicit',a,19,300))
 sumary['single_edits']=len(pairs)
def endpoints():
 rows=[]
 for dev,domains in [('dx',[[-13.75,48.125],[17.5,27.5]]),('fc',[[-17.75,26.625],[-6.125,18.625]])]:
  for low,high in domains:
   for policy in policies:
    d=edit(W,**{dev+'.outside_domain_C':[low,high]})
    if dev=='dx':d['fc']['enabled']=False
    else:d['dx'].update(n_enabled=0,available_cooling_kW=0)
    d['control'].update(initial_C=29.,normal_target_C=29.)
    c=conf(d,policy)
    for end in [low,high]:
     for x in [nextafter(end,-inf),end,nextafter(end,inf)]:
      y=call('endpoints.'+dev,c,x,80,ti=29)
      yes=low<=x<=high
      if yes:assert row(y)['mode']==dev.upper() and row(y)[dev.upper()+'_valid']
      else:assert y['reason']=='no_valid_mode' and y['valid_s']==0 and y['next_state'] is None
      rows.append([c.uid,dev,end,x,yes,y['mode_end'],y['reason']])
 save('endpoint.json',rows)
 sumary['endpoints']=len(rows)
def bad():
 items=[]
 def invalid(cfg,key):
  try:m.Config(cfg)
  except ValueError as err:items.append([key,str(err)]);return
  raise AssertionError(key)
 for path in ['dx.cop_min_outdoor_C','strategies.fixed.center_C','strategies.fixed.half_band_K',
              'strategies.fixed.entry_margin_K','strategies.capacity.entry_margin_K',
              'strategies.fixed.cap_reentry_fraction','strategies.capacity.cap_reentry_fraction']:
  for v in [None,True,'10',math.nan,inf,-inf]:
   invalid(edit(W,**{path:v}),path+' '+repr(v))
 for section in ['dx','fc']:
  k=section+'.outside_domain_C'
  for v in [None,False,[1],[1,2,3],[1,1],[2,0],[-273.15,20],[10,None],['7',20],[True,20],[math.nan,20],[-10,inf]]:
   invalid(edit(W,**{k:v}),k+' '+repr(v))
 for key,v in [('dx.cop_min_outdoor_K',10),('fc.outside_domain_K',[1,2]),('strategies.fixed.half_band_C',1),
               ('dx.evap_gap_K',294),('dx.cop_min_outdoor_C',8),('dx.cop_min_outdoor_C',-273.15),
               ('strategies.fixed.entry_margin_K',-1),('strategies.capacity.cap_reentry_fraction',1)]:
  invalid(edit(W,**{key:v}),key+' '+repr(v))
 # Positive-lift boundary moves with physical parameters. Rating need not lie in either domain.
 d=edit(W,**{'dx.cond_gap_K':11,'dx.cop_min_outdoor_C':7})
 invalid(d,'shifted zero lift')
 conf(edit(d,**{'dx.cop_min_outdoor_C':7.25}))
 conf(edit(C,**{'dx.cop_min_outdoor_C':5}))
 assert conf(edit(C,**{'dx.outside_domain_C':[15,19]})).eta==conf(C).eta
 c=conf(edit(C,**{'dx.outside_domain_C':[19,45],'fc.outside_domain_C':[-20,17]}))
 assert c.notices and call('gap',c,18,300)['reason']=='no_valid_mode'
 save('reject.json',items);sumary['rejected']=len(items)
def switch():
 seq=[]
 for center,h in [(13,1),(16.25,.625),(12.875,1.125),(13.25,0)]:
  c=conf(edit(W,**{'strategies.fixed.center_C':center,'strategies.fixed.half_band_K':h}))
  for prior,t in [('DX',center-h),('FC',center+h)]:
   for x,expect in zip([nextafter(t,-inf),t,nextafter(t,inf)],['FC','DX' if h and prior=='FC' else 'FC','DX']):
    y=call('fixed',c,x,180,old=prior)
    assert row(y)['mode']==expect,(x,expect)
    seq.append([center,h,prior,x,expect,row(y)['mode']])
  state=None;trace=[]
  for x in [center+2,center-h,center-h,center,center+h,nextafter(center+h,inf)]:
   y=call('fixed_path',c,x,180,state=state)
   trace.append(row(y)['mode']);state=y['next_state']
  assert trace==['DX','FC','FC','FC','DX' if h else 'FC','DX']
 capacities=[]
 for center in [8.25,19.875]:
  for H in [1,2]:
   c=conf(edit(W,**{'strategies.fixed.center_C':center,'strategies.capacity.entry_margin_K':H}),'capacity')
   for q in [300,500]:
    K=.55*1.2*1005*(3*34)/1000
    lim=24-q/K-H
    for t in [lim-.01,lim,lim+.01]:
     y=call('cap_switch',c,t,q);v=row(y)
     expect='FC' if K*(24-t-H)>=v['Q_req_kW'] else 'DX'
     assert abs(v['entry_C']-lim)<1e-10 and v['mode']==expect
     capacities.append([center,H,q,t,lim,v['mode'],v['Q_req_kW']])
 for a,b in zip(capacities[:12],capacities[12:],strict=True):assert a[1:]==b[1:]
 save('thresholds.json',dict(fixed=seq,capacity=capacities))
 sumary.update(fixed_sides=len(seq),capacity_checks=len(capacities))
def waves():
 cases={}
 for policy in policies:
  for label,lower,bound,expected in [('legacy',15,15,59),('extended',-10,15,0),('moved',15.125,15.125,59)]:
   d=edit(C,**{'dx.outside_domain_C':[lower,45]})
   c=conf(d,policy);state=None;trace=[]
   for i in range(60):
    x=bound+(.01 if i%2 else -.01)
    y=call('wave.'+label,c,x,it=620,sec=60,state=state,old=None)
    state=y['next_state'];z=row(y)
    assert y['complete'] and z['mode']==('DX' if i%2 or not expected else 'FC')
    trace.append(dict(minute=i+1,T=x,reason=z['reason'],mode=z['mode'],
                      **{k:y[k] for k in ['E_cool_kWh','switches','protections','fc_limited_takeovers',
                      'fc_limited_s','unmet_s','signed_heat_kWh','out_band_s','valid_s','T1_C']}))
   stat={k:fsum(v[k] for v in trace) for k in ['switches','protections','fc_limited_takeovers','fc_limited_s','unmet_s','signed_heat_kWh','E_cool_kWh','out_band_s','valid_s']}
   assert stat['switches']==expected
   assert stat['fc_limited_takeovers']==(29 if expected else 0)
   cases[policy+'/'+label]=dict(expected=expected,stats=stat,minutes=trace)
  # Below the custom threshold, FC is forced despite an unmet entry margin.
  c=conf(edit(W,**{'dx.outside_domain_C':[15.125,45],'strategies.capacity.entry_margin_K':6}),policy)
  z=call('custom_protect',c,15.12,400)
  assert z['protections']==1 and row(z)['mode']=='FC'
  z=call('custom_recover',c,15.125,690,state=z['next_state'])
  assert row(z)['mode']=='DX'
 save('waves.json',cases)
 sumary['waves']={k:v['stats'] for k,v in cases.items()}
def delivery():
 cases={}
 for pol in policies:
  base=edit(C,**{'dx.available_cooling_kW':370,'fc.Q_limit_kWth':400})
  c=conf(base,pol)
  a=call('recap',c,15,700,old='FC',prev=300,sec=2)
  st=a['next_state']
  assert row(a)['Q_act_kW']==400 and st['remaining_kW']==50
  b=call('recap',c,15,700,state=st,sec=1,act={'cap_kW':35})
  v=row(b);ti=24+300*2/30150
  expected=35*(132/285.15)*(ti-12+273.15)/(15+10-ti+12)
  assert v['mode']=='DX' and v['both_short'] and v['switched']==1 and v['trial_FC_kW']==350
  assert isclose(v['Q_act_kW'],expected,abs_tol=1e-9) and abs(b['next_state']['remaining_kW']-(50-(400-expected)))<1e-8
  end=call('recap',c,15,700,state=b['next_state'],sec=2,act={'cap_kW':35})
  full=call('recap_compare',c,15,700,state=st,sec=3,act={'cap_kW':35})
  assert end['next_state']==full['next_state'] and end['switches']==0 and end['next_state']['phase_us']==0
  assert abs(full['E_cool_kWh']-b['E_cool_kWh']-end['E_cool_kWh'])<1e-10
  tests=[]
  for diff,expect in [(0.,'DX'),(.0000008,'DX'),(.0000011,'FC')]:
   cc=conf(edit(base,**{'dx.available_cooling_kW':400-diff}),pol)
   z=row(call('parallel',cc,15,700,prev=330))
   assert z['mode']==expect
   tests.append([diff,expect,z['mode']])
  for diff,expect in [(1.5e-6,'DX'),(2.5e-6,'FC')]:
   cc=conf(edit(C,**{'dx.n_enabled':20,'dx.available_cooling_kW':2000-diff,'fc.Q_limit_kWth':2000,
               'fc.n_enabled':10,'fc.Vmax_m3_s':340,'shared_capacity_kWth':2500}),pol)
   z=row(call('relative_tie',cc,15,2100,prev=2000))
   assert z['mode']==expect and abs(z['trial_FC_kW']-z['trial_DX_kW'])>1e-6
   tests.append([diff,expect,z['mode']])
  for pref in ['FC','DX']:
   cc=conf(edit(base,**{'dx.available_cooling_kW':400,'initial_preference':pref}),pol)
   z=row(call('idle_tie',cc,15,700,prev=0,off=True,old='DX' if pref=='FC' else 'FC'))
   assert z['mode']==pref and z['reason']=='short_preference'
  for cap in [None,35]:
   cc=conf(edit(C,**{'dx.available_cooling_kW':300}),pol)
   act={} if cap is None else {'cap_kW':cap}
   y=call('flip',cc,15,700,old='FC',prev=300,act=act)
   z=row(y)
   assert z['mode']==('DX' if cap else 'FC')
   assert z['trial_DX_kW']==300 and abs(z['trial_FC_kW']-(35*.55*1.2*1005*.65/700*9 if cap else 450))<1e-8
  for key in ['fc.Q_limit_kWth','dx.available_cooling_kW','shared_capacity_kWth']:
   cc=conf(edit(C,**{key:0}),pol)
   z=row(call('zero',cc,15,700,old='FC',prev=0))
   assert z['mode']=={'fc.Q_limit_kWth':'DX','dx.available_cooling_kW':'FC','shared_capacity_kWth':None}[key]
  cc=conf(edit(C,**{'fc.n_enabled':0,'fc.Vmax_m3_s':0}),pol)
  assert row(call('zero_units',cc,15,300))['mode']=='DX'
  cases[pol]=dict(thermal_request=v['Q_req_kW'],lower_FC=v['trial_FC_kW'],trial_DX=v['trial_DX_kW'],
                 expected_DX=expected,delta=v['Q_act_kW']-expected,selected=v['mode'],switches=b['switches'],
                 remaining_kW=b['next_state']['remaining_kW'],tie_tests=tests,end_state=end['next_state'])
 save('recap.json',cases);sumary['recap']='both strategies'
def supplemental():
 for k,v in [('fc.outside_domain_F',[2,30]),('fc.Q_limit_kWth',True)]:
  d=edit(C,**{'fc.enabled':False,k:v})
  try: conf(d)
  except ValueError as e: codes[k]=str(e)
  else:raise AssertionError(k)
 for k in ['dx.cop_min_outdoor_C','fc.outside_domain_K']:
  try:conf({**C,k:9})
  except ValueError as e:codes['flat.'+k]=str(e)
  else:raise AssertionError(k)
 c=conf(edit(W,**{'initial_preference':'FC'}))
 assert row(call('initial',c,13.33,300,old=None))['mode']=='DX'
 c=conf(edit(W,**{'strategies.fixed.center_C':33}))
 assert any('positive FC' in k for k in c.notices)
 # This is an input validation limit only; it is not an equipment rating.
 c=conf(edit(W,**{'dx.outside_domain_C':[-273.1499999,30],'fc.enabled':False}))
 assert row(call('absolute_floor',c,-273.1499999,100))['DX_valid']
 save('reinforced.json',dict(reject=codes,other_checks=['initial','positive FC','absolute_floor']))
def main():
 for action in (paired,endpoints,bad,switch,waves,delivery,supplemental):
  action();print(action.__name__,'OK',flush=True)
 sumary.update(calls=len(steps),configs=len(configs),segments=sum(len(x['y']['segments']) for x in steps),
               version=s.VERSION,source={p.as_posix():digest(p) for k in ['src','configs'] for p in sorted(Path(k).rglob('*')) if p.is_file() and '__pycache__' not in p.parts})
 sumary['ok']=True
if __name__=='__main__':
 try:main()
 except Exception as ex:
  sumary.update(ok=False,first_difference=str(ex),index=len(steps));raise
 finally:
  save('configs.json',configs);save('summary.json',sumary)
  with gzip.open(out/'trace.jsonl.gz','xt',encoding='utf8') as stream:
   for record in steps:stream.write(json.dumps(record,allow_nan=False,separators=(',',':'))+'\n')
