"""Run Workload in the reference business-only interpreter. Pass each fresh directory into the power process."""
from base import *
import platform,math
from port_review import compare
def execute(lab,py,k,run,v,bundle):
 lab=lab.resolve();py=py.resolve();k=k.resolve();run=run.resolve();v=v.resolve()
 wl=lab/'Workload/step2';sys.path.insert(0,str(lab))
 output=run/'reference_aligned';output.mkdir(exist_ok=False)
 from JointPower.step2 import revision_1_1_1 as jp
 ref=rows(k/'handover/inputs/Workload基准清单.csv');ev=v/'environment'
 base=[str(py),'-I','-B','-X','utf8'];env=dict(os.environ,PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
 def call(cmd,name):
  z=subprocess.run(cmd,cwd=lab,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
  (output/name).write_bytes(z.stdout);return z
 z=call(base+['-c',"import sys,numpy,pandas,PIL,platform,json,importlib.metadata as m,importlib.util as i; print(json.dumps(dict(python=sys.version,arch=platform.machine(),versions=[numpy.__version__,pandas.__version__,PIL.__version__],power_missing=[n for n in ('sklearn','scipy','psutil','pyarrow','joblib') if not i.find_spec(n)],packages={d.name:d.version for d in m.distributions()})))"],'modules.log')
 z.check_returncode();facts=json.loads(z.stdout)
 z=call(base+['-m','pip','--disable-pip-version-check','check'],'check.log');facts.update(pip_check_exit=z.returncode,pip_log_sha256=sha(output/'check.log'),interpreter=sha(py),purpose='仅用于上游生成。模型实调由独立功率进程承担。')
 dump(ev/'workload_reference.json',facts)
 rec=[]
 for c,cfg in [('C','C72'),('D','template')]:
  tag='scratch/phase0_ref_'+c+'_'+str(time.time_ns())
  cmd=[str(py),'-B','-X','utf8','Workload/step2/run.py','run',f'Workload/step2/configs/{cfg}.json','--out',tag]
  if c=='C':cmd+=['--test-hours','72']
  if bundle:cmd+=['--bundle',str(bundle.resolve())]
  st=time.time();z=call(cmd,c+'.log');t=time.time()
  assert z.returncode==0,(c,z.returncode)
  src=wl/tag;files={a['相对业务场景目录']:a['文件_SHA256'] for a in ref if a['情景']==c}
  assert len(files)==12 and all(sha(src/key)==h for key,h in files.items())
  info=jp.inspect_inputs(src);sel=jp.resolve_bindings(src,c)
  assert sel and all(a['readiness']['instance_metering_ready'] for a in sel.values())
  d=output/c;opts=dict(hours=72,run='compat750',emit_host_power=True)
  if c=='C':
   opts['cuts']=[450]
   jp.simulate_annual(src,c,d,stop=450,**opts)
   jp.resume_annual(d/'checkpoints'/js(d/'committed.json')['path'],src,c,d,**opts)
  else:jp.simulate_annual(src,c,d,**opts)
  win=jp.query_window(src,c,d,0,seconds=1,run='compat750')
  ob=compare('upstream_ref_'+c,run/'chain/r1'/('new_'+c+'_compat750'),d,'reference_workload')
  ob.update(execution='live',cwd='LAB',sample_source=tag,command=['WL_PY',*[x if not os.path.isabs(x) else 'BUNDLE' for x in cmd[1:]]],versions=facts['versions'],matched_files=len(files),start=st,generation_end=t,end=time.time(),WL_python=sha(py),power_python=sha(Path(sys.executable)),forecast='simulate_annual(source,case,out,**opts)',options=opts,exit=0,query_run=win['run_id'])
  assert ob['physical_byte_matches']==6;rec.append(ob);dump(ev/'handoff_two_env.json',rec)
  print(c,ob['status'],ob['entry_kWh'],ob['physical_byte_matches'],ob['PORT_id'],flush=True)
if __name__=='__main__':
 a=argparse.ArgumentParser()
 for name in ('lab','py','kit','run','review','bundle'):a.add_argument('--'+name,type=Path,required=name!='bundle')
 x=a.parse_args();execute(x.lab,x.py,x.kit,x.run,x.review,x.bundle)

