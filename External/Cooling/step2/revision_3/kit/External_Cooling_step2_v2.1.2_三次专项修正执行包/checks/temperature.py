"""External Cooling 2.1.2. Offline public-API tests with independent C-case arithmetic.
Omit --model only to reproduce 2.1.1 limitations. Each invocation needs a fresh output file.
"""
import sys, json, hashlib, math, argparse
from datetime import timedelta
from pathlib import Path
from copy import deepcopy

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('baseline',type=Path)
p.add_argument('--model',type=Path)
p.add_argument('--out',type=Path,required=True)
a=p.parse_args()
old=a.model is None
base=a.baseline.resolve()
src=(a.model or base/'src').resolve()
dest=a.out.resolve()
if dest.exists() or dest.is_relative_to(base) or dest.is_relative_to(src):
    p.error('choose a new file outside the baseline and model source')
sys.path.insert(0,str(src))
import cooling21 as m
import settings21 as s
from bridge21 import batch
for mod in (m,s,sys.modules['bridge21'],sys.modules['years21']):
    if Path(mod.__file__).resolve().parent!=src: raise RuntimeError('mixed model source')
cfg=json.loads((base/'configs/C.json').read_text('utf-8-sig'))
def sha(x):return hashlib.sha256(x.read_bytes()).hexdigest()
def check(v,reason):
    if not v:raise ValueError(reason)
def eq(x,z,why):
    if type(z) in (float,int):
        check(type(x) in (float,int) and math.isfinite(x) and math.isclose(x,z,abs_tol=1e-6,rel_tol=1e-9),f'{why} {x!r} != {z!r}')
    else:check(type(x)==type(z) and x==z,f'{why} {x!r} != {z!r}')
def rejected(fn):
    try:fn()
    except ValueError as exc:return str(exc)
    raise ValueError('missing rejection')
def trial(name,fn,*args):
    rec=out['results'][name]={'ok':False,'trace':[]}
    try:
        fn(rec,*args)
        rec['ok']=True
    except Exception as exc:
        rec['error']=type(exc).__name__+' '+str(exc)
        print(name,rec['error'],file=sys.stderr)
def scenario(floor=10,dx=(-10,45),fc=(-10,25),enabled=True,center=13,h=1,H=2):
    d=deepcopy(cfg)
    d['dx']['outside_domain_C']=list(dx)
    d['dx']['cop_min_outdoor_C']=floor
    d['fc'].update(enabled=enabled,outside_domain_C=list(fc))
    d['strategies']['fixed'].update(center_C=center,half_band_K=h,entry_margin_K=H)
    d['strategies']['capacity']['entry_margin_K']=H
    return d
def configure(rec,d,policy):
    c=m.Config(deepcopy(d),policy)
    rec.update(uid=c.uid,policy=policy,settings=dict(dx=d['dx'],fc=d['fc'],strategies=d['strategies']))
    return c
def request(c,to,it,start=None,sec=5):
    return dict(start=start or c.t0.isoformat(),duration_s=sec,site_id=c.site,boundary='site_IT_AC_input',it_kW=it,
        T_out_C=to,solar_W_m2=0.,source='synthetic_212')
def call(rec,c,to,it,state=None,sec=5,act=None):
    x=request(c,to,it,state['start'] if state else None,sec)
    y=m.step(deepcopy(state),x,act or {},sec,c)
    rec['trace'].append(dict(input=x,action=act,complete=y['complete'],reason=y['reason'],switches=y['switches'],
                        energy=y['E_cool_kWh'],segments=y['segments']))
    return y
def first(y):
    check(y['complete'] and len(y['segments'])>0, 'incomplete')
    return y['segments'][0]
def old_reject(rec,d):
    rec['error_expected']=rejected(lambda:m.Config(d,'fixed'))
def legacy(rec,policy):
    c=configure(rec,cfg,policy)
    prev=m.initial(c,c.t0.isoformat(),24,300,'DX',True)
    row=first(call(rec,c,14.99,500,prev))
    eq(row['mode'],'FC','old domain takeover')
    eq(row['DX_valid'],False,'old domain')
    if old:
        d=deepcopy(cfg); d['dx']['cop_min_outdoor_C']=18;d['fc']['enabled']=False
        z=first(call(rec,m.Config(d,policy),16,500))
        eq(z['COP'],132/14,'v211 ignored key')
