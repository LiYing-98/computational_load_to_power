"""Portable readback of the supplied execution kit, legacy receipts and prior probes."""
from pathlib import Path
import ast,json,sys,hashlib,csv,gzip,zipfile,io,re
N=Path(__file__).resolve().parents[1];sys.path.insert(0,str(N/'tests'))
from stable111 import atomic,encode,load_json as read,loads,require_bytes
U=N/'JointPower_step2_revision_1_1_1_执行包';A=N/'audit';B=A/'baseline111'
LOCK='021abb5825d6bcd1e7b824eacfa056c22ca9aa7a5f26525716d1a97f36b4b5b6'
MF='ebb00daebd29ebd8e1ff056b89b221b8f5b4bbfb1c70a96589d55fb47ac51e3e'
COMMIT='9282fc52f11964b6955548bb4627a0cd47eab30e'
def sha(f):
 with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as s:return list(csv.DictReader(s))
def pre():
 assert __debug__ and sha(A/'plan111.lock')==LOCK
 lock=read(A/'plan111.lock')
 assert lock['source_manifest']==MF
 for k,h in lock['files'].items():assert sha(N/k)==h,k
 f=read(B/'fixed.json')
 assert f['manifest']==MF and f['items']==3044 and not f['wrong'] and f['commit']==COMMIT
 assert f['zip']=='c2da190778a1a21d8931d701efb4c5be0cb32f85fe20bc4e5eddc16e345e6195'
 assert sum(k.endswith('model_pipeline.joblib') for k in f['dependencies'])==2 and all(f['dependencies'].values())
 for root in (U,U/'prior'):
  for ln in (root/'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
   h,k=ln.split('  ',1);assert sha(root/k)==h,k
 kit={}
 with zipfile.ZipFile(U.with_suffix('.zip')) as z:
  assert set(z.namelist())=={f.relative_to(N).as_posix() for f in U.rglob('*') if f.is_file()}
  for k in z.namelist():
   p=N/k;data=z.read(k);s=data.decode('utf-8-sig')
   assert data==p.read_bytes() and s.strip() and k not in kit,k
   detail=dict(sha256=sha(p),lines=len(s.splitlines()),characters=len(s))
   if p.suffix=='.py':
    code=ast.parse(s);detail.update(functions=[n.name for n in ast.walk(code) if isinstance(n,ast.FunctionDef)],assertions=sum(isinstance(n,ast.Assert) for n in ast.walk(code)))
   elif p.suffix=='.csv':
    rr=list(csv.reader(io.StringIO(s)));assert all(len(v)==len(rr[0]) for v in rr),k
    detail.update(header=rr[0],records=len(rr)-1)
   elif p.suffix=='.json':
    raw=read(p);detail['structure']=list(raw) if isinstance(raw,dict) else len(raw)
   elif p.suffix=='.md':detail['headings']=re.findall(r'^#+ (.+)$',s,re.M)
   elif p.suffix=='.html':
    txt=re.sub(r'<[^>]+>','',s)
    assert '暂缓整包正式冻结' in txt and '5,361' in txt and '日志' in txt
   elif p.suffix=='.log':
    raw=loads(s.splitlines()[-1]);assert len(raw['commands'])==40
   kit[k]=detail
 assert len(kit)==49
 old=read(A/'original_ids.json.gz')
 assert {v['requirement'] for v in old.values()}=={r['id'] for r in rows(U/'reference/requirements_1_1.csv')}
 assert len(old)==3419 and sum(x['negative'] for x in old.values())==1470
 obs={}
 for k in 'kit roles cli23 compare16 oldfull ledger gpu oldcli oldser reference combined'.split():
  rec=read(B/(k+'.json'));p=B/(k+'.out')
  assert rec['exit']==0 and rec['t0']<rec['t1'] and rec['out']==sha(p) and rec['err']==sha(B/(k+'.err')),k
  s=p.read_text(encoding='utf8');obs[k]=loads(s.splitlines()[-1] if k=='oldfull' else s)
 oldfull=obs['oldfull'];assert oldfull['mode']=='full' and oldfull['status']=='PASS' and len(oldfull['commands'])==40 and all(c['exit']==0 for c in oldfull['commands'])
 prior=loads(oldfull['commands'][-1]['stdout'].strip().splitlines()[-1])
 assert prior['passed']==len(old) and prior['requirements']==94 and prior['expected_rejections']==1470
 assert obs['ledger']['inconsistent']==['L4+B'+str(i) for i in range(6)]
 assert obs['gpu']['flagged_false_with_selected_dependents']==20 and obs['gpu']['selected_fields_per_selector']=={'5':20}
 assert obs['oldcli']['experiment']['false_acceptance'] is True and len(obs['oldcli']['original_cli'])==23
 for group in ('reference','combined'):
  for faulty in ('boolean_as_integer','altered_runtime_calls_before_seal'):assert obs[group][faulty]['accepted'] is True
 lf=read(B/'lf111.json')
 assert [c['exit'] for c in lf['commands']]==[0,0,1,0] and 'stage aggregate counts or evidence drift' in lf['commands'][2]['err']
 assert lf['before']-lf['after']==lf['crlf']==5361 and lf['new']==read(U/'prior/evidence/serialization_probe.json')['bytes']['after_sha']
 assert obs['oldser']['bytes']['equal'] is True and obs['oldser']['os']=='Windows'
 return dict(task_zip=sha(U.with_suffix('.zip')),members=kit,plan=LOCK,records={p.name:sha(p) for p in sorted(B.iterdir()) if p.is_file()},history=prior)
if __name__=='__main__':
 r=pre();p=A/'materials111.json'
 if '--record' in sys.argv:atomic(p,encode(r))
 require_bytes(p,encode(r));print('KIT and original probes PASS',len(r['members']))
