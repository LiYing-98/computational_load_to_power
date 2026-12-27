"""Recompute derived tables, examples, plots and independent receipts outside the delivery.
A new working directory is required. Never writes to the reference tree.
"""
from pathlib import Path
import argparse,hashlib,os,shutil,sys,json,subprocess
def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('new',type=Path,help='nonexistent directory outside the repository')
    parser.add_argument('--repo',type=Path,help='optional root of the pinned local working tree')
    parser.add_argument('--raw',action='store_true',help='also open the original sensor and scheduler files')
    parser.add_argument('--no-images',action='store_true',help='skip 12 PNGs if Matplotlib and CJK fonts are not installed')
    parser.add_argument('--second',type=Path,help='alternate Python 3.12 for replay')
    opt=parser.parse_args()
    if sys.version_info[:2]!=(3,12) or not __debug__:parser.error('Use Python 3.12 without optimisation')
    ref=Path(__file__).resolve().parents[1];base=opt.new.resolve()
    repo=opt.repo.resolve()if opt.repo else None
    if opt.raw and not repo:parser.error('--raw needs --repo')
    if base.exists() or any(base.is_relative_to(d) for d in (ref,repo) if d):parser.error('use a new external folder')
    base.mkdir(parents=True);dest=base/'rebuild';boxes=base/'from_empty';boxes.mkdir()
    for folder in ['tests','figures','results','examples','audit','reproducibility']:
        (dest/folder).mkdir(parents=True)
    for folder in ('src','prototype'):
        shutil.copytree(ref/folder,dest/folder,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    def keep(group,names):
        for name in names.split():shutil.copyfile(ref/group/name,dest/group/name)
    keep('audit','controls.csv pins.csv sr670.csv titan.csv bouza.csv sources.csv module_points.csv NOTICE.md notice_check.csv leads.csv queries.csv')
    keep('reproducibility','before.json fixed_before.json')
    keep('tests','gate.json')
    if repo is None:
        keep('audit','bindings.csv measured_paper.csv hardware_prior.csv prior47.csv psu_input.csv quarter.csv host_q.csv history_jobs.csv raw_prior.csv prior_runs.csv prior_profiles.csv prior_energy.csv ref_K.csv old_plans.csv old_requests.json old_paths.csv psu_cases.csv g_table.csv c_table.csv rail_input.csv')
        keep('results','frozen.csv rails.csv')
    if not opt.raw:
        keep('audit','raw_channels.csv raw_jobs.csv coincidence.csv coincidence_mask.csv')
        keep('figures','raw10.csv')
        keep('tests','raw.json raw_host_check.csv clock.csv')
    inputs={p.relative_to(dest).as_posix() for p in dest.rglob('*') if p.is_file()}
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',MPLCONFIGDIR=str(base/'mpl'))
    env.pop('PYTHONOPTIMIZE',None)
    steps=[]
    def execute(name,*args,py=None):
        print('Running',name,flush=True)
        result=subprocess.run([str(py or sys.executable),'-B',str(dest/'src'/f'{name}.py'),*map(str,args)],cwd=boxes,env=env,capture_output=True)
        with (base/(name+'.txt')).open('xb')as log:log.write(result.stdout+result.stderr)
        if result.returncode:
            print((result.stdout+result.stderr)[-2000:].decode('utf-8','replace'));result.check_returncode()
        steps.append(dict(name=name,exit=result.returncode,stderr_bytes=len(result.stderr)))
    if repo:
        execute('bind','--repo',repo);execute('legacy',repo);execute('extract_controls',repo)
    if opt.raw:execute('raw_audit','--repo',repo,'--out',dest)
    if not opt.no_images:execute('observe')
    if opt.raw:execute('align',repo);execute('verify_clock',repo,'--write')
    for item in ('evidence','parts','capacity','sensitivity'):execute(item)
    execute('examples',boxes)
    execute('replay',boxes,'--write',py=opt.second.resolve() if opt.second else None)
    if not opt.no_images:execute('plates');execute('decisions')
    execute('independent','--write')
    execute('stability');execute('verify_stability','--write')
    table={p.relative_to(dest).as_posix():digest(p) for p in sorted(dest.rglob('*')) if p.is_file() and p.relative_to(dest).as_posix() not in inputs}
    expected={p.relative_to(ref).as_posix() for k in ('results','examples','figures') for p in (ref/k).rglob('*') if p.is_file()
              and p.relative_to(ref).as_posix() not in inputs and not (k=='figures' and p.name=='index.csv')}
    if opt.no_images:expected={k for k in expected if not k.endswith('.png')}
    absent=sorted(expected-table.keys())
    delta=[k for k,h in table.items() if not(ref/k).is_file() or digest(ref/k)!=h]
    res=dict(raw=opt.raw,repo=bool(repo),plots=not opt.no_images,second_interpreter=bool(opt.second),steps=steps,
             copied_inputs=len(inputs),new_outputs=len(table),identical=len(table)-len(delta),changed=delta,missing=absent,outputs=table)
    with (base/'compare.json').open('x',encoding='utf8')as out:json.dump(res,out,ensure_ascii=False,indent=2)
    print({k:v for k,v in res.items() if k not in ('steps','outputs')})
    if absent or delta:raise SystemExit(1)
if __name__=='__main__':main()
