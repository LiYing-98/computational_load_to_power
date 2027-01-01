"""Public revision API experiments. Each variation has an isolated user config and output."""
from runner import *
from copy import deepcopy
import math,gzip,csv,shutil
sys.path.insert(0,str(R))
from JointPower.step2 import revision_1_1_1 as api
from JointPower.step2.revision_1_1_1.src import bridge as br
from JointPower.step2.revision_1_1_1.src.guard import options
ROOT=N/'local'/('core_'+str(time.time_ns()));ROOT.mkdir(parents=True)
DEST=A/'core';DEST.mkdir(exist_ok=True)
C=R/'Workload/step2/results/C_crossday'
cache=ROOT/'cache';cases=[]
def record(tag,key,target,actual,ok=True,negative=False,**extra):
    assert not any(x['id']==key for x in cases),key
    cases.append(dict(id=key,criterion=tag,expected=target,actual=actual,negative=negative,status='PASS' if ok else 'FAIL',**extra))
    save(ROOT/'progress.json',cases)
    if not ok:raise AssertionError((key,target,actual))
def reject(tag,key,pattern,fn):
    try:fn()
    except (ValueError,TypeError,FileNotFoundError,NotADirectoryError,FileExistsError) as ex:
        val=rel(str(ex));return record(tag,key,pattern,val,pattern in val,True,error=type(ex).__name__)
    raise AssertionError(key+' accepted')
def fixture(file,content):
    # Preserve legacy test input bytes explicitly, including the intentional nonfinite tokens.
    # Only raw test fixtures use this writer. Audit receipts use strict JSON.
    atomic(file,json.dumps(content,ensure_ascii=False,indent=1,allow_nan=True).replace('\n','\r\n').encode())
def setting(folder,changes=(),cfg='C',name='研究园区'):
    folder.mkdir(exist_ok=True,parents=True)
    c=read(N/'configs'/(cfg+'.json'));s=read(N/'configs'/c['site']);h=read(N/'configs'/c['hardware'])
    obj=dict(c=c,h=h,s=s)
    for key,val in changes:
        z=obj
        for k in key.split('.')[:-1]:z=z[int(k) if k.isdigit() else k]
        k=key.split('.')[-1]
        if val is ...:del z[k]
        else:z[k]=val
    c.update(site='plant.json',hardware='device.json',notes={'说明':'第三方可编辑情景'})
    fixture(folder/'plant.json',s);fixture(folder/'device.json',h)
    fixture(folder/(name+'.json'),c)
    return folder/(name+'.json')
def subset(dst):
    z=read(dst/'summary.json')
    with gzip.open(dst/'segments.csv.gz','rt',encoding='utf8') as f:r=next(csv.DictReader(f))
    return dict(server=float(r['server_kW']),center=float(r['center_kW']),it=float(r['it_kW']),shared=float(r['shared_kW']),
        train=float(r['train_gpu_kW']),infer=float(r['infer_gpu_kW']),train_cpu=float(r['train_cpu_kW']),train_R=float(r['train_residual_kW']),
        infer_cpu=float(r['infer_cpu_kW']),infer_R=float(r['infer_residual_kW']),unused=float(r['bare_kW']),whole=float(r['whole_kW']),
        limit=z['limit_W'],origin=z['limit_origin'],hits=(int(r['train_capped_s'])+int(r['infer_capped_s']))/int(r['duration_s']),
        input=read(dst/'binding.json')['lock']['inputs'],quarter_sha=sha(dst/'quarter.csv'),n=read(dst/'effective.json')['user_fields'])
def user():
    variants=dict(reference=[],limit=[('h.limit_W',650)],nil=[('h.limit_W',None)],omit=[('h.limit_W',...),('h.limit_basis',...)],
        explicit=[('h.limit_W',1000)],R=[('h.inference.R_W',250)],CPU=[('h.inference.C_W',240)],keepGPU=[('h.training.gpu_policy','keep')],
        keepCPU=[('h.training.cpu_policy','keep'),('h.cpu_tdps_W',[300,300])],states=[('h.states_W.inactive',103),('h.states_W.standby',203)],
        initial=[('s.initial.T_C',25)],network=[('s.plan.groups.network.0.count',2)],eff=[('s.eta_IT',.92),('s.eta_nonIT',.93)])
    variants['combined']=sum((variants[k] for k in ('limit','R','CPU','keepGPU','keepCPU','states','initial','network','eff')),[])
    variants.update(rename1=[],rename2=[])
    results={}
    for v,changes in variants.items():
        d=ROOT/v;p=setting(d,changes);out=d/'run';options=dict(hours=1,run=v,cache=cache)
        if v=='combined':
            api.simulate_annual(None,p,out,cuts=[450],stop=450,**options)
            api.resume_annual(out/'checkpoints/450.json',None,p,out,cuts=[450],**options)
            other=ROOT/'fresh_copy';q=setting(other,changes,name='独立新用户')
            api.simulate_annual(None,q,other/'full',cuts=[450],hours=1,run='完全重算')
            assert sha(other/'full/quarter.csv')==sha(out/'quarter.csv')
            for fn in [p,p.parent/'device.json',p.parent/'plant.json']:assert read(fn)==read(N/'configs'/fn.name)
        else:api.simulate_annual(None,p,out,**options)
        r=subset(out);results[v]=r
        # Keep primary evidence independently of derived observations.
        folder=DEST/'raw'/v;folder.mkdir(parents=True,exist_ok=True)
        for fi in (p,d/'device.json',d/'plant.json'):shutil.copy2(fi,folder/fi.name)
        shutil.copytree(out,folder/'run',dirs_exist_ok=True)
        print('original',v,read(out/'complete.json')['run_id'],sha(out/'segments.csv.gz'),sha(out/'seal.json'),flush=True)
        print(v,r['center'],flush=True)
        x=results['reference'];dx=r['server']-x['server']; close=lambda a,b:math.isclose(a,b,abs_tol=1e-8)
        want={'limit':-1.3,'nil':1.950729983,'omit':1.950729983,'explicit':1.950729983,'R':.4,'CPU':.08,'states':.162,'keepCPU':0.,'initial':0.,'network':0.,'eff':0.,'rename1':0.,'rename2':0.}
        if v in ('nil','omit','explicit'):ok=abs(dx-1.950730)<1e-5 and r['origin']==dict(nil='null',omit='omitted',explicit='explicit')[v] and r['quarter_sha']==results['nil']['quarter_sha']
        elif v=='keepGPU':ok=r['train']<x['train']
        elif v=='combined':ok=close(r['server'],x['server']-.8+(results['keepGPU']['train']-x['train'])+.4+.08+.162) and r['it']>r['server']+x['shared']
        else:ok=close(dx,want.get(v,0))
        if v=='limit':ok&=r['hits']==13
        if v=='R':ok&=close(r['train_R']-x['train_R'],.2) and close(r['infer_R']-x['infer_R'],.2)
        if v=='initial':ok&=abs(r['center']-15.045965)<1e-6
        if v=='network':ok&=r['shared']>x['shared']
        if v=='eff':ok&=r['center']>x['center']
        if v.startswith('rename'):ok&=r['quarter_sha']==x['quarter_sha']
        record('R3.16' if v not in ('limit','nil','omit','explicit') else 'R2.05','user.'+v,'first segment delta or exact branch as defined in user()',r,ok,exit=0,changes=repr(changes))
    save(DEST/'user.json',results)
