"""Read-only public verification. Run with Python 3.12, without -O."""
import csv,json,io,hashlib,sys,subprocess,statistics as st
from pathlib import Path
from collections import defaultdict,Counter
from decimal import Decimal
R=Path(__file__).resolve().parents[1]
if not __debug__:raise RuntimeError('Run without -O')
def rows(k):
 with (R/k).open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
index=rows('reproducibility/public_manifest.csv')
assert len(set(x['path']for x in index))==len(index)
for r in index:
 p=(R/r['path']).resolve()
 assert p.is_relative_to(R) and p.stat().st_size==int(r['bytes']) and sha(p)==r['sha256'],r['path']
a=rows('analysis_reference.csv')
d={r['reference_id']:r for r in a};assert len(d)==len(a)==67
for f in ['parameters/whole.csv','parameters/non_gpu.csv','evidence/observations.csv','results/step4_interface.csv']:
 z=rows(f);assert len(z)==len(d)and {x['reference_id']for x in z}==set(d)
 for r in z:
  t=d[r['reference_id']]
  for col in (('N_b_W','state','value_kind')if f=='parameters/whole.csv'else('G_b_W','B_summary_W','B_b_W')if f=='parameters/non_gpu.csv'else ()):
   assert r[col]==t[col]
assert sum(r['reference_type']=='厂商工具'for r in a)==19
assert all(not x['N0_W']and not x['B_b_W']and x['can_connect_gpu']=='False'for x in a)
assert sum(bool(r['B_summary_W'])for r in a)==8
for r in a:
 if r['B_summary_W']:
  assert r['B_method']=='T3'and Decimal(r['N_b_W'])-Decimal(r['G_b_W'])==Decimal(r['B_summary_W'])
assert d['N06']['lower_exclusive_W'] and not d['N06']['N_b_W']
c=rows('parameters/coverage.csv');assert len(c)==len(set(t['target_id']for t in c))==184
assert set(t['target_id']for t in c)==set(t['target_id']for t in rows('scope/targets_v1.csv'))
totals={q:dict(Counter(t['value_kind']for t in c if t['target']==q))for q in ('N_b','N0','B_b','S1')}
assert totals=={'N_b':{'point':10,'bound':4,'missing':46},'N0':{'missing':52},'B_b':{'point':1,'bound':3,'missing':48},'S1':{'missing':20}}
assert len(rows('scope/extension_counts.csv'))==20
assert len(rows('audit/host_rows.csv'))==1270 and len(rows('audit/apa_joins.csv'))==738
m={}
for split,target in [('platform',76.26917),('manufacturer',94.10273)]:
 vals=defaultdict(lambda:defaultdict(list))
 data=rows('validation/host_L3_'+split+'.csv')
 assert len(data)==969
 for r in data:
  assert r['pool']=='main' and r['split']==split and r['features']=='L3_full'and r['method']=='Huber'
  vals[r['platform']][r['same_hardware']].append(abs(float(r['actual_W'])-float(r['pred_W'])))
 assert len(vals)==146
 m[split]=st.mean(st.mean(st.mean(y)for y in x.values())for x in vals.values())
 assert abs(m[split]-target)<1e-5,m
cmd=[sys.executable,'-B','-X','utf8','lookup.py','--input','examples/planning_cases.csv']
replay=json.loads(subprocess.check_output(cmd,cwd=R))
expected=rows('results/planning_answers.csv')
assert len(expected)==len(replay)==26 and len({r['case_id']for r in expected})==18
for a,b in zip(replay,expected,strict=True):
 for k,v in b.items():assert str(a.get(k,''))==v,(k,b['case_id'])
print(json.dumps(dict(result='PASS',files=len(index),targets=totals,reference_rows=len(d),cases=18,branches=len(replay),host_MAE_W=m),ensure_ascii=False,indent=2))
