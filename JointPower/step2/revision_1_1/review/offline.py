"""Offline integrity and arithmetic validation. No private model weights or third-party packages."""
from pathlib import Path
import json,gzip,hashlib,csv,sys,subprocess,concurrent.futures,time,os,tempfile
N=Path(__file__).resolve().parents[1];K='JointPower_step2_revision_执行包';A=N/'audit'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def check_files():
    items=read(N/'manifest.json')
    if items.get('version')!='JointPower-step2-revision-1.1' or items.get('baseline')!='ff4f08b95282c2dfe53ac4f0777d85ad9cff0a60':raise ValueError('manifest identity')
    if not set(('acceptance.json','audit/core/user.json','audit/tests.json','tests/judge.py','review/offline.py'))<=items['files'].keys() and 'acceptance.json' in items['files']:raise ValueError('partial manifest')
    if not items['files'] or 'audit/core/user.json' not in items['files']:raise ValueError('empty manifest')
    for k,v in items['files'].items():
        p=N/k
        if not (p.resolve().is_relative_to(N) and p.is_file() and p.stat().st_size==v['bytes'] and sha(p)==v['sha256']):raise ValueError('manifest mismatch '+k)
    print('manifest',len(items['files']),flush=True)
def run(task):
    t=time.perf_counter();cmd=[sys.executable,'-I','-S','-B','-X','utf8',*task]
    x=subprocess.run(cmd,capture_output=True,cwd=N,encoding='utf8')
    msg=' '.join(task)
    if x.returncode:raise ValueError(msg+' '+x.stderr[-800:]+' '+x.stdout[-250:])
    print('PASS',msg,round(time.perf_counter()-t,2),file=sys.stderr,flush=True)
    return dict(command=['python',*cmd[1:]],exit=x.returncode,version=sys.version.split()[0],sha256=sha(N/task[0]),elapsed_s=time.perf_counter()-t,stdout=x.stdout,stderr=x.stderr)
def main():
    if sys.flags.optimize:raise ValueError('use default assertions')
    if '--raw' not in sys.argv:check_files()
    if '--integrity' in sys.argv:
        if '--raw' in sys.argv:raise ValueError('missing integrity check')
        return
    plan=[r['case']+'/'+r['track'] for r in csv.DictReader((N/K/'reference/tracks.csv').open(encoding='utf-8-sig'))]
    checks=[[K+'/verify_kit.py'],[K+'/controls/check_partial.py','audit/partial_windows.json'],[K+'/controls/check_coverage.py','.'],
        ['tests/corecheck.py'],['tests/site_verify.py'],['tests/host_offline.py'],['tests/inventory_guard.py'],['tests/faults.py'],
        ['tests/biz_check.py','--check'],['tests/biz_offline.py'],['tests/compare.py','--state'],['tests/compare.py'],['tests/effects.py']]
    q='JointPower_step2_revision_1_1_执行包'
    checks += [[q+'/verify_kit.py'],[q+'/controls/check_cpu.py','.'],[q+'/controls/check_partial.py','audit/partial_windows.json']]
    checks.extend([['tests/'+k+'.py'] for k in ['materials11','rec_check','par_check','path_check11','reg11','evd_check11','metrics11']])
    tasks=[['verify.py',k] for k in plan]+checks
    if '--quick' in sys.argv:tasks=checks[:11]+[['verify.py','C/compat750','D/rated']]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(os.cpu_count() or 1,int(os.environ.get('JP_VERIFY_WORKERS','4')))) as pool:
        logs=list(pool.map(run,tasks))
    logs.append(run(['tests/judge.py']))
    print(json.dumps(dict(status='PASS',commands=logs,mode='quick' if '--quick' in sys.argv else 'full',weights=False),ensure_ascii=False))
if __name__=='__main__':main()
