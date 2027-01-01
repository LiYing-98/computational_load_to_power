"""Recovery fault worker. Never modifies the original workload, models, or successful runs."""
from pathlib import Path
import time,sys,json,gzip,hashlib,os,shutil,base64,io,csv
from types import SimpleNamespace
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from rec_plan import *
from rec_data import *
sys.path.insert(0,str(N.parents[2]))
from JointPower.step2 import revision_1_1_1 as api
from JointPower.step2.revision_1_1_1.src import engine as en,guard as gu,recovery as re,plant
from datetime import datetime,timedelta
ROOT=N.parents[2]
SITE=N/'configs/site_C.json'
SOURCE=ROOT/'Workload/step2/results'/T
BACKUP=N.parent/'revision/audit/state/portable_ref'
DEPDIR='Training/step7/revision/parameters/frozen.csv'
OPT=dict(hours=1,run=RUN,cuts=[450])
markers=[]
events=[]
logs={}
job=sys.argv[1]
R=N/sys.argv[2]
assert R.resolve().is_relative_to((N/'local/rec').resolve())
ctrl=R/'control'
pause=R/'pause'
calltrace=[]
def counter(fn,kind):
    def counted(*a,**k):
        calltrace.append([kind,*a[7:9]] if kind=='dispatch' else [kind])
        return fn(*a,**k)
    return counted
# Observe the real call sites without overriding any professional function's return value.
en.dispatch=counter(en.dispatch,'dispatch')
en.estimate=counter(en.estimate,'inference')
en.hosts=SimpleNamespace(**dict(vars(en.hosts),table=counter(en.hosts.table,'training')))
def event(op,func):
    start=time.time_ns();idx=len(calltrace)
    try:
        value=func()
    except ValueError as exc:
        record={'type':type(exc).__name__,'reason':clean(str(exc)),'ok':False}
    else:
        record={'value':value,'ok':True}
    record.update(action=op,start=start,end=time.time_ns(),calls=calltrace[idx:])
    return record
def clean(s):
    for p,v in [(ROOT,'ROOT'),(Path.home(),'HOME')]:
        for val in (str(p),p.as_posix()):s=s.replace(val,v)
    return s
def sim(d,conf='C',src=None,**kwargs):
    return event('simulate',lambda:api.simulate_annual(src,conf,d,**dict(OPT,**kwargs)))
def cont(d,sec,conf='C',src=None,cp=None,**kwargs):
    return event('resume',lambda:api.resume_annual(cp or d/'checkpoints'/f'{sec}.json',src,conf,d,**dict(OPT,**kwargs)))
def query(d,sec=0,n=1,conf='C',src=None,**opts):
    return event('query',lambda:api.query_window(src,conf,d,sec,n,run=opts.pop('run',RUN),host='H01',**opts))
def savecase(i,d,**data):
    assert i not in logs
    logs[i]=dict(case=i,run_id=runid(d),output=str(d.relative_to(R)).replace('\\','/'),**data)
def finish():
    out=dict(job=job,pid=os.getpid(),ppid=os.getppid(),host_os=os.name,interpreter=sys.version.split()[0],events=events,actions=logs,implementation=implementation(),time=time.time_ns())
    writeobs(R/'obs'/f'{job}.json.gz',out)
    print('OBS',job,len(logs),flush=True)
def copy(src,name):
    tgt=R/name
    assert tgt.resolve().is_relative_to(R.resolve())
    shutil.copytree(src,tgt)
    return tgt
def cfg(name,kind):
    d=R/name; d.mkdir()
    for f in ('hosts_C.json','site_C.json','C.json'):shutil.copyfile(N/'configs'/f,d/f)
    if kind in ('aux','network'):
        z=read(SITE)
        if kind=='aux':z['aux_kW']=None
        else:z['plan']['groups']['network'][0]['count']=None
        save(d/'site_C.json',z)
    return d/'C.json'
def conf_for(name):
    return R/'auxiliary/C.json' if name=='diagnostic' else 'C'
