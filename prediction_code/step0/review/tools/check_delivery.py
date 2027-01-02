"""Python 3.12 standard library. Check delivery, document links, numerical identities and coverage."""
import json,sys,hashlib,csv,itertools,argparse,math,re
from pathlib import Path
from collections import Counter
def sha(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(path):
 def refuse(s):raise ValueError(s)
 return json.loads(path.read_bytes(),parse_constant=refuse)
def rows(path):
 with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def verify(v,kit=None,pre=False):
 if not __debug__:raise ValueError('assertions required')
 v=v.resolve()
 root=[p for p in v.rglob('*') if p.is_file()];names={p.relative_to(v).as_posix() for p in root}
 sums=v/'SHA256SUMS.txt'
 if not pre:
  got={}
  for line in sums.read_text('utf-8-sig').splitlines():
   h,name=line.split('  ',1);f=v/name
   assert name not in got and f.resolve().is_relative_to(v) and f.is_file() and not f.is_symlink() and sha(f)==h,name
   got[name]=h
  assert set(got)==names-{'SHA256SUMS.txt'},'missing or extra files'
 links=0;tables=0;docs=0
 for p in root:
  assert p.suffix.lower() in ('.md','.json','.csv','.txt','.log','.py','.ps1') and p.resolve().is_relative_to(v) and not p.is_symlink(),p
  txt=p.read_text('utf-8-sig')
  assert '\x00' not in txt and not re.search(r'(?i)(?:\b[a-z]:[\\/]|[\w.-]+@[\w.-]+\.[a-z]{2,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|ghp_[a-z0-9]{25,}|sk-[a-z0-9]{25,})',txt),p
  if p.suffix=='.json':load(p);docs+=1
  if p.suffix=='.py':compile(txt,p.name,'exec')
  if p.suffix=='.csv':
   tables+=1
   with p.open(encoding='utf-8-sig',newline='') as f:
    reader=csv.reader(f,strict=True);head=next(reader);assert head and len(head)==len(set(head)) and all(len(x)==len(head) for x in reader),p
  if p.suffix=='.md':
   for href in re.findall(r'\]\(([^)]+)\)',txt):
    loc=href.split('#')[0]
    if loc and not loc.startswith('https://'):
     f=(p.parent/loc).resolve()
     assert f.is_relative_to(v) and f.is_file(),(p.name,loc)
     links+=1
 assert {'README.md','报告_阶段0.md','tools/phase0.py','environment/runtime.csv','portable/A.csv','portable/B.csv','portable/回传表.csv','inventory.csv','issues.csv','summary.json'}<=names
 def get(n):return rows(v/(n+'.csv'))
 points=get('model_points');combos=get('model_pairs');annual=get('annual_pairs');tracks=get('tracks_16');res=get('resume_pairs')
 model=get('models_12');ls=('L0','L0A','L1','L2','L3','L4');bs=tuple(f'B{i}' for i in range(6));ratios=('0','0.05','0.501','0.9999999999999999','1','-0.01','1.0001')
 assert len(model)==12 and set(x['level'] for x in model)==set(ls+bs)
 assert all(x['original_sha256']==x['actual_sha256']==x['expected_sha256'] and x['loaded']==x['called']=='True' for x in model if x['status']=='PASS')
 assert len(points)==len({x['test_id'] for x in points})==252 and {(x['L'],x['B'],x['rho_text']) for x in points}==set(itertools.product(ls,bs,ratios))
 assert Counter(x['case_type'] for x in points)=={'valid':180,'out_of_range':72}
 for x in points:
  if x['status']!='PASS':continue
  assert x['execution']=='live' and x['evidence'] and x['exit_code']=='0'
  if x['case_type']=='valid':
   assert (x['endpoint'].lower()=='true')==(x['rho_text']=='1')
   for key in ['ref_W','k_raw','k_used','precap_W','used_W']:
    val=float(x[key]);ref=float(x['expected_'+key])
    assert math.isfinite(val) and math.isclose(val,ref,rel_tol=1e-10 if key.startswith('k_') else 1e-9,abs_tol=1e-10 if key.startswith('k_') else 1e-6)
  else:assert 'rho_request outside [0,1]' in x['refusal']
 for t in [combos,annual,get('portable/annual_pairs')]:
  assert len(t)==36 and {(x['L'],x['B']) for x in t}==set(itertools.product(ls,bs))
 for c in combos:
  pts=[x for x in points if (x['L'],x['B'])==(c['L'],c['B'])]
  if c['status']=='PASS':assert sum(p['status']=='PASS' for p in pts)==7
  q=next(z for z in annual if (z['L'],z['B'])==(c['L'],c['B']))
  assert q['status']==c['annual_status'] and q['run_id']==c['annual_run_id']
  if q['status']=='PASS':assert q['run_id'] and q['quarters']=='4' and q['sealed']=='True' and q['L']==q['actual_L'] and q['B']==q['actual_B']
 assert len(tracks)==16 and len(set(x['track'] for x in tracks))==16 and len(res)==4 and {x['continuous'] for x in res}=={'A/compat750','A/rated','B/compat750','B/rated'}
 for x in tracks:
  if x['status']=='PASS':assert x['run_id'] and (v/x['evidence']).is_file() and all(x[k]=='PASS' for k in ['run','identity','seal','strict_bytes','script_strict','physical','history'])
 if kit:
  for t,f in [(points,'model_cases'),(annual,'annual_pairs')]:
   assert {x['test_id'] for x in t}=={x['test_id'] for x in rows(kit/('plan/'+f+'.csv'))}
  assert {x['track'] for x in tracks}=={x['轨迹'] for x in rows(kit/'handover/tables/验收基准_16轨.csv')}
 sm=load(v/'summary.json');gates=get('acceptance')
 live=load(v/'evidence/chain/live_c.json')
 assert live['run_id']==sm['handover_live_C'] and live['mode']=='live_C' and live['predicted'] is True and live['cursor_at_pause']==450 and live['quarters']==4
 assert len(gates)==len(sm['gate_results'])==17 and {x['gate'] for x in gates}=={f'G{i:02}' for i in range(1,18)}
 for x in gates:
  assert x['status']==next(z['status'] for z in sm['gate_results'] if z['gate']==x['gate'])
  if x['status']=='PASS':assert (v/x['evidence']).is_file(),x['gate']
 assert all((v/x['evidence']).is_file() for x in get('issues'))
 for key,t in [('models',model),('expert_pairs',combos),('annual_pairs',annual),('tracks_status',tracks),('resume_pairs',res),('modules',get('modules')),('api',get('api_live')),('negative_and_control',get('negatives')),('portable_comparison',get('portable/comparison')),('gates',gates)]:
  q=sm['gates'] if key=='gates' else sm['counts'][key]
  assert len(t)==q['planned'] and all(sum(x['status']==s for x in t)==q[s] for s in ('PASS','FAIL','BLOCKED','NOT_RUN'))
 for key in ['A','B','fixture','runtime']:
  t=get(('environment/' if key=='runtime' else 'portable/')+key);q=sm['portable'][key]
  assert len(t)==len(set(x['path'] for x in t))==q['files'] and sum(int(x['size']) for x in t)==q['bytes']
 assert len(get('api_checks'))==47 and len(get('evidence/chain/parameters_411'))==411 and len(get('evidence/chain/upstream_97'))==97 and len(get('evidence/chain/outputs_287'))==287
 if not pre:assert sm['gates']['NOT_RUN']==0 and sm['gate_results'][-1]['status']=='PASS'
 return dict(status='PASS',scope='review files only',predicted=False,files=len(names),tables=tables,json=docs,links=links,tracked=len(tracks),points=len(points),annual=len(annual),gates=sm['gates'])
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('review',type=Path);p.add_argument('--kit',type=Path)
 x=p.parse_args();print(json.dumps(verify(x.review,x.kit),ensure_ascii=False))
