"""Direct frozen handover test in a fresh destination. Keep the detailed log locally."""
from base import *
def read_run(o,name):
 dest=o/name;log=o/(name+'.txt')
 data=json.loads(log.read_text('utf-8-sig').splitlines()[-1])
 assert data['status']=='PASS' and data['mode']=='live_C' and data['predicted'] is True
 assert Path(data['out']).resolve()==dest and data['cursor_at_pause']==450
 cp=js(dest/'complete.json')
 assert cp['status']=='complete' and cp['energy_complete'] and cp['run_id']==data['run_id']==js(dest/'checkpoints/450.json')['lock']['id']==js(dest/'committed.json')['run_id']
 assert cp['seal']==sha(dest/'seal.json') and len(rows(dest/'quarter.csv'))==4
 for key,digest in js(dest/'seal.json').items():
  p=(dest/key).resolve()
  assert p.is_relative_to(dest) and sha(p)==digest
 return {**data,'out':'RUN/'+name,'complete_sha256':sha(dest/'complete.json'),'seal':cp['seal'],'log_sha256':sha(log),'quarters':4}
def run(k,o,v):
 k=k.resolve();o=o.resolve();v=v.resolve()
 lab=o/'lab';h=k/'handover';out=o/('live_c_'+str(time.time_ns()))
 assert not out.exists() and not (lab/'.git').exists() and lab.resolve().is_relative_to(o)
 sh=sha(h/'checks/c_smoke.py')
 assert sh=='1fcea1570cedc681a24d2c36ca7677e5c9d5da365e6e655f471ffd7da090768e'
 assert sha(lab/rev/'manifest.json')=='dca87273cc2eb0c56314937f171a3bc34083e6418db50b97f4c9093ec1fe49de'
 for z in rows(h/'models/LB_artifacts.csv'):
  p=(lab/z['原工程相对路径']).resolve()
  if not p.is_relative_to(lab) or sha(p)!=z['SHA256']:raise ValueError(z['层级'])
 args=[sys.executable,'-B','-X','utf8','checks/c_smoke.py','--root',str(lab),'--out',str(out)]
 start=time.time()
 with (o/(out.name+'.txt')).open('xb') as f:
  p=subprocess.run(args,cwd=h,stdout=f,stderr=subprocess.STDOUT,env=dict(os.environ,PYTHONPATH='',PYTHONNOUSERSITE='1',MPLCONFIGDIR=str(o/'mpl_smoke')))
 p.check_returncode()
 now=read_run(o,out.name)
 data=dict(**now,exit=p.returncode,script_sha256=sh,python=sha(Path(sys.executable)),cwd='H',start=start,end=time.time(),command='python -B -X utf8 checks/c_smoke.py --root LAB --out RUN/'+out.name)
 if (o/'pilot02.txt').exists():
  earlier=read_run(o,'pilot02')
  assert now['run_id']!=earlier['run_id'] and all(now[x]==earlier[x] for x in ['center_kWh','peak_15m_kW','pue','first_second_kW'])
  data['earlier_receipt']=earlier
 dump(v/'evidence/chain/live_c.json',data)
 print(now)
if __name__=='__main__':run(*map(Path,sys.argv[1:]))
