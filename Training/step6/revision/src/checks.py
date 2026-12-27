"""Second implementation: no pandas, read fixed input only for re-derivation."""
from common_rev import *
from statistics import fmean,quantiles
def run():
 a=read(O/'reproducibility/compute.json')['stdout'];b=read(K/'qa/review/review_values.json')
 assert a==b
 notes=[]
 def verify(item,d,r,n,u,src,method,key):
  assert abs(d-r)<1e-7,(item,d,r)
  notes.append(dict(item=item,method=method,keys=key,denominator=n,unit=u,reference=r,actual=d,difference=d-r,evidence=src,status='PASS'))
 q=collections.defaultdict(dict);h={};qh={};tail={}
 for row in rows(P/'results/diagnostic/alternative.csv'):
  i=int(row['i']);r=row['row_id'];assert i not in q[r]
  q[r][i]=(float(row['B_W']),float(row['B_W_Z']))
 for r,w in q.items():
  z={};p={};v={}
  for i,t in w.items():
   j=i-i%4
   if all(j+d in w for d in range(4)):
    p[i]=t
    if i==j:z[i//4]=tuple(map(fmean,zip(*[w[j+d] for d in range(4)])))
   else:v[i]=t
  if z:h[r]=z;qh[r]=p
  if v:tail[r]=v
 cross=[];smooth=[]
 def file(n):return rows(O/f'results/eagle/{n}.csv')
 for scope,t,dt in [('full_q',q,900),('hour_q',qh,900),('omitted_q',tail,900),('full_h',h,3600)]:
  w=[z-l for row in t.values() for l,z in row.values()]
  d=dict(scope=scope,step=dt,runs=len(t),n=len(w),signed_W=fmean(w),abs_W=fmean(map(abs,w)),p95_abs_W=quantiles(list(map(abs,w)),n=100,method='inclusive')[94],max_abs_W=max(map(abs,w)),net_kWh=math.fsum(w)*dt/3600000,sum_abs_kWh=math.fsum(map(abs,w))*dt/3600000)
  cross.append(d)
  if scope.startswith('full'):
   v,=[x for x in file('weighted') if x['scope']=='all' and x['weight']=='window' and int(x['step'])==dt]
   for key in ['n','signed_W','abs_W','p95_abs_W','max_abs_W','net_kWh','sum_abs_kWh']:
    verify(scope+' '+key,d[key],float(v[key]),len(w),key.split('_')[-1],'results/eagle/weighted.csv','fixed paired cells, integer grid, fsum','row_id,i')
   a={(r,i):(l,z) for r,u in t.items() for i,(l,z) in u.items()}
   for x in file('paired'+str(dt)):
    l,z=a.pop((x['row_id'],int(x['i'])))
    assert max(abs(l-float(x['L'])),abs(z-float(x['Z'])))<1e-7
   assert not a
 for scope,t,dt in [('multi_q',q,900),('multi_h',h,3600),('multi_h_same_quarters',qh,900)]:
  for k,label in enumerate('LZ'):
   err=[];pk=[];m=[]
   for r,u in t.items():
    if len(u)<2 or (scope.endswith('quarters') and len(h[r])<2):continue
    vals=[z[k] for z in u.values()];avg=fmean(vals);e=[avg-f for f in vals]
    m.append(fmean(map(abs,e)));err.extend(e);pk.append(avg-max(vals))
   d=dict(scope=scope,clock=label,step=dt,n_runs=len(pk),n_windows=len(err),MAE_time=fmean(map(abs,err)),MAE_run=fmean(m),mean_peak_bias=fmean(pk),p95_missed_peak=-quantiles(pk,n=100,method='inclusive')[4],max_missed_peak=-min(pk),net_kWh=math.fsum(err)*dt/3600000,sum_abs_kWh=math.fsum(map(abs,err))*dt/3600000)
   smooth.append(d)
   if scope.endswith('quarters'):continue
   ref,=[x for x in file('loss') if (x['step'],x['scope'],x['clock'],x['support'])==(str(dt),'all',label,'multiple')]
   for key in list(d)[3:]:
    verify(scope+' '+label+' '+key,d[key],float(ref[key]),len(err),'kWh' if 'kWh' in key else 'count' if key.startswith('n_') else 'W','results/eagle/loss.csv','independent means by run and scale','row_id,i')
 verify('hour energy vs same quarters',cross[3]['net_kWh'],cross[1]['net_kWh'],len(h),'kWh','results/eagle/same_time.csv','4 contiguous vs quarter cell totals','row_id,i//4')
 table('results/eagle/same_time.csv',cross);table('results/eagle/same_runs.csv',smooth)
 pubs=rows(P/'audit/paper_columns.csv');val={}
 for x in pubs:
  key=x['condition'],x['host']
  g=math.fsum(float(i) for i in x['gpu_values_or_total'].split('|'))
  val[key]=float(x['source_N_W'])-g,x['group']
  if x['family']=='VIN':verify(x['condition'],val[key][0]-float(x['source_C_W']),b['VIN'][key[0]]['R'],1,'W','results/papers/levels.csv','fsum N-all cards-C','condition')
 loo=rows(P/'results/means/loo.csv')
 for x in loo:
  m=x['condition'];y=x['host']
  vals=[b0 for (j,h0),(b0,s) in val.items() if j!=m and s==x['group'] and (h0==y)==(x['regime']=='same_host')]
  l=sorted(vals)
  est=(l[len(l)//2-1]+l[len(l)//2])/2 if x['model']=='median' else math.fsum(l)/len(l)
  assert abs(est-val[m,y][0]-float(x['error_W']))<1e-9
 verify('paired donor removal',len(loo),64,16,'cells','results/papers/folds.csv','reselect donors, central two sorted','condition,host,regime,model')
 table('audit/recalc.csv',notes)
 save('audit/independent.json',dict(template_keys=list(b),exact=True,checks=len(notes),new_hour_and_quarter_keys_verified=sum(i['n'] for i in [cross[0],cross[3]])))
 print(len(notes),'checks passed')
if __name__=='__main__':run()
