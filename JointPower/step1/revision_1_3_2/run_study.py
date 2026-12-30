"""Execute professional calls first. Start comparisons only after outputs are closed."""
from concurrent.futures import ThreadPoolExecutor
import argparse,hashlib,sys,subprocess,os,json,time
from pathlib import Path
N=Path(__file__).resolve().parent
ROOT=N.parents[2]
PY=[sys.executable,'-B','-X','utf8']
def execute(out):
    rel=out.relative_to(ROOT).as_posix()
    assert out.is_relative_to(N/'local') and not out.exists() and __debug__
    logs=out/'evidence/logs'
    logs.mkdir(parents=True)
    def command(key,args):
        print(key,'started',flush=True)
        process=subprocess.run(PY+args,cwd=ROOT,capture_output=True,encoding='utf8',errors='replace',
            env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',
                     MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',PYTHONHASHSEED='0'))
        log=('$ step4/.venv/Scripts/python.exe -B -X utf8 '+' '.join(args)+'\n'+process.stdout+process.stderr+'\nexit '+str(process.returncode))
        for name,p in (('<OUT>',out),('<ROOT>',ROOT),('<USER>',Path.home())):
            for path in (str(p),p.as_posix(),str(p).replace(chr(92),chr(92)*2)): log=log.replace(path,name)
        log=log.replace(rel,'<OUT>').replace(rel.replace('/',chr(92)),'<OUT>')
        (logs/(key+'.txt')).write_text(log,encoding='utf8')
        if process.returncode: raise RuntimeError(key+'\n'+log[-2000:])
        print(key,'PASS',flush=True)
    def call(name):
        return command(name,['-m','JointPower.step1.revision_1_3_2.tests.'+name,'--out',rel])
    def simple(key,path,*args):
        command(key,['-I','-S',str(path.relative_to(ROOT).as_posix()),*args])
    def manifest():
        contract=[*sorted((N/'src').glob('*.py')),N/'cli.py',N/'run_study.py',
            *(N/'tests'/f'{k}.py' for k in 'joint_run nohost_run path_run gpu_run boundary_run source_run train_run facility_run history_batch history_prepare feature_contract probes132'.split())]
        return {p.relative_to(N).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in contract}
    code=manifest()
    simple('pack',N/'task/run_checks.py','--phase','verify')
    simple('inputs',N/'task13/check/gen_boundary_cases.py','--baseline','JointPower/step1/revision_1_2','--out',rel+'/boundary')
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(call,['joint_run','nohost_run','path_run','gpu_run','boundary_run','source_run','train_run','facility_run']))
    with ThreadPoolExecutor(max_workers=4) as pool:
        names=['history_extra','cache_extra','meter_extra','features_extra','precision_extra','state_extra','cluster_extra','cache_physical']
        jobs=[pool.submit(call,name) for name in names]
        jobs.append(pool.submit(call,'origins'))
        jobs.append(pool.submit(command,'probes',[(N/'tests/probes132.py').relative_to(ROOT).as_posix(),'--repo','.','--revision','1.3.2','--out',rel+'/evidence/after']))
        for job in jobs:job.result()
    # No baseline results or expected tables have been opened in the prediction processes.
    assert code==manifest()
    code.update({p.relative_to(N).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((N/'tests').glob('*.py')) if p.stem in names+['origins','guard']})
    (out/'evidence/program.json').write_text(json.dumps(code,indent=1)+'\n','utf8')
    sealed={p.relative_to(out).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(out.rglob('*')) if p.is_file() and logs not in p.parents}
    (out/'evidence/seal.json').write_text(json.dumps(sealed,indent=1)+'\n','utf8')
    def cli(pair):
        action,case=pair
        command('cli_'+action,['-m','JointPower.step1.revision_1_3_2.cli',action,rel+'/cases/'+case+'.json',
            '--out',rel+'/evidence/cli/'+action+'.json']+(['--initial'] if action=='snapshot' else []))
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs=[pool.submit(call,name) for name in ('negative','gpu_check','train_check','facility_check','legacy_check')]
        jobs+=[pool.submit(cli,pair) for pair in [('validate','shared'),('resolve','simple'),('snapshot','shared'),('simulate','simple')]]
        jobs.append(pool.submit(simple,'probe_check',N/'tests/judge132.py',rel+'/evidence/after/observed.json','--revision','1.3.2'))
        jobs.append(pool.submit(simple,'boundary_check',N/'tests/boundary_check.py','--out',rel))
        jobs.append(pool.submit(command,'target',[(N/'task/run_checks.py').relative_to(ROOT).as_posix(),'--phase','target','--repo','.','--actual',rel+'/results','--out',rel+'/evidence/external']))
        jobs.append(pool.submit(simple,'external_resolution',N.parent/'revision_1_3/task/check/compare_resolution.py',rel+'/resolution_actual.json'))
        jobs.append(pool.submit(simple,'external_L4',N.parent/'revision_1_3/task/check/compare_L4_physics.py',rel+'/L4_actual.csv'))
        for kind,group in [('endpoint','gpu'),('gpu','gpu'),('native','train'),('training','train')]:
            jobs.append(pool.submit(simple,'external_'+kind,N.parent/'revision_1_3/task12/acceptance/compare.py',
                        kind,rel+'/evidence/'+group+'/'+kind+'_actual.csv'))
        for future in jobs:future.result()
    simple('independent',N/'independent.py','--out',rel,'--record')
    simple('audit',N/'tests/audit.py','--out',rel,'--record')
    simple('extensions',N/'tests/extended.py','--out',rel,'--record')
    simple('special',N/'tests/review131.py','--out',rel,'--record')
    simple('offline',N/'independent.py','--out',rel)
    print('All processes closed',flush=True)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    a=parser.parse_args()
    execute(a.out.resolve())
