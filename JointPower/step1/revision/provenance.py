"""Whole-kit parsing and SHA-256 audit of pre-existing files. No writes to source trees."""
import csv, hashlib, json, subprocess, sys, platform, zipfile, os, importlib.metadata as im
from pathlib import Path
from collections import Counter
R=Path(__file__).resolve().parent
S=R.parent
ROOT=S.parents[1]
K=R/'sources/kit'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def dump(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
def save(p,rows):
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def files(p):
    return {x.relative_to(p).as_posix():sha(x) for x in p.rglob('*') if x.is_file() and R not in x.parents}
def verify_kit():
    audit=[]
    sums={s.split('  ',1)[1]:s.split('  ',1)[0] for s in (K/'SHA256SUMS.txt').read_text('utf8').splitlines()}
    assert set(sums)|{'SHA256SUMS.txt'}=={p.relative_to(K).as_posix() for p in K.rglob('*') if p.is_file()}
    for p in sorted(K.rglob('*')):
        if not p.is_file():continue
        name=p.relative_to(K).as_posix()
        txt=p.read_text('utf-8-sig')
        h=sha(p)
        assert h==sums.get(name,h),name
        info=f'{len(txt.splitlines())} lines'
        if p.suffix=='.py':compile(txt,name,'exec')
        if p.suffix=='.json':
            obj=json.loads(txt);info=f'{len(obj)} entries'
        if p.suffix=='.csv':
            with p.open(encoding='utf-8-sig',newline='') as f:
                reader=csv.DictReader(f,strict=True)
                rows=list(reader)
                assert all(None not in r and None not in r.values() for r in rows)
                info=f'{len(rows)} rows {len(reader.fieldnames)} columns'
        audit.append(dict(path=name,sha256=h,read=info))
    return nullcheck(audit)
def nullcheck(audit):
    assert len(audit)==51
    return audit
def snapshot(out,phase,baseline):
    out.mkdir(exist_ok=True,parents=True)
    kit=verify_kit()
    orig=files(S)
    deps=list(csv.DictReader((S/'audit/upstream_after.csv').open(encoding='utf-8-sig')))
    local={x['path']:sha(ROOT/x['path']) if (ROOT/x['path']).is_file() else '' for x in deps}
    rows=[dict(path='JointPower/step1/'+p,sha256=v) for p,v in sorted(orig.items())]+[dict(path=p,sha256=v) for p,v in sorted(local.items())]
    def git(*args):return subprocess.check_output(['git','-C',str(ROOT),*args],encoding='utf-8').strip()
    status=git('-c','core.quotepath=false','status','--short','-uno')
    (out/(phase+'_tracked.txt')).write_text(status+'\n',encoding='utf8')
    save(out/(phase+'.csv'),rows)
    receipt=dict(original=len(orig),upstream_paths=len(local),upstream_present=sum(bool(x) for x in local.values()),changes_from_prior_audit=[x['path'] for x in deps if local[x['path']]!=x['sha256']],branch=git('branch','--show-current'),head=git('rev-parse','HEAD'),tracked_status_lines=len(status.splitlines()),kit_files=len(kit),python=platform.python_version(),dependencies={n:im.version(n) for n in ['numpy','pandas','pyarrow','scikit-learn','joblib','scipy','threadpoolctl']})
    if phase=='before':
        save(out/'kit_read.csv',kit)
        if os.environ.get('JP_IN'):
            z=Path(os.environ['JP_IN'])
            receipt['kit_sha256']=sha(z)
            with zipfile.ZipFile(z) as src:
                assert not src.testzip() and {n:hashlib.sha256(src.read(n)).hexdigest() for n in src.namelist()}=={x['path']:x['sha256'] for x in kit}
        published=ROOT.parent/'.runtime/jointpower_publish_6fb31/readback/JointPower/step1'
        if published.is_dir():
            ref=files(published)
            rows=[dict(path=p,local=orig.get(p,''),published=h,status='same' if orig.get(p)==h else 'different' if p in orig else 'published_only') for p,h in sorted(ref.items())]
            save(out/'published_9945bdfd.csv',rows)
            receipt['published']=dict(Counter(x['status'] for x in rows))
            receipt['local_additional']=len(set(orig)-set(ref))
    else:
        for suffix in ['.csv','_tracked.txt']:
            receipt['unchanged'+suffix]=sha(out/(phase+suffix))==sha(baseline/('before'+suffix))
        assert verify_kit()==list(csv.DictReader((baseline/'kit_read.csv').open(encoding='utf-8-sig')))
    dump(out/(phase+'.json'),receipt)
    print(json.dumps(receipt,ensure_ascii=False)[:1400])
    assert all(v for k,v in receipt.items() if k.startswith('unchanged'))
if __name__=='__main__':
    assert __debug__ and sys.argv[1] in {'before','after'}
    snapshot(Path(sys.argv[2]),sys.argv[1],Path(sys.argv[3]) if len(sys.argv)>3 else Path(sys.argv[2]))
