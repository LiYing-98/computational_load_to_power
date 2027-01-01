"""Real C runs, production API corruption and interruption probes. Originals are never edited."""
import sys,os,time,hashlib,json,gzip,base64,shutil,subprocess,traceback
from pathlib import Path
from unittest.mock import patch
N=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(N/'tests'))
sys.path.insert(0,str(N.parents[2]))
from stable111 import atomic,encode,compressed,load_json
from log111_identity import observe
from JointPower.step2 import revision_1_1_1 as jp
from JointPower.step2.revision_1_1_1.src import engine as eng,guard,telemetry
from JointPower.step2.revision_1_1_1.src.bridge import sha
assert __debug__ and Path(eng.__file__).resolve()==N/'src/engine.py'
A=N/'audit/log111'
P=N/'audit/plan_log111.json'
assert sha(P)=='ea7bea4a92236497fccde9d98bac4432e96806bdc76baa8988191820cf7dbd8b'
plan={r['id']:r for r in load_json(P)['cases']}
R=N/'local'/('log111_'+str(time.time_ns()))
A.mkdir(exist_ok=True,parents=True)
R.mkdir(exist_ok=False)
raw=dict(launch_plan=sha(N/'audit/plan_log111_identity.json'),identity_code=sha(N/'tests/log111_identity.py'),ppid=os.getppid(),host_os=os.name,plan_sha256=sha(P),runner=sha(Path(__file__)),pid=os.getpid(),version=sys.version.split()[0],start_ns=time.time_ns(),
    session=R.name,blobs={},cases={},fixtures={},configs={},source={p.relative_to(N).as_posix():sha(p) for p in sorted((N/'src').glob('*.py'))})
def store(data):
    h=hashlib.sha256(data).hexdigest()
    if h not in raw['blobs']:raw['blobs'][h]=base64.b64encode(data).decode()
    return h
def snap(d):
    return {p.relative_to(d).as_posix():store(p.read_bytes()) for p in sorted(d.rglob('*')) if p.is_file()}
def clone(src,name):
    dst=R/name
    assert dst.resolve().is_relative_to(R)
    return shutil.copytree(src,dst)
calls=[]
def watch(fn,kind):
    def observe(*a,**kw):
        calls.append([kind,*a[7:9]] if kind=='dispatch' else [kind])
        return fn(*a,**kw)
    return observe
eng.estimate=watch(eng.estimate,'estimate')
eng.dispatch=watch(eng.dispatch,'dispatch')
eng.hosts.table=watch(eng.hosts.table,'training')
def attempt(label,func):
    a=time.time_ns();idx=len(calls)
    try:x=func()
    except ValueError as e:r=dict(accepted=False,error='ValueError',reason=str(e))
    else:r=dict(accepted=True,value=x)
    return dict(label=label,started=a,ended=time.time_ns(),calls=calls[idx:],**r)
def add(i,src,d,actions,**extra):
    assert i in plan and i not in raw['cases'],i
    raw['cases'][i]=dict(fixture=src,actions=actions,post=snap(d),**extra)
    print(i,[(a['label'],a['accepted'],a.get('reason','')[:80]) for a in actions],flush=True)
def cfg(g):
    p=R/('cfg_'+g)
    p.mkdir()
    if g in ('reference','combined'):
        # Read-only registered user inputs only. No state or output is reused.
        src=N.parent/'revision_1_1/audit/core/raw'/g
        for name in ['研究园区.json','device.json','plant.json']:
            shutil.copyfile(src/name,p/name)
        f=p/'研究园区.json'
    else:
        for k in ('C.json','hosts_C.json'):shutil.copyfile(N/'configs'/k,p/k)
        site=load_json(N/'configs/site_C.json')
        if g=='unknown':site['aux_kW']=None
        else:site['plan']['groups']['network'][0]['count']=None
        atomic(p/'site_C.json',encode(site));f=p/'C.json'
    raw['configs'][g]=snap(p)
    return f
