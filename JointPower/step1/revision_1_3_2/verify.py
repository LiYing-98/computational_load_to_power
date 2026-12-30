"""Real models in a new directory. Compare the generated outputs with the delivered run."""
from datetime import datetime
import argparse,sys,hashlib,subprocess,json
from pathlib import Path
from baseline import collect,check,read,sha,save,N,R
from run_study import execute
from check_files import check as inventory

def artifacts(folder):
    return {p.relative_to(folder).as_posix():sha(p) for p in sorted(folder.rglob('*')) if p.is_file()
            and 'logs' not in p.relative_to(folder).parts}
def logs(folder):
    records={}
    for p in sorted((folder/'evidence/logs').glob('*.txt')):
        content=p.read_text('utf8').splitlines()
        if content[-1]!='exit 0':raise RuntimeError(p.name)
        records[p.name]=content[0]
    assert len(records)>=26
    return records
def comparison(out,prior,commands):
    observed=artifacts(out)
    changed=sorted(k for k in observed.keys()|prior.keys() if observed.get(k)!=prior.get(k))
    return dict(status='PASS' if not changed and logs(out)==commands else 'FAIL',
                compared=len(prior),regenerated=len(observed),changed=changed,
                commands_verified=logs(out)==commands,hashes=prior,commands=commands,
                method='exact SHA256 for all generated evidence except process logs, commands and return codes checked separately')
def main(out):
    assert __debug__ and out.is_relative_to(N/'local') and not out.exists()
    inventory(N)
    subprocess.run([sys.executable,'-B','-X','utf8','-m','JointPower.step1.revision_1_3_2.tests.origins'],cwd=R,check=True)
    subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',str(N/'tests/final_index.py')],cwd=N,check=True)
    prev=read(N/'evidence/repeat.json')
    before=collect()
    old=read(N/'evidence/before.json')
    changed=[k for k,v in old['files'].items() if before['files'].get(k)!=v]
    if changed:raise ValueError('baseline differs '+str(changed[:8]))
    execute(out)
    repeat=comparison(out,prev['hashes'],prev['commands'])
    traced=out/'entry_stages.json'
    subprocess.run([sys.executable,'-B','-X','utf8','-m','JointPower.step1.revision_1_3_2.tests.stage_trace','--out',str(traced)],cwd=R,check=True)
    assert sha(traced)==sha(N/'evidence/stage_trace.json')
    delta=check(before,collect())
    assert repeat['status']=='PASS' and not delta['different'] and not delta['missing']
    result={k:v for k,v in repeat.items() if k not in ('hashes','commands')}
    result['preservation']=delta
    save(out/'verification.json',result)
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--out',type=Path,default=N/'local'/datetime.now().strftime('verify_%Y%m%d_%H%M%S'))
    main(a.parse_args().out.resolve())
