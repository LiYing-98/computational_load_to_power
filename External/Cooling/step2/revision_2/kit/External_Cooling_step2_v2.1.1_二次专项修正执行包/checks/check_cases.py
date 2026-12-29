"""Review fixtures for External/Cooling/step2 revision_2. Run a separate process per version.
Only a trusted local repository is to be used. Output directory must not already exist.
"""
import argparse,copy,hashlib,importlib,json,math,sys,traceback
from datetime import timedelta
from pathlib import Path
from cold_reference import trajectory

def need(ok,why):
    if not ok: raise ValueError(why)
def compare(a,b,name):
    if b is None or type(b) is bool or isinstance(b,str):
        need(a==b and type(a)==type(b),f'{name}: {a!r} != {b!r}')
    else:
        need(type(a) in (int,float) and math.isfinite(a) and
             math.isclose(a,b,abs_tol=1e-6,rel_tol=1e-9),f'{name}: {a!r} != {b!r}')
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def clone(v):
    return json.loads(json.dumps(v,allow_nan=False))
def save(p,v):
    with p.open('x',encoding='utf-8') as f:
        json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)
def fs(rows,k):
    return math.fsum(x[k] for x in rows)

def calc(c,state,seconds,span,kw,to,action=None):
    x=dict(start=(c.t0+timedelta(seconds=seconds)).isoformat(),duration_s=span,site_id=c.site,
           boundary='site_IT_AC_input',it_kW=kw,T_out_C=to,solar_W_m2=0,source='synthetic_review')
    y=model.step(clone(state),x,action or {},span,c)
    return y

def wave(policy,driver,limit,fraction):
    spec=copy.deepcopy(base)
    spec['fc']['Q_limit_kWth']=limit
    if candidate: spec['strategies'][policy]['cap_reentry_fraction']=fraction
    c=model.Config(spec,policy)
    state=None
    seq=[]
    for j in range(62):
        sign=1 if j%2 else -1
        amb=15.5 + (sign*.02 if driver=='T' and j<60 else 0.)
        kw=(406.0725+(sign*.2 if driver=='IT' else 0.)) if j<60 else (404. if j==60 else 400.)
        y=calc(c,state,60*j,60,kw,amb)
        state=y['next_state']
        need(y['complete'] and state,'incomplete or lost checkpoint')
        seq.append(dict(minute=j+1,to=amb,it=kw,mode=y['mode_end'],switches=y['switches'],
                        protections=y['protections'],short=y['shortfall_kWh'],elec=y['E_cool_kWh'],
                        first=y['segments'][0],state_after_minute=state if j in (0,1,2,59,60) else None))
    save(out/(tag+'.json'),seq)
    locked=candidate and limit==400 and fraction>0
    target=(['FC']*60 if limit==800 else ['FC']+['DX']*59 if locked else ['FC','DX']*30)
    need([t['mode'] for t in seq]==target+(['DX','FC'] if locked and fraction==.01 else ['FC','FC']),'minute mode string or recovery')
    n=0 if limit==800 else 1 if locked else 59
    compare(fs(seq[:60],'switches'),n,'switches in 60 min')
    compare(seq[60]['switches'],int(limit==400 and fraction!=.01),'minute 61')
    compare(seq[61]['switches'],int(locked and fraction==.01),'minute 62')
    compare(fs(seq,'protections'),0,'protect')
    compare(fs(seq,'short'),0,'request shortfall')
    return dict(first60_switches=n,recovered=seq[-1]['mode'],first60_kWh=fs(seq[:-1],'elec'))

