"""Build only from a trusted inventory. Never add historical power outputs or runtime caches."""
from base import *
from collections import Counter
def select(name,kind):
 n=Path(name);f=n.name
 if 'registered' in kind or 'model' in kind or kind=='static':return 'A'
 if name.startswith('step5/.packages/'):return 'A'
 if name.startswith('step8/scripts/') and n.stem in ('engine','contract','splits','sources','context'):return 'A'
 if name in ('step8/revision/validation.py','step8/revision_2/core.py','step8/revision_2/feature_index.csv','step8/07_final_fit/final_fit_registry.json','step8_exp_1_2/scripts/ratio_methods.py'):return 'A'
 if (f=='completion_receipt.json' and n.parent.name=='full_fit') or (f=='__init__.py' and 'Workload' not in name and 'tests' not in name and 'audit/' not in name and '执行包' not in name):return 'A'
 if name.startswith(rev+'/configs/') and f in ('stress.json',):return 'A'
 if name.startswith('Workload/step2/engine/') and f not in ('figures.py','report.py') or name in ('Workload/step1/src/sampling.py','Workload/step2/run.py') or f in ('seren_jobs.csv','burst_weeks.csv') or name in ('Workload/step2/configs/template.json','Workload/step2/configs/C72.json'):return 'B'
 if name.startswith(('Workload/step2/results/B_leap_2040/','Workload/step2/results/C_crossday/')) or name.endswith('configs/L4_B5.json') or (name.startswith(rev+'/configs/') and f in ('B.json','C.json','D.json','hosts_B.json','hosts_C.json','hosts_D.json','site_B.json','site_C.json','site_D.json')):return 'fixture'
def explain(name,kind):
 f=Path(name).name;m=name.split('/')[0]
 who={'step3':'JP1.backend.dependencies','step5':'Step8.engine._backend_packages','step8':'Step8.predict / JP1.catalog','step8_exp_1_2':'gpu.raw / hosts.source_row','Training':'JP1.train / Step7','JointPower':'JP2.guard / bridge / engine','External':'facility / plant','Workload':'Workload.driver / JP2.business'}.get(m,m)
 a=('条件必需' if f.endswith('.joblib') or m=='step5' or kind=='static' or f=='completion_receipt.json' or 'stress.json' in name else '运行必需')
 if f in ('template.json','C72.json','seren_jobs.csv','burst_weeks.csv'):a='业务生成输入'
 if select(name,kind)=='fixture':a='用户项目输入示例'
 if not select(name,kind):a='仅验收' if 'archive' in kind or '/tests/' in name else '待确认或开发'
 use='预检/加载/预测'
 if f.endswith('.joblib'):use='选定层级时核对并加载'
 if m=='Workload':use='业务接入' if '/results/' in name else '重新生成业务'
 if m=='step3':use='依赖身份校验'
 if 'weather' in name:use='气象映射'
 if 'step5/.packages' in name:use='本地扩展库或随附元数据'
 failure={'条件必需':'对应层级或配置不可核验，附属元数据保留待裁剪','运行必需':'预检、导入或计算可能中断','业务生成输入':'指定再生成样例不可用','用户项目输入示例':'相应样例不可执行','仅验收':'该项复审不可用'}.get(a,'保留研究原件')
 lic='未获得再分发依据，授权本地装配'
 if m=='step5':lic='运行库授权另核，保留许可和原生组件声明'
 if f.endswith('.joblib') or '/inputs/' in name:lic='本机授权原件，不外发'
 return dict(module=m,classification=a,consumer=who,when=use,missing_effect=failure,licence=lic)
def plans(log,out):
 items=js(log)['files'];p={s:[] for s in ['A','B','fixture']}
 for x in items:
  n=x['path'];which=select(n,x['kind'])
  if not which:continue
  assert x['status']=='PASS',n
  entry={k:x[k] for k in ('path','size','sha256','kind')}
  entry.update(explain(n,x['kind']))
  p[which].append(entry)
 p['B']=p['A']+p['B']
 for name,body in p.items():
  write(out/(name+'.csv'),sorted(body,key=lambda x:x['path']))
  print(name,len(body),sum(x['size'] for x in body))
def assemble(manifest,src,dest,omit=None):
 dest=dest.resolve()
 if src and (dest.is_relative_to(src.resolve()) or src.resolve().is_relative_to(dest)):raise ValueError('select an independent destination')
 files=rows(manifest)
 def copy(row):
  name=row['path'];p=dest/name
  if name==omit:
   assert not p.exists();return
  if '..' in Path(name).parts or Path(name).is_absolute() or not p.resolve().is_relative_to(dest) or p.is_symlink():raise ValueError(name)
  if src and not p.exists():
   q=src/name
   if not q.resolve().is_relative_to(src.resolve()) or sha(q)!=row['sha256']:raise ValueError('incorrect source '+name)
   p.parent.mkdir(parents=True,exist_ok=True)
   with q.open('rb') as f,p.open('xb') as g:shutil.copyfileobj(f,g,1024**2)
  if p.stat().st_size!=int(row['size']) or sha(p)!=row['sha256']:raise ValueError('incorrect destination '+name)
 with concurrent.futures.ThreadPoolExecutor(1) as pool:list(pool.map(copy,files))
 print(manifest.name,'verified',len(files)-bool(omit),flush=True)
if __name__=='__main__':
 if sys.argv[1]=='plans':plans(*map(Path,sys.argv[2:]))
 else:
  a=argparse.ArgumentParser();a.add_argument('manifest',type=Path);a.add_argument('dest',type=Path);a.add_argument('--src',type=Path);a.add_argument('--omit');x=a.parse_args()
  assemble(x.manifest,x.src,x.dest,x.omit)


