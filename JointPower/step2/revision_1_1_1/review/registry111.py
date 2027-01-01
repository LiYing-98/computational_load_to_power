"""Per-artifact role register. Byte hashes always apply before decoding."""
from pathlib import Path
import sys,hashlib,gzip
N=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(N/'tests'))
from stable111 import table,require_bytes,atomic
NAME='audit/serialization_index111.csv'
CHAIN=['audit/core/check.json','audit/gate11.json','audit/evd11/check.json','audit/tests.json','acceptance.json','acceptance_matrix.csv','audit/case_mapping.csv','audit/observations.csv']
def kind(k):
 if k in CHAIN:return 'fixed-replay','tests/'+['corecheck','stage11','evd_check11','final11','final11','final11','final11','final11'][CHAIN.index(k)]
 for begin,writer in [('audit/physical111/','physical111'),('audit/ser111/','ser111'),('audit/dep111/cases','dep111_check'),('audit/cmd111/','cmd111_check'),('audit/log111/cases','log111_check'),('audit/par/check','par_check'),('audit/rec/check','rec_check'),('audit/reg11/check','reg11'),('audit/path11/check','path_check11'),('audit/restart','compare'),('audit/state/proof','compare'),('audit/parameter_index','inventory_index'),('audit/inventory/check','inventory_guard'),('audit/inventory/','inventory_sources'),('audit/biz/check','biz_check'),('audit/host/check','host_offline'),('audit/site/check','site_verify'),('audit/independent_','../verify'),('audit/effects/check','effects'),('audit/faults','faults')]:
  if k.startswith(begin):
   role='trial capture' if k.endswith(('replays.json','.gz')) or 'failed_' in k else 'derived from evidence'
   return role,('verify.py' if writer=='../verify' else 'tests/'+writer+'.py')
 if k.startswith('JointPower_'):return 'external','original kit'
 if k.endswith('.py') or k.startswith('configs/'):return 'versioned input','application or test source'
 if k.startswith(('audit/plan','audit/original_ids','audit/test_plan','audit/prior_plan','audit/par/plan','audit/rec/plan')):return 'plan','pre-registration'
 if k.startswith(('audit/baseline','audit/protect','audit/trial1','logs/prior11_')):return 'historical evidence','read only'
 if k.startswith('results/'):return 'per-run sealed','engine + guard'
 if k.startswith(('logs/','audit/processes/')):return 'observed','command and process logs'
 if k.startswith(('audit/observations111','audit/case_plan111','audit/expected_changes111','audit/chk111','acceptance')):return 'fixed given captures','tests/final111'
 if k.startswith('audit/') and k.endswith(('check.json','cases.json','.csv')):return 'derived from evidence','respective test module'
 if k.startswith('audit/'):return 'audit capture','individual stage'
 if k.startswith('reports/') and not k.endswith('.md') or k=='contracts/dependencies.json':return 'derived from runs','tests/metrics11'
 return 'document','research documentation'
def generate(items):
 for k in sorted(items):
  if k==NAME:continue
  v=items[k]
  role,origin=kind(k)
  content=''
  if k.endswith('.gz'):
   with gzip.open(N/k,'rb') as f:content=hashlib.file_digest(f,'sha256').hexdigest()
  yield dict(file=k,category=role,producer=origin,format=Path(k).suffix,bytes=v['bytes'],sha256=v['sha256'],uncompressed_sha256=content,reader='review/offline.py + '+('tests/ser111.py' if k in CHAIN else (origin+' / manifest.json' if origin.endswith('.py') else 'manifest.json')))
def registry(index,record=False):
 data=table(list(generate(index)))
 if record:atomic(N/NAME,data)
 else:require_bytes(N/NAME,data)
