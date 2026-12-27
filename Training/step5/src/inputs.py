"""Check the fixed commit, reproduce packaged checks and guard the historical workspace."""
from common import *
import subprocess,platform,zipfile,shutil,importlib.metadata,argparse,difflib
def git(repo,*args):
    return subprocess.check_output(['git','--no-optional-locks','-C',str(repo),*args],
        env=dict(os.environ,GIT_OPTIONAL_LOCKS='0',GIT_NO_LAZY_FETCH='1'))
def status():
    raw=git(R,'status','--porcelain=v1','-z','-uall','--','.',':(exclude)Training/step5')
    return dict(branch=git(R,'branch','--show-current').decode().strip(),head=git(R,'rev-parse','HEAD').decode().strip(),
       outside_step5_counts=dict(collections.Counter(t[:2].decode() for t in raw.split(b'\0') if t)),outside_sha256=sha(raw))
def kitcmd(out,cmd):
    r=subprocess.run([sys.executable,'-B',*cmd],cwd=K,capture_output=True)
    if r.stderr:print(r.stderr.decode('utf8')[:500])
    root(out).write_bytes(r.stdout)
    return r.returncode
def locate(n):
    if n.startswith('CPU/'):return R/'CPU/step3/.runtime/public_step3/files/README.md'
    if 'step2/revision/' in n:return T/'step2/revision/.runtime/release_revision/readback'/n
    return T/'step2/.runtime/release_step2/readback'/n
def versions():
    start=load(S/'audit/start.json')
    snap=status();save('audit/begin.json',dict(**snap,time=now()))
    if O==S:assert all(start[k]==v for k,v in snap.items())
    # Later replay may follow unrelated changes. Always protect the live start-to-finish snapshot.
    assert git(REFERENCE,'rev-parse','HEAD').strip().decode()==BASE
    assert kitcmd('audit/package.txt',['tools/check.py'])==0
    rc=kitcmd('audit/preflight.json',['inputs/preflight.py',str(R)])
    assert rc in (0,1)
    assert kitcmd('audit/synthetic_precheck.txt',['examples/check.py'])==0
    local=load(O/'audit/preflight.json')
    assert len(local['files'])==35 and local['version']==BASE
    paths=[v['path'] for v in read(K/'inputs/files.csv')]
    gitids={z.split(b'\t')[1].decode():z.split(b'\t')[0].split()[-1].decode() for z in git(REFERENCE,'ls-tree','-z','-r',BASE,'--',*paths).split(b'\0') if z}
    assert len(gitids)==len(paths)
    info=[];deltas=[];others=[]
    for t in read(K/'inputs/files.csv'):
        n=t['path'];a=R/n;state=local['files'][n]
        b=a if state=='PUBLIC' else locate(n)
        raw=b.read_bytes()
        assert sha(raw)==t['sha256'] and len(raw)==int(t['public_bytes']),n
        assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==gitids[n],n
        f=root('.runtime/pinned/'+n)
        if f.exists():assert digest(f)==t['sha256']
        else:f.write_bytes(raw)
        note='逐字节相同'
        if state!='PUBLIC':
            others.append(b)
            if n.endswith('.csv'):
                A=read(a);B=read(b);assert len(A)==len(B)
                changes=collections.Counter(k for x,y in zip(A,B) for k in set(x)|set(y) if x.get(k)!=y.get(k))
                assert set(changes)<={'member_index','trace_sha256','license_ref'}
                for key,num in sorted(changes.items()):
                    deltas.append(dict(path=n,field=key,changed=num,rows=len(A),effect='授权以固定版为准' if key=='license_ref' else '本机定位信息不用于计量、分组或评分'))
                note='仅许可说明调整，按固定版' if 'license_ref' in changes else '仅成员号与追溯哈希，72 行其余字段同值'
            else:
                a0=a.read_text(encoding='utf-8-sig').splitlines();b0=b.read_text(encoding='utf-8-sig').splitlines()
                diff=[t for t in difflib.ndiff(a0,b0) if t.startswith(('- ','+ '))]
                note={'CPU/step3/README.md':'公开导读、文件链接与重放说明。无推理参数移植',
                      'Training/step2/survey/report.md':'新增发布说明','Training/step2/revision/results/z12/report.md':'许可及上游引用说明核对，均为 46 次、299 机次'}[n]
                for i,line in enumerate(diff):deltas.append(dict(path=n,field='line'+str(i),changed=line[:1],rows=len(a0),effect=note,text=line[2:]))
        info.append(dict(path=n,scope=t['scope'],commit=BASE,local_state=state,actual_sha256=digest(a),resolved_sha256=sha(raw),
            from_file=pathref(b),git_blob=gitids[n],resolution=note,pinned='EXACT'))
    put('audit/versions.csv',info);put('audit/differences.csv',deltas)
    assert kitcmd('audit/preflight_fixed.json',['inputs/preflight.py',str(PIN)])==0
    p=load(O/'audit/preflight_fixed.json')
    assert set(p['files'].values())=={'PUBLIC'} and p['counts']==local['counts']
    assert (K/'review/NLR_NOTICE.md').read_bytes()==(T/'step2/sources/NLR_NOTICE.md').read_bytes()
    root('audit/NLR_NOTICE.md').write_bytes((K/'review/NLR_NOTICE.md').read_bytes())
    save('reproducibility/environment.json',dict(python=platform.python_version(),os=platform.system(),arch=platform.machine(),
        git=git(R,'--version').decode().strip(),package={n:importlib.metadata.version(n) for n in ['numpy','pandas','scipy','matplotlib','Pillow']},
        font='Microsoft YaHei',seed=51226,seed_use='tests/isolation.py order perturbation only',threads=1,git_fixed=BASE))
    print('Resolved 35 fixed objects',collections.Counter(v['local_state'] for v in info),flush=True)
    return others+[R/n for n in paths]
