"""Execute professional calls first. Start comparisons only after outputs are closed."""
from concurrent.futures import ThreadPoolExecutor
import argparse,hashlib,sys,subprocess,os,json,time
from pathlib import Path
N=Path(__file__).resolve().parent
ROOT=N.parents[2]
PY=[sys.executable,'-B','-X','utf8']
def execute(out,run_negative=True):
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
        log=log.replace(rel,'<OUT>')
        (logs/(key+'.txt')).write_text(log,encoding='utf8')
        if process.returncode: raise RuntimeError(key+'\n'+log[-2000:])
        print(key,'PASS',flush=True)
    def call(name):
        return command(name,['-m','JointPower.step1.revision_1_2.tests.'+name,'--out',rel])
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(call,['joint_run','gpu_run','train_run','facility_run']))
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(call,['gpu_check','train_check','facility_check','legacy_check']+(['negative'] if run_negative else [])))
    for kind,group in [('endpoint','gpu'),('gpu','gpu'),('native','train'),('training','train')]:
        command('external_'+kind,[(N/'task/acceptance/compare.py').relative_to(ROOT).as_posix(),
            kind,rel+'/evidence/'+group+'/'+kind+'_actual.csv'])
    for action,case in [('validate','shared'),('resolve','simple'),('snapshot','shared'),('simulate','simple')]:
        command('cli_'+action,['-m','JointPower.step1.revision_1_2.cli',action,rel+'/cases/'+case+'.json',
            '--out',rel+'/evidence/cli/'+action+'.json']+(['--initial'] if action=='snapshot' else []))
    print('All processes closed',flush=True)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    a=parser.parse_args()
    execute(a.out.resolve())
