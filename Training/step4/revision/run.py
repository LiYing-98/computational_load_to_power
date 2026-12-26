"""Revision entry point. Launch from Training/step4/revision. Writes only fresh output."""
import sys,os,time,subprocess,datetime,collections,json,argparse,csv
from pathlib import Path
V=Path(__file__).resolve().parent
sys.path.insert(0,str(V/'src'))
from preflight import sha,save,rows,dump
R=V.parents[2]
tasks=['r01','r02','r03','r04','r05']
def combine(o):
    for name,prefix,ids in [('rechecks','audit',tasks),('isolation','audit',tasks[1:4]),('comparisons','results',tasks[1:4])]:
        L=[]
        for t in ids:
            A=rows(o/prefix/(t+'_'+name+'.csv'))
            if L:assert set(A[0])==set(L[0]),(t,name,set(A[0])^set(L[0]))
            L+=A
        if name=='rechecks':
            assert len({z['check_id'] for z in L})==len(L) and all(z['result']=='PASS' for z in L)
            print('revision tests',dict(collections.Counter(z['task'] for z in L)))
        if name=='isolation':assert all(z['original_digest']==z['masked_digest'] and z['same_output']=='1' for z in L)
        save(o/prefix/(name+'.csv'),L)
def artifacts(o):
    for sub in ['audit','figures','results','plans','registry']:
        for p in sorted((o/sub).rglob('*')):
            if not p.is_file() or p.suffix=='.md':continue
            if sub=='audit' and not (p.name.startswith(('r01_','r02_','r03_','r04_','r05_')) or p.name in ['isolation.csv','rechecks.csv','group_audit.csv','preflight_local.json','preflight_public.json','inputs.csv','historical_review.txt','kit_examples.txt']):continue
            if p.name in ['index.csv','decisions.csv','changes.csv'] and p.parent==o/sub:continue
            yield p.relative_to(o)
def compare(o):
    A=set(artifacts(V));B=set(artifacts(o));L=[]
    for p in sorted(A|B):
        x=sha(V/p) if p in A else '';y=sha(o/p) if p in B else ''
        L.append(dict(path=p.as_posix(),formal_sha256=x,replay_sha256=y,match=x==y))
    save(o/'audit/byte_compare.csv',L)
    bad=[z['path'] for z in L if not z['match']]
    print('byte comparison',len(L),'differences',len(bad),bad[:15],flush=True)
    assert not bad
def verify(o):
    m=V/'reproducibility/outputs.csv'
    assert m.is_file()
    expected={z['path']:z for z in rows(m)}
    actual={p.relative_to(V).as_posix() for p in V.rglob('*') if p.is_file() and p!=m and p.relative_to(V).parts[0] not in ('.runtime','__pycache__') and '__pycache__' not in p.parts}
    assert actual==set(expected),list(actual^set(expected))[:6]
    for name,z in expected.items():assert sha(V/name)==z['sha256'],name
    for z in rows(V/'audit/inputs.csv'):assert sha(R.parent/z['project_path'])==z['sha256'],z['project_path']
    for z in rows(V/'audit/rechecks.csv'):assert z['result']=='PASS'
    for z in rows(V/'audit/acceptance.csv'):assert z['status']=='PASS'
    print('PASS',len(expected),'files + manifest,',len(rows(V/'audit/inputs.csv')),'protected inputs,',len(rows(V/'audit/rechecks.csv')),'new checks')
def main():
    if not __debug__:raise RuntimeError('Assertions required. Do not use -O')
    os.chdir(V)
    P=argparse.ArgumentParser(description=__doc__)
    P.add_argument('action',choices=['preflight','all','verify','independent','compare']+tasks)
    P.add_argument('--out',type=Path);a=P.parse_args()
    if a.action=='verify':verify(V);return
    out=(a.out or Path('.runtime')/(a.action+'_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))).resolve()
    if (V/'.runtime').resolve() not in out.parents:raise ValueError('Choose a fresh directory below revision/.runtime/')
    if a.action=='compare':compare(out);return
    if out.exists() and any(out.iterdir()):raise FileExistsError('Output must be empty')
    out.mkdir(parents=True,exist_ok=True);(out/'audit').mkdir(exist_ok=True)
    print('output',out.relative_to(V),flush=True)
    logger=[]
    env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MPLCONFIGDIR=str(out/'.runtime/mpl'),GIT_OPTIONAL_LOCKS='0')
    def run(file,*extra):
        cmd=[sys.executable,'-B',file,'--repo','../../..','--out',str(out.relative_to(V)),*extra]
        start=datetime.datetime.now().astimezone().isoformat();t=time.monotonic()
        print('START',file,*extra,flush=True)
        r=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        text=r.stdout.decode('utf-8','replace').replace(str(V),'[revision]').replace(str(R),'[repo]').replace(str(R.parent),'[project]')
        if r.returncode:print(text[-1400:])
        logger.append(dict(command='python '+' '.join(cmd[1:]),started=start,elapsed_s=round(time.monotonic()-t,3),exit_code=r.returncode,
            stdout_tail=text.strip()[-320:] if not r.returncode else 'FAILED'))
        dump(out/'audit/commands.json',logger)
        r.check_returncode();print('PASS',file,logger[-1]['elapsed_s'],flush=True)
    run('src/preflight.py')
    if a.action=='preflight':return
    for t in tasks if a.action in ('all','independent') else [a.action]:
        if t=='r05' and a.action=='r05':
            import shutil
            for p in ['results/r03/scores.csv','results/r02_jobs.csv']:
                (out/p).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(V/p,out/p)
        if a.action=='independent':
            if t=='r01':
                import shutil
                for sub in ['results','plans','registry','audit','figures']:shutil.copytree(V/sub,out/sub,dirs_exist_ok=True)
        else:run('src/'+t+'.py')
        run('tests/'+('r01_check' if t=='r01' else t)+'.py')
    run('src/preflight.py','--end')
    if a.action in ['all','independent']:
        combine(out)
        if a.action=='all':compare(out)
        else:
            for f in tasks:assert sha(out/'audit'/(f+'_rechecks.csv'))==sha(V/'audit'/(f+'_rechecks.csv'))
if __name__=='__main__':main()
