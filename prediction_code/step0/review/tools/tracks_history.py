"""Copy the three older release comparison inputs into a test tree, byte-for-byte."""
import argparse, csv, hashlib, json, shutil
from pathlib import Path
J = Path('JointPower/step2')
REV = J/'revision_1_1_1'
HISTORY = {'revision': '8053c2ef047776bc61c1c461de5cdc40bccb8c359606bd28d7a2d225d4a39b2b',
           'revision_1_1':'ebb00daebd29ebd8e1ff056b89b221b8f5b4bbfb1c70a96589d55fb47ac51e3e'}

def read(p):
    return json.loads(p.read_bytes())

def sha(p):
    with p.open('rb') as fd:
        return hashlib.file_digest(fd, 'sha256').hexdigest()

def copy_history(root, lab, out):
    if root.samefile(lab):
        raise ValueError('LAB must be a separate copy')
    refs = read(root/REV/'JointPower_step2_revision_执行包/reference/anchors.json')['legacy']
    plan = [(f'results/{c}/{tag}/quarter.csv', t['quarter_lf_sha256'], 'LF')
            for c, conf in refs.items() for tag,t in conf.items()]
    for v, sig in HISTORY.items():
        manifest = f'{v}/manifest.json'
        plan.append((manifest,sig,'raw'))
        if sha(root/J/manifest) != sig:
            continue
        names=('summary.json','quarter.csv','hour.csv')
        if v == 'revision_1_1':
            names += ('day.csv','month.csv','segments.csv.gz')
        for key,row in read(root/J/manifest)['files'].items():
            if (key=='reports/tracks.csv' and v=='revision_1_1') or (key.startswith('results/') and Path(key).name in names):
                plan.append((f'{v}/{key}',row['sha256'],'raw'))
    out.parent.mkdir(exist_ok=True,parents=True)
    passed=total=0
    with out.open('w', encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(('path','source_bytes','sha256','expected','compare_mode','observed','status','purpose'))
        for path,sig,kind in plan:
            rel=J/path
            a,b=root/rel, lab/rel
            if not b.resolve().is_relative_to(lab) or not a.resolve().is_relative_to(root):
                raise ValueError(path)
            actual=measured=''
            size=0
            try:
                size=a.stat().st_size
                actual=sha(a)
                measured=hashlib.sha256(a.read_bytes().replace(b'\r\n',b'\n')).hexdigest() if kind=='LF' else actual
                if measured != sig:
                    status='FAIL'
                else:
                    b.parent.mkdir(parents=True,exist_ok=True)
                    if not b.exists():
                        with a.open('rb') as s,b.open('xb') as dest:
                            shutil.copyfileobj(s,dest)
                    status='PASS' if not a.samefile(b) and sha(b)==actual else 'FAIL'
            except OSError:
                status='BLOCKED'
            w.writerow([rel.as_posix(),size,actual,sig,kind,measured,status,'historical_check_only'])
            if status=='PASS':
                passed+=1
                total+=size
    print('history',passed,'/',len(plan),'bytes',total,flush=True)
    return len(plan)==passed==155

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('root','lab','out'):
        ap.add_argument('--'+name,type=Path,required=True)
    a=ap.parse_args()
    a.lab.mkdir(exist_ok=True,parents=True)
    ok=copy_history(a.root.resolve(),a.lab.resolve(),a.out.resolve())
    raise SystemExit(0 if ok else 1)
