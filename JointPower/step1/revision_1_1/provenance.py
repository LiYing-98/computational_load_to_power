"""Check local component identities, compare against an available local Git snapshot."""
from inventory import *
from pathlib import Path
import subprocess
TARGET='052cdfe7dadbf924b53f9729d1318275793195f6'
def establish(dest):
    dest=local(dest)
    before={x['path']:x for x in rows(dest/'before.csv')}
    pins=js(G/'adapter_pins.json')
    committed={**pins['files'],**js(ROOT/'cluster/step1/src/live_pins.json')}
    for k,b in pins['bindings'].items():
        committed[b['source']]=b['original']
        committed[(G/'adapters'/Path(k).with_suffix('.patch')).relative_to(ROOT).as_posix()]=b['patch']
    committed['step8_exp_1_2/revision/adapter_pins.json']='bf19015fa1ef2dbb11c8e3bbd3232f10942733f4cca9cca87fc611f9887102cc'
    committed['step8_exp_1_2/revision/joint_planning.py']='9bd370e13bf8b8cf89285b0653ec453986efbd0b44e6cea9b8cb2cf8483f74ca'
    report=[]
    for k,v in sorted(committed.items()):
        observed=before.get(k,{}).get('sha256')
        report.append(dict(path=k,expected=v,observed=observed,matched=observed==v))
    table(dest/'registered.csv',report)
    selected='baseline/github_052cdfe7.json'
    snapshot=js(N/selected)
    assert snapshot['commit']==TARGET and len(snapshot['blobs'])==2011
    src=snapshot['blobs']
    data=[]
    if src:
        for k in sorted(set(src)|{k for k in before if k.startswith(('step8_exp_1_2/revision/','JointPower/step1/revision/'))}):
            f=ROOT/k
            blob=None
            if k in before and k in src and f.is_file():
                m=hashlib.sha1(('blob %d\0'%f.stat().st_size).encode())
                with f.open('rb') as rd:
                    while chunk:=rd.read(1024*1024):m.update(chunk)
                blob=m.hexdigest()
            status=('same' if blob==src[k] else 'different' if blob else 'remote_only') if k in src else ('local_only' if f.is_file() else 'neither')
            data.append(dict(path=k,status=status,local_blob=blob,snapshot_blob=src.get(k),registered=k in committed))
        table(dest/'git_comparison.csv',data)
    from collections import Counter
    repeat=[]
    for f in files(J/'results/batch_A'):
        k=f.relative_to(J/'results/batch_A')
        b=J/'results/batch_B'/k
        repeat.append(dict(path=k.as_posix(),first=sha(f),second=sha(b) if b.is_file() else '',match=b.is_file() and sha(f)==sha(b)))
    table(dest/'prior_batches.csv',repeat)
    s=dict(target=TARGET,available=bool(src),source=selected,registered=len(report),matched=sum(r['matched'] for r in report),
           inventory=Counter(r['status'] for r in data),versions=digest(pins),
           snapshot_registered=Counter(r['status'] for r in data if r['registered']),
           g=Counter(r['status'] for r in data if r['path'].startswith('step8_exp_1_2/revision/')),
           j=Counter(r['status'] for r in data if r['path'].startswith('JointPower/step1/revision/')),
           prior_batches=len(repeat),prior_different=[r['path'] for r in repeat if not r['match']])
    write(dest/'sources.json',s)
    print(s)
    assert s['matched']==len(report) and s['versions']=='bb6c430dfa6b5aab7c5a31e14508e5ff4b27212f287250f84e66ed70013323d1'
if __name__=='__main__':establish(Path(sys.argv[1]))
