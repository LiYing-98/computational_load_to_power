"""Explicit command sequences used for this revision. Use a new tree; immutable inputs are kept separate."""
from runner import *
from series import go
import csv,psutil,concurrent.futures
Q=N/'JointPower_step2_revision_1_1_执行包'
U=N/'JointPower_step2_revision_1_1_1_执行包'
T=N/'tests'
def run(label,file=None,*args,project=False):
 return call(label,T/((file or label)+'.py'),*args,offline=not project)
def control(label,file,*args):
 x=call(label,file,*args,offline=True)
 if file.parent==U/'controls':assert json.loads(x['stdout'])['status']=='PASS'
 return x
def inputs():
 control('kit11',Q/'verify_kit.py')
 control('self_cpu',Q/'controls/check_cpu.py',O/'revision','--self-test')
 control('self_partial',Q/'controls/check_partial.py','--self-test')
 run('materials11',None,'--record')
 run('reg_base','reg_baseline11','--record')
 control('old_evidence',T/'evidence.py','--old')
def short():
 for c in 'CD':
  for k in ('compat750','rated'):
   go(c,k)
   if (c,k)==('C','compat750'):
    control('single_C',Q/'controls/compare_physical.py','--base',O/'revision','--candidate',N,'--one','C/compat750')
    control('C111',U/'controls/compare16.py','--base',O/'revision_1_1','--candidate',N,'--one','C/compat750')
   control('kit_'+c+'_'+k,K/'controls/check_runs.py','--original',O,'--runs',N/'results','--one',c+'/'+k)
def smoke():
 d='local/demo_'+str(time.time_ns())
 for tag,opts in [('inspect','--source ../../../Workload/step2/results/C_crossday'),('resolve','--config C'),
      ('simulate','--config C --hours 1 --cuts 450 --stop 450 --out '+d),
      ('resume','--config C --hours 1 --cuts 450 --checkpoint '+d+'/checkpoints/450.json --out '+d),
      ('query','--config C --out '+d+' --host H01 --start 2027-01-01T00:00:00+08:00 --seconds 900')]:
  call('smoke_cli_'+tag,N/'run.py',tag,*opts.split())
def site():
 for name in ('site_old','site_api','site_fields','site_partial'):run(name,project=True)
 control('site_control',K/'controls/check_partial.py',A/'partial_windows.json')
 control('partial11',Q/'controls/check_partial.py',A/'partial_windows.json')
 run('site_build','site_verify','--record')
 run('site_verify')
def state():
 run('small_trace','check_queries','small',project=True)
 for r in (False,True):go('C','irregular'+('_resume' if r else ''),A/'state',[86400,104476,104477,104478,172800,212571,212572,212573],r,r,True)
 go('C','step1align',A/'state',[86391,86413,104476,104477,104478,172799,212571,212572,212573])
 run('cross',None,A/'cross',project=True)
 run('state_verify','compare','--state','--record')
def core():
 run('core_one','core','user','isolation',project=True)
 control('cpu_C_gate',Q/'controls/check_cpu.py',N)
 run('api','options',project=True)
 run('migration',project=True)
 control('cpu11',Q/'controls/check_cpu.py',N)
 run('damage',None,'resume','trace',project=True)
 control('cli23_111',U/'controls/cli23.py',N)
def par():
 run('par_reference','par_check','--mode','references')
 run('par_tracks','par_check','--record','--mode','tracks')
 run('par_build','par_check','--record')
 run('par_verify','par_check')
def old_core():
 run('corecheck',None,'--record')
 run('core_read','corecheck')
def stage():
 run('stage11','judge','--stage','--record')
 run('evd_fault11')
def inventory():
 run('inventory_index')
 control('coverage',K/'controls/check_coverage.py',N)
 run('inventory_sources')
 run('inventory_build','inventory_guard','--record')
 run('inventory_verify','inventory_guard')
def compare():
 control('physical11',Q/'controls/compare_physical.py','--base',O/'revision','--candidate',N)
 control('compare16_111',U/'controls/compare16.py','--base',O/'revision_1_1','--candidate',N)
 control('roles111',U/'controls/roles.py','--base',O/'revision_1_1','--candidate',N)
def preflight():
 run('trace_preflight','check_queries','all',project=True)
 call('preflight11',N/'review/archive.py')
 run('faults',None,'--record')
 run('faults_read','faults')
def finish():
 run('metrics11',None,'--record')
 run('reg11',None,'--record')
 run('reg_read','reg11')
 run('evd_check11',None,'--record')
 run('evd_read11','evd_check11')
 run('judge11','judge','--record')
 run('judgeread11','judge')
def annual():
 for c in 'AB':
  for k in ('compat750','compat750_resume','rated','rated_resume','stress_low750','stress_high750'):go(c,k)
def watch():
 from annual import execute
 todo=[(r['case'],r['track']) for r in csv.DictReader((U/'reference/tracks.csv').open(encoding='utf-8-sig'))]
 while todo:
  ready=[(c,k) for c,k in todo if (A/'processes'/('results_'+c+'_'+k+'.json')).exists() and ((c,k)!=('C','compat750') or (L/'cross.json').exists() and read(L/'cross.json')['exit']==0)]
  if not ready:time.sleep(8);continue
  for c,k in ready:
   labels=['independent_'+c+'_'+k]+(['old_check_'+c+'_'+k] if c!='D' else [])
   if not all((L/(v+'.json')).exists() and read(L/(v+'.json'))['exit']==0 for v in labels):execute(c,k)
   todo.remove((c,k))
 run('site_shortage',project=True)
 control('kit_full',K/'controls/check_runs.py','--original',O,'--runs',N/'results')
 run('compare_full','compare','--record')
 run('effects',None,'--record')
 run('trace_all','check_queries','all',project=True)
def biz():
 for op in ('inputs','binding','optional','expand','cross'):run('biz_'+op,'biz_run',op,project=True)
if __name__=='__main__':
 for x in sys.argv[1:]:
  if x not in 'inputs smoke short core site state par old_core stage inventory compare preflight finish annual watch biz'.split():raise ValueError(x)
  globals()[x]()

