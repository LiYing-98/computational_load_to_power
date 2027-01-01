"""Independent readback test of the frozen exported C trace.
Run python -I -B probe.py STAGE C_BUSINESS [audit/core/raw/reference/run].
STAGE contains the published manifest. C_BUSINESS is Workload/step2/results/C_crossday/business.
Default run is audit/core/raw/combined/run. This is an isolated unit test,
using no predictor, underlying source checks or reference inference model.
It loads guard/recovery/engine/windows unchanged, supplies the archived
resolved rates and independently indexed C business to the export phase.
"""
import os,sys,io,tempfile,shutil,json,csv,gzip,time,datetime as dt,hashlib,types,importlib
from pathlib import Path
import importlib.util
D=Path(sys.argv[1]).resolve()
C=Path(sys.argv[2]).resolve()
def stub(name,**kw):
    m=types.ModuleType(name)
    m.__dict__.update(kw)
    sys.modules[name]=m
    return m
def need(t,s):
    if not t: raise ValueError(s)
def sig(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def read(p):return json.loads(Path(p).read_bytes())
mf=read(D/'manifest.json')['files']
files=['src/'+k+'.py' for k in 'engine profiles partial windows guard bridge recovery'.split()]
for f in files: assert hashlib.sha256((D/f).read_bytes()).hexdigest()==mf[f]['sha256']
stub('local11',__path__=[str(D/'src')])
stub('local11.business')
stub('local11.hosts')
stub('local11.plant')
stub('JointPower.step1.revision_1_3_2.src',backend=types.SimpleNamespace(need=need),schema=types.SimpleNamespace(read=read),gpu=types.SimpleNamespace(signature=sig))
if importlib.util.find_spec('psutil') is None:stub('psutil')
engine=importlib.import_module('local11.engine')
r=engine.recovery
g=engine.guard
def rows(k):return list(csv.DictReader((C/(k+'.csv')).open(encoding='utf-8-sig')))
class Business:
    zero=dt.datetime.fromisoformat('2027-01-01T00:00:00+08:00')
    def __init__(self,meta):
        self.meta=meta
        self.jobs={j['job_id']:dict(j,N=int(j['allocated_gpus'])) for j in rows('training_jobs')}
    def offset(self,s):return int((dt.datetime.fromisoformat(s)-self.zero).total_seconds())
    def iso(self,t):return (self.zero+dt.timedelta(seconds=t)).isoformat()
    def slots(self,jid):return [[r['host_id'],int(r['slot'])] for r in rows('training_slots') if r['job_id']==jid]
    def state(self,t):
        active={k for k,v in self.jobs.items() if v['start']<=self.iso(t)<v['end']}
        assert len(active)==1
        n=self.jobs[next(iter(active))]['N']
        h=(n+3)//4
        return active,dict(training=h,inference=2,idle=0,standby=3-h,off=0,bare=0,inactive=4*h-n,train_gpu=n,infer_gpu=8,whole_gpu=4*(3-h))
    def events(self):
        active=set()
        for t in [0,104477,212572]:
            y,c=self.state(t)
            yield t,active-y,y-active,c
            active=y
res={}
def check(name,fn):
    try:res[name]=dict(accepted=True,value=fn())
    except Exception as e:res[name]=dict(accepted=False,value=type(e).__name__+' '+str(e))
def field(path,k,v):
    d=read(path);d[k]=v;g.save(path,d)
def flip(p):
    d=bytearray(p.read_bytes());d[6]^=1;p.write_bytes(d)
def change(cp):
    d=read(cp);d['thermal']['T_C']+=1;g.save(cp,d)
run=D/(sys.argv[3] if len(sys.argv)>3 else 'audit/core/raw/combined/run')
for c in ('training_jobs.csv','training_slots.csv'):
    assert hashlib.sha256((C/c).read_bytes()).hexdigest()==read(run/'input.json')['files']['business/'+c]['sha256']
for f in run.rglob('*'):
    if f.is_file():assert hashlib.sha256(f.read_bytes()).hexdigest()==mf[f.relative_to(D).as_posix()]['sha256']
with tempfile.TemporaryDirectory() as tmp:
    def fresh(name):return shutil.copytree(run,Path(tmp)/name)
    bind=read(run/'binding.json')
    b=Business(bind['raw'])
    engine.hosts.rates=lambda p:bind['rates']
    end=bind['lock']['end']
    def export(d):
        cp=r.read_checkpoint(d,d/f'checkpoints/{end}.json')
        z=engine._export(d,b,bind['profile'],cp,read(d/'training.json')['statistics'],lambda:None,None,time.perf_counter())
        assert z==read(run/'summary.json')
        assert g.sealed(d)==bind['lock']
        return z['center_kWh']
    check('baseline',lambda:g.sealed(run)['id'])
    d=fresh('seal');(d/'complete.json').unlink()
    check('only_complete_missing',lambda:export(d))
    d=fresh('last');(d/'complete.json').unlink();(d/'seal.json').unlink()
    for name in g.EXPORTS:(d/name).unlink()
    check('all_exports_missing',lambda:export(d))
    check('duplicate',lambda:export(d))
    d=fresh('changeout');(d/'complete.json').unlink();p=d/'hour.csv';p.write_bytes(p.read_bytes()+b' ')
    check('sealed_hour_damaged',lambda:export(d))
    d=fresh('flip');flip(d/'segments.csv.gz')
    check('altered_segment',lambda:g.sealed(d)['id'])
    d=fresh('bool');field(d/'complete.json','energy_complete',1)
    check('boolean_as_integer',lambda:g.sealed(d)['id'])
    d=fresh('falsereceipt');field(d/'complete.json','energy_complete',False)
    check('actual_boolean_false',lambda:g.sealed(d)['id'])
    d=fresh('time_after')
    if (d/'timing_0.json').is_file():
        field(d/'timing_0.json','calls',{'dummy':999})
        check('altered_runtime_calls_after_seal',lambda:g.sealed(d)['id'])
    d=fresh('training');field(d/'training.json','unexpected','changed')
    check('altered_training',lambda:g.sealed(d)['id'])
    if (run/'checkpoints/450.json').is_file():
        d=fresh('change');change(d/'checkpoints/450.json')
        check('altered_450temperature',lambda:g.sealed(d)['id'])
    d=fresh('time');(d/'complete.json').unlink();(d/'seal.json').unlink()
    if (d/'timing_0.json').is_file():
        field(d/'timing_0.json','calls',{'dummy':999})
        check('altered_runtime_calls_before_seal',lambda:export(d))
print(json.dumps(res,indent=2))
for name,row in res.items():
    assert row['accepted']==(name in ('baseline','only_complete_missing','all_exports_missing','boolean_as_integer','altered_runtime_calls_before_seal')), (name,row)
