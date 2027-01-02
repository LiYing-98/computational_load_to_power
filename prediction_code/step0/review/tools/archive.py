from base import *
def checks(k,o,e):
 k=k.resolve();o=o.resolve();h=k/'handover';l=o/'lab';v=l/rev
 d=o/'archive';d.mkdir(exist_ok=True);e.mkdir(exist_ok=True,parents=True)
 tasks=[('kit',k,'check_kit.py'),('example',h,'checks/read_example.py'),('manifest',h,'checks/check_baseline.py','--archive',v),('c_offline',h,'checks/c_smoke.py','--offline',v),('deps_C',h,'checks/check_baseline.py','--root',l,'--case','C'),('deps_all',h,'checks/check_baseline.py','--root',l),('offline',v,'review/offline.py')]
 def check(task):
  n,c,*cmd=task
  t=time.time();p=d/(n+'.txt');env=dict(os.environ,JP_VERIFY_WORKERS='3')
  args=[sys.executable,'-I','-S','-B','-X','utf8',*map(str,cmd)]
  with p.open('wb') as f:
   r=subprocess.run(args,cwd=c,env=env,stdout=f,stderr=subprocess.STDOUT)
  raw=p.read_text('utf8',errors='replace')
  text=raw.replace(str(l),'LAB').replace(str(k),'KIT').replace(str(o),'RUN')
  if n=='offline' and not r.returncode:
   msg=json.loads(raw.splitlines()[-1]);assert msg['mode']=='full' and msg['status']=='PASS'
   for row in msg['commands']:row['stdout_sha256']=hashlib.sha256(row.pop('stdout').encode()).hexdigest()
   text='\n'.join(raw.splitlines()[:-1])+'\n'+json.dumps(msg,ensure_ascii=False)
  text=text.replace(str(l),'LAB').replace(str(k),'KIT').replace(str(o),'RUN')
  (e/(n+'.txt')).write_text(text,encoding='utf8')
  rec=dict(id=n,start=t,end=time.time(),cwd={k:'KIT',h:'H',v:'REV'}[c],argv=['python',*[str(x).replace(str(l),'LAB') for x in args[1:]]],python=sha(Path(sys.executable)),script=sha(c/cmd[0]),exit=r.returncode,raw_sha256=sha(p),status='PASS' if r.returncode==0 else 'FAIL',predicted=False)
  dump(e/(n+'.json'),rec);print(n,r.returncode,flush=True)
 with concurrent.futures.ThreadPoolExecutor(3) as pool:list(pool.map(check,tasks))
 if any(js(e/(task[0]+'.json'))['exit'] for task in tasks):raise SystemExit(1)
if __name__=='__main__':checks(*map(Path,sys.argv[1:]))
