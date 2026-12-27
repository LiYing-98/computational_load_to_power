"""Offline verification of the GitHub review copy. Standard library only. No training."""
from pathlib import Path
import csv,hashlib,json,math,collections,statistics
D=Path(__file__).resolve().parent
methods=['C0','C1','C2N','C3B300','C3P300']
comparisons=['C0-vs-C1','C1-vs-C2N','C1-vs-C3B300','C0-vs-C3P300']
if not __debug__:raise SystemExit('Run without -O')
def rows(n):
 with (D/n).open(encoding='utf-8-sig',newline='') as f:
  yield from csv.DictReader(f)
def index(n,keys='path'):
 a={}
 for r in rows(n):
  k=tuple(r[t] for t in keys.split()) if ' ' in keys else r[keys]
  assert k not in a,(n,k)
  a[k]=r
 return a
def sig(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()
def near(x,y,eps=1e-8):
 assert math.isclose(float(x),float(y),abs_tol=eps,rel_tol=1e-11),(x,y)
def main():
 m=index('PUBLIC_MANIFEST.csv')
 for n,z in m.items():
  p=(D/n).resolve()
  assert D in p.parents and p.is_file() and p.stat().st_size==int(z['bytes']) and sig(p)==z['sha256'],n
 local=index('web/local_files.csv');public=index('reproducibility/files.csv')
 original='reproducibility/files.csv';sc=index('PUBLIC_SCOPE.csv')
 assert set(local)==set(public) and set(sc)==set(local)|{original} and len(sc)==229
 assert sig(D/'web/local_files.csv')=='98eaa68b87f41c435c104535b41f88d1341d3227ea8a1f65320fd3094976ae22'
 for n,x in sc.items():
  l=local[n] if n!=original else m['web/local_files.csv']
  for k in ['bytes','sha256']:
   assert l[k]==x['local_'+k] and m[n][k]==x['public_'+k]
   if n!=original:assert public[n][k]==m[n][k]
  assert (x['local_sha256']==x['public_sha256'])==(x['kind']=='original')
 assert all(x['kind']=='original' for n,x in sc.items() if n.split('/')[0] in ('src','results','reports','plans','figures','audit','registry'))
 def cut(n,small,fn):
  extracted=[r for r in rows(n) if fn(r)]
  assert extracted==list(rows('web/'+small+'.csv')),small
 def main_q(r):return r['scheme']=='prior' and r['period']=='q15' and r['method'] in methods
 cut('results/job_scores.csv','job_scores',main_q)
 cut('results/gains.csv','gains',lambda r:r['scheme'] in ('leave','prior','disjoint','prior_disjoint','size','prior_size') and r['period']=='q15' and r['axis'] in ('business','all') and r['support_set']=='native' and r['comparison'] in comparisons)
 cut('results/coverage.csv','coverage',lambda r:r['period']=='q15' and r['method'] in methods)
 cut('results/scores.csv','service',lambda r:r['scheme']=='prior' and r['comparison']=='single' and r['support_set']=='service' and r['method'] in methods)
 cut('results/pairs.csv','pairs',lambda r:r['scheme']=='prior' and r['period']=='q15' and r['support_set']=='native' and r['comparison'] in comparisons)
 cut('results/locked.csv','locked',lambda r:r['scheme']=='prior' and r['method'] in methods)
 ws=index('web/quarters.csv','run_id start_s')
 assert len(ws)==334
 seen=set()
 for z in rows('results/predictions.csv'):
  if z['scheme']!='prior' or z['scale_s']!='900' or z['method'] not in methods:continue
  k=z['run_id'],z['start_s'];model=z['method']
  assert (k,model) not in seen
  seen.add((k,model));r=ws[k]
  assert all(z[h]==r[h] for h in 'node_count end_s valid_s observed_W gpu4_W support_sha256'.split())
  for s,h in [('executed','executed_method'),('W','predicted_W'),('error_W','error_W'),('group_net_kWh','group_net_kWh'),('support','support')]:
   assert z[h]==r[model+'_'+s]
 assert len(seen)==len(ws)*len(methods)
 raw=index('web/job_scores.csv','run_id method')
 assert len(raw)==230
 targets=collections.defaultdict(list)
 for (j,t),x in ws.items():targets[j].append(x)
 assert len(targets)==46
 errors={};direct={};all_rows={}
 for model in methods:
  direct[model]=set();all_rows[model]=set()
  for j,g in targets.items():
   q=raw[j,model];support={r[model+'_support'] for r in g}
   assert support=={q['branch']} and int(q['windows'])==len(g)
   if q['branch']=='unknown':
    assert all(r[model+'_W']==r[model+'_error_W']=='' for r in g) and not q['MAE_W']
    continue
   if q['branch']=='direct':direct[model].add(j)
   all_rows[model].add(j)
   s=a=net=ae=pct=0.
   for r in g:
    t=float(r['valid_s']);obs=float(r['observed_W']);err=float(r[model+'_W'])-obs
    de=t*err*int(r['node_count'])/3600000
    near(err,r[model+'_error_W']);near(de,r[model+'_group_net_kWh'])
    s+=t;a+=t*abs(err);net+=de;ae+=abs(de);pct+=t*abs(err/obs)*100
   errors[j,model]=a/s
   for k,v in [('MAE_W',a/s),('MAPE_pct',pct/s),('group_net_kWh',net),('group_abs_kWh',ae)]:
    near(q[k],v)
 for r in rows('web/service.csv'):
  if r['period']!='q15':continue
  model=r['method'];ids=all_rows[model]
  assert int(r['paired_jobs'])==len(ids) and int(r['windows'])==sum(len(targets[j]) for j in ids)
  near(r['MAE_W'],statistics.mean(errors[j,model] for j in ids))
  for h in ('group_net_kWh','group_abs_kWh'):near(r[h],math.fsum(float(raw[j,model][h]) for j in ids))
 checks={}
 for r in rows('web/gains.csv'):
  if r['scheme']!='prior' or r['axis']!='all':continue
  a,b=r['comparison'].split('-vs-')
  ids=direct[a]&direct[b]
  delta=[errors[j,a]-errors[j,b] for j in ids]
  near(statistics.mean(delta),r['gain_W'])
  assert int(r['paired_jobs'])==len(ids) and int(r['windows'])==sum(len(targets[j]) for j in ids)
  checks[r['comparison']]=[len(ids),round(statistics.mean(delta),8)]
 assert set(checks)==set(comparisons)
 print(json.dumps(dict(status='PASS',local_scope=len(sc),byte_identical=sum(x['kind']=='original' for x in sc.values()),published=len(m)+1,jobs=len(targets),quarters=len(ws),job_scores=len(raw),checked_direct_gains=checks),ensure_ascii=False))
if __name__=='__main__':main()