configs={g:cfg(g) for g in ('reference','combined','unknown','invalid_thermal')}
def opts(g):return dict(hours=1,run=g,cuts=[450] if g=='combined' else [])
def sim(g,d,**kw):return jp.simulate_annual(None,configs[g],d,**opts(g),**kw)
def resume(g,d,sec=3600):
    return jp.resume_annual(d/'checkpoints'/f'{sec}.json',None,configs[g],d,**opts(g))
def ask(g,d,diag=False,at=0):
    q=jp.query_window(None,configs[g],d,at,1,diagnostic=diag,run=g)
    return dict(id=q['run_id'],diagnostic=q['diagnostic'],start=q['start'],end=q['end'],overlap_s=sum(j['overlap_s'] for j in q['segments']))
class Interrupt(OSError):pass
def interrupt(g,name,fn):
    d=R/name if g=='reference' else clone(R/'paused',name)
    def stop(where,folder,at):
        assert folder==d
        if where=='after_pointer' and at==3600:raise Interrupt(where)
    real=eng.save
    def stop_save(f,x):
        real(f,x)
        if f.name=='attempt_0.json':raise Interrupt(f.name)
    def stop_finish(*args):raise Interrupt('before_seal')
    ctx={'tip':patch.object(eng.recovery,'boundary',stop),'intent':patch.object(eng,'save',stop_save),
         'export':patch.object(guard,'finish',stop_finish)}
    idx=len(calls);start=time.time_ns()
    try:
        with ctx[fn]:resume(g,d,450) if g=='combined' else sim(g,d)
    except Interrupt as exc:
        raw['fixtures'][name]=dict(at=str(exc),files=snap(d),start=start,end=time.time_ns(),calls=calls[idx:],group=g)
        return d
    raise AssertionError('did not interrupt '+fn)
def initial():
    for g in configs:
        d=R/g
        if g=='combined':
            pause=R/'paused'
            first=attempt('pause_450',lambda:sim(g,pause,stop=450))
            raw['fixtures']['paused']=dict(group=g,files=snap(pause),origin=first)
            clone(pause,g);a=attempt('resume_450',lambda:resume(g,d,450))
        else:a=attempt('simulate',lambda:sim(g,d))
        assert a['accepted'],a
        raw['fixtures'][g]=dict(group=g,files=snap(d),origin=a)
        if g in ('reference','combined'):
            add('LOG-03/'+g+'/live',g,d,[a,attempt('ordinary',lambda:ask(g,d))])
        else:
            for diag in (False,True):
                key='diagnostic' if diag else 'normal'
                add('LOG-02/'+g+'/'+key,g,d,[attempt(key,lambda:ask(g,d,diag))])
def receipt(i,g,k):
    if k=='old_cp':
        d=clone(R/'paused','oldcp')
        p=d/'committed.json'
        atomic(p,encode(dict(load_json(p),version='JP2R-state-3')))
        pre=snap(d)
        return add(i,'paused',d,[attempt('resume_450',lambda:resume('combined',d,450))],pre=pre)
    d=clone(R/g,'receipt'+str(len(raw['cases'])))
    path=d/'complete.json';z=load_json(path)
    flags=dict(one=1,float=1.,string='true',null=None,false=False,zero=0,object_as_flag={})
    if k in flags:z['energy_complete']=flags[k]
    elif k=='missing':del z['lock']
    elif k=='surplus':z['note']='unexpected'
    elif k.startswith('bad_'):
        key=k[4:]
        z['run_id' if key=='run' else key]=dict(run='0'*32,version='JP2R-state-3',lock='a'*64,seal='0'*64,status='partial')[key]
    if k=='duplicate':payload=b'{"energy_complete":true,'+encode(z)[1:]
    elif k in ('nonfinite','overflow'):payload=encode(z).replace(b'true',b'NaN' if k=='nonfinite' else b'1e999')
    else:payload=encode(z)
    atomic(path,payload);pre=snap(d)
    checks=[attempt('sealed',lambda:guard.sealed(d,diagnostic=True)),
            attempt('ordinary',lambda:ask(g,d)),attempt('diagnostic',lambda:ask(g,d,True)),
            attempt('resume',lambda:resume(g,d)),attempt('offline',lambda:telemetry.audit(d))]
    add(i,g,d,checks,pre=pre)
