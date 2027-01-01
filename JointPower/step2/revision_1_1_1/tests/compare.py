"""Standard-library reconstruction of checkpoint/time boundaries and physical equality."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
import sys,hashlib,json,gzip,csv,importlib.util
from itertools import zip_longest
N=Path(__file__).resolve().parents[1];A=N/'audit';K=N/'JointPower_step2_revision_执行包'
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def zipped(p):
    with gzip.open(p,'rb') as f:return json.load(f)
def need(v,m):
    if not v:raise ValueError(str(m))
spec=importlib.util.spec_from_file_location('independent_audit',K/'prior/energy/checkpoint_audit.py')
checker=importlib.util.module_from_spec(spec)
# The unchanged prior audit reads its CLI base at import, even when only audit(d) is used.
original_argv=sys.argv
try:
    sys.argv=[str(spec.origin),str(N)]
    spec.loader.exec_module(checker)
finally:
    sys.argv=original_argv
def except_keys(obj,*keys):return {k:v for k,v in obj.items() if k not in keys}
def same_segment(d1,d2):
    for f in ('segments.csv.gz','training.csv.gz','inference.csv.gz','weather.csv.gz','deployments.json.gz','selection.json.gz'):
        with gzip.open(d1/f,'rb') as left,gzip.open(d2/f,'rb') as right:
            i=0
            while True:
                x,y=left.read(65536),right.read(65536)
                if x!=y:raise ValueError(f'{f} difference from byte {i+next(j for j,pair in enumerate(zip_longest(x,y)) if pair[0]!=pair[1])}')
                if not x:break
                i+=len(x)
    for f in ('quarter.csv','hour.csv','day.csv','month.csv','training.json'):
        need(sha(d1/f)==sha(d2/f),f)
    a,b=(read(d/'summary.json') for d in (d1,d2))
    need(a['run_id']!=b['run_id'] and except_keys(a,'run','run_id')==except_keys(b,'run','run_id'),'identity or summary')
    cp=[]
    for p in sorted((d1/'checkpoints').glob('*.json'),key=lambda p:int(p.stem)):
        x=read(p);y=read(d2/'checkpoints'/p.name)
        for k in ['cursor','time','thermal','running','counts','quarter','hour','sums']:need(x[k]==y[k],(p.name,k))
        need(except_keys(x['lock'],'id','run')==except_keys(y['lock'],'id','run'),'configuration divergence')
        cp.append([x['cursor'],x['thermal']['phase_us'],len(x['running']),x['quarter'].get('duration_s',0)])
    need(cp and len(cp)==len(list((d2/'checkpoints').glob('*.json'))),'different checkpoint count')
    return dict(pair=d2.relative_to(N).as_posix(),compared_checkpoints=cp,max_error=0,first_difference=None,match='byte-identical physical events and window files, identical partial integrals, slots, ages, controller and thermal state')
def verify_one(d):
    label='_'.join(d.relative_to(N).parts[-3:])
    if d.parent.name=='C' and d.parent.parent.name=='state':label='state_C_'+d.name
    runs=read(A/'processes'/(label+'.json'))
    need(runs['seal']==sha(d/'seal.json') and runs['receipt']==sha(d/'complete.json'),'process trace digest')
    ps=runs['processes'];expected=read(d/'binding.json')['lock']
    times=[0]+(expected['cuts'] if d.name.endswith('_resume') else [])
    need([p['start'] for p in ps]==times,'restart sequence')
    need([p['end'] for p in ps]==times[1:]+[expected['end']],'restart gaps')
    for p in ps:
        log=N/'logs'/(p['log']+'.json')
        need(p['sha256']==sha(log) and not p['exit'] and read(log)['exit']==0,'command exit')
        need(('resume' if p['start'] else 'simulate') in read(log)['command'],'entry point')
        need(p['worker_pid']==read(d/('timing_'+str(p['start'])+'.json'))['pid'],'worker pid')
        need(p['checkpoint']==sha(d/'checkpoints'/(str(p['end'])+'.json')),'checkpoint hash')
        need(p['first']['start']==p['start_iso'] and p['run_id']==expected['id'],'first event')
    need(len({p['worker_pid'] for p in ps})==len(ps),'process reused')
    report=checker.audit(d)
    return dict(report,workers=[p['worker_pid'] for p in ps],starts=times,identity=expected['id'])
def state():
    base=A/'state/C/irregular'
    cp=read(base/'checkpoints/104476.json')
    need(cp['running']['C1'][1]==108076 and cp['thermal']['phase_us']==1000000 and cp['quarter']['duration_s']==cp['hour']['duration_s']==76,'interior age and phase')
    with (N/'results/C/compat750/quarter.csv').open() as f:q=list(csv.DictReader(f))
    for i,ns,gs in [(116,1800,5323),(236,1072,3216)]:
        need(int(q[i]['active_node_s'])==ns and int(q[i]['active_gpu_s'])==gs,'cross-window '+str(i))
    multi=read(A/'cross/restarts.json')
    direct=zipped(A/'cross/irregular/continuous.json.gz')['segments']
    with gzip.open(base.with_name('step1align')/'segments.csv.gz','rt') as f:
        physical=list(csv.DictReader(f))
    need(len(physical)==multi['irregular']['matched']==len(direct),'event count')
    peak=0
    for x,y in zip(physical,direct):
        need(x['start']==y['start'] and x['end']==y['end'] and json.loads(x['thermal_after'])==y['facility']['next_state'],'unaccelerated physics')
        peak=max(peak,abs(float(x['center_kW'])-y['power_kW']['center']))
    need(peak<1e-6,'direct endpoint')
    return dict(status='PASS',matched=[same_segment(base,base.with_name('irregular_resume'))],events=len(physical),step1_direct_kW_max=peak,
        public_runs={k:v['matched'] for k,v in multi.items()},resume=[verify_one(d) for d in (base,base.with_name('irregular_resume'))],
        interior=dict(age=108076,window_s=76,phase_us=cp['thermal']['phase_us']),windows=[q[116],q[236]])
def main():
    if '--state' in sys.argv:result=state();out=A/'state/proof.json'
    else:
        checks={};pairs=[]
        with (K/'reference/tracks.csv').open(encoding='utf-8-sig') as f:
            for x in csv.DictReader(f):
                k=x['case']+'/'+x['track'];d=N/'results'/k
                checks[k]=verify_one(d)
                if d.name.endswith('_resume'):pairs.append(same_segment(d.with_name(d.name.removesuffix('_resume')),d))
        need(len({x['identity'] for x in checks.values()})==len(checks)==16 and len(pairs)==4,'identity count')
        result=dict(status='PASS',checks=checks,matched=pairs);out=A/'restart.json'
    if '--record' in sys.argv:stable111.save_text(out,json.dumps(result,indent=1,ensure_ascii=False),'utf8')
    else:need(read(out)==result,'comparison receipt')
    print(out.name,len(result['matched']),'PASS')
if __name__=='__main__':main()
