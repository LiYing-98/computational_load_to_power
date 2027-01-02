"""Audit original working tree and local hashes, without switching Git revisions."""
from base import *
from pack import explain
import collections,re
PIN='3cfa7836b9aa0abe1d70efef6c62b948a369e4b0'
def git(r,*args):
 return subprocess.run(['git','--no-optional-locks','-C',str(r),*args],capture_output=True)
def snapshot(r,d):
 start=time.time()
 q=git(r,'status','--porcelain=v1','-u','normal','--','.',':(exclude)prediction_code/step0')
 q.check_returncode();d.write_bytes(q.stdout)
 return [start,time.time()]
def stats(f):
 data=f.read_text('utf-8-sig').splitlines()
 return dict(entries=len(data),logical_sha256=hashlib.sha256('\n'.join(data).encode()).hexdigest(),by_status=dict(collections.Counter(p[:2] for p in data)),by_area=dict(collections.Counter((p[3:].split('/')[0] if '/' in p and re.fullmatch('[a-zA-Z_0-9]+',p[3:].split('/')[0]) else 'other') for p in data)))
def compare(r,o,v,post):
 e=v/'evidence';f=o/'git_before.txt';g=o/('git_'+post+'.txt')
 times=snapshot(r,g)
 head=git(r,'rev-parse','HEAD').stdout.decode().strip()
 src=js(o/'lab'/rev/'audit/protect/before.json')
 result=dict(snapshot_interval=times,local_head=head,local_head_at_original_audit=src['meta']['head'],frozen=PIN,local_object=git(r,'cat-file','-t',PIN).returncode==0,before=stats(f),after=stats(g),comparison='logical lines of git --no-optional-locks status --porcelain=v1 -u normal -- . :(exclude)prediction_code/step0')
 result['unchanged']=result['before']==result['after']
 print('git',result['unchanged'],result['before']['entries'],result['after']['entries'],flush=True)
 allfiles={x['path']:x for x in js(o/'copy.json')['files']}
 hist=rows(v/'evidence/tracks/history_files.csv')
 for x in hist:allfiles[x['path']]=dict(path=x['path'],sha256=x['sha256'],expected=x['expected'],kind='history',size=x['source_bytes'],status=x['status'])
 for x in [f.relative_to(o/'lab').as_posix() for folder in ['JointPower/step1/revision_1_3_2/tests','step8/revision'] for f in (o/'lab'/folder).glob('*.py')]:
  loc=o/'lab'/x
  if loc.is_file() and x not in allfiles:allfiles[x]=dict(path=x,sha256=sha(loc),expected='',kind='support',size=loc.stat().st_size,status='PASS')
 before=src['files'];trusted={};origins={}
 def pin(n,h,s):
  if n in trusted:assert h==trusted[n],(n,s)
  trusted[n]=h;origins[n]=s
 for n in allfiles:
  if n in before:pin(n,before[n],'REV/audit/protect/before.json')
 for row in rows(r/'Workload/step2/audit/delivery.csv'):pin('Workload/step2/'+row['file'],row['sha256'],'WL/audit/delivery.csv')
 bundle='Workload/step1/source/Workload_step1_执行包/'
 for s in (r/bundle/'SHA256SUMS.txt').read_text('utf-8-sig').splitlines():
  sig,fname=s.split('  ',1);pin(bundle+fname,sig,'Workload/step1 原包签名表')
 for z in js(o/'lab/step8/revision_2/pins.json').values():pin('step8/'+z['relative_dir']+'/full_fit/completion_receipt.json',z['receipt_sha256'],'S8R2.1 pins')
 pin('step8/07_final_fit/final_fit_registry.json','08bef07832525fd28b072eaeeba16e547db1a757eed10659f428d7d47311c303','predict.REGISTRY_SHA')
 pin('step8_exp_1_2/scripts/ratio_methods.py','24163298ca8937e9e2afca18ba40f46c144423c30d8ec85300ecc34352ce7128','raw_ratio_v2.CODE')
 group={}
 for key in ['B','A','fixture']:
  for rec in rows(v/'portable'/(key+'.csv')):group[rec['path']]={**rec,'mode':key}
 loaded={x['path'] for x in rows(v/'environment/modules.csv') if x['path'].startswith('ROOT/')}
 model={x['path']:x for x in rows(v/'models_12.csv')}
 version=dict(JointPower='JP2 1.1.1',Training='S01 F / C0 / Step7 revision',step8='S8R2.1',step8_exp_1_2='raw_ratio_v2',External='IT 1.0.1 / PSD 1.0.0 / Aux 1.0.0 / Cooling 2.1.2',Workload='Step2 / JP-annual-1.0',step5='CatBoost 1.2.8 / XGBoost 3.0.5',step3='冻结摘要')
 def item(n):
  x=allfiles[n];k=x['kind'];z=group.get(n,{});where='本地工程'
  if k=='history':where='历史复审清单'
  elif 'registered' in k:where='76 登记表'
  elif k=='business':where='交接 48 清单'
  elif 'archive' in k:where='1.1.1 原件清单'
  elif k=='static':where='来源快照索引'
  elif k=='identity':where='冻结决定'
  if n in model:where='LB_artifacts + 专业锁'
  if not x['expected'] and n in origins:where=origins[n]
  wanted=x['expected'] or trusted.get(n,'')
  obs=sha(r/n) if (r/n).is_file() else ''
  same=obs==x['sha256']
  if wanted and k!='history' and wanted!=obs:print('conflict',n,flush=True)
  area=n.split('/')[0];ver=version.get(area,'见路径')
  if n.startswith('JointPower/step1/'):ver='JP-1.3.2'
  if k=='history':ver=n.split('/')[2]
  details=explain(n,k)
  if k=='history':details.update(classification='仅验收',consumer='replicate.py 历史对照',when='全轨完成后',missing_effect='只影响对应历史对照')
  elif k.startswith('archive') and n not in group:details.update(consumer='REV 原件清单/复审程序',when='归档核验')
  elif k=='business' and n not in group:details.update(classification='用户项目输入示例',when='指定回归',missing_effect='相应回归无法开展')
  elif k=='identity':details.update(classification='仅验收',consumer='check_baseline.py',when='核对冻结身份')
  elif n.startswith('step8/scripts/') and n not in group:details.update(classification='仅开发或研究')
  details.update({a:z[a] for a in details if a in z})
  valid=(x['status']=='PASS' and same and (k=='history' or not wanted or obs==wanted))
  return dict(path=n,source=where,version=ver,exists=bool(obs),size=x['size'],expected_sha256=wanted,original_sha256=x['sha256'],actual_sha256=obs,unchanged=same,authority=('本地留证，无独立外部锁' if not wanted else 'LF基准另见历史表' if k=='history' else '独立摘要已登记'),kind=k,placement=z.get('mode','-'),opened=z.get('observed_in',''),loaded='ROOT/'+n in loaded or n in model,called=model.get(n,{}).get('called','见动态证据' if z else 'NA'),action='原位核对并物理复制，未修补',status='PASS' if valid else 'FAIL',**details)
 with concurrent.futures.ThreadPoolExecutor(5) as pool:data=list(pool.map(item,sorted(allfiles)))
 result.update(checked=len(data),matched=sum(q['status']=='PASS' for q in data),size=sum(int(q['size']) for q in data),mismatches=[q['path'] for q in data if q['status']!='PASS'],archive_count=sum('archive' in x['kind'] for x in data),registered_count=sum('registered' in x['kind'] for x in data),business_count=sum('business' in x['kind'] for x in data),files_with_independent_hash=sum(bool(x['expected_sha256']) for x in data),distinct_paths=len(set(x['path'] for x in data)))
 result['status']='PASS' if result['unchanged'] and result['matched']==result['checked'] else 'FAIL'
 write(v/'inventory.csv',data);dump(e/'protection.json',result);print(result['status'],result['checked'],result['matched'])
 if result['status']!='PASS':raise SystemExit(1)
if __name__=='__main__':
 a=argparse.ArgumentParser()
 for opt in ('root','out','review'):a.add_argument('--'+opt,type=Path,required=True)
 a.add_argument('--when',choices=['before','after','interim'],default='after')
 x=a.parse_args()
 if x.when=='before':
  f=x.out/'git_before.txt'
  if f.exists():raise FileExistsError(f)
  snapshot(x.root,f)
 else:compare(x.root,x.out,x.review,x.when)