def setup():
    cfg('auxiliary','aux')
    z=sim(ctrl)
    savecase('control',ctrl,attempt=z,snap=snap(ctrl,True),q=query(ctrl,0,3600))
    z=sim(pause,stop=450)
    savecase('pause',pause,attempt=z,snap=snap(pause,True))
def trip(name):
    hook,t,tip,how,diag=TRIPS[name]
    d=R/name
    class PlannedError(OSError):pass
    def boundary(k,out,now):
        assert Path(out).resolve()==d.resolve()
        events.append([k,now])
        if k==hook and now==t:
            savecase(name+'.fault',d,snap=snap(d,True),marker=[k,now],mechanism=how,calls=calltrace)
            finish()
            if how=='io':raise PlannedError(name)
            print('KILL_NOW:'+name,flush=True)
            time.sleep(180)
            raise RuntimeError('parent did not terminate at requested marker')
    re.boundary=boundary
    try:z=sim(d,conf_for(name))
    except PlannedError:
        print('INJECTED_IO:'+name,file=sys.stderr,flush=True)
        sys.exit(72)
    raise ValueError('marker not reached '+name+' '+str(z)[:250])
def mutate(d,k,*,local=None,foreign=None):
    key=FILES[k]
    p=(d/key) if local is None else local
    before=fp(p) if p.exists() else None
    msg=dict(target=key,before=before)
    if k in ('cp','pointer','training','config','summary','binding'):
        q=read(p)
        if k=='cp':q['thermal']['T_C']+=1
        elif k=='pointer':q['path']='451.json'
        elif k=='training':q['table']['5']['scenario_W']=700
        elif k=='config':q['limit_W']=650
        elif k=='summary':q['center_kWh']+=1
        else:q['diagnostics']['original_center_kWh']=0
        save(p,q)
    elif k=='foreign_cp':shutil.copyfile(foreign/key,p)
    elif k=='missing':p.unlink()
    elif k=='short':p.write_bytes(p.read_bytes()[:-1])
    elif k=='extra':shutil.copyfile(d/'checkpoints/450.json',p)
    elif k in ('history','dependency','tail'):
        with p.open('ab') as f:f.write(TAIL)
    elif k=='lost_window':
        with gzip.open(p,'rb') as f:x=json.load(f)
        assert len(x)==4
        p.write_bytes(gzip.compress(json.dumps(x[:-1]).encode(),mtime=0))
    elif k in ('repeat','shuffled','second'):
        with gzip.open(p,'rt',encoding='utf8',newline='') as f:x=list(csv.DictReader(f))
        if k=='repeat':x.insert(1,deepcopy(x[0]))
        elif k=='shuffled':x[1],x[2]=x[2],x[1]
        else:x[0]['duration_s']='449'
        buf=io.StringIO(newline=''); w=csv.DictWriter(buf,list(x[0]));w.writeheader();w.writerows(x)
        p.write_bytes(gzip.compress(buf.getvalue().encode(),mtime=0))
    elif k=='seal':
        q=read(p);q['quarter.csv']='a'*64;save(p,q)
    elif k in ('static','quarter'):
        with p.open('ab') as f:f.write(b' ')
    else:
        x=bytearray(p.read_bytes()); x[6]^=1;p.write_bytes(x)
    msg['after']=fp(p) if p.exists() else None
    if k in ('cp','segments','repeat','shuffled','second','lost_window','short','block','pointer','extra','tail','foreign_cp') and p.exists():
        msg['payload']=encode(p)
    return msg
def observe_recovery(name,d,tip,conf,already=False):
    pre=snap(d)
    a=event('completed',lambda:read(d/'summary.json')) if already else cont(d,tip,conf)
    post=snap(d,True)
    diag=name=='diagnostic'
    q=query(d,0,3600,conf,diagnostic=diag)
    savecase(name+'.ok',d,pre=pre,attempt=a,snap=post,q=q)
    if diag:savecase('diagnostic.read',d,attempt=query(d,0,1,conf))
    savecase(name+'.duplicate',d,pre=snap(d),attempt=cont(d,3600,conf),post=snap(d))