def isolation():
    # Guard both the installed design and any sibling user design, even if the read would not change power.
    forbid=[False];seen=[]
    def hook(event,args):
        if event=='open' and forbid[0] and str(args[0]).endswith('stress.json'):
            seen.append(rel(str(args[0])));raise AssertionError('unexpected stress access')
    sys.addaudithook(hook)
    raw=read(N/'configs/stress.json')
    mutations={'delete':None,'broken':'{','base':dict(raw,base=.9),'restart':dict(raw,restart=1.1),'high':dict(raw,high=1.25)}
    baseline=None
    for mode,value in mutations.items():
        d=ROOT/('isolate'+mode);p=setting(d);file=d/'stress.json'
        def mutate():
            if value is None:file.unlink(missing_ok=True)
            elif type(value)==str:file.write_text(value)
            else:fixture(file,value)
        args=dict(hours=1,run='reference',cache=cache,cuts=[453])
        mutate();forbid[0]=True
        api.simulate_annual(None,p,d/'base',**args)
        api.query_window(None,p,d/'base',0,cache=cache)
        forbid[0]=False;fixture(file,raw);forbid[0]=True
        api.simulate_annual(None,p,d/'reopen',stop=453,**args)
        forbid[0]=False;mutate();forbid[0]=True
        api.resume_annual(d/'reopen/checkpoints/453.json',None,p,d/'reopen',**args)
        api.query_window(None,p,d/'reopen',0,cache=cache)
        forbid[0]=False
        for k in ['base','reopen']:
            x=read(d/k/'binding.json')['lock'];x.pop('id')
            y=dict(lock=x,quarter=sha(d/k/'quarter.csv'),events=sha(d/k/'segments.csv.gz'),stress_reads=list(seen))
            if baseline is None:baseline=y
            record('R2.02','isolated.'+mode+'.'+k,'no experiment file opened, identity and physical match',y,y==baseline and x['design'] is None and not seen)
    bad=[('method','disabled','method'),('method','future','method'),('version','v0','version'),('low',...,'required'),('high',...,'required'),('base',1,'unknown'),('restart',1,'unknown'),('only_above',65,'only_above'),('low',0,'stress.low'),('low',-.9,'stress.low'),('low',True,'stress.low'),('low',float('inf'),'non-finite'),('high',float('nan'),'non-finite'),('high',1,'stress.high')]
    for i,(k,v,why) in enumerate(bad):
        data=raw.copy()
        if v is ...:del data[k]
        else:data[k]=v
        fixture(file,data)
        reject('R2.03','stress.invalid.'+str(i),why,lambda:api.simulate_annual(None,p,d/'invalid',hours=1,stress='low',design=file))
    fixture(file,dict(raw,high=1.17))
    out=d/'exp';pars=dict(hours=1,stress='high',design=file,cuts=[123])
    api.simulate_annual(None,p,out,**pars,stop=123)
    cp=out/'checkpoints/123.json';old=read(cp)['lock']['design']
    fixture(file,raw)
    reject('R2.03','stress.switch','checkpoint mismatch design',lambda:api.resume_annual(cp,None,p,out,**pars))
    fixture(file,dict(raw,high=1.17));api.resume_annual(cp,None,p,out,**pars)
    record('R2.01','stress.explicit','actual factor retained',old,old['factor']==1.17 and old['sha256']==sha(file) and read(out/'training.json')['factor']==1.17)
if __name__=='__main__':
    for f in (sys.argv[1:] or ['user','isolation']):
        globals()[f]();save(DEST/(f+'_cases.json'),cases);cases.clear()
