"""Recreate the research outputs from a prepared workspace in a new empty directory."""
from rvlib import *
p=argparse.ArgumentParser()
for k in ['work','kit','out']:p.add_argument('--'+k,required=True,type=Path)
p.add_argument('--repo',type=Path);p.add_argument('--acceptance',action='store_true')
p.add_argument('--compare',action='store_true')
a=p.parse_args()
w,k,o=[t.resolve()for t in (a.work,a.kit,a.out)]
if not __debug__ or o.exists()or any(o.is_relative_to(t) for t in (ROOT,w,k)):raise ValueError('New independent output is required')
for t in rows(ROOT/'audit/base_index.csv'):assert sha(w/'base'/t['path'])==t['sha256']
for t in rows(ROOT/'audit/upstream_index.csv'):assert sha(w/'fixed'/t['path'])==t['sha256']
for line in (ROOT/'audit/kit.sha256').read_text(encoding='utf-8-sig').splitlines():
    h,path=line.split('  ',1);assert sha(k/path)==h,path
o.mkdir(parents=True);product=o/'product'
env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',MPLCONFIGDIR=str(o/'mpl'))
def run(script,*args):
    print('run',script.name,flush=True)
    subprocess.run([sys.executable,'-B',script,*args],check=True,cwd=o,env=env)
run(ROOT/'src/build_engine.py','--base',w/'base','--out',o/'runtime')
entry=o/'runtime/prototype/run.py'
for name in ['units','budget','history','cross','reconcile','redraw','exercise']:
    argv=['--work',w,'--out',product]
    if name not in ['history','redraw']:
        argv+=['--kit',k,'--entry',entry]
        if a.repo:argv+=['--repo',a.repo.resolve()]
    run(ROOT/'src'/(name+'.py'),*argv)
run(k/'tools/check_history.py','--file',product/'audit/landmarks.csv','--out',o/'history')
if a.compare:
    diff=[]
    for d in [product,o/'runtime']:
        for file in sorted(d.rglob('*')):
            if not file.is_file():continue
            rel=file.relative_to(d).as_posix()
            if rel=='runtime_files.csv':rel='audit/'+rel
            origin=ROOT/rel
            diff.append(dict(path=rel,replay_sha=sha(file),same_bytes=origin.is_file()and sha(origin)==sha(file)))
    save(o/'comparison.csv',diff)
    print('Compared',len(diff),'files, differences',[i['path']for i in diff if not i['same_bytes']],flush=True)
if a.acceptance:
    run(k/'tools/check_alert.py','--entry',w/'base/prototype/run.py','--out',o/'old_alert','--baseline')
    run(k/'tools/check_alert.py','--entry',entry,'--out',o/'alerts')
    run(k/'tools/check_gpu.py','--entry',entry,'--out',o/'gpu')
    run(k/'tools/regress.py','--work',w,'--entry',entry,'--out',o/'regression','--annual')
    run(ROOT/'src/collect.py','--source',o,'--out',o/'receipts')
if a.compare and not all(i['same_bytes'] for i in diff):raise ValueError('See comparison.csv for numerical, metadata or rendering differences')