def protected(extras):
    d={};need={}
    def add(p,source,ref=None):
        n=p.relative_to(W).as_posix();need[n]=source
        if ref is not None:
            if n in d:assert d[n]==ref
            d[n]=ref
    for z in read(PREV/'audit/protected.csv'):add(W/z['project_path'],'inherited',z['sha256'])
    assert digest(PREV/'audit/outputs.csv')=='a194749f8cff7bc180da7a45d1a6ef4e89bb26049b9ae75ea18135c575c82ad0'
    for z in read(PREV/'audit/outputs.csv'):add(PREV/z['path'],'revision_2',z['sha256'])
    add(PREV/'audit/outputs.csv','revision_2')
    pub=REFERENCE/'Training/step4/revision_2'
    assert digest(pub/'PUBLIC_MANIFEST.csv')=='bd5a9517e118899c1cd5af36e76052b4df99a1ad70265ca776ed86e72c1c08cc'
    for z in read(pub/'PUBLIC_MANIFEST.csv'):add(pub/z['path'],'fixed_revision2',z['sha256'])
    add(pub/'PUBLIC_MANIFEST.csv','fixed_revision2')
    for f in K.rglob('*'):
        if f.is_file():add(f,'kit')
    for p in extras:add(p,'specified')
    for p in [ARCHIVE,CACHE/'index.csv',SURVEY/'X09_zip',SURVEY/'X09_meta',SURVEY/'X09_paper',T/'step1/sources/nlr_map.csv',T/'step1/nlr/runs.csv',T/'step1/nlr/paper.csv',
              R/'Node/step4/evidence/sources.csv',R/'Node/step4/kestrel/training.csv',R/'Node/step4/kestrel/report.md',R/'Node/step4/kestrel/hosts.csv',
              R/'CPU/step3/02_data_audit/hardware_inventory.csv',R/'CPU/step3/02_data_audit/sku_specifications.csv',R/'CPU/step3/02_data_audit/source_audit_summary.csv']:
        add(p,'additional')
    for z in read(N/'channels.csv'):add(CACHE/(z['channel_id']+'.npz'),'aligned_raw',z['cache_sha256'])
    for z in read(O/'audit/extra_inputs.csv') if (O/'audit/extra_inputs.csv').exists() else []:add(R/z['path'],'other',z['sha256'])
    ls=[]
    for n in sorted(need):
        p=W/n;h=digest(p)
        assert n not in d or d[n]==h,n
        ls.append(dict(project_path=n,source=need[n],bytes=p.stat().st_size,sha256=h))
    put('reproducibility/protected.csv',ls)
    print('checked protected inputs',len(ls),flush=True)
def finish():
    t=status();start=load(O/'audit/begin.json')
    assert all(t[k]==start[k] for k in t)
    x=read(O/'reproducibility/protected.csv')
    for r in x:
        p=W/r['project_path']
        assert p.stat().st_size==int(r['bytes']) and digest(p)==r['sha256'],p.name
    for z in read(O/'audit/external/other_protected.csv'):
        assert digest(W/z['path_from_workspace'])==z['sha256']
    save('audit/end.json',dict(**t,time=now(),protected=len(x),extra_readonly=2,result='PASS'))
    print('unchanged',len(x))
if __name__=='__main__':
    if '--end' in sys.argv:finish()
    else:protected(versions())
