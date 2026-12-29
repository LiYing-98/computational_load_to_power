"""Read-only source and workspace comparison with recorded initial state."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
import json,hashlib,csv,subprocess
ROOT=Path(__file__).resolve().parents[1]
repo=ROOT.parents[1]; S=ROOT.parent/'step1'; source=ROOT/'source'; audit=ROOT/'audit'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def git(*args):
    return subprocess.check_output(['git','--no-optional-locks','-c','core.quotepath=false',*args],cwd=repo).decode('utf-8').splitlines()
def main():
    initial=json.loads((audit/'initial.json').read_text('utf-8-sig'))
    changed={}
    for p in sorted(S.rglob('*')):
        if p.is_file():changed[p.relative_to(S).as_posix()]=sha(p)
    expected=initial['step1']
    files=[k for k in expected.keys()|changed.keys() if expected.get(k)!=changed.get(k)]
    reference={}
    for row in (source/'SHA256SUMS.txt').read_text('utf-8-sig').splitlines():
        val,k=row.split(None,1)
        reference[k]=val==sha(source/k)
    with (S/'audit/interface/versions.csv').open(encoding='utf-8-sig') as f:
        interface={r['path']:sha(repo/r['path'])==r['sha256'] for r in csv.DictReader(f)}
    old=(audit/'initial_status.txt').read_text('utf-8-sig').splitlines()
    new=git('status','--porcelain','-unormal')
    delta=set(old)^set(new)
    outside=sorted(s for s in delta if not s[3:].startswith('Workload/step2/'))
    outcome=dict(step1_files=len(changed),step1_delta=sorted(files),source=reference,interface=interface,
        branch=git('branch','--show-current')[0],head=git('rev-parse','HEAD')[0],before_rows=len(old),after_rows=len(new),
        outside_status_delta=len(outside),outside_examples=outside[:6],scope='file hashes for Step1 and interface pins, other paths by Git status only')
    outcome['passed']=not files and all(reference.values()) and all(interface.values()) and not outside and all(outcome[k]==initial[k] for k in ('head','branch'))
    (audit/'protection.json').write_text(json.dumps(outcome,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print(outcome['passed'],len(outside),outside[:5],files[:4],[k for k,b in interface.items() if not b])
if __name__=='__main__':main()
