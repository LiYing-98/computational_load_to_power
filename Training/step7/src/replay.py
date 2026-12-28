"""Isolated reconstruction and byte comparison. No input tree or delivery writes."""
from study import *
import subprocess,shutil
q=argparse.ArgumentParser()
q.add_argument('--training',type=Path,required=True)
q.add_argument('--out',type=Path,required=True)
q.add_argument('--annual',action='store_true')
p=q.parse_args();base=p.training.resolve();out=p.out.resolve();src=Path(__file__).resolve().parent;root=src.parent
assert __debug__ and not out.is_relative_to(base.parent) and not out.is_relative_to(root)
index=rows(root/'audit/input_index.csv')
assert base.name=='Training' and len(index)==97 and all(sha(base.parent/i['path'])==i['sha256'] for i in index)
out.mkdir(parents=True);work=out/'recreated';(work/'figures').mkdir(parents=True)
def call(name,*a):
    print(name,flush=True)
    subprocess.run([sys.executable,'-B',src/(name+'.py'),*a],check=True,cwd=out)
def new(name):
    call(name,'--training',base,'--out',work)
def history(name):
    call(name,'--base',base,'--out',work)
new('intake');new('observe');new('fold_lock');history('hist_lock')
call('independent','--training',base,'--audit',work/'audit','--out',out/'independent')
for h in (out/'independent').glob('*.csv'):shutil.copyfile(h,work/'audit'/h.name)
for n in ('hist_replay','hist_figures','hist_scores'):history(n)
call('compare',work)
for n in ('capacity','rails_check','hosts','scenarios'):new(n)
call('evidence_plots',work)
call('engine_prepare','--training',base,'--out',out/'build')
call('cal_inputs','--out',work/'examples/calendar')
if p.annual:
    call('cal_run','--examples',work/'examples/calendar','--entry',root/'prototype/run.py','--out',out/'runs')
    call('cal_reference','--examples',work/'examples/calendar','--fixed',base,'--runs',out/'runs','--out',out/'calendar_proof')
    for h in (out/'calendar_proof').iterdir():shutil.copyfile(h,work/'tests'/h.name)
checks=[]
for d in (work,out/'build'):
    for z in sorted(d.rglob('*')):
        if not z.is_file():continue
        name=z.relative_to(d);orig=root/name
        checks.append(dict(path=name.as_posix(),sha256=sha(z),identical=orig.is_file()and sha(orig)==sha(z)))
if p.annual:
    import gzip
    for z in sorted((root/'results/cal_annual').glob('*.gz')):
        case,suffix=z.name[:-7].rsplit('_',1)
        w=out/'runs'/case/(suffix+'.csv')
        checks.append(dict(path=z.relative_to(root).as_posix()+' [content]',sha256=sha(w),identical=hashlib.sha256(gzip.decompress(z.read_bytes())).hexdigest()==sha(w)))
save(out/'reproduced.csv',checks)
bad=[r['path']for r in checks if not r['identical']]
print(len(checks),'comparisons, differences',bad)
assert not bad
