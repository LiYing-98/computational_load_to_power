"""Read-only checks against the two authenticated historical trees. No checkout."""
import argparse,csv,collections,hashlib,json,subprocess,os,sys,platform,datetime,importlib.metadata
from pathlib import Path
def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p):
    with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def dump(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def save(p,x):
    with open(p,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(x[0]),lineterminator='\n'); w.writeheader(); w.writerows(x)
def git(r,*cmd):
    return subprocess.check_output(['git','--no-optional-locks','-C',r,*cmd],env={**os.environ,'GIT_NO_LAZY_FETCH':'1'})
def snapshot(r):
    g=git(r,'status','--porcelain=v1','-z','-uall','--','.',':(exclude)Training/step4/revision')
    return dict(branch=git(r,'branch','--show-current').decode().strip(),head=git(r,'rev-parse','HEAD').decode().strip(),
      outside_revision_status_sha256=hashlib.sha256(g).hexdigest(),status_counts=dict(collections.Counter(z[:2].decode(errors='replace') for z in g.split(b'\0') if z)),
      time=datetime.datetime.now().astimezone().isoformat(),python=platform.python_version(),packages={n:importlib.metadata.version(n) for n in ['numpy','pandas','matplotlib','scipy','Pillow']})
def check(r,o,kit,end=False):
    s=r/'Training/step4';t=s.parent;b=s/'.runtime/release_step4/readback';a=o/'audit';a.mkdir(parents=True,exist_ok=True)
    state=snapshot(r)
    if not end:dump(a/'start.json',state)
    else:
        old=json.loads((a/'start.json').read_text(encoding='utf-8'))
        dump(a/'end.json',state);assert all(state[k]==old[k] for k in old if k!='time')
        for m in rows(a/'inputs.csv'):assert sha(r.parent/m['project_path'])==m['sha256'],m['project_path']
        print('protected inputs and Git status unchanged');return
    def call(p,name,*args):
        result=subprocess.check_output([sys.executable,'-B',p,*args]);(a/name).write_bytes(result);return result
    assert sha(kit/'inputs/source_index.csv')=='90378d098d80cc5ed6ee0f7a542ea3725ee9c732368660d28b21694fa65b2932'
    for name,repo,mode in [('local',r,'CORE_ONLY'),('public',b,'PUBLIC_FULL')]:
        rec=json.loads(call(kit/'inputs/preflight.py','preflight_'+name+'.json','--repo',repo))
        assert rec['status']==mode and rec['core']['variant']==name
        if name=='public':assert git(repo,'rev-parse','HEAD').decode().strip()==rec['reference']
        print(name,mode,rec['crosscheck']['matched'],flush=True)
    call(kit/'examples/check_examples.py','kit_examples.txt')
    splits=collections.defaultdict(list)
    for row in rows(s/'audit/splits.csv'):splits[row['split_id']].append(row)
    jobs={j['run_id']:j for j in rows(s/'results/jobs.csv')}
    n=rows(t/'step1/nlr/runs.csv');x=rows(t/'step2/survey/x04_runs.csv')
    for data,f in [(n,'session_id'),(n,'original_job_id'),(x,'source_run_sha256'),(x,'trace_sha256'),(x,'watts_sha256')]:
        assert len({v[f] for v in data if v[f]})==len(data)
    assert not any(j['duplicate_of'] for j in x)
    groups={j['run_id']:'NLR-'+j['original_job_id'] for j in n}|{j['run_id']:'X-'+j['source_run_sha256'][:12] for j in x}
    assert len(set(groups.values()))==len(jobs)==297
    assert collections.Counter(j['quality'] for j in jobs.values())==dict(full=46,PASS_MAIN=122,PASS_LIMITED=129)
    out=[]
    for key,part in splits.items():
        sig=hashlib.sha256(json.dumps(sorted((z['group_id'],z['role'],z['reason']) for z in part),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        test=[jobs[z['run_id']] for z in part if z['role']=='test']
        u=test[0];mode=part[0]['protocol']
        assert len(test)==1 or mode=='block'
        assert len(part)==len(set(z['group_id'] for z in part))==sum(j['source']==u['source'] for j in jobs.values())
        for z in part:
            j=jobs[z['run_id']]
            assert sig==z['membership_digest'] and groups[j['run_id']]==j['group_id']==z['group_id'] and j['source']==u['source']
            same=j['active_cards']==u['active_cards']
            ok=j['gpu']==u['gpu'] and j['quality']!='PASS_LIMITED'
            allow=ok and (mode not in ('same','prior') or same) and (mode!='prior' or (j['end_local'] and j['end_local']<u['start_local']))
            held=same if mode=='block' else j['run_id']==u['run_id']
            assert z['role']==('test' if ok and held else 'train' if allow else 'exclude')
        out.append(dict(split_id=key,protocol=mode,membership_sha256=sig,n=len(part),test=len(test),train=sum(z['role']=='train' for z in part),leaks=0,check='PASS'))
    save(a/'group_audit.csv',out);print('groups',len(out),sum(z['n'] for z in out),flush=True)
    assert len(out)==390
    paths={}
    def record(p,source,ref=None):
        h=sha(p); rel=p.relative_to(r.parent).as_posix()
        if ref:assert h==ref,rel
        paths[rel]=dict(project_path=rel,bytes=p.stat().st_size,sha256=h,source=source)
    for row in rows(s/'reproducibility/inputs.csv'):record(r.parent/row['project_path'],'upstream',row['sha256'])
    for row in rows(s/'reproducibility/outputs.csv'):record(s/row['path'],'local',row['sha256'])
    record(s/'reproducibility/outputs.csv','local')
    for p in sorted((b/'Training/step4').rglob('*')):
        if p.is_file():record(p,'published')
    for p in sorted(kit.rglob('*')):
        if p.is_file():record(p,'kit_checksum_only_for_review')
    for p in sorted((s/'.runtime/mesh').rglob('*.npz')):record(p,'mesh')
    save(a/'inputs.csv',list(paths.values()))
    print('protected',len(paths),flush=True)
    call(b/'Training/step4/review.py','historical_review.txt')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--kit',type=Path);p.add_argument('--end',action='store_true');a=p.parse_args();r=a.repo.resolve()
    check(r,a.out.resolve(),(a.kit or r.parent/'.runtime/Training_step4_revision_kit_1c07354e').resolve(),a.end)
