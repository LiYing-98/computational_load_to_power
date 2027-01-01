"""Offline integrity and arithmetic validation. No private model weights or third-party packages."""
from pathlib import Path
import json,gzip,hashlib,csv,sys,subprocess,concurrent.futures,time,os,tempfile
N=Path(__file__).resolve().parents[1];K='JointPower_step2_revision_执行包';A=N/'audit'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
sys.path.insert(0,str(N/'tests'))
from stable111 import load_json as read
def check_files():
    items=read(N/'manifest.json')
    if items.get('version')!='JointPower-step2-revision-1.1.1' or items.get('baseline')!='9282fc52f11964b6955548bb4627a0cd47eab30e':raise ValueError('manifest identity')
    if items.get('formal') is not False or items.get('frozen') is not False:raise ValueError('invalid scope')
    expected={'audit/core/user.json','audit/core/check.json','audit/gate11.json','tests/judge.py','review/offline.py','tests/final111.py','review/check_package.py','run.py','verify.py','audit/plan111.lock'}
    for k in ['A','B','C','D']:
        for t in ['compat750','rated']:expected.add('results/'+k+'/'+t+'/complete.json')
    if '--preflight' in sys.argv:
        if items.get('stage')!='preflight':raise ValueError('not a preflight')
    else:
        if items.get('stage')!='delivery':raise ValueError('not a final package')
        expected.update({'acceptance.json','audit/tests.json','audit/serialization_index111.csv','acceptance111.json','acceptance_matrix111.csv','audit/observations111.csv'})
    if not expected<=set(items['files']):raise ValueError('partial manifest')
    for k,v in items['files'].items():
        p=N/k
        if not (p.resolve().is_relative_to(N) and p.is_file() and p.stat().st_size==v['bytes'] and sha(p)==v['sha256']):raise ValueError('manifest mismatch '+k)
    if 'audit/serialization_index111.csv' in items['files']:
        sys.path.insert(0,str(N/'review'))
        from registry111 import registry
        registry(items['files'])
    elif '--integrity' not in sys.argv:raise ValueError('missing register')
    print('manifest',len(items['files']),flush=True)
def run(task):
    t=time.perf_counter();cmd=[sys.executable,'-I','-S','-B','-X','utf8',*task]
    start=time.time_ns();h=sha(N/task[0])
    with subprocess.Popen(cmd,cwd=N,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as x:
        out,err=x.communicate()
    end=time.time_ns()
    assert sha(N/task[0])==h
    x.stdout=out.decode('utf8');x.stderr=err.decode('utf8')
    msg=' '.join(task)
    if x.returncode:raise ValueError(msg+' '+x.stderr[-800:]+' '+x.stdout[-250:])
    if not x.stdout.strip() or 'FAIL' in x.stdout or x.stderr:raise ValueError('inconsistent output '+msg)
    if task[0] in ('tests/judge.py','tests/final111.py') or x.stdout.lstrip().startswith('{"status"'):
        if json.loads(x.stdout.strip().splitlines()[-1])['status']!='PASS':raise ValueError('missing PASS '+msg)
    print('PASS',msg,round(time.perf_counter()-t,2),file=sys.stderr,flush=True)
    return dict(start_ns=start,end_ns=end,pid=x.pid,launcher_pid=os.getpid(),cwd='UNPACKED',interpreter_sha256=sha(Path(sys.executable)),command=['python',*cmd[1:]],exit=x.returncode,version=sys.version.split()[0],sha256=sha(N/task[0]),elapsed_s=time.perf_counter()-t,stdout=x.stdout,stderr=x.stderr)
def commands():
    plan=[r['case']+'/'+r['track'] for r in csv.DictReader((N/K/'reference/tracks.csv').open(encoding='utf-8-sig'))]
    checks=[[K+'/verify_kit.py'],[K+'/controls/check_partial.py','audit/partial_windows.json'],[K+'/controls/check_coverage.py','.'],
        ['tests/corecheck.py'],['tests/site_verify.py'],['tests/host_offline.py'],['tests/inventory_guard.py'],['tests/faults.py'],
        ['tests/biz_check.py','--check'],['tests/biz_offline.py'],['tests/compare.py','--state'],['tests/compare.py'],['tests/effects.py']]
    q='JointPower_step2_revision_1_1_执行包'
    checks += [[q+'/verify_kit.py'],[q+'/controls/check_cpu.py','.'],[q+'/controls/check_partial.py','audit/partial_windows.json']]
    checks.extend([['tests/'+k+'.py'] for k in ['materials11','rec_check','par_check','path_check11','reg11','evd_check11','metrics11']])
    u='JointPower_step2_revision_1_1_1_执行包'
    checks += [[u+'/verify_kit.py'],[u+'/controls/cli23.py','.']]
    checks += [['tests/'+k+'.py'] for k in ['materials111','log111_check','dep111_check','cmd111_check','ser111','physical111']]
    tasks=[['verify.py',k] for k in plan]+checks
    return tasks,checks
def main():
    if sys.flags.optimize:raise ValueError('use default assertions')
    if sys.argv[1:] not in ([],['--quick'],['--integrity'],['--integrity','--preflight']):raise ValueError('unrecognized offline options')
    check_files()
    if '--integrity' in sys.argv:
        return
    tasks,checks=commands()
    if '--quick' in sys.argv:tasks=checks[:11]+[['verify.py','C/compat750','D/rated']]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(os.cpu_count() or 1,int(os.environ.get('JP_VERIFY_WORKERS','4')))) as pool:
        logs=list(pool.map(run,tasks))
    logs.append(run(['tests/judge.py']))
    if '--quick' not in sys.argv:logs.append(run(['tests/final111.py']))
    print(json.dumps(dict(status='PASS',dispatcher=os.getpid(),parent=os.getppid(),commands=logs,mode='quick' if '--quick' in sys.argv else 'full',weights=False),ensure_ascii=False))
if __name__=='__main__':main()
