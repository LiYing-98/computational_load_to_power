"""Lock the inherited expectations and the task before candidate runs."""
from startup import *
import shutil,re,csv,ast,io
def setup():
 t=N/'audit'
 for k in ['src','tests','configs','contracts','JointPower_step2_revision_执行包','JointPower_step2_revision_1_1_执行包','JointPower_step2_revision_1_1_执行包.zip','__init__.py','run.py','migrate.py','verify.py','review/replicate.py','review/offline.py','review/archive.py']:
  x=B/k
  for p in (x.rglob('*') if x.is_dir() else [x]):
   if not p.is_file() or p.name in ('initstage.py',) or '__pycache__' in p.parts:continue
   q=N/p.relative_to(B);assert not q.exists(),q;q.parent.mkdir(parents=True,exist_ok=True)
   if p.suffix=='.py' and '执行包' not in k:
    s=re.sub(r'\brevision_1_1\b','revision_1_1_1',p.read_text('utf-8-sig')).replace('JP2R-state-3','JP2R-state-4')
    if k.startswith('review/'):s=s.replace('JointPower-step2-revision-1.1','JointPower-step2-revision-1.1.1').replace('ff4f08b95282c2dfe53ac4f0777d85ad9cff0a60','9282fc52f11964b6955548bb4627a0cd47eab30e').replace('JointPower_step2_revision_1_1_review.zip','JointPower_step2_revision_1_1_1_review.zip')
    q.write_bytes(s.encode())
   else:shutil.copyfile(p,q)
 for k,h in read(B/'audit/plan11/lock.json')['files'].items():
  if not (N/k).exists():
   (N/k).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(B/k,N/k)
  assert sha(N/k)==h
 for k in ['audit/plan11/lock.json','audit/protect/anchor.json','logs/prior11_evidence.json','logs/prior11_state.json','logs/prior11_reference.json']:
  (N/k).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(B/k,N/k)
 p=N/'tests/lockbase.py'
 s=p.read_text().replace("B=N.parent/'revision';K=N/'JointPower_step2_revision_1_1_执行包'","B=N.parent/'revision_1_1';K=N/'JointPower_step2_revision_1_1_1_执行包'")
 s=s[:s.index('W=R.parent')]+s[s.index('def sha'):s.index('def base():')]+s[s.index('def protect():'):]
 s=s.split("if __name__")[0]+"if __name__=='__main__':protect()\n"
 p.write_bytes(s.encode())
 print('Prepared candidate skeleton')
def prereg():
 t=N/'audit'
 cases={}
 def add(key,names,rule,neg=False):
  for i in names.split():
   cases[key+'/'+i]=dict(rule=rule,negative=neg)
 add('SER-01','inventory','each stable output classified with digest and reader, full deterministic chain included')
 add('SER-02','atomic csv gzip strict','binary atomic replacement, fixed UTF8 JSON and CSV, fixed gzip metadata, finite and unique')
 for env in ['lf','crlf']:
  add('SER-03',' '.join(env+'.'+n for n in ['clean','partial','repeat1','repeat2','readonly']),'real isolated subprocess with emulated default text translation; same bytes JSON types and status as original; --record then read')
 add('SER-04','value type field unit exit duplicate newline','mutate one element at a time, require rejection on raw evidence/semantic path, restore and pass',True)
 for r in csv.DictReader((N/K/'reference/tracks.csv').open(encoding='utf-8-sig')):
  q=r['case']+'/'+r['track']
  add('CHK-01',q,'new distinct identity, layer, fresh calls and cut/pause/checkpoints per reference/tracks.csv')
  if r['execution']=='resume':add('CHK-01',q+'.restart','paired uninterrupted and restart agree by event/window, identity in each run and state')
  add('CHK-02',q,'unchanged vs 1.1 all six physical tables incl summary; check event integrals full precision, limits and cooling')
 add('CHK-01','partial trace','R4 35 windows, C H01 104476+3 ages, transitions and midnight')
 add('CHK-02','shortage','B 40 s, 1.263089 kWh thermal, no overtemperature, low/high=26/44')
 add('CHK-03','roles cli23 compare16 old94','unmodified kit tools succeed, 94 inherited requirements by pinned ID, no failures or blocks')
 add('CHK-04','preflight protected','preflight fresh unpacked package integrity, tamper rollback, recovery; original file comparison; mandatory external final readback')
 save(t/'plan_root111.json',cases)
 old=read(B/'audit/tests.json')
 ids={i:dict(requirement=r['requirement'],negative=r['negative'],expected=r['expected']) for i,r in old.items()}
 assert len(ids)==3419
 (t/'original_ids.json.gz').write_bytes(gzip.compress(json.dumps(ids,ensure_ascii=False).encode(),mtime=0))
 files=[*sorted(t.glob('plan_*111.json')),t/'original_ids.json.gz',N/K/'SHA256SUMS.txt',N/K/'reference/requirements_1_1.csv',N/K/'templates/acceptance_delta.csv',N/K/'reference/tracks.csv']
 save(t/'plan111.lock',dict(time_ns=time.time_ns(),source=sha(B/'audit/tests.json'),source_manifest=sha(B/'manifest.json'),files={f.relative_to(N).as_posix():sha(f) for f in files},scope='prior11 source receipts and expectations only historical; no old run used as new; physical and dispatch models unchanged; new recovery protocol and ledger re-run all tracks'))
 print(sha(t/'plan111.lock'))
if __name__=='__main__':prereg();setup()
