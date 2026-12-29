"""One command for the Workload Step1 research snapshot. No network or power computation."""
import sys
sys.dont_write_bytecode=True
import argparse
import contextlib
import datetime
import json
import os
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory
import time
import traceback
import numpy as np
import pandas as pd
import PIL
from src import common,history,sampling,inference,interface,visual
from tests import boundaries

ROOT=Path(__file__).resolve().parent
AUD=ROOT/'audit'

def cli(cmd,cwd):
    p=subprocess.run(cmd,cwd=cwd,env={**os.environ,'PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1'},
                     stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    print(p.stdout.decode('utf-8',errors='replace').strip(),flush=True)
    if p.returncode:
        raise RuntimeError(f"exit {p.returncode}: {cmd[2]}")

def generated(b,out):
    history.generate(b,out)
    sampling.generate(b,out)
    inference.generate(b,out)

def repeat(b,seed):
    from decimal import Decimal as D
    checks=[]
    with TemporaryDirectory(dir=AUD,prefix='repeat_') as tmp:
        t=Path(tmp)
        generated(b,t)
        for p in sorted((t/'results').rglob('*')):
            if p.is_file():
                rel=p.relative_to(t)
                a=common.sha(ROOT/rel)
                c=common.sha(p)
                checks.append(dict(file=rel.as_posix(),first_sha256=a,second_sha256=c,status='通过' if a==c else '失败'))
        common.save(AUD/'repeatability.csv',checks)
        if not checks or any(r['status']=='失败' for r in checks):
            raise RuntimeError('business file mismatch')
        alt=t/'alternate'
        totals=inference.generate(b,alt,override_seed=seed)
        if common.sha(alt/'results/proposed/week_draws.csv')==common.sha(ROOT/'results/proposed/week_draws.csv'):
            raise ValueError('alternate seed did not change weekly draws')
        altchecks=[]
        for r in totals:
            s=r['scenario']
            folder=alt/'results'/('reference' if s=='web' else 'proposed/'+s)
            rows=common.load(folder/'hourly.csv')
            q=D(0)
            error=D(0)
            nbad=0
            for j,v in enumerate(rows):
                x,y,z=map(D,[v['rho_online_exec'],v['rho_batch_exec'],v['rho_exec']])
                nbad+=int(not (j==int(v['hour_index']) and min(x,y,z)>=0 and z<=1 and abs(x+y-z)<=D('1e-12')))
                error=max(error,abs(q-D(v['queue_start'])))
                q+=D(v['batch_arrivals'])-D(v['batch_expired'])-D(v['batch_served'])
                error=max(error,abs(q-D(v['queue_end'])))
            ok=len(rows)==8760 and not nbad and error<=D('1e-10')
            altchecks.append(dict(seed=seed,scenario=s,hours=len(rows),violations=nbad,queue_max_absolute_error=error,
                queue_limit='1e-10',unit=r['unit'],status='通过' if ok else '失败'))
        common.save(AUD/'other_seed.csv',altchecks)
        if any(r['status']=='失败' for r in altchecks):
            raise ValueError('alternate seed has structural violations')
    print('Repeated business files:',len(checks))

def run(b,cfg):
    now=datetime.datetime.now().astimezone()
    print('Started',now.isoformat(),flush=True)
    common.dump(AUD/'environment.json',dict(executable=sys.executable,python=platform.python_version(),
        platform=platform.platform(),numpy=np.__version__,pandas=pd.__version__,pillow=PIL.__version__,
        bundle=str(b),version=cfg['version'],date=now.isoformat(),run_dir=str(ROOT)))
    if not (ROOT.parents[1]/'Training').is_dir() or cfg['power_calculation']:
        raise ValueError('unexpected workspace or research scope')
    cli([sys.executable,'-B','preflight.py'],b)
    common.source_summary(b,ROOT)
    if common.read_json(b/cfg['experiment'])['version']!=cfg['version']:
        raise ValueError('incompatible experiment')
    failures=[]
    def step(name,fn):
        print('START',name,flush=True)
        before=time.perf_counter()
        try:
            fn()
        except Exception:
            failures.append(name)
            traceback.print_exc()
        print('FAIL' if name in failures else 'PASS',name,round(time.perf_counter()-before,3),'s',flush=True)
    def small():
        checks=boundaries.run(b,ROOT)
        if any(r['status']!='通过' for r in checks):
            raise ValueError('boundary tests failed')
    step('history',lambda:history.generate(b,ROOT))
    step('sampling',lambda:sampling.generate(b,ROOT))
    step('inference',lambda:inference.generate(b,ROOT))
    step('toy and counterexamples',small)
    step('interfaces',lambda:interface.run(b,ROOT))
    step('independent validation',lambda:cli([sys.executable,'-B','tests/check_results.py',str(b),str(ROOT)],ROOT))
    step('sampling validation',lambda:sampling.validate(b,ROOT))
    step('replication',lambda:repeat(b,cfg['second_seed']))
    step('history figures and text',lambda:history.render(b,ROOT))
    step('sampling figures and text',lambda:sampling.render(b,ROOT))
    step('inference figures',lambda:visual.render(ROOT))
    step('snapshot recheck',lambda:cli([sys.executable,'-B','preflight.py'],b))
    groups=[]
    for item in ['acceptance','boundary_tests','sampling_checks','interface/checks','interface/acceptance','repeatability','other_seed']:
        path=AUD/(item+'.csv')
        if not path.exists():
            failures.append(item)
            continue
        rows=common.load(path)
        ok=sum(r['status'] in ('PASS','通过') for r in rows)
        unknown=sum(r['status']=='证据不足' for r in rows)
        bad=len(rows)-ok-unknown
        groups.append(dict(file=item+'.csv',passed=ok,failed=bad,insufficient=unknown,total=len(rows)))
        if bad or not rows:
            failures.append(item)
    common.save(AUD/'validation_summary.csv',groups)
    if not failures:
        from src.report import publish
        step('research report',lambda:publish(b,ROOT))
    common.dump(AUD/'run_status.json',dict(required_passed=not failures,failed_groups=failures,
        evidence_insufficient=sum(r['insufficient'] for r in groups),power_calculation=False,production_schedule=False))
    print('Completed',datetime.datetime.now().astimezone().isoformat(),failures,flush=True)
    if failures:
        raise RuntimeError(failures)

if __name__=='__main__':
    cfg=common.read_json(ROOT/'configs/study.json')
    ap=argparse.ArgumentParser()
    ap.add_argument('--bundle',type=Path,default=ROOT/cfg['bundle'])
    args=ap.parse_args()
    AUD.mkdir(parents=True,exist_ok=True)
    b=args.bundle.resolve()
    log=AUD/('run_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.log')
    print('Workload Step1 log',log,flush=True)
    common.dump(AUD/'run_status.json',dict(required_passed=False,state='running',log=log.name))
    with log.open('w',encoding='utf8') as f,contextlib.redirect_stdout(f),contextlib.redirect_stderr(f):
        try:
            run(b,cfg)
        except Exception:
            traceback.print_exc()
            common.dump(AUD/'run_status.json',dict(required_passed=False,state='failed',log=log.name))
            raise SystemExit(1)
    print('PASS - see audit/validation_summary.csv and reports/final_research_report.md')
