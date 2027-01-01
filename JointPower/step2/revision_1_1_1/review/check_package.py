"""Final external gate. Run from this folder's parent, optionally point at a separate receipt folder."""
import sys,os,zipfile,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from offline import commands,sha,N,read
from stable111 import loads,encode
D=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else N/'review'
def same(x,y):assert type(x) is type(y) and x==y,(x,y)
def valid(x,code=0):
 same(x['exit'],code)
 assert type(x['pid']) is int and x['pid']>0 and type(x['start_ns']) is type(x['end_ns']) is type(x['launcher_pid']) is int and x['launcher_pid']>0 and x['start_ns']<x['end_ns'] and len(x['interpreter_sha256'])==64
 assert x['version'] and type(x['stdout'])==type(x['stderr'])==str
def main():
 assert __debug__
 a=read(D/'receipt.json');o=read(D/'offline_receipt.json')
 assert a['archive']=='JointPower_step2_revision_1_1_1_review.zip'
 f=D/a['archive'];s=sha(f)
 assert a['status']==o['status']=='PASS' and a['frozen'] is a['formal'] is False
 assert a['bytes']==f.stat().st_size and a['offline']==sha(D/'offline_receipt.json') and a['sha256']==s
 assert (D/'SHA256SUMS.txt').read_bytes()==''.join(sha(p)+'  '+p.name+'\n' for p in [f,D/'receipt.json',D/'offline_receipt.json']).encode()
 assert a['index']==sha(N/'manifest.json') and a['protected']==sha(N/'audit/protect/after.json')
 assert a['after_readonly']=='unchanged'
 with zipfile.ZipFile(f) as z:
  assert sha(N/'manifest.json')==hashlib.sha256(z.read('manifest.json')).hexdigest()
  mf=read(N/'manifest.json')['files'];assert len(mf)==a['records']
  assert len(z.namelist())==len(mf)+1 and set(z.namelist())==set(mf)|{'manifest.json'}
  for k,v in mf.items():
   assert (N/k).resolve().is_relative_to(N) and sha(N/k)==v['sha256']
   with z.open(k) as fp:assert z.getinfo(k).file_size==v['bytes'] and hashlib.file_digest(fp,'sha256').hexdigest()==v['sha256'],k
 prefix=['python','-I','-S','-B','-X','utf8']
 top=o['invocation'];valid(top);same(o['exit'],0)
 assert top['command']==prefix+['review/offline.py'] and top['cwd']=='UNPACKED'
 assert top['script_sha256']==sha(N/'review/offline.py')
 assert o['mode']=='full' and o['weights'] is False
 assert loads(top['stdout'].split('\n',1)[1])=={k:o[k] for k in ('status','mode','weights','commands','dispatcher','parent')}
 assert type(o['dispatcher']) is type(o['parent']) is int and o['dispatcher']>0 and o['parent']>0
 assert (o['dispatcher']==top['pid'] and o['parent']==top['launcher_pid']) or o['parent']==top['pid']
 assert len(o['commands'])==a['tests']
 for task,p in zip(commands()[0]+[['tests/judge.py'],['tests/final111.py']],o['commands'],strict=True):
  valid(p);same(prefix+task,p['command']);same('UNPACKED',p['cwd'])
  assert p['sha256']==mf[task[0]]['sha256'] and p['stdout'].strip() and p['interpreter_sha256']==top['interpreter_sha256']
  assert p['launcher_pid']==o['dispatcher'] and p['version']==top['version'] and not p['stderr'] and 'FAIL' not in p['stdout']
  if task[0]=='tests/final111.py':assert encode(loads(p['stdout'].splitlines()[-1]))==encode(read(N/'acceptance111.json'))
  elif task[0]=='tests/judge.py':
   j=loads(p['stdout'].splitlines()[-1]);v=read(N/'acceptance.json')
   for k,z in dict(status='PASS',requirements=v['requirements'],**v['scores']).items():same(j[k],z)
  elif task[0]=='verify.py':assert p['stdout'].startswith(task[1]+' PASS ')
  elif p['stdout'].lstrip().startswith('{"status"'):assert loads(p['stdout'].strip().splitlines()[-1])['status']=='PASS'
  assert top['start_ns']<=p['start_ns']<p['end_ns']<=top['end_ns']
 for j,r in enumerate([a['negative']['invocation'],a['repaired']]):
  valid(r,1-j);same(r['command'],prefix+['review/offline.py','--integrity'])
  assert r['script_sha256']==top['script_sha256'] and r['cwd']=='UNPACKED'
 assert 'manifest mismatch audit/core/user.json' in a['negative']['invocation']['stderr']
 assert a['negative']['changed']!=sha(N/'audit/core/user.json') and a['manifest_negative'] is True
 p=a['live'];valid(p)
 assert p['cwd']=='NEW' and p['command'][:6]==['python','-B','-X','utf8','NEW/tests/check_queries.py','extract']
 assert len(p['command'])==8 and p['command'][6].endswith('/unpacked') and p['command'][7].endswith('/recovered')
 assert p['script_sha256']==sha(N/'tests/check_queries.py') and {k:a[k] for k in ['queried','resume']}==loads(p['stdout'].splitlines()[-1])
 assert a['resume']['status']=='PASS' and a['resume']['from_s']==450 and a['resume']['to_s']==3600 and set(a['queried'])==set('ABCD')
 result=read(N/'acceptance111.json')
 assert result['status']=='PASS' and not any(result['scores'][k] for k in ['failed','blocked','not_run'])
 print(json.dumps(dict(status='PASS',archive=s,records=len(mf),commands=a['tests'],scope='limited technical review only',formal=False,frozen=False)))
if __name__=='__main__':main()
