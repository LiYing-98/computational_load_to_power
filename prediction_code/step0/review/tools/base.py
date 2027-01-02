import os,sys,shutil,hashlib,json,csv,time,concurrent.futures,subprocess,argparse
from pathlib import Path
P=Path(__file__).resolve().parents[1]
rev='JointPower/step2/revision_1_1_1'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def dump(p,t):
 p.parent.mkdir(exist_ok=True,parents=True)
 p.write_text(json.dumps(t,ensure_ascii=False,indent=1,allow_nan=False),encoding='utf8')
def write(p,data):
 p.parent.mkdir(exist_ok=True,parents=True)
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in data for k in r)));w.writeheader();w.writerows(data)
def js(p):return json.loads(p.read_bytes())
def build(r,k,o):
 lab=o/'lab';h=k/'handover';log=o/'copy.json';start=time.time()
 if not __debug__ or os.getenv('PYTHONOPTIMIZE'):raise RuntimeError('enable Python assertions')
 if (lab.exists() and any(lab.iterdir())) or lab.is_symlink() or lab.is_junction():raise ValueError('empty physical LAB only')
 if o==r or o.is_relative_to(r) and not o.is_relative_to(r/'prediction_code/step0'):raise ValueError('use an isolated output')
 if r.is_relative_to(lab) or k.is_relative_to(lab):raise ValueError('unsafe LAB')
 files={}
 def add(name,expect='',kind='support'):
  name=Path(name).as_posix()
  if name not in files:files[name]=(expect,kind)
  elif expect:
   assert files[name][0] in ('',expect)
   files[name]=(expect,kind+'+'+files[name][1])
 for x in rows(h/'tables/登记依赖_76.csv'):add(x['项目根目录相对路径'],x['SHA256'],'registered')
 for x in rows(h/'models/LB_artifacts.csv'):
  name=x['原工程相对路径'];add(name,x['SHA256'],'model')
  if x['层级'][0]=='L':
   for t in (r/name).parent.glob('*.json'):add(t.relative_to(r))
 for x in rows(h/'inputs/Workload基准清单.csv'):
  d=Path('Workload/step2/results')/x['scenario_id']
  add(d/x['相对业务场景目录'],x['文件_SHA256'],'business')
  if (r/d/'files.csv').is_file():add(d/'files.csv')
 for path in ['JointPower/step1/revision_1_3_2/src','JointPower/step1/revision_1_3_2/configs','step8/revision_2','step8/scripts','step8_exp_1_2/revision_2','Workload/step2/configs','Workload/step2/engine','Workload/step1/source/Workload_step1_执行包/inputs','Training/step7/revision/prototype','Training/step7/revision/parameters','External/Cooling/step2/revision_3/src']:
  for t in (r/path).rglob('*' if path.startswith(('Workload','JointPower','Training','External')) else '*.py'):
   if t.is_file() and '__pycache__' not in t.parts:add(t.relative_to(r))
 for rel in ['step8/revision_2/feature_index.csv','Workload/step2/run.py','Workload/step2/requirements.txt','Workload/step1/source/Workload_step1_执行包/experiment.json','Workload/step1/source/Workload_step1_执行包/SHA256SUMS.txt','JointPower/step2/__init__.py','JointPower/step1/revision_1_3_2/__init__.py']:
  if (r/rel).is_file(): add(rel)
 for rel in ['step8/07_final_fit/final_fit_registry.json','step8_exp_1_2/scripts/ratio_methods.py']:add(rel)
 for t in (r/'step5/.packages').rglob('*'):
  if t.is_file() and '__pycache__' not in t.parts:add(t.relative_to(r))
 for rel in ['JointPower/step1/revision_1_3_2/tests/train_run.py','Workload/step1/src/sampling.py','step8/revision/validation.py']:add(rel)
 for rel in ['source_manifest','method_evidence_manifest']:
  for m in js(r/f'step8/01_data/06_manifests/{rel}.json')['sources']:
   if m.get('snapshot_path') and (m['role'].startswith('static_') or m['id'] in ('model_field_mapping','transformers4571_modeling_qwen3_moe')):add('step8/'+m['snapshot_path'],m['sha256'],'static')
 for name in list(files):
  for d in Path(name).parents:
   if (r/d/'__init__.py').is_file():add(d/'__init__.py')
 mf=r/rev/'manifest.json'
 assert sha(mf)=='dca87273cc2eb0c56314937f171a3bc34083e6418db50b97f4c9093ec1fe49de'
 assert sha(r/rev/'contracts/dependencies.json')=='13ef270caffc2eea9c6ce28c82e3c2e8465de3ea1a43522b8646244b294bfd33'
 add(rev+'/manifest.json',sha(mf),'identity')
 for key,v in js(mf)['files'].items():add(rev+'/'+key,v['sha256'],'archive')
 print('planned',len(files),flush=True)
 def one(name):
  src=r/name;dst=lab/name;expect,kind=files[name]
  result=dict(path=name,expected=expect,kind=kind)
  try:
   assert not Path(name).is_absolute() and '..' not in Path(name).parts
   result.update(size=src.stat().st_size,sha256=sha(src));assert not expect or result['sha256']==expect,'hash'
   dst.parent.mkdir(exist_ok=True,parents=True)
   assert dst.resolve().is_relative_to(lab) and not dst.exists() and not dst.is_symlink()
   with src.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b,1024**2)
   assert dst.stat().st_nlink==1
   assert sha(dst)==result['sha256'],'copy'
   result['status']='PASS'
  except Exception as e:result.update(status='BLOCKED',issue=str(e));print(name,str(e),flush=True)
  return result
 with concurrent.futures.ThreadPoolExecutor(8) as ex:
  result=list(ex.map(one,files))
 dump(log,dict(start=start,end=time.time(),files=result))
 print(len(result),sum(x['status']=='PASS' for x in result),sum(x.get('size',0) for x in result))
 if any(x['status']!='PASS' for x in result):raise SystemExit(2)
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',type=Path,required=True);a.add_argument('--kit',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
 x=a.parse_args();build(x.root.resolve(),x.kit.resolve(),x.out.resolve())



