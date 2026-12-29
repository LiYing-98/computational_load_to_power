"""Fresh full acceptance. Reports the stages that failed and continues independent checks."""
import argparse, os, time, sys, subprocess, json, traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inventory import N,ROOT,J,js,write,sha,snap,local
from provenance import establish
from run_case import fresh
from make_cases import build

def verify(dest,strict=False):
    if not __debug__:raise RuntimeError('Assertions must be enabled')
    root=fresh(dest)
    root.mkdir(parents=True)
    ev=root/'evidence'
    runs=root/'results'
    cases=root/'cases'
    print('Verification',root,flush=True)
    log={}
    def record(key,fn,*args):
        start=time.perf_counter()
        detail={'command':fn.__name__+' '+str(args),'exit_code':0}
        try:
            value=fn(*args)
            if value:detail.update(value)
        except Exception:
            detail.update(exit_code=1,stderr=traceback.format_exc())
        detail['elapsed_s']=time.perf_counter()-start
        write(ev/'commands'/(key+'.json'),detail)
        log[key]=detail['exit_code']
        print(key,detail['exit_code'],round(detail['elapsed_s'],2),flush=True)
    def execute(*args):
        cmd=[sys.executable,'-B','-X','utf8',*map(str,args)]
        p=subprocess.run(cmd,cwd=ROOT,capture_output=True,encoding='utf-8',errors='replace')
        return dict(command=cmd,exit_code=p.returncode,stdout=p.stdout,stderr=p.stderr)
    def launch(key,*args):record(key,execute,*args)
    record('initial',snap,ev/'upstream','before')
    record('registry',establish,ev/'upstream')
    record('inputs',build,cases)
    if strict:launch('strict_and_site',N/'legacy_checks.py','--out',ev/'legacy')
    launch('points',N/'probe_suite.py','--out',ev/'probes')
    for batch in ['legacy','new_A','new_B']:
        launch(batch,N/'run_case.py',cases,'--batch','--out',runs/batch,*(['--legacy'] if batch=='legacy' else []))
    launch('entry',N/'tests/check_entry.py','--cases',cases,'--out',ev/'entry')
    launch('independent',N/'independent.py','--runs',runs,'--cases',cases,'--out',ev/'reconciliation')
    launch('single','-m','JointPower.step1.revision_1_1.run_case',J/'cases/mixed','--out',runs/'demo_01')
    launch('branch','-m','JointPower.step1.revision_1_1.run_case',J/'sources/kit/fixtures/mini_2h','--inference-only','--out',runs/'mini_01')
    launch('old_single','-m','JointPower.step1.revision_1_1.run_case',J/'cases/within_day','--legacy','--out',runs/'previous_01')
    if not strict:launch('archived_strict_and_site',N/'legacy_checks.py','--check',N/'evidence/legacy')
    record('final',snap,ev/'upstream','after')
    write(ev/'steps.json',log)
    launch('acceptance',N/'assess.py',root)
    print(root,'PASS' if all(v==0 for v in log.values()) else 'CHECK ERRORS',flush=True)
    return int(any(log.values()))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--strict',action='store_true',help='also run the entire historical replay instead of checking its retained evidence')
    args=p.parse_args()
    raise SystemExit(verify(args.out,args.strict))
