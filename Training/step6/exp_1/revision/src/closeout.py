"""Confirm the live checkout, protected upstream bytes and the pinned external views. Does not modify inputs or Git."""
from base import *
from pathlib import Path
def compare_status(pre,current,snapshot):
    if snapshot is None:return None
    start=Path(snapshot).read_bytes()
    assert sha(start)==pre['workspace']['sha256']
    old={n for n in start.split(b'\x00')if n};new={n for n in current.split(b'\x00')if n}
    def changes(t):
        # Publish summary groups only. Do not publish other tasks' raw filenames.
        return dict(total=len(t),sha256=sha(b'\0'.join(sorted(t))),
            by_scope=Counter(' '.join([v[:2].decode(),'/'.join(v[3:].decode('utf-8','replace').split('/')[:3])])for v in t))
    return dict(original_status_entries=len(old),current_status_entries=len(new),added=changes(new-old),removed=changes(old-new),
       original_entries_intact=old<=new,all_differences_in_other_project=all(n.startswith(b'?? External/Cooling/step1/')for n in old^new),
       observation='只比对状态路径与计数，未读取无关任务内容。保留原始仓库差异，不能将它称为仓库状态完全相同。')
def run(snapshot=None):
    project=B.parents[3];direct=B.parent
    env=dict(os.environ,GIT_OPTIONAL_LOCKS='0',GIT_NO_LAZY_FETCH='1')
    pre=read(B/'audit/begin.json')
    def git(*cmd):return subprocess.check_output(['git','-C',str(project),*cmd],env=env)
    raw=git('status','--porcelain=v1','-z','-uall','--','.',':(exclude)Training/step6/exp_1/revision')
    using=dict(branch=git('branch','--show-current').decode().strip(),commit=git('rev-parse','HEAD').decode().strip(),
            counts=Counter(n[:2].decode()for n in raw.split(b'\0')if n),sha256=sha(raw))
    pin=rows(B/'audit/inputs.csv');base=rows(B/'audit/protected.csv')
    assert len(base)==918 and len(pin)==332
    issues=defaultdict(list)
    for r in base:
        p=project/r['path']
        if not p.is_file()or sha(p)!=r['sha256']:issues['upstream'].append(r['path'])
    for r in pin:
        prior=r['stage']=='fixed';n=r['path'];local=(project if prior else direct)/n
        path=(F if prior else E)/n
        if not local.is_file()or sha(local)!=r['local']:issues['working'].append(n)
        if not path.is_file()or sha(path)!=r['expected']:issues['selected'].append(n);continue
        b=path.read_bytes()
        if hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()!=r['blob']:issues['blob'].append(n)
    compare=read(B/'tests/raw.json')['hashes']
    inputs=dict(raw312=project/'CPU/step2/01_data/raw/dataset.zip',index=project/'Training/step1/.runtime/nlr/index.csv',
        range302=direct/'.runtime/302_202509.part',step5=project/'Training/step5/results/meter/host_windows.csv')
    for n,p in inputs.items():
        if not p.is_file() or sha(p)!=compare[n]:issues['raw'].append(n)
    k=kit()
    names={'exp_in_situ':(k/'tools/check.py','--exp',direct),'original_verifier_isolated':(E/'src/verify_delivery.py',)}
    calls={}
    for label,items in names.items():
        p=subprocess.run([sys.executable,'-B',*map(str,items)],cwd=k if len(items)>1 else E,env=env,capture_output=True)
        calls[label]=dict(tool_sha256=sha(items[0]),exit=p.returncode,stdout=p.stdout.decode('utf8'),stderr=p.stderr.decode('utf8'))
        if p.returncode:issues['baseline_exit'].append(label)
    if sha(B/'audit/protocol.md')!=pre['protocol_sha256']:issues['rules'].append('protocol.md')
    delta=compare_status(pre,raw,snapshot)
    same_history=using['branch']==pre['workspace']['branch'] and using['commit']==pre['workspace']['commit']
    result=dict(utc=now(),upstream_bytes='PASS'if not issues else 'FAIL',branch_commit_same=same_history,
        status_delta=delta,status='PASS' if not issues and pre['workspace']==using else 'REVIEW',
        scope='Git status before/after excludes Training/step6/exp_1/revision only. Earlier content checked by file digest.',
        workspace=using,same_status=using==pre['workspace'],protected=len(base),inputs=Counter(r['stage']for r in pin),pinned_blobs=len(pin),raw_inputs=len(inputs),
        prior_distinct_versions=[r['path']for r in pin if r['expected']!=r['local']],calls=calls,issues=issues)
    return result
if __name__=='__main__':
    g=run(sys.argv[sys.argv.index('--snapshot')+1] if '--snapshot' in sys.argv else None)
    print(json.dumps({k:v for k,v in g.items()if k!='calls'},ensure_ascii=False))
    if '--record'in sys.argv:save('audit/end.json',g,True)
    if g['status']!='PASS':raise SystemExit(1)
