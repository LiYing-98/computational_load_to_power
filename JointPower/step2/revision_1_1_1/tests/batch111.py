"""Fresh output only. The long calculations can also be run from review/replicate.py."""
from suite111 import *
import concurrent.futures as cf,traceback
def bootstrap():
 # Short reference, combined and deployments must pass before the full matrix.
 d=N/'local'/('initial_'+str(time.time_ns()))
 sys.path.insert(0,str(R))
 from JointPower.step2 import revision_1_1_1 as jp
 from JointPower.step2.revision_1_1_1.src import guard
 assert Path(jp.__file__).resolve()==N/'__init__.py'
 b=jp.simulate_annual(None,'C',d,hours=1,run='initial')
 assert abs(b['center_kWh']-15.005264378628858)<1e-9
 e=read(d/'effective.json')
 cards=[r for r in e['rows'] if r['path'].startswith('profiles.') and r['path'].endswith('.cards')]
 assert cards and all(r['model_used'] and 'x_hardware_num_gpus' in r['selected_dependencies'] for r in cards)
 assert all(not r['model_used'] for r in e['rows'] if r['path']=='hardware.cards')
 assert guard.sealed(d)['id']==b['run_id']
 save(A/'initial111.json',dict(module=rel(jp.__file__),python=platform.python_version(),pid=os.getpid(),started=read(d/'timing_0.json'),source={p.relative_to(N).as_posix():sha(p) for p in sorted([N/'run.py',N/'__init__.py',*(N/'src').glob('*.py')])},summary=b,width=cards))
 print('Passed per-instance width gate',b['center_kWh'],flush=True)
def worker(case,k):
 if (A/'processes'/('results_'+case+'_'+k+'.json')).exists():
  assert (N/'results'/case/k/'complete.json').exists()
  return
 for key,h in read(A/'initial111.json')['source'].items():assert sha(N/key)==h,key
 print('starting',case,k,round(psutil.virtual_memory().available/2**20),flush=True)
 go(case,k)
def parallel():
 assert all((A/'processes'/('results_'+c+'_'+k+'.json')).exists() for c in 'CD' for k in ('compat750','rated'))
 assert json.loads(read(L/'C111.json')['stdout'])['status']=='PASS'
 seq=[('B','compat750'),('A','compat750'),('B','compat750_resume'),('B','rated'),('B','rated_resume'),('A','compat750_resume'),('B','stress_low750'),('B','stress_high750'),('A','rated'),('A','stress_low750'),('A','rated_resume'),('A','stress_high750')]
 with cf.ThreadPoolExecutor(6) as pool:
  active=[]
  while seq or active:
   for f in active.copy():
    if f.done():active.remove(f);f.result()
   if seq and len(active)<6 and psutil.virtual_memory().available/2**20>(950 if not active else 1030+(400 if seq[0][0]=='A' else 250)):
    active.append(pool.submit(worker,*seq.pop(0)));time.sleep(7)
   else:time.sleep(6)
def hosts():
 import host_run
 host_run.main('all')
 run('path11',project=True);run('path_build','path_check11','--record');run('path_check','path_check11')
def business():
 for op in ('inputs','binding','optional'):run('biz_'+op,'biz_run',op,project=True)
 wait_results(['A_compat750','B_compat750'])
 run('biz_expand','biz_run','expand',project=True)
 wait_all()
 run('biz_cross','biz_run','cross',project=True)
def wait_results(keys):
 while not all((A/'processes'/('results_'+v+'.json')).exists() for v in keys):time.sleep(10)
def wait_all():
 while len(list((A/'processes').glob('results_*.json')))<16:time.sleep(10)
def crossstate():
 run('cross',None,A/'cross',project=True)
 run('small_trace','check_queries','small',project=True)
 for r in (False,True):go('C','irregular'+('_resume' if r else ''),A/'state',[86400,104476,104477,104478,172800,212571,212572,212573],r,r,True)
 go('C','step1align',A/'state',[86391,86413,104476,104477,104478,172799,212571,212572,212573])
 run('state_verify','compare','--state','--record')
def primary():
 run('core_one','core','user','isolation',project=True)
 control('cpu_C_gate',Q/'controls/check_cpu.py',N)
 run('api','options',project=True)
 run('migration',project=True)
 control('cpu11',Q/'controls/check_cpu.py',N)
 while not (A/'cross/input.json').is_file():time.sleep(4)
 run('damage',None,'resume','trace',project=True)
 control('cli23_111',U/'controls/cli23.py',N)
 while not (A/'core/order.json').exists() or not (L/'small_trace.json').exists():time.sleep(5)
 old_core()
def sites():
 site()
 smoke()
def deps():
 run('par_live',project=True)
 while not all((A/f).is_file() for f in ['core/api_cases.json','site/check.json','biz/binding.json','biz/optional.json','host/check.json']):time.sleep(5)
 run('inventory_index')
 control('coverage',K/'controls/check_coverage.py',N)
 run('par_reference','par_check','--mode','references')
 wait_all()
 par()
def merged():
 wait_all()
 compare()
def main():
 for arg in sys.argv[1:]:
  if arg not in 'bootstrap hosts parallel short business crossstate primary sites deps watch merged'.split():raise ValueError(arg)
  globals()[arg]()
if __name__=='__main__':main()