def recover():
    for name,(hook,t,tip,how,diag) in TRIPS.items():
        d=R/name; conf=conf_for(name)
        if name!='complete':
            for sec in (0,3500):
                savecase(name+'.query'+str(sec),d,attempt=query(d,sec,1,conf))
        if not tip:
            savecase(name+'.early',d,pre=snap(d),attempt=cont(d,450,conf),post=snap(d))
            continue
        bad=copy(d,'bad_'+name)
        k='summary' if name=='complete' else 'quarter' if name=='seal' else 'cp'
        change=mutate(bad,k)
        savecase(name+'.bad',bad,change=change,pre=snap(bad),
                 attempt=query(bad,0,1,conf) if name=='complete' else cont(bad,tip,conf),post=snap(bad))
        if tip==3600 and name!='complete':
            savecase(name+'.stale',d,pre=snap(d),attempt=cont(d,450,conf),post=snap(d))
        observe_recovery(name,d,tip,conf,name=='complete')
    for k in ('power_tail','tail_bad'):
        d=copy(pause,k)
        extra=mutate(d,'tail')
        if k=='tail_bad':
            savecase(k,d,extra=extra,change=mutate(d,'segments'),pre=snap(d),attempt=cont(d,450),post=snap(d))
        else:savecase(k,d,extra=extra,pre=snap(d),attempt=cont(d,450),snap=snap(d,True),q=query(d,0,3600))
def staging(k,name):
    # Redirect only one dependency read to an isolated byte-identical model file.
    # No production source or archive is modified. All model predictions stay live.
    conf='C'; src=target=None;previous=gu.jp
    if k=='history':
        src=copy(SOURCE,name+'_workload');target=src/'business/training_jobs.csv'
    if k=='dependency':
        target=R/(name+'_frozen.csv')
        shutil.copyfile(ROOT/DEPDIR,target)
        def dependencies():
            v=previous.dependencies()
            assert v[DEPDIR]==sha(ROOT/DEPDIR)
            v[DEPDIR]=sha(target)
            return v
        gu.jp=SimpleNamespace(**dict(vars(previous),dependencies=dependencies))
    if k=='config':conf=cfg(name+'_cfg',None);target=conf.parent/'hosts_C.json'
    return conf,src,target,previous
def inflight(k):
    name='live.inflight.'+k;d=R/name
    conf,src,target,previous=staging(k,name)
    probe={}
    def hook(label,out,now):
        if label=='before_dispatch' and now==450:
            assert not probe
            probe['before']=snap(d,True)
            probe['change']=mutate(d,k,local=target)
            probe['point']=[label,now]
    re.boundary=hook
    try:
        z=sim(d,conf,src)
        savecase(name,d,attempt=z,post=snap(d),**probe)
        for sec in (0,3500):
            savecase('live.'+k+'.read'+str(sec),d,attempt=query(d,sec,1,conf,src))
    finally:
        gu.jp=previous
def change_and_refuse(name,k,source,tip,phase,mode='cold'):
    d=copy(source,name)
    conf,src,target,previous=staging(k,name)
    try:
        before=snap(d,True)
        cache=R/'cache' if mode=='warm' else None
        warming=None
        if cache is not None:
            api.inspect_inputs(src or SOURCE,cache=cache)
            warming=api.inspect_inputs(src or SOURCE,cache=cache)
            assert warming['cache_hit'] is True
            if phase=='closed':
                q=query(d,0,1,conf,src,cache=cache)
                assert q['ok']
                warming['successful_read']=q['value']['run_id']
        change=mutate(d,k,local=target,foreign=pause if phase=='closed' else ctrl)
        pre=snap(d)
        if phase=='closed':z=query(d,3500,1,conf,src,cache=cache)
        else:z=cont(d,tip,conf,src,cache=cache)
        savecase(name,d,before=before,change=change,pre=pre,attempt=z,post=snap(d),warming=warming)
    finally:gu.jp=previous
