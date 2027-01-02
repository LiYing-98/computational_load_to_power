"""Use local manifests, a separate Windows runtime and an external driver. Includes an omission/recovery test."""
from base import *
from pack import assemble
from runtime import check
T=Path(__file__).resolve().parent
def stage(p,lab,k,review,code,run,tag):
 p=p.resolve();lab=lab.resolve();k=k.resolve();review=review.resolve()
 if not __debug__ or os.environ.get('PYTHONOPTIMIZE'):raise ValueError('keep assertions')
 for leaf in [code,tag]:
  if not leaf or leaf in ('.','..') or Path(leaf).name!=leaf or ':' in leaf or '/' in leaf or chr(92) in leaf:raise ValueError('use single relative names')
 if (lab/'.git').exists() or any((d/'.git').exists() and (d/'JointPower').exists() for d in (p,*p.parents)):raise ValueError('select a separate PORT outside the project')
 if any(not x.resolve().is_relative_to(p) for x in (p/code,p/'rt',p/'runs'/tag,p/'inspector',p/'unrelated')):raise ValueError('unsafe test destination')
 if p.is_relative_to(lab) or lab.is_relative_to(p) or p.is_relative_to(T.parent):raise ValueError('PORT must be separate')
 sub=p/code;rt=p/'rt';python=rt/'python.exe';aud=p/'inspector'
 target=p/'runs'/tag;target.mkdir(parents=True,exist_ok=False);log=target/'logs';log.mkdir()
 for d in ['plan','handover/models']:(aud/d).mkdir(parents=True,exist_ok=True)
 def install(src,dst):
  if not dst.exists():shutil.copyfile(src,dst)
  if sha(src)!=sha(dst):raise ValueError('change test roots on tool version changes: '+dst.name)
 for n in ['matrix_annual.py','chain.py','envprobe.py']:
  if (T/n).exists():install(T/n,aud/n)
 for n in ['plan/annual_pairs.csv','handover/models/LB_artifacts.csv']:install(k/n,aud/n)
 install(T/'observer.py',rt/'Lib/site-packages/sitecustomize.py')
 if run!='go':
  missing=next(x['原工程相对路径'] for x in rows(aud/'handover/models/LB_artifacts.csv') if x['层级']=='L1') if run=='missing' else None
  for typ in (['B'] if run=='B' else ['A'])+['fixture']:
   assemble(review/'portable'/(typ+'.csv'),lab,sub,missing if typ=='A' else None)
 cwd=p/'unrelated';cwd.mkdir(exist_ok=True)
 tmp=target/'tmp';tmp.mkdir()
 env={s:os.environ[s] for s in ('SystemRoot','WINDIR','COMSPEC','PATHEXT','NUMBER_OF_PROCESSORS','PROCESSOR_ARCHITECTURE','OS','SystemDrive') if s in os.environ}
 env.update(PATH=os.pathsep.join(map(str,[rt,Path(env['SystemRoot'])/'System32',env['SystemRoot']])),P0_BASE=str(p),P0_ROOT=str(sub),P0_LOG=str(log),PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',TEMP=str(tmp),TMP=str(tmp),HOME=str(tmp),USERPROFILE=str(tmp),LOCALAPPDATA=str(tmp),APPDATA=str(tmp),MPLCONFIGDIR=str(tmp/'mpl'),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
 if run in ('matrix','smoke','go'):
  args=[aud/'matrix_annual.py','--kit',aud]+([] if run=='matrix' else ['--only','A_L3_B3'])
 elif run in ('environment','missing'):args=[aud/'envprobe.py']
 else:args=[aud/'chain.py','--mode',('B' if run=='B' else 'A')]
 cmd=[python,'-I','-B','-X','utf8',*args,'--root',sub,'--out',target/'out']
 t=time.time()
 with (target/'process.log').open('wb') as f:q=subprocess.run(list(map(str,cmd)),cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT)
 text=(target/'process.log').read_text('utf8',errors='replace').replace(str(p),'PORT')
 info=dict(command=[str(x).replace(str(p),'PORT') for x in cmd],cwd='PORT/unrelated',start=t,end=time.time(),exit=q.returncode,tag=tag,driver=sha(args[0]),python=sha(python),observer=sha(T/'observer.py'),log=sha(target/'process.log'),tail=text[-1800:])
 logs=[js(f) for f in log.glob('*.json')]
 info.update(processes=len(logs),network=sum(len(x['network']) for x in logs),child_count=sum(len(x['children']) for x in logs),denied=[d for x in logs for d in x['denied']][:15],foreign=[v for x in logs for v in list(x['modules'].values())+x['native'] if v.startswith('EXTERNAL/')][:10])
 info['instrumentation']=bool(logs and len(logs)==info['child_count']+1 and 'Error in sitecustomize' not in text)
 dump(target/'receipt.json',info);print(info,flush=True)
 if run=='missing' and 'verified L1 FileNotFoundError 3/3 groups' not in text:return 1
 return int(bool(q.returncode or info['network'] or info['denied'] or info['foreign'] or not info['instrumentation']))
if __name__=='__main__':
 a=argparse.ArgumentParser()
 for f in ['port','lab','kit','review']:a.add_argument('--'+f,type=Path,required=True)
 a.add_argument('--code',required=True);a.add_argument('--run',required=True,choices=['A','B','missing','matrix','smoke','environment','go']);a.add_argument('--tag',required=True);x=a.parse_args()
 sys.exit(stage(x.port,x.lab,x.kit,x.review,x.code,x.run,x.tag))

