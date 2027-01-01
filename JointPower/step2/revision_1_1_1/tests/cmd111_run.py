"""Actual CMD negative controls. Use the project interpreter with --legal, stdlib for the suite."""
import sys,os,time,shutil,subprocess,tempfile,concurrent.futures,platform
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cmd111_mutations import *
from stable111 import atomic
S=N/'audit/cmd111';T=L/'cmd111'
def put(path,x):
    if path.exists() and path.read_bytes()!=encode(x):
        prior=N/'logs/history/cmd111'/str(time.time_ns())/path.name
        atomic(prior,path.read_bytes())
    atomic(path,encode(x))
def legal():
    import runner
    argv=[v.replace(PRE,N.as_posix()) for v in plan()['legal']]
    runner.call('cmd111_legal',N/'run.py',*argv)
def ignore(folder,names):
    p=Path(folder)
    if p==N:return ['local','manifest.json','acceptance111.json','acceptance_matrix111.csv']
    if p in (N/'logs',N/'audit'):return ['cmd111','history']
    if p==N/'review':return [v for v in names if v.endswith('.zip') or '.zip.' in v]
    return ['__pycache__','.git']
def separate_copy(original,dest):
    # For unchanged files only, use hard links to the independent scratch template, never to NEW.
    try:return os.link(original,dest)
    except OSError:return shutil.copyfile(original,dest)
def trial(work,seq,key,path,args):
    start=time.time_ns()
    cmd=[sys.executable,*ISO[1:],path,*args]
    proc=subprocess.Popen(cmd,cwd=work,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    out,err=proc.communicate(timeout=600)
    end=time.time_ns()
    def redact(b):
        s=b.decode('utf8')
        for root,token in [(work,'COPY'),(N,'NEW'),(N.parents[2],'ROOT'),(Path(sys.executable).parents[1],'VENV'),(Path.home(),'HOME')]:
            for v in [str(root).replace('\\','\\\\'),str(root),root.as_posix()]:s=s.replace(v,token)
        return s
    return dict(label=key,seq=seq,pid=proc.pid,launcher_pid=os.getpid(),cwd=work.relative_to(N).as_posix(),
                command=['python',*cmd[1:]],script_sha256=sha(work/path),interpreter_sha256=sha(Path(sys.executable)),
                version=platform.python_version(),start_ns=start,end_ns=end,exit=proc.returncode,stdout=redact(out),stderr=redact(err))
def group(root,script,mode):
    t=plan()
    base=root/'base';key=script+'_'+mode
    work=root/key
    shutil.copytree(base,work,copy_function=separate_copy)
    record=mode=='first'
    scope=list(t['strip_only'])+['audit/gate11.json','audit/core/check.json']
    # Even stale controls use distinct materialized copies of all mutable files.
    raw={f:(base/f).read_bytes() for f in scope}
    for f,data in raw.items():atomic(work/f,data)
    def status():
        return {f:sha(work/f) if (work/f).exists() else None for f in scope}
    original=status()
    dest=T/(key+'.json')
    script_name='tests/'+script+'.py'
    logbook=dict(key=key,plan=LOCK,implementation=implementation(),pristine=original,calls=[])
    def invoke(label,spec=None):
        need(status()==original,'not restored before '+label)
        absent=t['strip_only'] if record else []
        for f in absent:(work/f).unlink()
        obs={'before':status(),'changes':{}}
        if spec is not None:
            for f,b in change(spec).items():
                p=work/f
                pristine=sha(base/f)
                need(sha(p)==pristine and hexbytes(b)!=pristine,f+' wrong mutation target')
                atomic(p,b)
                obs['changes'][f]=[pristine,sha(p)]
        try:
            entry=trial(work,len(logbook['calls']),label,script_name,['--record'] if record else [])
            obs.update(entry);obs['after']=status()
            logbook['calls'].append(obs)
            if spec is None:
                need(entry['exit']==0 and entry['stdout'].strip(),key+' clean failed '+entry['stderr'][-1100:])
            else:
                obs['rejection']=diagnosis(label,spec,entry['exit'],entry['stderr'])
                if record:
                    need(not (work/'acceptance.json').exists() and not (work/'audit/gate11.json').exists(),key+' stale PASS')
                    if script=='corecheck':need(not (work/'audit/core/check.json').exists(),key+' retained stale core')
                else:need(obs['after']==original,key+' mutated in read-only mode')
        finally:
            for f,(_,altered) in obs['changes'].items():
                p=work/f
                need(sha(p)==altered,'tester rewrote injected evidence')
                atomic(p,(base/f).read_bytes())
            obs['restored']={f:sha(work/f) for f in obs['changes']}
            for f,digest in status().items():
                if digest!=original[f]:atomic(work/f,raw[f])
            obs['restored_summaries']=status()
            need(obs['restored_summaries']==original,key+' incomplete restoration')
            if spec is not None and 'rejection' in obs:
                # Only 23 primary logs are rechecked in this per-mutation quick re-read.
                # Full production entry runs both before and after every series.
                obs['recheck']=trial(work,obs['seq'],label,'tests/cmd111_primary.py',[])
                need(obs['recheck']['exit']==0 and obs['recheck']['stdout'].strip()=='primary CMD verified',key+' bad repair '+label)
    try:
        invoke('clean')
        for i,(label,spec) in enumerate(t['changes'].items()):
            invoke(label,spec)
            if not (i+1)%12:print(key,i+1,'semantic rejections',flush=True)
        invoke('restored')
    except BaseException:
        put(N/'logs/history/cmd111'/str(time.time_ns())/(key+'.failed.json'),logbook)
        raise
    put(dest,logbook)
    print(key,'checked and restored',len(logbook['calls']),flush=True)
    return key
def main():
    import cmd111_check
    check_cmd()
    cmd111_check.positive()
    t=plan()
    print('Input gate passed; preparing independent non-linked scratch template',flush=True)
    initial=implementation()
    where=N/'local';where.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='cmd_'+str(time.time_ns())+'_',dir=where) as d:
        root=Path(d)
        shutil.copytree(N,root/'base',ignore=ignore,copy_function=shutil.copyfile)
        schedule=[(script,mode) for script in reversed(t['paths']) for mode in t['modes']]
        with concurrent.futures.ThreadPoolExecutor(max_workers=int(os.environ.get('JP_CMD_WORKERS','4'))) as pool:
            fs=[pool.submit(group,root,*x) for x in schedule]
            for f in concurrent.futures.as_completed(fs):f.result()
    need(initial==implementation(),'checker implementation drift during experiment')
    cmd111_check.verify(record=True)
if __name__=='__main__':
    if not __debug__:raise ValueError('assertions required')
    if sys.argv[1:]==['--legal']:legal()
    elif not sys.argv[1:]:main()
    else:raise ValueError('unexpected options')