def matrix(phase):
    for k in SESSIONS[phase]:
        if phase=='live':inflight(k)
        else:
            for mode in ('cold','warm'):
                change_and_refuse(phase+'.'+mode+'.'+k,k,pause if phase=='pending' else ctrl,450,phase,mode)
def terminal():
    # Use the original killed/raised specimens; no reconstruction by deleting complete.json.
    for k in END_BAD:change_and_refuse('terminal.'+k,k,R/'generate',3600,'terminal')
    for k in WRONG:
        d=copy(BACKUP.parent/'portable' if k=='old' else pause,'wrong.'+k)
        opt={'outside':{'cp':pause/'checkpoints/450.json'},'run':{'run':'different'},
             'span':{'hours':2},'detail':{'emit_host_power':True},'stop':{'stop':450},
             'changed_cuts':{'cuts':[450,800]},'old':{'run':'portable'}}[k]
        if k=='old':
            old=copy(BACKUP,'legacy');savecase('wrong.legacy_query',old,pre=snap(old),attempt=query(old,run='portable'),post=snap(old))
        savecase('wrong.'+k,d,pre=snap(d),attempt=cont(d,450,**opt),post=snap(d))
    for id,k in [('seal.repair','quarter'),('seal.corrupt','seal'),('export.repair','quarter')]:
        d=copy(R/('quarter' if id=='export.repair' else 'seal'),id)
        before=snap(d,True)
        change=mutate(d,k)
        pre=snap(d)
        z=cont(d,3600)
        if id=='export.repair':savecase(id,d,before=before,change=change,pre=pre,attempt=z,snap=snap(d,True),q=query(d,0,3600))
        else:savecase(id,d,before=before,change=change,pre=pre,attempt=z,post=snap(d))
def edge():
    d=R/'edge'
    a=sim(d,hours=72,cuts=EDGE)
    savecase('chain.proof',d,attempt=a,snap=snap(d,True),workload=encode(SOURCE/'business/training_jobs.csv'))
    for s in [*EDGE,259200]:
        savecase('edge.'+str(s),d,checkpoint=read(d/'checkpoints'/f'{s}.json'),q=query(d,s-1,1 if s==259200 else 2))
    savecase('edge.query',d,attempt=query(d,104476,3))
    conf=cfg('network','network')
    d=R/'missing'
    savecase('thermal.diagnostic',d,attempt=sim(d,conf),snap=snap(d,True),q=query(d,0,3600,conf,diagnostic=True))
    savecase('thermal.read',d,attempt=query(d,conf=conf))
    z=R/'missing_stop'
    x=sim(z,conf,stop=450)
    savecase('thermal.invalid_stop',z,attempt=x,post=snap(z))
    # Isolated original professional B action. Not an annual dynamic-action feature.
    raw=read(SITE)
    s=raw['spec']['start'];start=datetime.fromisoformat(s)
    iso=lambda t:(start+timedelta(seconds=t)).isoformat()
    site=plant.normalize(raw,s);th=plant.initial(site,s)
    point=plant.bind(site,s); wx=plant.weather(site,s,iso(3600))
    with gzip.open(ctrl/'segments.csv.gz','rt') as f:server=float(next(csv.DictReader(f))['server_kW'])
    steps=[]
    for a in (0,900):
        action={'control_mode':'B','cap_kW':0.1}
        out=point(site,iso(a),900,server,wx[0],action,th)
        steps.append(dict(before=th,weather=wx[0],action=action,reply=out));th=out['next_state']
    savecase('thermal.prefix',ctrl,steps=steps,site=sha(SITE),server=server)
if __name__=='__main__':
    assert __debug__ and Path(en.__file__).resolve()==N/'src/engine.py'
    x=locked()
    if job.startswith('trip_'):trip(job[5:])
    elif job.startswith('matrix_'):matrix(job[7:])
    else:dict(setup=setup,terminal=terminal,recover=recover,edge=edge)[job]()
    finish()


