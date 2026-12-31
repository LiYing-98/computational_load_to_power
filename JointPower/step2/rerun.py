"""Fresh local weighted replication of the ten official trajectories, cross-gate and fixed checks."""
from pathlib import Path
import json,sys,hashlib,subprocess,gzip,os,time
N=Path(__file__).resolve().parent;R=N.parents[1]
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    run=N/'local'/('replication_'+str(time.time_ns()));run.mkdir(parents=True,exist_ok=False)
    tool=N/'JointPower_step2_执行包';old=N.parent/'step1/revision_1_3_2';log=[]
    def call(script,*args,offline=False):
        cmd=[sys.executable,*(['-I','-S'] if offline else []),'-B','-X','utf8',str(script),*map(str,args)]
        pr=subprocess.run(cmd,cwd=R,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (run/(str(len(log))+'.log')).write_bytes(pr.stdout);log.append(dict(script=script.name,exit=pr.returncode))
        (run/'calls.json').write_text(json.dumps(log,indent=1),'utf8')
        if pr.returncode:raise RuntimeError(f'{script.name}: {pr.stdout.decode("utf8","replace")[-800:]}')
    call(tool/'verify_kit.py',offline=True)
    for k in ('check_files','independent'):call(old/(k+'.py'),offline=True)
    call(old/'task/run_checks.py','--phase','target','--repo','.', '--actual',old/'results','--out',run/'jp132')
    for c in 'CBAD':
        cfg=json.loads((N/'configs'/(c+'.json')).read_bytes())
        name=cfg['scenario_id'];src=R/'Workload/step2/results'/name
        call(tool/'controls/check_inputs.py','--case',c,'--source',src,offline=True)
        if c=='C':
            call(N/'tests/cross.py',run/'C_cross')
            call(N/'tests/state.py',run/'C_tests')
            call(N/'tests/plant_run.py','--out',run/'plant')
        print(c,'verified inputs',flush=True)
        stops={'B':[5097600,5184000],'A':[15724800]}.get(c,[])
        for variant in (['base','restart','low','high'] if c in 'AB' else ['base']):
            d=run/c/variant
            args=['--source',src,'--config',c,'--out',d,'--run',variant,'--cache',run/'index']
            if c=='D':args+=['--hours',72]
            if stops:args+=['--cuts',*stops]
            prior=None
            for until in (stops if variant=='restart' else [])+[0]:
                how=['simulate'] if prior is None else ['resume','--checkpoint',d/'checkpoints'/f'{prior}.json']
                call(N/'run.py',*how,*args,*(['--stop',until] if until else []));prior=until
            if variant=='base' and c!='D':
                call(tool/'controls/check_results.py','--case',c,'--export',d,'--audit',R/'Workload/step2/audit'/name,offline=True)
            for item in ['hour.csv','quarter.csv','summary.json','segments.csv.gz','training.json']:
                if sha(d/item)!=sha(N/'results'/c/variant/item):raise ValueError('inspect difference '+c+'/'+variant+'/'+item)
            print(c,variant,'identical',flush=True)
    print('replication complete',run.relative_to(R))
if __name__=='__main__':main()
