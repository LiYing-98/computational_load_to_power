"""Fresh full-weight recomputation. Original delivered runs are read for comparison only after sealing."""
import sys,os,subprocess,json,csv,time,hashlib,gzip,concurrent.futures
from pathlib import Path
N=Path(__file__).resolve().parents[1];R=N.parents[2]
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=1),'utf8')
def invoke(d,label,script,args,offline=False):
    cmd=[sys.executable,*(['-I','-S'] if offline else []),'-B','-X','utf8',str(script),*map(str,args)]
    t=time.perf_counter();x=subprocess.run(cmd,cwd=N,capture_output=True,encoding='utf8')
    save(d/(label+'.json'),dict(exit=x.returncode,elapsed_s=time.perf_counter()-t,command=cmd[1:],stdout=x.stdout,stderr=x.stderr))
    if x.returncode:raise RuntimeError(label+' '+x.stderr[-600:])
def track(job):
    d,c,k,h,n,stop,stress=job
    log=d/'logs'/c/k;log.mkdir(parents=True)
    out=d/'results'/c/k
    cfg=c+('_rated' if k.startswith('rated') else '')
    args=['--config',cfg,'--run',k,'--out',out,'--hours',h,'--cache',d/'cache'/c]
    if stress:args+=['--stress',stress]
    if n:args+=['--cuts',*n]
    last=0
    for i,v in enumerate((n if stop else [])+[None]):
        command=['resume','--checkpoint',out/'checkpoints'/f'{last}.json'] if last else ['simulate']
        invoke(log,str(i),N/'run.py',command+args+(['--stop',v] if v else []));last=v
    seal=read(out/'seal.json');expected=N/'results'/c/k
    assert sha(out/'seal.json')==read(out/'complete.json')['seal']
    for key in ['quarter.csv','hour.csv','day.csv','month.csv','segments.csv.gz','training.json']:
        if sha(out/key)!=seal[key] or sha(expected/key)!=seal[key]:raise RuntimeError('first differing file '+c+'/'+k+'/'+key)
    print('matched',c,k,flush=True)
def main():
    d=N/'local'/('rebuild_'+str(time.time_ns()));d.mkdir(parents=True)
    tasks=[]
    for c,h in [('C',72),('D',72),('B',8784),('A',8760)]:
        cuts={'B':[5097600,5184000],'A':[15724800]}.get(c,[])
        template=['compat750','rated']+(['compat750_resume','rated_resume','stress_low750','stress_high750'] if cuts else [])
        jobs=[(d,c,k,h,cuts,k.endswith('_resume'),k.split('_')[1][:-3] if k.startswith('stress_') else None) for k in template]
        track(jobs[0])
        with concurrent.futures.ThreadPoolExecutor(max_workers=int(os.environ.get('JP_WORKERS','2'))) as pool:list(pool.map(track,jobs[1:]))
    invoke(d,'independent',N/'JointPower_step2_revision_执行包/controls/check_runs.py',['--original',N.parent,'--runs',d/'results'],True)
    invoke(d,'reference',N/'JointPower_step2_revision_1_1_执行包/controls/compare_physical.py',['--base',N.parent/'revision','--candidate',d],True)
    print('PASS',d)
if __name__=='__main__':main()