def timing_change(d,name,start=450):
    prefix='recovery' if name.startswith('recovery_') else 'timing'
    p=d/f'{prefix}_{start}.json';x=load_json(p)
    if name in ('dummy','fake_pause'):x['calls']={'dummy':999}
    elif name in ('L','B_rows','raw_reuse','training'):x['calls'][name]+=1
    elif name in ('pid','pause_pid','recovery_pid'):x['pid']+=1
    elif name=='start':x['start']=0
    elif name=='missing':del x['phases']
    elif name in ('duplicate','recovery_duplicate','unknown_cursor'):
        return shutil.copyfile(p,d/f'{prefix}_451.json')
    elif name=='negative':x['calls']['training']=-1
    elif name in ('duplicate_key','recovery_key'):return atomic(p,b'{"pid":1,'+encode(x)[1:])
    elif name=='bool_counter':x['calls']['training']=True
    elif name=='event_count':x['progress'][0]['events']+=1
    elif name=='wrong_until':x['progress'][0]['until']='2027-01-01T00:30:00+08:00'
    elif name=='phase':x['phases']['input_s']=-1.
    elif name=='missing_timing':return p.unlink()
    elif name=='recovery_from':x['resume_from']=0
    elif name=='recovery_calls':x['estimated_calls']+=1
    elif name=='recovery_negative':x['elapsed_s']=-1.
    elif name=='recovery_missing':del x['elapsed_s']
    elif name=='recovery_dispatch':x['dispatches']+=1
    else:raise AssertionError(name)
    atomic(p,encode(x))
def inject(i,mode,k):
    if mode=='postwrite':
        d=clone(R/'paused','live_'+k)
        observed={}
        real=eng.save
        def save(f,x):
            real(f,x)
            if f.name=='recovery_450.json':
                observed['original']=snap(d)
                timing_change(d,k)
                observed['pre']=snap(d)
        with patch.object(eng,'save',save):
            row=attempt('resume_with_write_hook',lambda:resume('combined',d,450))
        assert 'pre' in observed and 'seal.json' not in observed['pre']
        return add(i,'paused',d,[row],**observed)
    src='combined' if mode=='sealed' else 'unsealed_combined'
    d=clone(R/src,mode+'_'+k)
    timing_change(d,k);pre=snap(d)
    if mode=='sealed':
        checks=[attempt('ordinary',lambda:ask('combined',d)),attempt('offline',lambda:telemetry.audit(d))]
    else:checks=[attempt('resume',lambda:resume('combined',d))]
    add(i,src,d,checks,pre=pre)
def identities(i,k):
    if k=='fake_calls':
        d=R/'fake_calls';original=eng.estimate
        def changed(*a,**kw):
            t=original(*a,**kw)
            t[-1]['L']+=1
            return t
        with patch.object(eng,'estimate',changed):
            row=attempt('simulate_count_fault',lambda:sim('reference',d))
        return add(i,'reference',d,[row],fault='L + 1 after estimate')
    if k in ('pause_pid','wrong_b_rows','fake_pause'):
        d=clone(R/'paused','identity_'+k);src='paused';at=450
        timing_change(d,'B_rows' if k=='wrong_b_rows' else k,0)
    else:
        src='unsealed_combined';at=3600
        d=clone(R/src,'identity_'+k)
        if k=='borrowed_timing':shutil.copyfile(R/'reference/timing_0.json',d/'timing_0.json')
        elif k=='unknown_cursor':timing_change(d,k)
        elif k=='fake_final':shutil.copyfile(d/'recovery_450.json',d/'recovery_3600.json')
        elif k=='missing_receipt':(d/'registered_450.json').unlink()
        elif k=='masked_digest':
            timing_change(d,'L')
            p=d/'registered_450.json';z=load_json(p)
            z['entries']['timing_450.json']=sha(d/'timing_450.json')
            atomic(p,encode(z))
        else:raise AssertionError(k)
    pre=snap(d)
    add(i,src,d,[attempt('resume',lambda:resume('combined',d,at))],pre=pre)
