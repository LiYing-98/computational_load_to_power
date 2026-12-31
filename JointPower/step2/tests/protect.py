from pathlib import Path
import hashlib,subprocess,platform,os,json,sys,importlib.metadata as md,shutil,psutil,collections,time
N=Path(__file__).resolve().parents[1];R=N.parents[1];O=R/'JointPower/step1/revision_1_3_2';A=N/'audit/baseline'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def git(*args):return subprocess.check_output(['git','--no-optional-locks',*args],cwd=R)
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=1),'utf8')
def get(p):return json.loads(p.read_bytes())
def run():
    remote=R.parent/'.runtime/jp132_pub_20261230_225652'
    state=git('status','--porcelain','--','.',':(exclude)JointPower/step2')
    files=set(get(O/'evidence/before.json')['files'])
    for folder in [O,R/'Workload/step2',R/'External/Cooling/step2/data/year_2026_01',N/'source',N/'JointPower_step2_执行包']:
        files.update(p.relative_to(R).as_posix() for p in folder.rglob('*') if p.is_file() and not {'local','.runtime','__pycache__'}.intersection(p.relative_to(folder).parts))
    listing={k:sha(R/k) if (R/k).is_file() else None for k in sorted(files)}
    same=[]
    if remote.exists():
        rb=remote/'readback'/O.relative_to(R)
        for p in rb.rglob('*'):
            if p.is_file() and p.name!='test.txt':
                key=p.relative_to(remote/'readback').as_posix()
                assert listing.get(key)==sha(p),key
                same.append(key)
        assert len(same)==1941
        save(A/'remote_verified.json',get(remote/'remote_verified.json'))
    d=dict(published_match=len(same),head=git('rev-parse','HEAD').decode().strip(),status_sha=hashlib.sha256(state).hexdigest(),git_counts=dict(collections.Counter(q[:2].decode() for q in state.splitlines())),python=platform.python_version(),exe=Path(sys.executable).relative_to(R).as_posix(),packages={p.metadata['Name']:p.version for p in md.distributions()},cpu=platform.processor(),threads=os.cpu_count(),total_RAM=psutil.virtual_memory().total,free_RAM=psutil.virtual_memory().available,disk_free=shutil.disk_usage(N).free,files=listing)
    original=A/'before.json'
    if not original.exists():
        save(original,d)
        (N/'local/status-before.txt').write_bytes(state)
    else:
        old=get(original)
        changes=sorted(k for k in old['files'].keys()|listing.keys() if old['files'].get(k)!=listing.get(k))
        save(A/'preservation.json',dict(files=len(files),changes=changes,status_same=d['status_sha']==old['status_sha'],head_same=d['head']==old['head'],missing=[k for k,v in listing.items() if not v],packages_same=d['packages']==old['packages'],published_match=len(same)))
        assert not changes,changes[:10]
    print(len(files),len(same),[k for k,v in listing.items() if not v][:5])
if __name__=='__main__':run()
