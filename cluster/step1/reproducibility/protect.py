"""Read only upstream. Cover local research trees + explicitly referenced cached inputs."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import os,hashlib,sys,json,csv,subprocess
R=Path(__file__).resolve().parents[1]
A=R/'audit'
ROOT=R.parents[1]
N=ROOT/'Node/step6'
temp=R/'.runtime/work'
def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p):
    with p.open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def read(p):return json.loads(p.read_bytes())
def write(p,obj):
    with p.open('x',encoding='utf8',newline='\n')as f:json.dump(obj,f,ensure_ascii=False,indent=2,sort_keys=True)
def scan(stage):
    old=read(N/'audit/frozen_after.json')
    paths=set()
    for folder in old['folders']+['Node/step6']:
        for d,sub,names in os.walk(ROOT/folder):
            sub[:]=[s for s in sub if s not in old['excluded'] and not (Path(d)/s).is_symlink()]
            paths.update((Path(d)/s).relative_to(ROOT).as_posix() for s in names if not (Path(d)/s).is_symlink())
    sources=rows(N/'audit/sources.csv')+rows(N/'audit/pinned_inputs.csv')
    paths.update(x['path'] for x in sources)
    paths=sorted(paths)
    with ThreadPoolExecutor(6)as ex:current=dict(zip(paths,ex.map(lambda p:sha(ROOT/p),paths)))
    write(temp/(stage+'.json'),current)
    man=N/'reproducibility/manifest.csv'
    sources+=[dict(path='Node/step6/'+x['path'],sha256=x['sha256']) for x in rows(man)]
    sources+=[dict(path=x['upstream_path'],sha256=x['sha256']) for x in rows(R/'examples/sources.csv')]
    issues=[x['path'] for x in sources if current.get(x['path'])!=x['sha256']]
    prev=read(temp/'before.json')
    diff=[p for p in sorted(set(prev)|set(current)) if prev.get(p)!=current.get(p)]
    status=subprocess.check_output(['git','--no-optional-locks','status','--porcelain','--untracked-files=normal'],cwd=ROOT)
    def outside(s):return [x for x in s.splitlines() if not x[3:].startswith(b'cluster/')]
    same=outside(status)==outside((temp/'status.before').read_bytes())
    summary=dict(files=len(current),manifest_sha256=sha(temp/(stage+'.json')),folders=old['folders']+['Node/step6'],
        excluded_dirs=old['excluded'],plus_explicit_sources=True,step6_manifest=sha(man),pinned_rows=len(sources),
        mismatches=issues,changes=diff,git_outside_cluster_unchanged=same)
    print(summary,flush=True);write(A/('freeze_'+stage+'.json'),summary)
    if diff or issues or not same:raise SystemExit(1)
if __name__=='__main__':
    if sys.argv[1] not in ('before','after'):raise ValueError('before or after')
    scan(sys.argv[1])