def restore(i,g,k):
    if k=='new_process_tail':
        d=clone(R/'paused','cross_process')
        with (d/'segments.csv.gz').open('ab') as f:f.write(b'uncommitted')
        before=snap(d)
        rel=lambda x:x.relative_to(N).as_posix()
        args=['-B','-X','utf8','run.py','resume','--config',rel(configs[g]),'--hours','1','--cuts','450','--run',g,
              '--out',rel(d),'--checkpoint',rel(d/'checkpoints/450.json')]
        begin=time.time_ns()
        p=subprocess.Popen([sys.executable,*args],cwd=N,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf8')
        worker=observe(p)
        stdout,stderr=p.communicate()
        action=dict(accepted=p.returncode==0,label='resume_cli',started=begin,ended=time.time_ns(),worker=worker,pid=p.pid,script=sha(N/'run.py'),
                    argv=['python',*args],stdout=stdout,stderr=stderr,exit=p.returncode,cwd='.')
        return add(i,'paused',d,[action],pre=before)
    if k in ('after_pointer','missing_with_intent'):
        src='interrupt_'+g+'_'+k
        d=interrupt(g,src,'tip' if k=='after_pointer' else 'intent')
    elif k=='finalize':
        src='unsealed_'+g;d=clone(R/src,'final_'+g)
    else:
        src=g;d=clone(R/g,'repair_'+g+'_'+k)
        if k in ('missing_complete','sealed_missing_timing','seal_corrupt'):(d/'complete.json').unlink()
        if k=='sealed_missing_timing':(d/'timing_0.json').unlink()
        if k=='seal_corrupt':
            f=d/'hour.csv'
            with f.open('ab') as w:w.write(b' ')
        if k in ('rollback','pause_terminal'):
            (d/'seal.json').unlink();(d/'complete.json').unlink()
    pre=snap(d)
    if k=='first_last':checks=[attempt('first',lambda:ask(g,d)),attempt('last',lambda:ask(g,d,at=3599))]
    elif k=='rollback':checks=[attempt('resume_old',lambda:resume(g,d,450))]
    else:checks=[attempt('resume',lambda:resume(g,d))]
    add(i,src,d,checks,pre=pre)
def run():
    initial()
    for g in ('reference','combined'):interrupt(g,'unsealed_'+g,'export')
    for i,row in plan.items():
        g=row['group'];k=row['name'];req=i.split('/')[0]
        if i in raw['cases']:continue
        if req in ('LOG-01','LOG-02'):receipt(i,g,k)
        elif req=='LOG-04':inject(i,g,k)
        elif req=='LOG-05':restore(i,g,k)
        elif g=='identity':identities(i,k)
        elif g=='mode':
            src={'normal':'reference','paused':'paused','resumed':'combined','finalize':'interrupt_reference_after_pointer'}[k]
            d=R/src
            if k=='paused':
                checks=[attempt('pause_check',lambda:eng.recovery.read_checkpoint(d,d/'checkpoints/450.json')['cursor'])]
            else:checks=[attempt('readback',lambda:telemetry.audit(d))]
            add(i,src,d,checks)
        else:raise AssertionError(i)
    assert set(raw['cases'])==set(plan)
if __name__=='__main__':
    try:run()
    except Exception:
        raw.update(error=traceback.format_exc().replace(str(N.parents[2]),'ROOT'))
        atomic(A/('failed_'+R.name+'.json.gz'),compressed(encode(raw)))
        raise
    raw.update(end_ns=time.time_ns())
    atomic(A/'raw.json.gz',compressed(encode(raw)))
    print('LOG real samples',len(raw['cases']),sha(A/'raw.json.gz'))