def dx_point(rec,policy,to,floor,domain,ti=24):
    d=scenario(floor,domain,enabled=False)
    d['control'].update(initial_C=ti,normal_target_C=ti)
    c=configure(rec,d,policy)
    y=call(rec,c,to,500)
    r=first(y)
    teff=max(to,floor)
    expected=4*33/285.15*(ti-12+273.15)/(teff+10-(ti-12))
    q=500+4+1.185*(to-ti)
    rec['oracle']=dict(cop=expected,effective=teff,load=q,power=q/expected)
    for key,v in dict(mode='DX',T_out_C=to,T_out_eff_C=teff,Q_load_kW=q,
            Q_act_kW=q,P_cool_kW=q/expected,COP=expected).items():eq(r[key],v,key)
    eq(y['E_cool_kWh'],q/expected*5/3600,'electricity')
def gap(rec,policy,to,domain):
    c=configure(rec,scenario(dx=domain,enabled=False),policy)
    y=call(rec,c,to,500)
    check(not y['complete'] and y['valid_s']==0 and y['E_cool_kWh'] is None and y['next_state'] is None,'outside temperature incorrectly clipped')
def free(rec,policy,to,floor,ti,fc):
    d=scenario(floor,(-10,45),fc)
    d['control'].update(initial_C=ti,normal_target_C=ti)
    d['dx'].update(n_enabled=0,available_cooling_kW=0)
    c=configure(rec,d,policy)
    row=first(call(rec,c,to,80))
    q=80+4+1.185*(to-ti)
    cop=.55*1.2*1005*.65/700*(ti-to)
    for key,v in dict(mode='FC',Q_FC_max_kW=min(800,67.6566*(ti-to)),T_out_C=to,
                      Q_load_kW=q,COP=cop,Q_act_kW=q,P_cool_kW=q/cop).items():eq(row[key],v,key)
def seq(rec,center,h,points,expected):
    c=configure(rec,scenario(center=center,h=h),'fixed')
    state=m.initial(c,c.t0.isoformat(),24.,300.,'DX',True)
    modes=[]
    for t in points:
        y=call(rec,c,t,300-4-1.185*(t-24),state)
        state=json.loads(json.dumps(y['next_state'],allow_nan=False))
        modes.append(first(y)['mode'])
    rec['expected']=expected.split()
    eq(modes,rec['expected'],'cooling/warming sequence')
def capacity(rec,q,to,center,H,want):
    c=configure(rec,scenario(center=center,H=H),'capacity')
    state=m.initial(c,c.t0.isoformat(),24.,q,'DX',True)
    row=first(call(rec,c,to,q-4-1.185*(to-24),state))
    eq(row['mode'],want,'ability choice');eq(row['entry_C'],24-q/67.6566-H,'entry_C')
def boundary(rec,policy):
    c=configure(rec,scenario(center=17,floor=15),policy)
    st=None;n=0
    for i in range(60):
        y=call(rec,c,15.01 if i%2 else 14.99,620,st,60)
        first(y);n+=y['switches']
        eq(y['DX_s'],60,'DX availability')
        st=y['next_state']
    eq(n,0,'unnecessary switching near 15')
def power(rec,policy,limit):
    d=deepcopy(cfg);d['dx']['available_cooling_kW']=300.
    c=configure(rec,d,policy)
    x=m.initial(c,c.t0.isoformat(),24.,300.,'FC',True)
    act={} if limit is None else dict(control_mode='B',cap_kW=limit)
    row=first(call(rec,c,15.,706.665,x,5,act))
    eq(row['Q_req_kW'],700.,'both short')
    expected='DX' if limit is not None or old else 'FC'
    eq(row['mode'],expected,'comparison after constraints')
    eq(row['Q_act_kW'],300 if expected=='DX' else 450,'delivery')
    eq(row['P_cool_kW'],300/(132/13) if expected=='DX' else 450/(.55*1.2*1005*.65/700*9),'power')
