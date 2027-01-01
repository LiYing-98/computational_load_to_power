"""Run the 24 CPU acceptance mutations in a disposable working copy.
Usage: python -I -S -B -X utf8 fault_probe.py STAGE
Run only on a trusted, verified archive. Keep about 1 GiB of free space.
"""
from pathlib import Path
import sys,tempfile,subprocess,json,shutil
def run(d,script,record):
    a=[sys.executable,'-I','-S','-B','-X','utf8','tests/'+script+'.py']
    if record:a+=['--record']
    p=subprocess.run(a,cwd=d,capture_output=True,text=True,encoding='utf8')
    return dict(command=['python']+a[1:],exit=p.returncode,final_error=p.stderr.strip().splitlines()[-1:],acceptance_file=(d/'acceptance.json').is_file())
def inspect(stage):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'copy'
        shutil.copytree(stage,path,ignore=shutil.ignore_patterns('local','.git','__pycache__','*.zip.0*'))
        valid=run(path,'judge',False)
        if valid['exit']:raise ValueError(valid)
        src=path/'audit/core/user.json'
        obs=path/'audit/core/user_cases.json'
        originals={p:p.read_bytes() for p in [src,obs,*(path/k for k in ['acceptance.json','acceptance_matrix.csv','audit/tests.json','audit/gate11.json','audit/core/check.json'])]}
        results=[]
        for case in range(1,7):
            for script in ('corecheck','judge'):
                for record in (True,False):
                    v=json.loads(originals[src]);c=json.loads(originals[obs])
                    user=next(i for i in c if i['id']=='user.CPU')
                    for k in ('infer_cpu','server','it','center') if case==6 else ('infer_cpu','server'):
                        if case in (1,5,6):v['CPU'][k]=v['reference'][k]
                        if case in (2,5,6):user['actual'][k]=v['reference'][k]
                    if case==3:user['exit']=1
                    if case==4:user['actual']=None
                    if case in (1,5,6):src.write_bytes(json.dumps(v,ensure_ascii=False,indent=1).encode())
                    if case!=1:obs.write_bytes(json.dumps(c,ensure_ascii=False,indent=1).encode())
                    evidence=run(path,script,record)
                    reason=['source','increment','exit','actual','increment','increment'][case-1]
                    evidence.update(case='F'+str(case),detected=(evidence['exit']==1 and 'R3.16/core.user.CPU '+reason in str(evidence['final_error']) and evidence['acceptance_file']!=record))
                    results.append(evidence)
                    for k,b in originals.items():
                        if not k.is_file() or k.read_bytes()!=b:k.write_bytes(b)
        restored=run(path,'judge',False)
        return dict(before=valid,after=restored,detected=sum(r['detected'] for r in results),tests=results)
if __name__=='__main__':
    v=inspect(Path(sys.argv[1]).resolve())
    print(json.dumps(v,ensure_ascii=False,indent=2))
    if v['after']['exit'] or v['detected']!=24:sys.exit(1)
