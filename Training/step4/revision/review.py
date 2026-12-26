"""Verify the published Training Step4 revision with Python's standard library."""
from pathlib import Path
import csv,json,hashlib,collections,statistics,math,sys
D=Path(__file__).resolve().parent
def read(n):
 with (D/n).open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def rows(n):
 with (D/n).open('r',encoding='utf-8-sig',newline='') as f:return list(csv.reader(f))
def sha(n):return hashlib.sha256((D/n).read_bytes()).hexdigest()
def verify():
 if not __debug__:raise RuntimeError('Assertions required')
 manifest=read('PUBLIC_MANIFEST.csv');mapping=read('PUBLIC_SCOPE.csv')
 M={r['path']:r for r in manifest}
 assert len(M)==len(manifest)
 for n,r in M.items():
  p=D/n
  assert p.resolve().is_relative_to(D) and p.is_file() and not p.is_symlink() and p.stat().st_size==int(r['bytes']) and sha(n)==r['sha256'],n
 local='reproducibility/local_outputs.csv';orig='reproducibility/outputs.csv'
 assert sha(local)=='bac8d69632eae7ffed5cc7ffb08c873d2609a474c7fa2e32cb538067667fb67b'
 L={r['path']:r['sha256'] for r in read(local)};L[orig]=sha(local)
 assert len(L)==len(mapping)==714 and set(L)=={x['path'] for x in mapping}
 assert {r['path']:r['sha256'] for r in read(orig)}=={n:M[n]['sha256'] for n in L if n!=orig}
 for r in mapping:
  n=r['path'];assert L[n]==r['local_sha256'] and M[n]['sha256']==r['public_sha256']
  assert (r['local_sha256']==r['public_sha256'])==(r['change']=='unchanged')
 assert {r['path'] for r in mapping if r['change']!='unchanged'}=={orig,'README.md','audit/inputs.csv'}
 G=collections.defaultdict(list);parts=read('web/parts.csv');total=0
 for r in parts:G[r['table']].append(r)
 assert set(G)=={n for n in L if n.endswith('.csv') and int(M[n]['bytes'])>400000}
 for n,group in G.items():
  src=rows(n);ix=1
  for j,r in enumerate(group,1):
   chunk=rows(r['file']);assert len(chunk)-1==int(r['rows'])<=2000 and int(r['first'])==ix
   assert sha(r['file'])==r['sha256'] and int(r['part'])==j and chunk[0]==src[0]
   assert chunk[1:]==src[ix:ix+len(chunk)-1],n
   ix+=len(chunk)-1;assert int(r['last'])==ix-1
  assert ix==len(src);total+=ix-1
 ex=read('web/extracts.csv')
 for x in ex:
  filters=json.loads(x['filter_json'])
  target=[r for r in read(x['table']) if all(r[k] in v for k,v in filters.items())]
  assert len(target)==int(x['rows']) and target==read(x['file'])
 C=read('audit/rechecks.csv');iso=read('audit/isolation.csv')
 assert len(C)==len(set(x['check_id'] for x in C))==2559 and all(x['result']=='PASS' for x in C)
 assert len(iso)==1320 and all(z['original_digest']==z['masked_digest'] for z in iso)
 accept=read('audit/acceptance.csv');assert len(accept)==5 and all(z['status']=='PASS' for z in accept)
 def near(v,e):assert abs(v-e)<.0051,(v,e)
 def mean(g,f):return statistics.fmean(float(z[f]) for z in g)
 R=[r for r in read('results/r01/reserve.csv') if r['scale_s']=='60' and r['revised_input_W']]
 assert len(R)==1415
 near(min(float(r['revised_input_W']) for r in R),1730.81);near(max(float(r['revised_delta_W']) for r in R if r['revised_delta_W']),6967.57)
 J=read('results/r02_jobs.csv')
 for c,n,w,u,v in [('same25',25,270,122.99,93.54),('same11',11,82,105.83,77.99),('prior11',11,82,151.61,136.00)]:
  for m,t in [('matched',u),('blocks',v)]:
   q=[r for r in J if r['cohort']==c and r['method']==m]
   assert len(q)==n and sum(int(r['n_windows']) for r in q)==w;near(mean(q,'mae_A_W4'),t)
   assert all(abs(float(r['closure_W4sq']))<1e-5 for r in q)
 P=read('web/r03_pairs.csv');assert len(P)==38 and sum(int(z['common_windows']) for z in P)==251 and sum(float(z['diff_W4'])>0 for z in P)==34
 near(mean(P,'diff_W4'),139.52)
 for table,gain in [('peft',31.67),('holdout',31.20)]:
  A=read('web/r03_'+table+'.csv');assert len(A)==88;near(mean(A,'mae_ref_W4')-mean(A,'mae_new_W4'),gain)
 B=read('web/r04_b3.csv');assert len(B)==122 and not any(int(r['all_matched']) for r in B)
 near(mean(B,'mae_W4'),79.74);near(mean(B,'wape_pct'),10.67)
 exits=read('results/r04_exits.csv');assert len(exits)==255 and all(x['why']=='unreported' for x in exits)
 calls=read('results/r05_calls.csv');assert len(calls)==47 and len(read('web/r05_callable.csv'))==22
 year=read('web/r05_annual.csv');assert len(year)==4
 for z in year:
  assert float(z['running_card_h'])==7866480 and float(z['other_unknown_h'])==893520 and z['total_kWh']==''
  near(float(z['known_kWh'])/1000,{'B0_365d':4392.854,'B1_365d':4539.770}[z['scenario']])
 return dict(status='PASS',public_files=len(M)+1,formal_files=len(L),tables=len(G),parts=len(parts),split_data_rows=total,extracts=len(ex),checks=len(C),isolation=len(iso),scope='archive, row identity and selected statistics, no raw telemetry reconstruction')
if __name__=='__main__':print(json.dumps(verify(),ensure_ascii=False,indent=2))
