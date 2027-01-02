"""Stage 0 operator. No Git writes, no retraining, no original-directory prediction."""
from pathlib import Path
import sys,os,argparse,time,subprocess,shutil,uuid
T=Path(__file__).resolve().parent
sys.path.insert(0,str(T))
from base import sha,dump,js,rows,write,rev
def run():
 ap=argparse.ArgumentParser(description=__doc__)
 for k in ('root','kit','out','port','bundle','workload-python','failed-only','existing-lab'):
  ap.add_argument('--'+k,type=Path,required=k in ('root','kit','out'))
 ap.add_argument('--phase',choices=['all','prepare','archive','matrix','chain','fields','tracks','track-audit','portable','protect','spot','receive','collect'],default='all')
 ap.add_argument('--workers',type=int,choices=range(1,6),default=2)
 ap.add_argument('--ids',help='comma separated M_... / A_... / N_... indices')
 x=ap.parse_args()
 if not __debug__ or os.getenv('PYTHONOPTIMIZE'):raise SystemExit('Keep assertions enabled.')
 root,k,w=[d.resolve() for d in (x.root,x.kit,x.out)]
 if not (root/rev/'manifest.json').is_file() or not (k/'check_kit.py').is_file():raise ValueError('ROOT/KIT')
 if w.is_relative_to(root) and not w.is_relative_to(root/'prediction_code/step0'):raise ValueError('select a new application-side workspace')
 if root.is_relative_to(w) or k.is_relative_to(w) or w.is_relative_to(k) or (w/'.git').exists():raise ValueError('independent output only')
 retry=x.failed_only is not None
 steps='prepare archive matrix chain fields tracks track-audit portable protect collect'.split() if x.phase=='all' else [x.phase]
 if retry or x.ids:steps=['spot']
 o=w/'run';v=w/'review';lab=o/'lab' if not x.existing_lab else x.existing_lab.resolve()
 if x.existing_lab and steps!=['spot']:raise ValueError('--existing-lab supports spot/ID retests only')
 if lab==root or (lab/'.git').exists() or (lab.is_relative_to(root) and not lab.is_relative_to(root/'prediction_code/step0')):raise ValueError('LAB must be independent')
 port=(x.port.resolve() if x.port else w/'isolated')
 if 'portable' in steps and (port.is_relative_to(root) or root.is_relative_to(port) or port.is_relative_to(lab) or port==w or w.is_relative_to(port)):raise ValueError('set --port to a fresh sibling of ROOT')
 if 'prepare' in steps and w.exists() and any(w.iterdir()):raise FileExistsError('start from empty --out')
 if 'portable' in steps and port.exists() and any(port.iterdir()):raise FileExistsError('fresh --port required')
 for d in (o,v/'environment',v/'evidence',v/'portable'):d.mkdir(exist_ok=True,parents=True)
 if any(not d.resolve().is_relative_to(w) for d in (o,v,v/'environment',v/'evidence',v/'portable')):raise ValueError('no junctions')
 log=o/'driver'/str(time.time_ns());log.mkdir(parents=True)
 counter=0;issues=[]
 def do(name,*args,flags=(),essential=True):
  nonlocal counter
  counter+=1
  cmd=[sys.executable,*flags,'-B','-X','utf8',str(T/name),*map(str,args)]
  path=log/(str(counter)+'_'+name+'.log')
  print(counter,name,time.strftime('%H:%M:%S'),flush=True);start=time.time()
  with path.open('xb') as f:proc=subprocess.run(cmd,cwd=w,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONNOUSERSITE='1',PYTHONPATH=''),stdout=f,stderr=subprocess.STDOUT)
  dump(path.with_suffix('.json'),dict(command=cmd,start=start,end=time.time(),exit=proc.returncode,cwd=str(w),python=sha(Path(sys.executable)),script=sha(T/name),log=sha(path)))
  if proc.returncode:
   issues.append([name,proc.returncode]);print(path.read_text('utf8',errors='replace')[-950:],flush=True)
   if essential:raise RuntimeError(name+' failed, see '+str(path))
  return proc.returncode
 bundle=[] if x.bundle is None else ['--bundle',str(x.bundle.resolve())]
 chain=o/'chain/r1';expert=o/'matrix';modules=o/'chain/m1'
 protect=['--root',root,'--out',o,'--review',v]
 shared=['--lab',lab,'--kit',k]
 def verify():
  rc=subprocess.call([sys.executable,'-I','-S','-B','-X','utf8','check_kit.py'],cwd=k)
  if rc:raise ValueError('KIT integrity')
  if sha(root/rev/'manifest.json')!='dca87273cc2eb0c56314937f171a3bc34083e6418db50b97f4c9093ec1fe49de':raise ValueError('wrong revision')
 verify()
 for step in steps:
  try:
   if step in ('receive','prepare'):
    do('receive.py',k,v/'evidence/archive')
    if step=='receive':continue
    do('protect.py',*protect,'--when','before')
    do('base.py','--root',root,'--kit',k,'--out',o)
    do('tracks_history.py','--root',root,'--lab',lab,'--out',v/'evidence/tracks/history_files.csv',essential=False)
    do('envprobe.py','--root',lab,'--out',o/'envmain','--lab',flags=['-I'])
    shutil.copyfile(o/'envmain/probe.json',v/'environment/lab.json')
    with (o/'pip_check.txt').open('wb') as f:subprocess.call([sys.executable,'-I','-B','-X','utf8','-m','pip','--disable-pip-version-check','check'],stdout=f,stderr=subprocess.STDOUT)
   if step in ('matrix','chain','fields','tracks','portable','spot'):
    if (lab/'.git').exists() or not (lab/rev/'manifest.json').is_file() or sha(lab/rev/'manifest.json')!=sha(root/rev/'manifest.json'):raise ValueError('verify the LAB first')
    for i in rows(k/'handover/models/LB_artifacts.csv'):
     p=lab/i['原工程相对路径']
     if step=='spot' and not p.exists():continue
     if not p.is_file() or not p.resolve().is_relative_to(lab) or sha(p)!=i['SHA256']:raise ValueError('model unavailable '+i['层级'])
   if step=='archive':do('archive.py',k,o,v/'evidence/archive')
   if step=='spot':
    sel=['--ids',x.ids or 'M_L1_B3_03,M_L1_B3_06']
    if retry:sel=['--failed-only',x.failed_only.resolve()]
    do('matrix_retry.py',*shared,'--out',o/('spot_'+uuid.uuid4().hex[:8]),*sel,flags=['-I'])
   if step=='matrix':
    do('matrix.py','--root',root,*shared,'--out',expert,'--review',v,'--phase','all')
   if step=='chain':
    do('live_c.py',k,o,v,essential=False)
    do('chain.py','--root',lab,'--out',chain,'--review',v,'--mode','all',*bundle,flags=['-I'])
    do('chain_modules.py','--root',lab,'--chain',chain,'--out',modules,'--review',v,*bundle,flags=['-I'])
    if x.workload_python:do('upstream_ref.py','--lab',lab,'--py',x.workload_python.resolve(),'--kit',k,'--run',o,'--review',v,*bundle)
   if step=='fields':
    do('chain_fields.py','--root',lab,'--kit',k,'--chain',chain,'--modules',modules,'--annual',expert/'annual','--review',v,flags=['-I','-S'])
    do('chain_tdp.py','--root',lab,'--annual',expert/'annual','--out',o/'chain/t1','--review',v,flags=['-I'])
   if step=='tracks':do('tracks_run.py',*shared,'--out',o/'tracks','--workers',x.workers,essential=False)
   if step=='track-audit':
    do('tracks_audit.py',*shared,'--jobs',o/'tracks','--out',v,essential=False)
    head=js(v/'evidence/tracks/launcher.json')['launcher']
    do('tracks_crossday.py','--lab',lab,'--rebuild',lab/rev/'local'/head['rebuild'],'--out',v/'evidence/tracks/crossday.json')
   if step=='portable':
    dst=v/'portable';lock=v/'environment/runtime.csv'
    do('pack.py','plans',o/'copy.json',dst)
    do('runtime.py','build',port/'rt',lock)
    do('runtime.py','check',port/'rt',lock)
    for tag,tree,action in [('a2','labless','A'),('a36','labless','matrix'),('b1','生成 加联算','B'),('missing2','独立 验证','missing'),('repaired','独立 验证','A'),('ep1','labless','environment'),('中文B','业务 目录','smoke'),('中文C','业务 目录','A')]:
     p=port/'离线 重建' if tag.startswith('中文') else port
     if tag=='中文B':do('pack.py',lock,p/'rt','--src',port/'rt')
     do('isolate.py','--port',p,*shared,'--review',v,'--code',tree,'--run',action,'--tag',tag,essential=False)
    do('port_review.py',port,o,v)
   if step=='protect':do('protect.py',*protect)
   if step=='collect':
    do('prepare_review.py',o,v)
    do('conclude.py',k,o,v)
  except Exception as error:
   issues.append([step,str(error)]);print(step,error,flush=True)
   if step=='prepare' or len(steps)==1:break
 dump(log/'run.json',dict(steps=steps,failures=issues));print('driver exit',int(bool(issues)))
 return int(bool(issues))
if __name__=='__main__':sys.exit(run())
