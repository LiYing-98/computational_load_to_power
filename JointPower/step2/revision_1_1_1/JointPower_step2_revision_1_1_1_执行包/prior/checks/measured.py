from pathlib import Path
import csv,sys,json,collections,hashlib,math,gzip
base=Path(sys.argv[1]).resolve();target=Path(__file__).resolve().parent
def csvload(f):return list(csv.DictReader((base/f).open(encoding='utf-8-sig')))
def read(f):return json.loads((base/f).read_bytes())
def sha(path):return hashlib.sha256((base/path).read_bytes()).hexdigest()
rows=csvload('audit/observations.csv')
by={r['case_id']:r for r in rows};groups=collections.defaultdict(list)
tests=read('audit/tests.json')
req={v['id']:v for v in csvload('acceptance_matrix.csv')}
accept=read('acceptance.json');manifest=read('manifest.json')['files']
assert len(by)==len(rows)==len(tests)==3419 and by.keys()==tests.keys()
assert len(req)==94
all_files=set()
for i,r in by.items():
  t=tests[i]
  assert r['status']==t['status']=='PASS' and r['actual_pointer']==t['id']==i
  assert str(t['negative'])==r['expected_rejection']
  assert r['actual_source']==t['source'] and r['actual_sha256']==t['sha256']
  assert r['command_log'].split(' | ')==list(t['process']['command_logs'])
  assert r['command_sha256'].split(' | ')==list(t['process']['command_logs'].values())
  for f,h in [*t['process']['command_logs'].items(),(t['source'],t['sha256'])]:
    assert manifest[f]['sha256']==h and (f in all_files or sha(f)==h),(i,f)
    all_files.add(f)
  groups[t['requirement']].append(t)
assert groups.keys()==req.keys()
for i,t in groups.items():
  assert len(t)==int(req[i]['passed'])==int(req[i]['tested'])
  assert sum(q['negative'] for q in t)==int(req[i]['expected_rejections'])
assert sum(t['negative'] for t in tests.values())==1470==accept['scores']['expected_rejections']
cpu={}
for v,value in [('reference',200),('CPU',240)]:
  d='audit/core/raw/'+v+'/'
  cfg=read(d+'device.json')
  run=d+'run/'
  q=read(run+'binding.json')
  with gzip.open(base/(run+'segments.csv.gz'),'rt',encoding='utf-8-sig') as f:r=next(csv.DictReader(f))
  with gzip.open(base/(run+'deployments.json.gz'),'rt') as f:deploy=json.load(f)
  hosts={t[0] for g in deploy.values() for inst in g['instances'].values() for t in inst}
  assert q['rates']['C_W']==cfg['inference']['C_W']==value
  assert q['lock']['inputs']['hardware']==sha(d+'device.json')
  assert (hosts,int(r['duration_s']))==({'H03','H04'},900)
  assert float(r['infer_cpu_kW'])==len(hosts)*value/1000
  c=read('audit/core/user.json')[v]
  deduced=tests['R3.16/core.user.'+v]['actual']
  assert c==deduced
  for field in ['infer_cpu','server','center','it']:assert float(r[field+'_kW'])==c[field]
  cpu[v]={k:c[k] for k in ['infer_cpu','server','center','it']}
diff={k:cpu['CPU'][k]-cpu['reference'][k] for k in cpu['CPU']}
assert all(math.isclose(diff[k],.08,abs_tol=1e-10) for k in ('infer_cpu','server','it'))
out=dict(unique=len(by),criteria=len(groups),refused=sum(t['negative'] for t in tests.values()),files=len(all_files),cpu=cpu,delta=diff)
print(json.dumps(out,indent=2))
