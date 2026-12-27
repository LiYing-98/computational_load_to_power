"""Rebuild everything in an empty scratch directory, never overwrite the delivery."""
from common_rev import *
from concurrent.futures import ThreadPoolExecutor
def clean(x):
 for key,p in [('OUT',O),('FIXED',F),('KIT',K),('REPO',R),('HOME',Path.home())]:
  for t in [str(p).replace('\\','\\\\'),str(p),p.as_posix()]:x=x.replace(t,'$'+key)
 return x
def execute(line):
 a=line.split();p=B/'src'/(a[0]+'.py')
 env=dict(os.environ,REVR_OUT=str(O),REVR_KIT=str(K),PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MPLCONFIGDIR=str(O/'.runtime/mpl'/a[0]))
 cmd=[sys.executable,'-B',str(p),*a[1:]]
 x=subprocess.run(cmd,cwd=B,capture_output=True,encoding='utf8',env=env)
 name=line.replace(' ','_')
 save('.runtime/logs/'+name+'.json',dict(command='python -B src/'+p.name+' '+' '.join(a[1:]),program=sha(p),exit=x.returncode,stdout=clean(x.stdout),stderr=clean(x.stderr)))
 print(line,x.returncode,clean(x.stderr)[-420:],flush=True);assert x.returncode==0,line
def batch(lines):
 for line in lines:execute(line)
def run():
 assert O!=B
 part=sys.argv[1] if len(sys.argv)>1 else 'all'
 if part in ('all','first'):
  assert not O.exists()
  O.mkdir(parents=True)
  with ThreadPoolExecutor(max_workers=3) as pool:
   threads=[pool.submit(batch,ls) for ls in [['common_rev start','common_rev after'],['visual','eagle','hours_extra','scenarios'],['timechain']]]
   for x in threads:x.result()
 if part in ('all','last'):
  batch(['means','transfer','measure','regrid','checks','charts','catalog','common_rev finish'])
 if part=='only':batch(sys.argv[2:])
if __name__=='__main__':run()
