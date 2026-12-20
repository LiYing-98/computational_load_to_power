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
public=R/'public' if (R/'public/reproducibility/public_manifest.csv').is_file() else R
index=rows('reproducibility/public_manifest.csv')
assert sha(public/'reproducibility/public_manifest.csv')==sha(R/'reproducibility/public_manifest.csv')
names={x['path'] for x in index}
assert {'analysis_reference.csv','lookup.py','src/b_evidence.py','src/coverage3.py','src/observations.py','tests/b_revision.py','tests/lookup_revision.py','tests/revision_checks.py','validation/host_revision_metrics.csv','results/step4_interface.csv','reports/revision.md'} <= names

assert len(set(x['path']for x in index))==len(index)
for r in index:
 p=(public/r['path']).resolve()
 assert p.is_relative_to(public) and p.stat().st_size==int(r['bytes']) and sha(p)==r['sha256'],r['path']
 if r['path'].startswith(('parameters/','validation/','tests/','examples/','scope/','results/','reproducibility/baseline/')) and not r['path'].endswith('.md') or r['path'] in ('analysis_reference.csv','lookup.py','evidence/observations.csv','src/b_evidence.py','src/coverage3.py','src/observations.py','src/host_revision.py','src/hardware_revision.py','audit/host_rows.csv','audit/host_revision_flags.csv','audit/hardware_revision.csv','reproducibility/review.py','reproducibility/replay_host.py'):
  assert sha(R/r['path'])==r['sha256'],r['path']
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
# Additional revision checks. The original criteria above still apply.
def doc(key):return json.loads((R/key).read_text(encoding='utf-8-sig'))
old={r['path']:r for r in rows('reproducibility/baseline/public_manifest.csv')}
assert len(old)==178
for key,file in [('parameters/coverage.csv','coverage.csv'),('results/planning_answers.csv','planning_answers.csv'),('reproducibility/review.py','review.py.txt'),('reproducibility/replay_host.py','replay_host.py.txt')]:
 assert old[key]['sha256']==sha(R/'reproducibility/baseline'/file)
for key in ('scope/targets_v1.csv','scope/scope_v1.csv','audit/host_rows.csv','validation/host_folds.csv','validation/host_metrics.csv','validation/host_L3_platform.csv','validation/host_L3_manufacturer.csv','examples/planning_cases.csv'):
 assert old[key]['sha256']==sha(R/key),key
assert expected==rows('reproducibility/baseline/planning_answers.csv')
assert all(x['changed_fields']=='0'and x['before_sha256']==x['after_sha256']for x in rows('validation/planning_revision.csv'))
assert Counter(r['target']for r in c)=={'N_b':60,'N0':52,'B_b':52,'S1':20}
assert not any(r['reliable_B']=='True'or r['formal_B_W'] or r['formal_ids'] or r['can_connect_gpu']=='True' for r in c)
assert {r['seed_id']for r in c if r['conditional_ids']}=={'GL32','GL26','GL29','GL31'}
for row in rows('results/step4_interface.csv'):
 ref=d[row['reference_id']]
 for f in ('B_method','B_b_W','B_summary_W','B_gap','can_derive_B','can_connect_gpu','can_use_N0','N0_W'):
  assert ref[f]==row[f],(ref['reference_id'],f)
 assert row['eligible']==row['can_connect_gpu']=='False'and row['interface_gap']and row['B_gap']
for f in ('evidence/observations.csv','parameters/whole.csv','parameters/non_gpu.csv','results/step4_interface.csv'):
 assert not any('synthetic'in str(r).lower() for r in rows(f))
hardware={r['reference_id']:r for r in rows('evidence/observations.csv')}
for x in rows('audit/hardware_revision.csv'):
 assert hardware[x['reference_id']][x['field']]==x['new_value'] and x['pdf_page'] and x['basis'],x['field']
assert d['N03']['B_summary_W']=='264.438'and d['N03']['factory_psu']=='4'and d['N03']['rerun_psu']=='2'and not d['N03']['psu']
assert d['N09']['driver']=='610.57'and d['N09']['cards']=='2'and d['N09']['installed_confirmed']=='yes'and d['N09']['estimate']=='True'
suspect=[r for r in rows('audit/host_rows.csv')if r['eligible']=='True'and int(r['n_cpu'])>int(r['sockets_supported'])]
marked=rows('audit/host_revision_flags.csv')
assert len(suspect)==len(marked)==22 and len({r['pd_id']for r in marked})==18
assert {r['reference_id']for r in suspect}=={r['reference_id']for r in marked}
assert sum(r['pd_id']=='4441881'and r['n_cpu']=='4'and r['sockets_supported']=='2'for r in marked)==3
assert len(rows('audit/host_revision_screen.csv'))==969
assert len(rows('validation/host_revision_checks.csv'))==67 and all(r['passed']=='True' for r in rows('validation/host_revision_checks.csv'))
# Independent unweighted means within identical hardware, then within each platform, then across platforms.
pred=rows('validation/host_revision_predictions.csv')
metrics=rows('validation/host_revision_metrics.csv')
assert len(metrics)==12 and len({(r['case'],r['n_cpu']) for r in metrics})==12
worst=0
for metric in metrics:
 data=[x for x in pred if x['case']==metric['case'] and x['stratum']==metric['n_cpu']]
 assert len(data)==int(metric['n']) and len({x['platform'] for x in data})==int(metric['platforms'])
 for col,fn in [('bias_W',float),('MAE_W',abs)]:
  cells=defaultdict(lambda:defaultdict(list))
  for r in data:cells[r['platform']][r['same_hardware']].append(fn(float(r['pred_W'])-float(r['actual_W'])))
  estimate=st.mean(st.mean(st.mean(y)for y in x.values())for x in cells.values())
  worst=max(worst,abs(estimate-float(metric[col])))
assert worst<1e-6,worst
for key,n in [('b_revision',19),('lookup_revision',50),('revision_pipeline',32)]:
 table=rows('validation/'+key+'.csv')
 assert len(table)==n and all(r['passed']=='True'for r in table),key
orig=rows('reproducibility/baseline/b_before.csv')
assert orig[0]['test']=='T1'and orig[0]['Nb']=='point'and orig[0]['reliable_B']=='0'
obs={r['test']:r for r in rows('validation/b_revision.csv')}
for k in ('T1','T2','formal_and_estimate','duplicate_family','no_gpu_connection'):
 assert obs[k]['total_B']=='1'and obs[k]['formal_value']=='310'
assert obs['withdraw']['total_B']=='0'and obs['no_gpu_connection']['can_connect_gpu']=='0'
assert doc('validation/lookup_tests.json')['passed']==100 and doc('validation/account_status.json')['total_cases']==96
assert doc('validation/integrity.json')['status']=='PASS'
print(json.dumps(dict(result='PASS',files=len(index),targets=totals,reference_rows=len(d),cases=18,branches=len(replay),host_MAE_W=m,flagged=len(suspect),max_recomputed_error_W=worst,revision_probes=101),ensure_ascii=False,indent=2))