def transient(policy,it,dt):
    spec=copy.deepcopy(base)
    spec['control']['dt_s']=dt
    c=model.Config(spec,policy)
    a=calc(c,None,0,900,150,14.99)
    need(a['complete'] and a['next_state'],'first window')
    y=calc(c,a['next_state'],900,900,it,14.99)
    save(out/(tag+'.json'),dict(first=a,second=y))
    s,ref=trajectory(it,dt)
    if not candidate and it!=600:
        compare(y['reason'],'no_valid_mode','old gap')
        if it==614 and dt==5:
            compare(y['valid_s'],5.,'old prefix')
            for key,v in [('Q_req_kW',615.9836657545605),('Q_load_kW',607.2614435323383),
                          ('Q_FC_max_kW',613.1090460000001)]:
                compare(y['failure'][key],v,key)
        need(y['next_state'] is None and y['E_cool_kWh'] is None,'old gap propagated')
        return dict(valid_s=y['valid_s'],old_gap=y['reason'])
    for k,v in s.items(): compare(y[k],v,k)
    compare(y['reason'],None if s['complete'] else 'room_outside','stop reason')
    need((y['next_state'] is not None)==s['complete'],'state vs completeness')
    compare(y['P_cool_kW'],s['E_cool_kWh']*4 if s['complete'] else None,'P')
    compare(y['cooling_kWh'],s['E_cool_kWh'],'alias E')
    compare(y['cooling_kW'],y['P_cool_kW'],'alias P')
    compare(y['FC_s'],s['valid_s'],'FC time')
    compare(y['DX_s'],0.,'DX time')
    compare(y['switches'],0.,'switches')
    # No exact steady point occurs in these four second windows on these grids.
    need(len(y['segments'])==len(ref),'use native steps in nonstationary tests')
    for j,(actual,expected) in enumerate(zip(y['segments'],ref,strict=True)):
        compare(actual['mode'],'FC',f'step {j} mode')
        for k,v in expected.items():
            if k!='cap_s': compare(actual[k],v,f'step {j} {k}')
    if candidate and it==614 and dt==5:
        u=calc(c,a['next_state'],900,7,it,14.99)
        need(u['complete'] and u['next_state'],'7s prefix')
        v=calc(c,u['next_state'],907,893,it,14.99)
        need(v['complete'] and v['next_state'],'893s tail')
        for k in ['E_cool_kWh','Q_cool_kWh','shortfall_kWh','heat_deficit_kWh','switches','protections']:
            compare(u[k]+v[k],y[k],'split '+k)
        for k in ['T_C','Q_prev_kW','mode','phase_us','remaining_kW']:
            compare(v['next_state'][k],y['next_state'][k],'restart '+k)
        save(out/(tag+'_split.json'),[u,v])
    return {k:y[k] for k in ('valid_s','E_cool_kWh','known_cool_kWh','T1_C','reason')}

def trial(name,fun,*params):
    global tag
    tag=name
    try: results[tag]=dict(ok=True,observed=fun(*params))
    except Exception:
        results[tag]=dict(ok=False,trace=traceback.format_exc())
        print(tag,results[tag]['trace'],file=sys.stderr)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=('baseline','candidate'))
    p.add_argument('--baseline',type=Path,required=True,help='v2.1.0 revision root')
    p.add_argument('--model',type=Path,help='directory with candidate Python module')
    p.add_argument('--module',default='cooling21',help='module name without .py')
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    candidate=args.stage=='candidate'
    src=args.baseline.resolve(strict=True)
    if candidate and args.model is None: p.error('candidate needs --model')
    root=args.model.resolve(strict=True) if candidate else src
    if candidate: need(root!=src and src not in root.parents,'use a separate candidate')
    out=args.out.resolve()
    need(src not in out.parents and src!=out,'output inside baseline')
    need(args.module.isidentifier(),'single module name required')
    fp=src/'data/C.json'
    base=json.loads(fp.read_text(encoding='utf-8-sig'))
    sys.path.insert(0,str(root))
    model=importlib.import_module(args.module)
    path=Path(model.__file__).resolve()
    need(path.parent==root,'incorrect model path')
    out.mkdir(parents=True,exist_ok=False)
    results={}
    for policy in ('fixed','capacity'):
        for driver in ('T','IT'):
            for limit,frac in ([(800,.005),(400,0.),(400,.001),(400,.005),(400,.01)] if candidate else [(800,0.),(400,0.)]):
                trial(f'{policy}_{driver}_{limit}_{frac}',wave,policy,driver,limit,frac)
        for dt in (5,2.5):
            for it in (600,614,950,1050):
                trial(f'{policy}_150_{it}_{dt}s',transient,policy,it,dt)
    ok=all(x['ok'] for x in results.values())
    meta=dict(stage=args.stage,python=sys.version,entry=path.name,entry_sha256=digest(path),
              C_sha256=digest(fp),count=len(results),passed=sum(x['ok'] for x in results.values()),
              all_passed=ok,results=results)
    save(out/'checks.json',meta)
    print(args.stage,meta['passed'],'/',len(results),'fixture checks only')
    sys.exit(0 if ok else 1)
