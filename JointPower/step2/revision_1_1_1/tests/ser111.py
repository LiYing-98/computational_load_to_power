"""Write the identical experiment again under two newline defaults, without refreshing a single measurement."""
from pathlib import Path
import sys,subprocess,shutil,tempfile,os,platform,hashlib,io,csv,copy,time,json,concurrent.futures,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from materials111 import N,A,U,LOCK,sha,rows
from stable111 import atomic,encode,load_json as read,loads,table,compressed,require_bytes
S=A/'ser111'
T=N/'tests'
RAW=S/'replays.json'
CORE='audit/core/check.json'
OUTPUTS=[CORE,'audit/gate11.json','audit/evd11/check.json','audit/tests.json','acceptance.json','acceptance_matrix.csv','audit/case_mapping.csv','audit/observations.csv']
WRITER=['corecheck','stage11','evd_check11']+['final11']*5
POLICY=dict(json='UTF-8 no BOM, insertion order, indent=1, separators comma and colon-space, LF, no final LF. Explicitly versioned auxiliary exports may have a final LF or indent=2.',csv='summary tables UTF-8-SIG, header and field order from schema, minimal quoting, CRLF; physical input tables keep their contract',gzip='binary gzip, explicit compression and mtime=0; raw byte hash per individual archive, no cross-zlib byte claim',plans='original immutable plan artifacts by digest, never rewritten as fresh evidence',runtime='run and process identity, clock, original command streams and terminal evidence immutable within one capture',original='source packages, supplied datasets and old measurements immutable, no normalization on read')
BOOT=r"""import sys,runpy,io,builtins,pathlib
mode=sys.argv[1]; nl={'lf':'\n','crlf':'\r\n'}[mode]
def install(f):
 def op(file,mode='r',*a,**kw):
  if 'b' not in mode and any(flag in mode for flag in 'wax')  :
   if len(a)>=4:
    if a[3] is None:a=(*a[:3],nl,*a[4:])
   elif kw.get('newline') is None:kw['newline']=nl
  return f(file,mode,*a,**kw)
 return op
io.open=install(io.open);builtins.open=install(builtins.open)
p=pathlib.Path('local')/('text-'+mode);p.parent.mkdir(exist_ok=True)
p.write_text('a\nb\n',encoding='utf8')
assert p.read_bytes()==('a'+nl+'b'+nl).encode()
print('translation='+p.read_bytes().hex(),flush=True)
sys.argv=sys.argv[2:];runpy.run_path(sys.argv[0],run_name='__main__')"""
def digest(b):return hashlib.sha256(b).hexdigest()
def info(b,kind):
 x=loads(b) if kind.endswith('json') else list(csv.reader(io.StringIO(b.decode('utf-8-sig'),newline='')))
 return dict(sha=digest(b),bytes=len(b),crlf=b.count(b'\r\n'),lf=b.count(b'\n'),bom=b.startswith(b'\xef\xbb\xbf'),parsed=digest(json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode()))
def fingerprint(d):return {k:info((d/k).read_bytes(),k) for k in OUTPUTS}
def alter(name):
 if name=='unit':
  key='acceptance_matrix.csv';items=rows(N/key)
  r=next((r for r in items if 'kW' in r['unit']),items[0])
  r['unit']=r['unit'].replace('kW','MW') if 'kW' in r['unit'] else 'MW'
  return key,table(items),'stale or changed aggregation acceptance_matrix.csv'
 p=N/CORE;x=read(p);record=x['cases'][0];assert type(record['actual']) is int
 if name=='value':record['actual']+=1
 elif name=='type':record['actual']=float(record['actual'])
 elif name=='field':record['case_id']=record.pop('id')
 elif name=='exit':record['process_exit']=1
 elif name=='duplicate':return CORE,b'{"status":"PASS",'+p.read_bytes()[1:],'duplicate key'
 elif name=='newline':return CORE,p.read_bytes().replace(b'\n',b'\r\n'),'noncanonical or stale check.json'
 else:raise KeyError(name)
 return CORE,encode(x),'core.check stale aggregate'
def commands(tag):
 core=['corecheck','--record'];judge=['judge','--record'];stage=['judge','--stage','--record']
 if tag=='initial':return [['judge']]
 if tag=='partial':return [core,['judge'],judge,['judge']]
 if tag=='readonly':return [['corecheck'],['evd_check11'],['judge']]
 if tag in ['repeat1','repeat2','clean']:return [core,stage,['evd_check11','--record'],judge,['judge']]
 if tag=='unit':return [['judge']]
 return [['judge','--stage']]
