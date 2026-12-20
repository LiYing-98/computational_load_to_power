"""Offline review of the published derived results. Run with Python 3.12, without -O."""
from pathlib import Path
from collections import Counter, defaultdict
import csv, hashlib, json, statistics, math
root=Path(__file__).resolve().parents[1]
def read(f):
 with (root/f).open(encoding='utf-8-sig',newline='')as fp:return list(csv.DictReader(fp))
def digest(f):
 with (root/f).open('rb')as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def verify():
 assert __debug__
 m=root/'reproducibility/public_manifest.csv'
 if m.is_file():
  manifest=read(m)
  for x in manifest:
   path=(root/x['path']).resolve()
   assert path.is_relative_to(root)and digest(path)==x['sha256'],x['path']
  print('Manifest files',len(manifest))
 for r in read('reproducibility/replay_files.csv'):
  assert r['first_sha256']==r['second_sha256']==digest(r['path']),r['path']
 q=read('parameters/coverage.csv')
 assert len(q)==728 and sum(r['applicable']=='True'for r in q)==659 and not any(r['formal_available']=='True'for r in q)
 w={x['window_id']:x for x in read('evidence/windows.csv')}
 p=read('evidence/pairs.csv')
 assert len(w)==4379 and len(p)==3755
 assert [k for k,v in w.items()if v['CPU_mean_W']]==['IJAVA_0']
 assert float(w['IJAVA_0']['CPU_mean_W'])==20.85
 for x in p:
  before,after=[w[x[k+'_window_id']]for k in ('from','to')]
  assert x['host_id']==before['host_id']==after['host_id']!=''
  assert all(x['can_dC'+j]=='False'and x['dC'+j+'_W']==''for j in ('01','02','12','22'))
  d=[(a,b)for a,b in [('proxy_delta_W','cpu_proxy_W'),('estimated_delta_W','cpu_raw_value'if x['source_id']=='IPOLICY'else'cpu_est_W'),('reported_delta_W','cpu_raw_value')]if x[a]]
  assert len(d)==1
  a,b=d[0];assert abs(float(x[a])-(float(after[b])-float(before[b])))<1e-7
 assert sum(int(x['contrasts']) for x in read('analysis_pairs.csv'))==len(p)
 sheet=read('results/step5_interface.csv')
 assert len(sheet)==len({x['row_id']for x in sheet})==8197
 assert len({x['reference_id']for x in sheet if x['reference_id']})==67
 assert not any(x[k]=='True'for k in ('eligible_node','eligible_residual')for x in sheet)
 assert [x['cpu_record_id']for x in sheet if x['eligible_cpu']=='True']==['IJAVA_0']
 s=read('analysis_models.csv');err=read('kestrel/joint_errors.csv')
 assert sum(int(x['pairs'])for x in s)==247
 for row in s:
  for model in ['M0','M3']:
   z=[x for x in err if x['model_id']==model and x['mode']==row['mode']]
   assert len(z)==int(row['windows'])==2*len({x['pair']for x in z})
   for k in ('C2','dC22'):
    assert abs(statistics.mean(float(x[k+'_abs_err_W'])for x in z)-float(row[model+'_'+k+'_MAE_W']))<1e-7
 b=defaultdict(dict)
 for x in read('audit/blackwell.csv'):b[x['model']][x['req_s']]=int(x['C_W'])
 assert sorted((statistics.mean(d.values()),d['8']-d['4'])for d in b.values())==[(313.6,28),(355.4,0)]
 t=[read('tests/'+s+'_results.csv')for s in ('ledger','lookup')]
 assert list(map(len,t))==[98,85]and all(x['passed']=='True'for g in t for x in g)
 return dict(status='PASS',scope='公开派生表交叉复算及原研究测试回执核对，不代表跨机或三态参数通过',windows=len(w),pairs=len(p),formal_pairs=0,interface_rows=len(sheet),test_receipts=sum(map(len,t)),held_pairs=247,identical_replay_files=len(read('reproducibility/replay_files.csv')))
if __name__=='__main__':
 if not __debug__:raise RuntimeError('Do not disable assertions')
 summary=verify()
 receipt=root/'reproducibility/public_check.json'
 if receipt.exists():assert json.loads(receipt.read_bytes())==summary
 print(json.dumps(summary,ensure_ascii=False))
