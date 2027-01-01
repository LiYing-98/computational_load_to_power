"""Use the independent integrator supplied by the reviewers on every real track.
Keep a portable baseline manifest and original summary records. No model import."""
from pathlib import Path
import sys,hashlib,time,math,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from materials111 import A,N,U,MF,sha,rows
from stable111 import load_json as read,encode,atomic,compressed,require_bytes
sys.path.insert(0,str(U/'prior/checks'))
import numeric
B=N.parent/'revision_1_1';D=A/'physical111'
T={r['case']+'/'+r['track']:r for r in rows(U/'reference/tracks.csv')}
PHYS=['segments.csv.gz','quarter.csv','hour.csv','day.csv','month.csv']
def archive(f,do):
 p=D/(f+'.gz')
 if do:atomic(p,compressed((B/f).read_bytes()))
 raw=gzip.decompress(p.read_bytes())
 return hashlib.sha256(raw).hexdigest(),json.loads(raw)
def measure():
 assert sha(B/'manifest.json')==MF
 assert Path(numeric.__file__).resolve()==U/'prior/checks/numeric.py'
 archive('manifest.json',True)
 pending=list(T)
 while pending:
  ready=[k for k in pending if (A/'processes'/('results_'+k.replace('/','_')+'.json')).exists() and (N/'results'/k.removesuffix('_resume')/'complete.json').is_file()]
  if not ready:time.sleep(12);continue
  for k in ready:
   archive('results/'+k+'/summary.json',True)
   data=numeric.track((N,B,k))
   atomic(D/(k+'.json'),encode(data))
   print('integrated',k,data['events'],data['center_kWh'],flush=True)
   pending.remove(k)
def layers(x):
 if type(x)==list:
  for v in x:yield from layers(v)
 elif type(x)==dict:
  if 'L' in x and 'B' in x:yield x['L']+'+'+x['B']
  for v in x.values():yield from layers(v)
def verify():
 base,manifest=archive('manifest.json',False)
 assert base==MF
 ref={r['track']:r for r in read(U/'prior/evidence/numeric.json')['rows']}
 results={};ids=set()
 for k,t in T.items():
  code='results/'+k+'/';d=N/code
  s=read(d/'summary.json');h,b=archive(code+'summary.json',False)
  assert h==manifest['files'][code+'summary.json']['sha256']
  assert s['run_id']!=b['run_id'] and s['run_id'] not in ids
  ids.add(s['run_id'])
  assert set(s)==set(b) and [key for key in s if encode(s[key])!=encode(b[key])]==['run_id'],k
  assert s['hours']==int(t['hours']) and s['limit_W']==(1000 if t['cap_input']=='omitted' else 750)
  run=read(A/'processes'/('results_'+k.replace('/','_')+'.json'))
  procs=run['processes']
  cuts=[15724800] if k[0]=='A' else [5097600,5184000] if k[0]=='B' else []
  assert run['status']=='PASS' and [p['start'] for p in procs]==[0]+(cuts if t['execution']=='resume' else [])
  assert all(p['exit']==0 and sha(N/'logs'/(p['log']+'.json'))==p['sha256'] for p in procs)
  assert procs[-1]['end']==s['duration_s']
  paths=list(layers(read(d/'binding.json')))
  assert set(paths)=={'L3+B3' if k[0] in 'AB' else 'L1+B3'},(k,paths)
  hashes={f:sha(d/f) for f in PHYS}
  for f,v in hashes.items():
   assert v==manifest['files'][code+f]['sha256']==read(d/'seal.json')[f],k+f
   if k.endswith('_resume'):assert v==results[k.removesuffix('_resume')]['tables'][f]
  values=read(D/(k+'.json'));old=ref[k]
  assert set(values)==set(old)
  for key,val in values.items():
   if type(val)==float:assert math.isclose(val,old[key],abs_tol=1e-10,rel_tol=1e-12),(k,key)
   else:assert val==old[key],(k,key)
  err={x:abs(values[x]-s[x]) for x in values.keys() & s.keys() if type(values[x]) in (int,float)}
  err['load_factor']=abs(values['center_kWh']/values['hours']/values['peak_15m_kW']-s['load_factor'])
  for key,value in err.items():
   assert value<=(1e-10 if key in ['pue','load_factor'] else max(1e-6,abs(s[key])*1e-9)),(k,key,value)
  assert max(values['max_balance_kW'])<1e-6
  z=read(A/('independent_'+k.replace('/','_')+'.json'))
  assert z['status']=='PASS' and z['events']==values['events']
  assert z['checked']['quarter']==s['quarters'] and z['checked']['hour']==s['hours']
  if k[0]=='B':
   expected={'low':26,'high':44}.get(t['experiment'],40)
   assert values['unmet_s']==expected and values['out_band_s']==0
   if expected==40:assert abs(values['shortfall_kWh']-1.263089)<1e-6
  results[k]=dict(run_id=s['run_id'],prior_id=b['run_id'],layers=paths,processes=len(procs),tables=hashes,summary_changed=['run_id'],integration=values,abs_error=dict(sorted(err.items())),checked=z['checked'],per_unit_max=z['max_abs'])
 totals={k:sum(r['integration'][k] for r in results.values()) for k in ['events','quarters','hours']}
 assert totals==read(U/'prior/evidence/numeric.json')['totals']
 return dict(status='PASS',base=MF,integrator=sha(U/'prior/checks/numeric.py'),totals=totals,tracks=results)
if __name__=='__main__':
 assert __debug__
 if '--measure' in sys.argv:measure()
 else:
  x=verify()
  if '--record' in sys.argv:atomic(D/'check.json',encode(x))
  require_bytes(D/'check.json',encode(x))
  print('physical PASS',x['totals'])