def invocation(mode,cmd):return ['python','-I','-S','-B','-X','utf8','-c','BOOT',mode,'tests/'+cmd[0]+'.py',*cmd[1:]]
def run(d,mode,cmd):
 args=invocation(mode,cmd);job=[sys.executable,*args[1:]];job[job.index('BOOT')]=BOOT
 t=time.time_ns()
 with subprocess.Popen(job,cwd=d,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:out,err=p.communicate()
 end=time.time_ns()
 def clean(o):
  s=o.decode('utf8','strict')
  for a,k in ((d,'COPY'),(N,'NEW'),(N.parents[2],'ROOT'),(Path.home(),'HOME')):
   s=s.replace(str(a),k).replace(a.as_posix(),k)
  return s
 return dict(argv=args,cwd='COPY',pid=p.pid,started=t,finished=end,exit=p.returncode,version=platform.python_version(),script=sha(d/args[9]),stdout=clean(out),stderr=clean(err))
def replay(mode):
 jobs={};logs=[]
 with tempfile.TemporaryDirectory(dir=N/'local',prefix='ser_') as td:
  d=Path(td)/'copy'
  def ignore(folder,names):
   if Path(folder)==N:return ['local','manifest.json','acceptance111.json','acceptance_matrix111.csv']
   if Path(folder)==N/'review':return [f for f in names if not f.endswith(('.md','.py'))]
   return ['__pycache__']
  shutil.copytree(N,d,ignore=ignore)
  proof=fingerprint(d)
  def attempt(tag,cmd,want=0,why=''):
   r=run(d,mode,cmd);logs.append(r)
   if r['exit']!=want or why not in r['stderr']:
    atomic(S/('failed_'+mode+'_'+str(time.time_ns())+'.json'),encode(logs))
    raise ValueError((mode,tag,r['exit'],r['stderr'][-700:],r['stdout'][-250:]))
   return r
  for tag in ['initial','clean','partial','repeat1','repeat2','readonly']:
   if tag=='clean':
    for k in OUTPUTS:(d/k).unlink()
   log=[attempt(tag,c) for c in commands(tag)]
   snap=fingerprint(d);assert snap==proof,(tag,mode,[k for k in OUTPUTS if proof[k]!=snap[k]])
   jobs[tag]=dict(log=log,measured=snap)
   print(mode,tag,len(log),flush=True)
  if mode=='lf':
   for tag in 'value type field unit exit duplicate newline'.split():
    name,b,why=alter(tag);f=d/name;before=f.read_bytes()
    try:
     atomic(f,b)
     fail=attempt(tag,commands(tag)[0],1,why)
    finally:atomic(f,before)
    ok=attempt(tag,commands(tag)[0])
    jobs[tag]=dict(file=name,original=digest(before),modified=digest(b),restored=sha(f),error=why,log=[fail,ok])
    print(tag,why,flush=True)
  assert fingerprint(d)==proof
 return jobs
def checkrun(r,mode,cmd,exit):
 args=invocation(mode,cmd)
 assert r['argv']==args and r['cwd']=='COPY' and r['script']==sha(N/args[9])
 assert type(r['pid']) is int and r['pid']>0 and type(r['exit']) is int and r['exit']==exit and 0<r['started']<r['finished']
 assert r['stdout'].splitlines()[0]=='translation='+('610a620a' if mode=='lf' else '610d0a620d0a')
 if not exit:
  assert not r['stderr'] and len(r['stdout'].splitlines())>=2
  if cmd[0]=='judge':assert loads(r['stdout'].splitlines()[-1])['status']=='PASS'
def verify():
 plans=read(A/'plan_root111.json');cases=[];out=[];r=read(RAW)
 def add(key,actual):
  k='SER-'+key;t=plans[k]
  requirement,label=key.split('/')
  if requirement=='01':link='inventory.json'
  elif requirement=='02':link='selftests.json#'+label
  elif requirement=='03':link='replays.json#modes/'+label.replace('.','/')
  else:link='replays.json#modes/lf/'+label
  cases.append(dict(id=k,expected=t['rule'],actual=actual,passed=True,negative=t['negative'],evidence='audit/ser111/'+link))
 assert r['boot']==BOOT and r['lock']==LOCK and r['scheme']==POLICY
 p=fingerprint(N)
 assert all((not x['bom'] and not x['crlf']) if k.endswith('json') else (x['bom'] and x['lf']==x['crlf']) for k,x in p.items())
 assert all((N/k).read_bytes()==encode(read(N/k)) for k in p if k.endswith('json'))
 assert all((N/k).read_bytes()==table(rows(N/k)) for k in p if k.endswith('csv'))
 inv=[dict(file=k,writer='tests/'+w+'.py',script=sha(T/(w+'.py')),reader='stage11/judge/final11 + package manifest',**p[k]) for k,w in zip(OUTPUTS,WRITER)]
 add('01/inventory',dict(chain=inv,classes=POLICY))
 b=encode({'a':1,'汉':[True,None]})
 with tempfile.TemporaryDirectory() as t:
  f=Path(t)/'atomic';atomic(f,b'prior');atomic(f,b)
  assert f.read_bytes()==b and list(Path(t).iterdir())==[f]
 add('02/atomic',info(b,'json'))
 val=table([dict(a='a,b',b='c"d')]);assert val==b'\xef\xbb\xbfa,b\r\n"a,b","c""d"\r\n'
 add('02/csv',dict(bytes=val.hex()))
 z=compressed(b);assert z==compressed(b) and not any(z[4:8]) and gzip.decompress(z)==b
 add('02/gzip',dict(mtime=0,content=digest(b)))
 for bad in [b'{"x":1,"x":2}',b'NaN',b'1e9999']:
  try:loads(bad)
  except ValueError:pass
  else:raise ValueError('strict JSON control')
 add('02/strict',dict(duplicate=True,overflow=True,nan=True))
 for mode in ['lf','crlf']:
  data=r['modes'][mode];prev=0
  for tag in ['initial','clean','partial','repeat1','repeat2','readonly']:
   job=data[tag];logs=job['log']
   for cmd,x in zip(commands(tag),logs,strict=True):
    checkrun(x,mode,cmd,0);assert x['version']==r['version'];assert x['started']>prev;prev=x['finished']
   assert job['measured']==p
   for k,q in job['measured'].items():
    x=p[k]
    out.append(dict(case_id=mode+'.'+tag,environment=r['host']+' '+r['version'],real_or_simulated='simulated '+mode,document=k,input_identity=LOCK,first_sha256=x['sha'],second_sha256=q['sha'],first_bytes=x['bytes'],second_bytes=q['bytes'],first_crlf=x['crlf'],second_crlf=q['crlf'],parsed_equal=x['parsed']==q['parsed'],bytes_equal=x['sha']==q['sha'],judge_exit=logs[-1]['exit'],restored_exit='',status='PASS',evidence_path='audit/ser111/replays.json#modes/'+mode+'/'+tag))
   if tag!='initial':add('03/'+mode+'.'+tag,dict(documents=len(p),log_count=len(logs),exits=[i['exit'] for i in logs],sha256={k:x['sha'] for k,x in p.items()}))
 for key in 'value type field unit exit duplicate newline'.split():
  name,b,why=alter(key);job=r['modes']['lf'][key];failure,healthy=job['log']
  assert job['file']==name and job['original']==job['restored']==sha(N/name)!=job['modified']==digest(b) and job['error']==why
  for i,x in enumerate(job['log']):
   checkrun(x,'lf',commands(key)[0],1-i)
   assert x['version']==r['version']
  assert why in failure['stderr'] and failure['finished']<healthy['started']
  before=p[name]
  out.append(dict(case_id='lf.reject.'+key,environment=r['host']+' '+r['version'],real_or_simulated='simulated lf',document=name,input_identity=LOCK,first_sha256=before['sha'],second_sha256=digest(b),first_bytes=before['bytes'],second_bytes=len(b),first_crlf=before['crlf'],second_crlf=b.count(bytes([13,10])),parsed_equal=(info(b,name)['parsed']==before['parsed']) if key!='duplicate' else 'invalid duplicate',bytes_equal=before['sha']==digest(b),judge_exit=failure['exit'],restored_exit=healthy['exit'],status='PASS',evidence_path='audit/ser111/replays.json#modes/lf/'+key))
  add('04/'+key,dict(file=name,reason=why,changed=digest(b),declined=failure['exit'],restored=healthy['exit']))
 assert set(x['id'] for x in cases)=={i for i in plans if i.startswith('SER-')}
 return {S/'selftests.json':encode({x['id'].split('/')[-1]:x['actual'] for x in cases if x['id'].startswith('SER-02/')}),S/'cases.json':encode(cases),S/'rewrite_audit.csv':table(out),S/'inventory.json':encode(inv)}
if __name__=='__main__':
 assert __debug__
 if '--record' in sys.argv:
  with concurrent.futures.ThreadPoolExecutor(2) as pool:
   runs=dict(zip(['lf','crlf'],pool.map(replay,['lf','crlf'])))
  atomic(RAW,encode(dict(modes=runs,boot=BOOT,host=platform.system(),version=platform.python_version(),lock=LOCK,scheme=POLICY)))
 for f,b in verify().items():
  if '--record' in sys.argv or '--tables' in sys.argv:atomic(f,b)
  require_bytes(f,b)
 print('SER PASS',len(read(S/'cases.json')))
