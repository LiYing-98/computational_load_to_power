"""Read-only inventory of upstream modules and immutable live dependency pins."""
from pathlib import Path
import subprocess, hashlib, json, sys, collections, csv
STEP=Path(__file__).resolve().parent
ROOT=STEP.parents[1]
ARCHIVE=ROOT.parent/'.runtime/aux1_c68e/publish_01/read.git'
REF='3b94d5d093c862cdc8e8295f147050f0ae02b9fc'
DIRS=['cluster/step1','Training/step7/revision','External/IT/step1','External/Cooling/step1/revision','External/PSD/step1','External/Auxiliary/step1']
def git(*args):
    return subprocess.check_output(['git','--no-optional-locks',*args],cwd=ROOT).decode('utf8').strip()
def inventory():
    files=git('--git-dir='+str(ARCHIVE),'ls-tree','-r','-z',REF,'--',*DIRS)
    blobs={s.split('\t',1)[1]:s.split('\t')[0].split()[2] for s in files.split('\0') if s}
    pins=json.loads((ROOT/'cluster/step1/src/live_pins.json').read_text('utf8'))
    paths={p.relative_to(ROOT).as_posix() for d in DIRS for p in (ROOT/d).rglob('*') if p.is_file() and not any(t in p.parts for t in ('.runtime','.venv','__pycache__','.git','.pytest_cache'))}
    paths|=set(blobs)|set(pins)
    paths|={p.relative_to(ROOT).as_posix() for p in (ROOT/'prediction_code/step1').glob('**/README.md') if '.runtime' not in p.parts}
    for f in sorted(paths):
        p=ROOT/f
        ref=blobs.get(f,'')
        if not p.is_file():
            yield f,'','','',ref,'absent',''
            continue
        a=hashlib.sha256()
        b=hashlib.sha1(f'blob {p.stat().st_size}\0'.encode())
        with p.open('rb') as fh:
            for buf in iter(lambda:fh.read(2**20),b''):
                a.update(buf);b.update(buf)
        digest=a.hexdigest()
        state='outside_tree_comparison' if not ref and not any(f.startswith(d+'/') for d in DIRS) else 'extra' if not ref else 'exact' if b.hexdigest()==ref else 'different'
        if state=='different':
            line=('version https://git-lfs.github.com/spec/v1\noid sha256:'+digest+'\nsize '+str(p.stat().st_size)+'\n').encode()
            if hashlib.sha1(f'blob {len(line)}\0'.encode()+line).hexdigest()==ref:state='LFS_content_matches'
            elif p.stat().st_size<20_000_000:
                line=p.read_bytes().replace(b'\r\n',b'\n')
                if hashlib.sha1(f'blob {len(line)}\0'.encode()+line).hexdigest()==ref:state='CRLF_only'
        yield f,p.stat().st_size,digest,b.hexdigest(),ref,state,('match' if digest==pins[f] else 'fail') if f in pins else ''
if __name__=='__main__':
    dest=STEP/'audit'/('upstream_'+sys.argv[1]+'.csv')
    rows=list(inventory())
    with dest.open('x',encoding='utf8',newline='') as fp:
        w=csv.writer(fp)
        w.writerow(['path','bytes','sha256','local_git_blob','snapshot_git_blob','comparison','live_pin'])
        w.writerows(rows)
    report=dict(head=git('rev-parse','HEAD'),branch=git('branch','--show-current'),archive=str(ARCHIVE),base=REF,dirs=DIRS,
       counts=collections.Counter(r[5] for r in rows),pins=collections.Counter(r[6] for r in rows if r[6]), compared=len(rows),
       sha256=hashlib.sha256(dest.read_bytes()).hexdigest(), excluded=['.runtime','.venv','__pycache__','.git','.pytest_cache'])
    if sys.argv[1]!='before':
        report['same_as_before']=(STEP/'audit/upstream_before.csv').read_bytes()==dest.read_bytes()
    dest.with_suffix('.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(report)
