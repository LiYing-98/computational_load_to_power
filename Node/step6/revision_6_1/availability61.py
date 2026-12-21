"""Compare the 739 original inputs with the local study and the pinned public Git tree."""
from pathlib import Path
from collections import Counter
import csv,hashlib,json,shutil,subprocess,sys
V=Path(__file__).resolve().parent;R=V.parent;ROOT=R.parents[1]
sys.path.insert(0,str(R/'src'))
from base6 import rows,write,js,digest,save
def blob(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def build(out,git_repo,export=None):
    commit=js(V/'baseline.json')['step6_public']
    tree=subprocess.check_output(['git','--no-lazy-fetch','ls-tree','-r','-z',commit],cwd=git_repo).decode().split('\0')
    paths={s.split('\t')[1]:s.split('\t')[0].split()[-1] for s in tree if s}
    alt={'CPU/step1':'CPU/step1/.runtime/github_cpu_release_50717fe/files',
         'Node/step1':'Node/step1/.runtime/public_node1/files',
         'Node/step2':'Node/step2/.runtime/node2_readback_0d63fb2/Node/step2',
         'Node/step3':'Node/step3/.runtime/rev1/publish/release/Node/step3'}
    result=[];extras=[]
    for i,row in enumerate(rows(R/'audit/sources.csv'),1):
        k=row['path'];p=ROOT/k;exp=row['sha256'];a=digest(p) if p.is_file()else ''
        status='match'if a==exp else 'missing'if not a else 'version_difference'
        oid=paths.get(k,'');alt_key=None;published=''
        if oid:
            if not p.is_file()or blob(p.read_bytes())!=oid:
                f=k.split('/',2)
                alt_key=alt['/'.join(f[:2])]+'/'+f[2]
                p=ROOT/alt_key
                extras.append(dict(path=alt_key,represents=k,public_blob=oid,sha256=digest(p),purpose='按已发布 Git blob 核对公开差异及隔离实验'))
            assert blob(p.read_bytes())==oid,k
            published=digest(p)
            if export:
                to=export/k
                to.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(p,to)
        pub='match' if published==exp else 'version_difference' if oid else 'missing_cache'if '/.runtime/' in k else 'missing_weight' if k.endswith('joblib')else 'missing'
        stage=('E3 raw' if '/.runtime/'in k else 'E3 absolute' if k.endswith('model_pipeline.joblib') else 'E1 N02 / E3 physical' if k=='Node/step1/analysis_windows.csv' else 'E2 / E3' if k.startswith('step8') else 'E3 evidence')
        effect={'match':'原版校验可用','version_difference':'公开字节不同，定位字段或文档版本，禁止覆盖本地','missing_cache':'公开树无遥测，保留冻结窗审计','missing_weight':'无绝对工件，保留 E1 和 E2','missing':'仅可回放公开表'}[pub]
        result.append(dict(item=i,path=k,expected_sha256=exp,actual_sha256=a,status=status,affected_stage=stage,reason='本地 '+status+'。'+effect,public_blob=oid,public_sha256=published,public_status=pub,role=row['use']))
    assert len(result)==len({x['path']for x in result})==739
    write(out/'availability.csv',result);write(out/'public_versions.csv',extras)
    print(json.dumps(dict(public_commit=commit,local=Counter(a['status']for a in result),public=Counter(a['public_status']for a in result),extra_versions=len(extras))))
if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument('--out',type=Path,required=True)
    cli.add_argument('--git-repo',type=Path,required=True)
    cli.add_argument('--export',type=Path)
    a=cli.parse_args()
    if a.export:assert a.export.resolve().is_relative_to(R/'.runtime')
    build(a.out,a.git_repo,a.export)
