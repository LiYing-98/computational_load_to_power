"""Portable REG-01..05 receipt reconciliation. Only the Python standard library is used.
Rechecks actual evidence. Baseline measurements are consulted solely as expectations.
Archive checks execute verify.py and compare.py separately as a second calculation path.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
from datetime import datetime,timedelta
import sys,math,json,csv,gzip,argparse,hashlib,importlib.util
from collections import Counter

N=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(N/'tests'))
from log111_identity import process_fields,exercise
A=N/'audit'
R=N/'results'
K=N/'JointPower_step2_revision_1_1_执行包'
OUTPUT=A/'reg11/check.json'
ROOT='ROOT/JointPower/step2/revision_1_1_1'
VER='JP2R-state-4'
def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
base=load_module('base11',N/'tests/reg_baseline11.py')

def need(ok,what):
    if not ok:raise ValueError(what)
def unique(items):
    d={}
    for k,v in items:
        need(k not in d,'duplicate key '+k)
        d[k]=v
    return d
def read(path):
    p=Path(path)
    raw=gzip.decompress(p.read_bytes()) if p.suffix=='.gz' else p.read_bytes()
    return json.loads(raw,object_pairs_hook=unique)
def rows(p):
    with (gzip.open(p,'rt',encoding='utf-8-sig',newline='') if p.suffix=='.gz' else p.open(encoding='utf-8-sig',newline='')) as f:
        reader=csv.DictReader(f)
        need(len(set(reader.fieldnames))==len(reader.fieldnames),'header '+p.name)
        for row in reader:
            need(None not in row and None not in row.values(),'row width '+p.name)
            yield row
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def sig(x):
    return base.digest(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8'))
def eq(got,want,where):
    # Canonical JSON distinguishes booleans, floats and integer fields.
    if sig(got)!=sig(want):
        raise ValueError(f'{where}: expected {str(want)[:240]} observed {str(got)[:240]}')
def without(d,*keys):return {k:v for k,v in d.items() if k not in keys}
def sub(d,keys):return {k:d[k] for k in keys.split()}
def close(x,y,where,ratio=False):
    e,r=(1.e-10,1.e-10) if ratio else (1.e-6,1.e-9)
    need(type(x) in (int,float) and math.isfinite(x) and math.isclose(x,y,rel_tol=r,abs_tol=e),f'{where}: {x} vs {y}')
def log(name,script,args=None):
    z=read(N/'logs'/(name+'.json'))
    p=N/script; cmd=z['command']; i=cmd.index('utf8')+1
    need(cmd[i]==ROOT+'/'+p.relative_to(N).as_posix() and sha(p)==z['script_sha256'],name+' script')
    need(type(z['exit']) is int and z['exit']==0 and z['pid']>0 and z['end_ns']>=z['start_ns']
         and z['elapsed']>0 and z['version'].startswith('3.12.'),name+' process')
    if args is not None:eq(cmd[i+1:],args,name+' arguments')
    return z
def report(cases,name,**obj):
    need(name not in cases and obj,'duplicate or empty '+name)
    cases[name]=obj

def record_track(cases,k,spec,ref,epoch):
    """Reconcile actual subprocess work, complete receipt, sealed files and independently generated numbers."""
    c,t=k.split('/');p=R/k; h=int(spec['hours'])
    z=read(p/'summary.json');cfg=read(p/'binding.json'); lock=cfg['lock']
    done=read(p/'complete.json');uid=z['run_id'];stamp=read(p/'seal.json')
    plan_cuts=[int(x) for x in spec['cut_seconds'].split('|') if x]
    need(lock['state_version']==VER and lock['run']==t==z['run'] and lock['id']==uid and
         lock['end']==h*3600==z['duration_s'] and lock['cuts']==plan_cuts and z['hours']==h and z['quarters']==4*h,k+' run')
    eq(done,dict(status='complete',energy_complete=True,run_id=uid,lock=sig(lock),seal=sha(p/'seal.json'),version=VER),k+' complete')
    need(set(stamp)>={'summary.json','training.json','inference.csv.gz','effective.json','binding.json','static.json','committed.json',*base.FILES},k+' seal membership')
    for name,digest in stamp.items():
        f=p/name
        need(f.is_file() and f.resolve().is_relative_to(p.resolve()) and sha(f)==digest,k+' seal '+name)
    for name in ('hardware','site'):
        need(lock['inputs'][name]==sha(N/'configs'/cfg['explicit'][name]),k+' input '+name)
    code=c+('_rated' if t.startswith('rated') else '')
    need(lock['inputs']['binding']==sha(N/'configs'/(code+'.json')),k+' binding')
    inputs=read(p/'input.json');ledger=read(p/'effective.json')
    need(inputs['fingerprint']==lock['history'] and inputs['manifest']['business_version']==z['business_version']
         and ledger['run_id']==uid and all(x['run_id']==uid for x in ledger['rows']) and len(ledger['rows'])>=ledger['user_fields']>0,k+' workload or ledger')
    need(sig(cfg['dependencies'])==lock['dependencies'] and cfg['versions']['joint']=='JP-1.3.2',k+' dependencies')
    for name,digest in cfg['dependencies'].items():
        if name.startswith(ROOT[5:]+'/'):need(sha(N/name.split('/',3)[3])==digest,k+' dependency '+name)
    stress=spec['experiment'];rated=spec['cap_input']=='omitted'
    need((z['limit_origin'],z['limit_W'])==(('omitted',1000) if rated else ('explicit',750)),k+' cap')
    lib=read(p/'training.json')
    need(lib['factor']=={'low':.9,'high':1.1,'none':1.}[stress] and
         (lock['design'] is None if stress=='none' else lock['design']['tier']==stress and
          lock['design']['sha256']==sha(N/'configs/stress.json')),k+' experimental design')
    calls=[];workers=[];events=0;key=k.replace('/','_')
    ps=A/'processes'/('results_'+key+'.json');proc=read(ps)
    need(proc['status']=='PASS' and proc['seal']==done['seal'] and proc['receipt']==sha(p/'complete.json'),k+' process receipt')
    times=[0]+(plan_cuts if spec['execution']=='resume' else [])+[h*3600]
    need(len(proc['processes'])==len(times)-1,k+' process count')
    for i,r in enumerate(proc['processes']):
        a,b=times[i:i+2]; cp=p/'checkpoints'/f'{b}.json'
        label=f'results_{key}_{i}'
        need(r['log']==label and r['sha256']==sha(N/'logs'/(label+'.json')),k+' process hash')
        job=log(label,'run.py');cmd=job['command']
        need(job['start_ns']>=epoch and job['pid']==r['pid'] and job['elapsed']==r['elapsed'] and
             ('resume' if i else 'simulate') in cmd and cmd[cmd.index('--run')+1]==t and
             cmd[cmd.index('--config')+1]==code and cmd[cmd.index('--out')+1]==ROOT+'/results/'+k,k+' launch '+label)
        x=read(p/f'timing_{a}.json');f=x['calls'];g=x['progress'][-1]
        worker=process_fields(x)
        route=exercise(worker,job['pid'],job['launcher_pid'])
        eq(process_fields(read(cp)['execution']),worker,k+' process checkpoint')
        eq(process_fields(read(p/f'registered_{a}.json')),worker,k+' registration')
        if a:eq(process_fields(read(p/f'recovery_{a}.json')),worker,k+' recovery worker')
        eq([r['worker_pid'],r['worker_ppid'],r['host_os'],r['launcher_pid'],r['pid'],r['launch_route']],
           [worker['pid'],worker['ppid'],worker['host_os'],job['launcher_pid'],job['pid'],route],k+' launch binding')
        need((r['start'],r['end'],r['exit'],r['worker_pid'],r['run_id'])==(a,b,0,x['pid'],uid) and x['start']==a and
             x['pid']>0 and r['checkpoint']==sha(cp) and read(cp)['cursor']==b and read(cp)['lock']==lock,k+' checkpoint process '+label)
        need(f['bound_points']==f['config_hits']==f['catalog_hits']==g['events']>0 and g['peak_RSS']>0 and g['io_s']>0 and
             f['L']>0 and f['B_batch']>0 and f['B_rows']>0 and f['training']==len(lib['table'])==lib['calls']>0 and
             f['unavailable_state_fallbacks']==0,k+' physical call accounting '+label)
        if i:
            resume=read(p/f'recovery_{a}.json')
            need(resume['run_id']==uid and resume['pid']==x['pid'] and resume['mode']=='resume' and
                 (resume['resume_from'],resume['resume_to'],resume['new_integration_s'],resume['dispatches'])==
                 (a,b,b-a,f['bound_points']),k+' resume accounting')
        if b==times[-1]:eq(json.loads(job['stdout'].splitlines()[-1]),z,k+' CLI result')
        workers.append(x['pid']);events+=f['bound_points']
        calls.append(dict(pid=x['pid'],launcher=job['pid'],seconds=[a,b],python=job['version'],elapsed_s=r['elapsed'],
                          peak_RSS=g['peak_RSS'],commit_s=g['io_s'],actual_calls=f))
    need(len(workers)==len(set(workers)),k+' distinct workers')
    report(cases,'REG-01/'+k+'.fresh',run_id=uid,inputs=lock['inputs'],business=lock['history'],versions=cfg['versions'],
           prediction=lock['prediction'],dependencies=lock['dependencies'],selection=stamp['selection.json.gz'],
           ledger=stamp['effective.json'],effective_rows=len(ledger['rows']),processes=ps.relative_to(N).as_posix(),
           receipt=sha(ps),seal=done['seal'],complete=proc['receipt'],events=events,executions=calls)

    # Exact identity of all physical fields is stricter than rounded printed metrics.
    old=json.loads(ref['summary'])
    need(uid!=old['run_id'],k+' stale identity')
    for field in sorted(set(old)|set(z)):
        if field!='run_id':eq(z[field],old[field],k+' summary.'+field)
    matches={}
    for name,m in ref['files'].items():
        need((p/name).stat().st_size==m['bytes'] and stamp[name]==m['sha256'],k+' baseline bytes '+name)
        matches[name]=stamp[name]
    header={f:len(next(rows(p/f))) for f in ('quarter.csv','hour.csv')}
    report(cases,'REG-01/'+k+'.physical',track=k,files=matches,manifest=base.BASE_SHA,summary=stamp['summary.json'],
           fields=len(old)-1,excluded=['run_id'],max_error=0,first_difference='none',calendar=[z['start'],z['end']],
           observed=sub(z,'quarters hours center_kWh mean_kW pue load_factor peak_15m_kW peak_15m_at peak_15m_ties peak_hour_kW peak_hour_at peak_hour_ties'))
    q=A/f'independent_{key}.json';v=read(q)
    js=log('independent_'+key,'verify.py',[k,'--record'])
    need(js['stdout'].split()[:3]==[k,'PASS',str(events)],k+' arithmetic exit')
    # Resumes additionally seal a per-process recovery journal in this version.
    expected=json.loads(ref['arithmetic'])
    for field in set(v)|set(expected):
        if field!='files':eq(v[field],expected[field],k+' independent '+field)
    need(v['events']==events and v['files']==len(stamp) and v['training_jobs']==lib['statistics']['all']['jobs'],k+' arithmetic coverage')
    eq(v['checked'],dict(quarter=h*4,hour=h,day=h//24,month=12 if h>72 else 1),k+' calendar')
    for t0 in ['infer','train']:
        close(v['clipped_kWh'][t0],z[t0+'_pre_kWh']-z[t0+'_gpu_kWh'],k+' clipped '+t0)
    close(z['pue'],z['center_kWh']/z['it_kWh'],k+' pue',True)
    close(z['load_factor'],z['center_kWh']/h/z['peak_15m_kW'],k+' load factor',True)
    close(z['center_kWh'],math.fsum(z[w+'_kWh'] for w in ['it','cooling','loss','aux']),k+' AC')
    close(z['center_kWh'],z['it_kWh']/cfg['site']['eta_IT']+(z['cooling_kWh']+z['aux_kWh'])/cfg['site']['eta_nonIT'],k+' AC efficiency')
    need(z['cooling_satisfied'] is (z['unmet_s']==0) and z['within_band'] is (z['out_band_s']==0),k+' cooling flags')
    report(cases,'REG-01/'+k+'.arithmetic',source=q.relative_to(N).as_posix(),sha256=sha(q),generator=js['script_sha256'],
           **sub(v,'events checked training_jobs clipped_kWh maximum_W min_C max_C checks max_abs'),
           observed=sub(z,'train_capped_s infer_capped_s DX_s FC_s switches unmet_s shortfall_kWh out_band_s cooling_satisfied within_band p50_15m_kW p95_15m_kW p99_15m_kW p50_hour_kW p95_hour_kW p99_hour_kW'))
    return dict(summary=z,header=header,workers=workers,starts=times[:-1],metrics=v)

def pairs(cases,alltracks):
    src=A/'restart.json';z=read(src)
    need(z['status']=='PASS' and set(z['checks'])==set(alltracks) and len(z['matched'])==4,'restart coverage')
    for key,data in alltracks.items():
        q=z['checks'][key]
        eq(sub(q,'workers starts identity'),dict(workers=data['workers'],starts=data['starts'],identity=data['summary']['run_id']),key+' restart identity')
        if not key.endswith('_resume'):continue
        original=key.removesuffix('_resume')
        one,two=R/original,R/key
        eq(without(data['summary'],'run','run_id'),without(alltracks[original]['summary'],'run','run_id'),key+' replay totals')
        for f in base.FILES:eq(sha(one/f),sha(two/f),key+' replay '+f)
        times=[];files=lambda p:{f.name for f in (p/'checkpoints').glob('*.json')}
        eq(sorted(files(one)),sorted(files(two)),key+' checkpoint set')
        for name in sorted(files(one),key=lambda name:int(name.split('.')[0])):
            a,b=(read(d/'checkpoints'/name) for d in (one,two))
            for field in 'cursor time thermal running counts quarter hour sums parts'.split():eq(a[field],b[field],key+' '+name+' '+field)
            eq(without(a['lock'],'id','run'),without(b['lock'],'id','run'),key+' lock')
            times.append([b['cursor'],b['thermal']['phase_us'],len(b['running']),b['quarter'].get('duration_s',0)])
        [r]=[x for x in z['matched'] if x['pair']=='results/'+key]
        eq(times,r['compared_checkpoints'],key+' comparison')
        need(q['checkpoints']==len(times) and r['max_error']==0 and r['first_difference'] is None and
             len(q['restored'])==len(q['starts'])-1>0,key+' restore')
        report(cases,'REG-02/'+key,source='audit/restart.json',sha256=sha(src),track=original,compared=times,max_error=0,
               workers=q['workers'],starts=q['starts'],cuts=q['restored'],events=data['metrics']['events'])

def small(cases):
    d=R/'C/compat750';core=A/'core';p=A/'state';one=p/'C/irregular';two=p/'C/irregular_resume'
    z=read(d/'summary.json');o=read(core/'order.json');ev=list(rows(d/'segments.csv.gz'))
    need(o['status']=='PASS' and o['maximum']==0 and o['detail'] is True and o['cache_hit'] is False and
         o['quarter']==sha(d/'quarter.csv') and o['events']==len(ev)==290 and o['equal']==['quarter','hour','day','month'],'order physical')
    eq(o['groups'],list(reversed(read(N/'configs/C.json')['groups'])),'group order')
    close(math.fsum(o['hosts'].values())/1000,float(ev[-1]['server_kW']),'detail last segment')
    log('small_trace','tests/check_queries.py',['small'])
    report(cases,'REG-02/order',source='audit/core/order.json',sha256=sha(core/'order.json'),**o)
    pair=read(p/'proof.json');cold=read(one/'input.json');warm=read(two/'input.json')
    need(pair['status']=='PASS' and cold['cache_hit'] is False and warm['cache_hit'] is True and
         cold['fingerprint']==warm['fingerprint']==read(d/'input.json')['fingerprint'],'state cache identity')
    eq(pair['interior'],dict(age=108076,window_s=76,phase_us=1000000),'interior checkpoint')
    need(len(pair['matched'])==1 and pair['matched'][0]['max_error']==0 and len(pair['matched'][0]['compared_checkpoints'])==9,'state coverage')
    maximum=0.;count=0
    for i,(a,b) in enumerate(zip(rows(one/'segments.csv.gz'),rows(two/'segments.csv.gz'),strict=True)):
        need(a==b,'detail state physical row '+str(i))
        hosts=json.loads(a['host_W']);target=float(a['server_kW'])*1000
        need(len(hosts)==5 and abs(math.fsum(hosts.values())-target)<1e-6,'host arithmetic '+a['start'])
        maximum=max(maximum,abs(math.fsum(hosts.values())-target));count+=1
    for f in base.FILES:eq(sha(one/f),sha(two/f),'cache '+f)
    report(cases,'REG-02/detail',events=count,hosts=5,maximum_W=maximum,segments=sha(one/'segments.csv.gz'))
    report(cases,'REG-02/cache',source='audit/state/proof.json',sha256=sha(p/'proof.json'),events=count,
           cold=cold['cache_hit'],warm=warm['cache_hit'],cache_identity=cold['fingerprint'],matched=pair['matched'][0]['compared_checkpoints'])
    log('state_verify','tests/compare.py',['--state','--record'])
    direct=read(A/'cross/irregular/continuous.json.gz')['segments'];delta=0.
    for i,(actual,ref) in enumerate(zip(rows(p/'C/step1align/segments.csv.gz'),direct,strict=True)):
        need((actual['start'],actual['end'])==(ref['start'],ref['end']) and
             json.loads(actual['thermal_after'])==ref['facility']['next_state'],'direct at '+actual['start'])
        delta=max(delta,abs(float(actual['center_kW'])-ref['power_kW']['center']))
    need(len(direct)==pair['events']==297 and delta==pair['step1_direct_kW_max'] and delta<1e-6,'direct maximum')
    eq(pair['public_runs'],dict(daily=290,irregular=297),'direct counts')
    report(cases,'REG-02/step1',source='audit/state/proof.json',sha256=sha(p/'proof.json'),events=len(direct),
           direct_sha256=sha(A/'cross/irregular/continuous.json.gz'),max_kW=delta,public_runs=pair['public_runs'])
    sample=read(core/'change3.json')
    need(sample['run_id']==z['run_id'] and sample['ledger_sha256']==sha(d/'effective.json') and not sample['diagnostic'],'C query provenance')
    stamp=datetime.fromisoformat(z['start'])
    def iso(t):return (stamp+timedelta(seconds=t)).isoformat()
    need(sample['start']==iso(104476) and sample['end']==iso(104479),'C query clock')
    seen={x['start']:x for x in ev};jobs=[]
    for x in sample['segments']:
        r=x['record'];need(x['host']['host_id']=='H01' and r==seen[r['start']],'H01 event')
        tr=x['training'];jobs.append([tr['row']['job_id'],tr['age_s'],x['overlap_s']])
    eq(jobs,[['C1',108076,1],['C2',0,2]],'REG-03/C')
    report(cases,'REG-03/C',source='audit/core/change3.json',sha256=sha(core/'change3.json'),run_id=z['run_id'],jobs=jobs)
    offsets=[t+i for t in (86400,104477,172800,212572) for i in (-1,0,1)]
    checks=read(core/'seconds.json')
    eq([x['offset'] for x in checks],offsets,'C query offsets')
    for x in checks:
        t=x['offset'];j=0 if t<104477 else 1 if t<212572 else 2
        [event]=[row for row in ev if row['start']<=iso(t)<row['end']]
        need(x['seconds']==1 and x['actual_job']=='C'+str(j+1) and x['age_s']==t-(-3600,104477,212572)[j]
             and x['iso']==iso(t) and x['record_start']==event['start'] and x['thermal']==event['thermal_before'],'query '+str(t))
    report(cases,'REG-03/boundaries',source='audit/core/seconds.json',sha256=sha(core/'seconds.json'),
           seconds=[sub(x,'offset actual_job age_s seconds') for x in checks])
    quarters=list(rows(d/'quarter.csv'));matched={}
    for i,ns,gs in [(116,1800,5323),(236,1072,3216)]:
        parts=[r for r in ev if iso(i*900)<=r['start']<iso((i+1)*900)]
        totals=[sum(int(r[j]) for r in parts) for j in ('duration_s','active_node_s','active_gpu_s')]
        eq(totals,[900,ns,gs],'boundary seconds '+str(i))
        eq(totals,[int(quarters[i][j]) for j in ('duration_s','active_node_s','active_gpu_s')],'boundary quarter '+str(i))
        matched[str(i)]=dict(start=quarters[i]['start'],node_s=ns,gpu_s=gs,segments=len(parts))
    report(cases,'REG-03/windows',windows=matched,quarter=sha(d/'quarter.csv'))

def boundary_case(cases,c):
    d=R/c/'compat750';z=read(d/'summary.json');p=A/'biz'/z['scenario_id']
    v=read(p/'verification.json');tot=v['totals'];stamp=read(p/'sealed.json')
    need(v['status']=='PASS' and v['max_integer_difference']==0 and v['seal']==sha(p/'sealed.json') and
         v['business_version']==z['business_version'] and
         read(p/'input.json')['fingerprint']==read(d/'input.json')['fingerprint'],c+' business')
    for name in ('job_placement.csv.gz','input.json','quarter.csv'):eq(sha(p/name),stamp[name],c+' '+name)
    scope=[x for x in rows(p/'job_placement.csv.gz') if x['start']<z['end'] and x['end']>z['start']]
    need(len(scope)=={'A':38930,'B':4863,'D':8}[c],c+' active job count')
    expected={x['job_id']:[x['start'],x['end'],int(x['allocated_gpus'])] for x in scope}
    need(len(expected)==len(scope),c+' duplicate job')
    for name in ('compat750','rated'):
        metered={r['job_id']:[r['start'],r['end'],int(r['N'])] for r in rows(d.with_name(name)/'training.csv.gz')}
        eq(metered,expected,c+' actual metered jobs '+name)
    excluded=list(rows(p/'excluded.csv'))
    need(all(r['job_id'] not in expected and int(r['metered_training_card_s'])==0 for r in excluded),c+' exclusion')
    extra=dict(source=p.relative_to(N).as_posix(),sha256=sha(p/'verification.json'),active=len(scope),
               placements=sha(p/'job_placement.csv.gz'),metered=sha(d/'training.csv.gz'))
    if c=='A':
        q=read(p/'queue.json')['summary']
        ns=[sum(x['start']<z['start'] for x in scope),sum(x['start']==z['start'] for x in scope),
            sum(x['end']>z['end'] for x in scope),sum(x['reason']=='unstarted_year_end' for x in excluded)]
        eq(ns,[14,1,22,147],'A arrivals')
        eq(ns,[tot[k] for k in ['opening_running_jobs','start_exactly_at_origin','closing_running_jobs','unstarted_year_end']],'A official counters')
        need(q['closing_queue']['jobs']==147 and q['closing_running']['jobs']==22 and
             sum(q[k]['remaining_card_s'] for k in ('closing_running','closing_queue'))==828417168,'A outstanding')
        extra.update(opening_running=ns[0],at_origin=ns[1],closing_running=ns[2],closing_queue=ns[3],queue=sha(p/'queue.json'))
    if c=='B':
        leap=count=0
        for row,x in zip(rows(d/'quarter.csv'),rows(p/'quarter.csv'),strict=True):
            need(row['start']==x['start'] and int(row['unused_gpu_s'])==int(x['bare_s'])==3600 and int(x['inactive_s'])==0,'B spare '+row['start'])
            leap+=int(row['start'].startswith('2040-02-29'));count+=1
        need(count==35136 and leap==96 and z['unused_gpu_s']==tot['unused_gpu_s']==4*8784*3600,'B leap day')
        extra.update(spare_per_window=4,leap_quarters=leap,observed_quarters=count)
    if c=='D':
        rejected={x['job_id'] for x in excluded if x['reason']=='rejected'}
        need(len(rejected)==tot['rejected_jobs']==189 and tot['jobs']==read(d/'input.json')['jobs']==727 and z['hours']==72,'D queue')
        extra.update(hours=z['hours'],raw=tot['jobs'],rejected=len(rejected),excluded=sha(p/'excluded.csv'))
    report(cases,'REG-03/'+c,**extra)

def independent(cases):
    core=A/'core'
    cpu=K/'controls/check_cpu.py';partial=K/'controls/check_partial.py'
    module=load_module('cpu_check',cpu)
    sources=[core/'user.json',core/'user_cases.json']
    got=module.validate(*map(read,sources))
    observed=json.loads(log('cpu11',cpu,[ROOT])['stdout'],object_pairs_hook=unique)
    eq(observed,dict(status='PASS',mode='C_compat750_observations',server_kW=got,
                     sha256={p.name:sha(p) for p in sources}),'REG-05/cpu')
    report(cases,'REG-05/cpu',source='logs/cpu11.json',digest=sha(N/'logs/cpu11.json'),output=observed)
    source=A/'partial_windows.json';actual=read(source)
    load_module('partial_check',partial).verify(actual)
    output=json.loads(log('partial11',partial,[ROOT+'/audit/partial_windows.json'])['stdout'],object_pairs_hook=unique)
    eq(output,dict(status='PASS',mode='check_export',input_sha256=sha(source),cases=7,windows=35,components=7),'REG-05/partial')
    report(cases,'REG-05/partial',source='logs/partial11.json',digest=sha(N/'logs/partial11.json'),output=output)
    for name,samples in actual['cases'].items():
        d=A/'site/partial'/name
        eq(samples['refs'],{f:sha(d/f) for f in ('events.json.gz','quarter.csv','hour.csv')},name+' partial receipts')
        raw=list(rows(d/'quarter.csv'))+list(rows(d/'hour.csv'))
        supplied=samples['quarters']+[samples['hour']]
        need(len(raw)==len(supplied)==5,name+' partial length')
        for component in 'server shared it cooling aux loss center'.split():
            key='REG-04/'+name+'.'+component
            measured=[]
            for i,(r,v) in enumerate(zip(raw,supplied)):
                need(r['start']==v['start'] and int(r['duration_s'])==v['duration_s'] and
                     r['missing']==v['missing'] and r['reason']==v['reason'],key+' partial window '+str(i))
                row={}
                for k,label in [(component+'_kWh','complete_kWh'),('known_'+component+'_kWh','known_kWh'),(component+'_valid_s','valid_s')]:
                    x=None if r[k]=='' else float(r[k])
                    need((x is None and v[k] is None) or (x is not None and type(v[k]) in (int,float) and v[k]==x),
                         key+' window '+str(i)+' '+k)
                    row[label]=x
                need((row['complete_kWh'] is None)==(row['valid_s']<v['duration_s']),key+' coverage')
                if name=='thermal_prefix' and component=='center':
                    if i in (0,4):
                        close(row['valid_s'],423.7087326169067,key+' thermal prefix')
                        close(row['known_kWh'],1.6944112460885845,key+' known inlet')
                    else:
                        need(row['valid_s']==0 and 'no_restart_state' in r['reason'],key+' failed thermal state')
                measured.append(dict(start=v['start'],duration_s=v['duration_s'],**row))
            report(cases,key,source='audit/partial_windows.json',sha256=output['input_sha256'],refs=samples['refs'],windows=measured)

def physical(cases,m):
    entry=log('physical11',K/'controls/compare_physical.py');cmd=entry['command']
    need('--one' not in cmd and '--candidate' in cmd and '--base' in cmd,'REG-05/physical CLI')
    observed=json.loads(entry['stdout'],object_pairs_hook=unique)
    need(observed['status']=='PASS' and observed['mode']=='full' and observed['scope']=='physical export only','REG-05/physical mode')
    labels=[r['track'] for r in observed['comparisons']]
    need(len(labels)==len(set(labels))==16 and set(labels)==set(m),'REG-05/physical coverage')
    measured={}
    for r in observed['comparisons']:
        k=r['track'];z=m[k]['summary']
        fields={'summary.json':len(z)-2,**m[k]['header']}
        counts={'summary.json':1,'quarter.csv':z['quarters'],'hour.csv':z['hours']}
        expect={f:dict(fields=n,rows=counts[f],max_nonzero_abs={}) for f,n in fields.items()}
        eq(r['baseline'],expect,k+' physical baseline')
        eq(r['recovery'],expect if k.endswith('_resume') else {},k+' physical recovery')
        measured[k]=counts
    report(cases,'REG-05/physical',source='logs/physical11.json',sha256=sha(N/'logs/physical11.json'),mode='full',
           compared=measured,tracks=len(labels),replays=sum(k.endswith('_resume') for k in labels),max_nonzero_abs={})

def extracted(cases):
    f=A/'delivery/preflight.json';p=read(f)
    need(p['status']=='PASS' and p['records']>0 and p['bytes']>0 and not p['frozen'] and not p['formal'] and
         p['manifest_negative'] is True and p['real_project'] is True and p['recovered'] is True and
         p['live']['exit']==0 and p['live']['elapsed']>0 and p['live']['version'].startswith('3.12.'),'REG-05/extracted preflight')
    for key in ('index','sha256'):
        need(len(p[key])==64 and int(p[key],16)>0,'preflight '+key)
    got=json.loads(p['live']['stdout'].strip().splitlines()[-1],object_pairs_hook=unique)
    eq(got,sub(p,'queried resume'),'preflight actual')
    eq(p['queried'],list('CABD'),'preflight queries')
    ref=A/'state/portable_ref';paused=read(A/'state/portable/checkpoints/450.json')
    q=p['resume']
    need(q['status']=='PASS' and q['run_id']==paused['lock']['id'] and q['from_s']==450 and q['to_s']==3600 and
         q['quarter']==sha(ref/'quarter.csv'),'preflight checkpoint')
    close(q['center'],15.005264378628858,'preflight C')
    report(cases,'REG-05/extracted',source='audit/delivery/preflight.json',digest=sha(f),scope='fresh unpacked preflight, external archive receipt follows',
           **sub(p,'records bytes sha256 index manifest_negative queried resume'))

def evaluate():
    target=A/'plan11/delta.json';lock=read(A/'plan11/lock.json')
    need(sha(target)==lock['files']['audit/plan11/delta.json'],'REG changed plan')
    expected={k for k,v in read(target).items() if k.startswith('REG-') and v['source']=='audit/reg11/check.json'}
    need(len(expected)==115,'REG plan width')
    reference=base.load();cases={};m={}
    for k,spec in base.tracks().items():
        m[k]=record_track(cases,k,spec,reference[k],lock['time_ns'])
    need(len({z['summary']['run_id'] for z in m.values()})==16,'REG-01 run_id collision')
    need(sum(z['summary']['quarters'] for z in m.values())==422208,'REG-01 total quarters')
    pairs(cases,m)
    small(cases)
    for name in 'ABD':boundary_case(cases,name)
    independent(cases)
    physical(cases,m)
    extracted(cases)
    need(set(cases)==expected,'REG case mismatch '+str(sorted(set(cases)^expected)))
    return dict(status='PASS',cases=cases)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--record',action='store_true')
    write=ap.parse_args().record
    if not __debug__:raise RuntimeError('No optimized interpreter for verification')
    try:
        result=evaluate()
    except Exception as e:
        if write:
            OUTPUT.parent.mkdir(parents=True,exist_ok=True)
            stable111.save_text(OUTPUT,json.dumps(dict(status='FAIL',cases={},error=type(e).__name__)),encoding='utf8')
        raise
    if write:
        tmp=OUTPUT.with_suffix('.json.tmp')
        stable111.save_text(tmp,json.dumps(result,ensure_ascii=False,allow_nan=False,indent=1),encoding='utf8')
        tmp.replace(OUTPUT)
    old=read(OUTPUT)
    need(old.get('status')=='PASS' and set(old)=={'status','cases'} and set(old['cases'])==set(result['cases']),'REG receipt structure')
    for key,v in result['cases'].items():eq(old['cases'][key],v,'stale REG receipt '+key)
    print('PASS',len(result['cases']),'REG cases, 16 tracks and 422208 quarter-hours including paired replays')
if __name__=='__main__':main()