def api(rec,policy):
    d=scenario(floor=11.25,enabled=False)
    c=configure(rec,d,policy)
    y=call(rec,c,-5,500,sec=10)
    r=first(y)
    eq(r['COP'],132/9.25,'custom COP')
    z=call(rec,c,-5,500,sec=3)
    saved=json.loads(json.dumps(z['next_state'],allow_nan=False))
    last=call(rec,c,-5,500,saved,7)
    eq(z['E_cool_kWh']+last['E_cool_kWh'],y['E_cool_kWh'],'split energy')
    eq(last['next_state'],y['next_state'],'split checkpoint')
    d['dx']['cop_min_outdoor_C']=12.
    c2=m.Config(d,policy)
    rec['reject_changed']=rejected(lambda:m.step(deepcopy(saved),request(c2,-5,500,saved['start'],7),{},7,c2))
    it=request(c,-5,500,sec=10);it['evidence']='test_only'
    met={k:it[k] for k in ('start','duration_s','T_out_C','solar_W_m2','source')}
    site=dict(site_id=c.site,thermal_id=c.case,formal=False,timezone=c.offset)
    rows=list(batch(site,[met],[it],c,(c.t0+timedelta(seconds=10)).isoformat()))
    eq(len(rows),1,'batch count'); eq(rows[0][1],y['next_state'],'batch state')
    eq(rows[0][0]['P_cool_kW'],y['P_cool_kW'],'power via batch')
def invalid(rec,label):
    d=scenario()
    if label=='reverse':d['dx']['outside_domain_C']=[30,12]
    elif label=='fc_order':d['fc']['outside_domain_C']=[5,5]
    elif label=='negative_h':d['strategies']['fixed']['half_band_K']=-1
    elif label=='negative_H':d['strategies']['capacity']['entry_margin_K']=-1
    elif label=='unit_b':d['strategies']['fixed']['cap_reentry_fraction']=1
    else:d['dx']['cop_min_outdoor_C']={'bool':True,'nan':math.nan,'inf':math.inf,'null':None,'str':'10','zero_lift':8,'negative_lift':7}[label]
    rec['reject']=rejected(lambda:m.Config(d,'capacity' if label=='negative_H' else 'fixed'))
out=dict(stage='v211_reproduction' if old else 'v212_acceptance',version=s.VERSION,
         config_sha256=sha(base/'configs/C.json'),sources={x.name:sha(x) for x in sorted(src.glob('*.py'))},results={})
for policy in ('fixed','capacity'):
    label=policy+'/'
    trial(label+'old_config',legacy,policy)
    for lim in (None,35):trial(label+'both_short_cap_'+str(lim),power,policy,lim)
    if old:continue
    for i,(t,f,dom,ti) in enumerate([(-5,15,(-10,45),24),(-5,10,(-10,45),24),(0,10,(-10,45),24),
          (10,10,(-10,45),24),(12,10,(-10,45),24),(16,18,(-10,45),24),(16,5,(15,45),24),
          (-10,10,(-10,45),24),(48,10,(-10,48),24),(-5,10,(-10,45),25),(35,10,(-10,45),24)]):
        trial(label+'dx_'+str(i),dx_point,policy,t,f,dom,ti)
    for t in (-10.001,48.001):trial(label+'gap_'+str(t),gap,policy,t,(-10,48))
    for t,f,ti in [(-15,10,24),(-5,15,24),(-5,10,24),(26,10,29)]:
        trial(label+f'fc_{t}_{f}',free,policy,t,f,ti,(-18,27))
    trial(label+'15_wave',boundary,policy)
    trial(label+'batch_restart',api,policy)
if old:
    trial('old_dx_guard',old_reject,scenario())
    trial('old_fc_guard',old_reject,scenario(dx=(15,45),fc=(-18,27)))
else:
    points=[17,14,13,12.01,12,13,13.99,14]
    trial('fixed_13',seq,13,1,points,'DX DX DX DX FC FC FC DX')
    trial('fixed_17',seq,17,1,points,'DX FC FC FC FC FC FC FC')
    trial('fixed_band',seq,13,2,[12,11,14.99,15],'DX FC FC DX')
    for c0 in (13,17):
        for q,t,H,mode in [(300,17,2,'FC'),(500,15,2,'DX'),(500,14.5,2,'FC'),(500,15,1,'FC')]:
            trial(f'capacity_{c0}_{q}_{t}_{H}',capacity,q,t,c0,H,mode)
    for k in ('bool','nan','inf','null','str','zero_lift','negative_lift','reverse','fc_order','negative_h','negative_H','unit_b'):
        trial('reject_'+k,invalid,k)
out['passed']=sum(x['ok'] for x in out['results'].values())
out['count']=len(out['results'])
out['ok']=out['version']==('cooling21/2.1.1' if old else 'cooling21/2.1.2') and out['passed']==out['count']
dest.parent.mkdir(exist_ok=True,parents=True)
with dest.open('x',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False,allow_nan=False,indent=2)
print(out['stage'],out['version'],out['passed'],'/',out['count'],'overall',out['ok'])
sys.exit(0 if out['ok'] else 1)
