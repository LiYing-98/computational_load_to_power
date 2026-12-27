"""Create an isolated fresh run. Inputs must match the pinned bytes. No checkout, network, training or writes to previous stages."""
import argparse,os,sys,hashlib,subprocess,zipfile,json,csv,shutil,datetime
from pathlib import Path
if not __debug__:raise SystemExit('Use Python 3.12 with assertions enabled.')
B=Path(__file__).resolve().parents[1]
PROJECT=B.parents[3] if len(B.parents)>=4 and B.parent.name=='exp_1' else B/'external_project'
def sha(p):
    with p.open('rb')as h:return hashlib.file_digest(h,'sha256').hexdigest()
def write(path,v):
    with path.open('x',encoding='utf8')as f:json.dump(v,f,ensure_ascii=False,indent=2)
def extract(zip_path,dest):
    with zipfile.ZipFile(zip_path)as f:
        for x in f.infolist():
            p=(dest/x.filename).resolve();assert p.is_relative_to(dest)and ':'not in x.filename
            if x.is_dir():continue
            p.parent.mkdir(parents=True,exist_ok=True)
            with p.open('xb')as v:v.write(f.read(x))
def read(n):return json.loads(Path(n).read_bytes())
def rows(n):
    with n.open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def start(a):
    u=a.dest.resolve()
    if u.exists():raise ValueError('Choose a new directory for each replay')
    if any(u.is_relative_to(x) for x in (a.project.resolve(),a.exp.resolve(),B)) and not u.is_relative_to(B/'.runtime'):raise ValueError('Use an isolated directory outside the research repository or under this revision/.runtime')
    u.mkdir(parents=True)
    z=a.kit.resolve();k=u/'package';src=a.exp.resolve();tree=a.fixed.resolve()
    if z.is_file():
        assert sha(z)==read(B/'audit/begin.json')['zip']
        extract(z,k)
    else:k=z
    for n,h in read(B/'audit/begin.json')['kit'].items():assert sha(k/n)==h,n
    rev=u/'old_review';extract(next((k/'review').glob('*.zip')),rev)
    E=u/'exp';F=u/'fixed';O=u/'run';O.mkdir()
    for row in rows(B/'audit/inputs.csv'):
        stage=row['stage']=='exp';n=row['path'];d=(E if stage else F)/n;names=[src/n]if stage else[tree/n]
        if not stage and a.alternate:names.append(a.alternate.resolve()/n)
        valid=next((p for p in names if p.is_file()and sha(p)==row['expected']),None)
        if not valid:raise ValueError('missing pinned input: '+n)
        assert d.resolve().is_relative_to(u)
        d.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(valid,d)
    for sub in ['config','prototype','src']:
        shutil.copytree(B/sub,O/sub,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for n in ('inputs.csv','protected.csv','begin.json','protocol.md','links.csv','NOTICE.md','observation.md'):
        (O/'audit').mkdir(exist_ok=True);shutil.copyfile(B/'audit'/n,O/'audit'/n)
    (O/'tests').mkdir(exist_ok=True)
    env={x:y for x,y in os.environ.items()if not x.startswith(('EX1_','REVR_','EXR_'))}
    if os.environ.get('EXR_BROWSER'):env['EXR_BROWSER']=os.environ['EXR_BROWSER']
    env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',MPLCONFIGDIR=str(u/'mpl'),EXR_BASE=str(E),
        EXR_PROJECT=str(a.project.resolve()),EX1_FIXED=str(F),EXR_KIT=str(k),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    commands=[]
    def call(tag,*args,cwd=O,code=0,bin=sys.executable):
        cmd=([bin,'-B']if bin==sys.executable else[bin])+[str(s)for s in args]
        d=subprocess.run(cmd,cwd=cwd,capture_output=True,env=env,timeout=3600)
        out=d.stdout.decode('utf-8','replace');error=d.stderr.decode('utf-8','replace')
        def redact(v):
            for path,name in [(k,'$KIT'),(u,'$WORK'),(B,'$STAGE'),(Path(sys.executable),'$PYTHON')]:
                v=v.replace(str(path),name)
            return v
        commands.append(dict(step=tag,command=[redact(s)for s in cmd],exit=d.returncode,expected=code,
                   stdout=redact(out),stderr=redact(error)))
        write(u/(tag+'.json'),commands[-1])
        print(tag,d.returncode,flush=True)
        if d.returncode!=code:raise RuntimeError(error[-650:]+' / '+out[-280:])
        return out
    call('kit',k/'tools/check.py','--exp',E,cwd=k)
    call('old_delivery',E/'src/verify_delivery.py',cwd=E)
    check=json.loads(call('historical',k/'tools/baseline.py',F,'--replay',cwd=k));assert check['status']=='PASS'
    call('selftest',k/'qa/check.py','--self-test',cwd=k)
    call('qa_before',k/'qa/check.py','--run',E/'prototype/qa_adapter.py','--save',O/'tests/old_15.json',cwd=k)
    q=json.loads(call('original_replay',rev/'replay.py',E,F,cwd=rev));assert(q['plans'],q['variants'],q['failed'])==(35,131,[])
    call('gate_old',k/'tools/gate.py',E,F,E/'prototype/run.py',O/'tests/probe_old.json',cwd=k,code=1)
    for s in ['before','boundary','observe','power','scales','terminal','capacity_audit','impacts','independent','page','page_math','figures','exam','compare','challenge','examples','limits','cent_check','portable']:
        call(s,O/('src/'+s+'.py'),*(['--archive']if s=='exam'else []))
    if a.raw:call('raw',O/'src/raw.py')
    if a.browser:call('browser',O/'src/web_test.cjs','ui',bin='node')
    data=[]
    # Compare all generated tables, images and response files. Receipts containing UTC or browser version are checked semantically.
    for p in sorted(O.rglob('*')):
        if not p.is_file():continue
        n=p.relative_to(O).as_posix();target=B/n
        if n.startswith(('config/','src/','prototype/'))or n in ('audit/inputs.csv','audit/protected.csv','audit/begin.json','audit/links.csv','audit/protocol.md','audit/NOTICE.md','audit/observation.md'):continue
        if n.startswith('tests/ui/'):target=B/n.replace('tests/ui/','tests/ui_02/')
        if not target.exists():raise ValueError('missing comparison record '+n)
        h=sha(p);first=sha(target)
        state='EXACT'if first==h else'DIFFERENT'
        if n in ('tests/exam_receipt.json','audit/first_plot.json') and state!='EXACT':
            old,new=read(target),read(p)
            for x in (old,new):x.pop('utc')
            if old==new:state='UTC_ONLY'
        if n.startswith('tests/ui/')and n.endswith('.png')and state!='EXACT':state='INSPECT_IMAGE'
        data.append(dict(path=n,archive=first,replay=h,result=state))
    count=sum(r['result']=='EXACT'for r in data)
    dif=[r['path']for r in data if r['result']not in ('UTC_ONLY','EXACT')]
    result=dict(status='PASS'if not dif else'REVIEW',commands=len(commands),compared=len(data),exact=count,
           utc_only=[x['path']for x in data if x['result']=='UTC_ONLY'],differences=dif,raw=a.raw,browser=a.browser)
    write(u/'summary.json',result);write(u/'comparison.json',data);write(u/'steps.json',commands)
    print(result)
    if dif:raise SystemExit(1)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--kit',type=Path,required=True,help='Original revision ZIP or its extracted root')
    p.add_argument('--dest',type=Path,required=True,help='New directory, never reused')
    p.add_argument('--exp',type=Path,default=B.parent)
    p.add_argument('--project',type=Path,default=PROJECT)
    p.add_argument('--fixed',type=Path,default=Path(os.environ.get('EX1_FIXED',PROJECT)))
    p.add_argument('--alternate',type=Path,help='Additional historical root, used only for byte-matched recovery before test execution')
    p.add_argument('--raw',action='store_true');p.add_argument('--browser',action='store_true')
    start(p.parse_args())
