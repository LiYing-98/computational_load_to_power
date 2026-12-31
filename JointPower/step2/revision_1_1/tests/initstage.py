from pathlib import Path
import sys,json,shutil,re,hashlib,csv
N=Path(__file__).resolve().parents[1];B=N.parent/'revision';A=N/'audit'
assert (A/'protect/anchor.json').exists()
for key in ['src','tests','configs','contracts','JointPower_step2_revision_执行包','__init__.py','run.py','migrate.py','verify.py','review/replicate.py','review/offline.py']:
    p=B/key
    for s in p.rglob('*') if p.is_dir() else [p]:
        if not s.is_file() or '__pycache__' in s.parts or s.name in ('preserve.py','materials.py'):continue
        dst=N/s.relative_to(B)
        assert not dst.exists(),dst
        dst.parent.mkdir(parents=True,exist_ok=True)
        if s.suffix=='.py' and not key.endswith('执行包'):
            t=s.read_text('utf-8-sig')
            t=re.sub(r'JointPower\.step2\.revision(?!_)','JointPower.step2.revision_1_1',t)
            t=re.sub(r'(from JointPower\.step2 import revision)(?!_)',r'\1_1_1',t)
            t=t.replace('JointPower/step2/revision/','JointPower/step2/revision_1_1/').replace('/step2/revision/','/step2/revision_1_1/').replace('JP2R-state-2','JP2R-state-3')
            if dst.name=='runner.py':
                t=t.replace('t=time.perf_counter()',"start_ns=time.time_ns();t=time.perf_counter()").replace('z=dict(command=',"z=dict(start_ns=start_ns,end_ns=time.time_ns(),command=").replace("env=dict(os.environ,","env=dict(os.environ,TMP=str(N/'local'),TEMP=str(N/'local'),TMPDIR=str(N/'local'),")
            dst.write_bytes(t.encode('utf8'))
        else:shutil.copyfile(s,dst)
for a,b in [('plan.csv','plan.csv'),('test_plan.json','test_plan.json')]:shutil.copyfile(B/'audit'/a,A/b)
plan={'reference':dict(cmd='KIT/prior/review_params.py ROOT',expected=['bf61 incorrectly accepted','C1 null used','wrong polarity model and revision change']),
      'state':dict(cmd='KIT/prior/state_probe.py ROOT',expected=['accepted stale history','blocked final resume','real L1']),
      'evidence':dict(cmd='KIT/prior/evidence_counterexample.py BASE',expected=['false success for inconsistent, changed, null and nonzero exit'])}
(A/'prior_plan.json').write_text(json.dumps(plan,indent=1),'utf8')
sys.path.insert(0,str(N/'tests'))
from runner import *
Q=N/'JointPower_step2_revision_1_1_执行包'
call('kit11',Q/'verify_kit.py',offline=True)
for label,file,path in [('reference','review_params',R),('state','state_probe',R),('evidence','evidence_counterexample',B)]:
    call('prior11_'+label,Q/'prior'/(file+'.py'),path,ok=False)
call('self_cpu',Q/'controls/check_cpu.py',B,'--self-test',offline=True)
call('self_partial',Q/'controls/check_partial.py','--self-test',offline=True)

