"""Check the delivered files with the standard library. Extra reruns are ignored."""
from inventory import N,sha,js,files,get
from pathlib import Path
import argparse,sys,re,zipfile,hashlib
manifest=N/'SHA256SUMS.txt'
archive=N/'JointPower_step1_revision_1_1_review.zip'
prefix='JointPower/step1/revision_1_1/'
def paths():
    for f in files(N):
        key=f.relative_to(N).as_posix()
        if key.startswith(('_work/','jp_')) or f in (manifest,archive):continue
        yield key
def check(create=False):
    if create:
        assert js(N/'evidence/acceptance.json')['status']=='PASS'
        assert js(N/'results/verification_01/evidence/acceptance.json')['status']=='PASS'
        for p in [N/'README.md',N/'handoff_to_workload.md',N/'report.md']:
            for name in re.findall(r'\]\(([^)]+)\)',get(p)):
                if name.startswith(('https://','#')) or name==manifest.name:continue
                if not (p.parent/name).exists():raise FileNotFoundError(name)
        keys=sorted(paths())
        if manifest.exists():raise FileExistsError(manifest)
        lines=[]
        for name in keys:
            f=N/name
            if f.suffix.lower() in ('.joblib','.parquet','.cbm','.pkl','.pyc'):raise ValueError('weight, dataset or cache '+name)
            lines.append(sha(f)+'  '+name+'\n')
        with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for name in keys:z.write(N/name,prefix+name)
            z.writestr(prefix+manifest.name,''.join(lines).encode('utf8'))
        with zipfile.ZipFile(archive) as z:
            if len(z.namelist())!=len(lines)+1:raise ValueError('file count')
            for line in lines:
                expected,name=line.rstrip('\n').split('  ',1)
                if hashlib.sha256(z.read(prefix+name)).hexdigest()!=expected:raise ValueError(name)
            assert z.read(prefix+manifest.name)==''.join(lines).encode('utf8')
        lines.append(sha(archive)+'  '+archive.name+'\n')
        with manifest.open('x',encoding='utf8',newline='\n') as f:f.writelines(lines)
    seen=set()
    failures=[]
    size=0
    for line in get(manifest).splitlines():
        value,k=line.split('  ',1)
        p=(N/k).resolve()
        if k in seen or not p.is_relative_to(N) or not p.is_file() or sha(p)!=value:
            failures.append(k)
        else:size+=p.stat().st_size
        seen.add(k)
    print('PASS' if not failures and seen else 'FAIL',len(seen),'files',size,'bytes','errors',len(failures),'manifest',sha(manifest))
    for k in failures:print(k)
    return int(bool(failures) or not seen)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--create',action='store_true',help='first delivery only, refuses to replace a list')
    raise SystemExit(check(p.parse_args().create))
