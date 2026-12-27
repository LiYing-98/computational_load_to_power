"""Published cells only. Decimal arithmetic, joint exclusion by model, no parameter export."""
from common_rev import *
from decimal import Decimal as D
from statistics import mean,median
from itertools import combinations
def out(n,t):
 table('results/papers/'+n+'.csv',t)
def run():
 papers=rows(P/'audit/paper_columns.csv');vin=[];lat=[];pr=[];folds=[];bounds=[];pairs=[]
 for x in papers:
  n=D(x['source_N_W']);g=list(map(D,x['gpu_values_or_total'].split('|')));b=n-sum(g);k=int(x['active_cards']);c=x['source_C_W']
  r=b-D(c) if c else None
  wrong=n-sum(g[:k])-D(c) if c and k>0 else None
  d=dict(host=x['host'],key=x['condition'],state=x['group'],active=k,N=n,G=sum(g),C=c,B=b,R=r,R_working_only=wrong,location=x['report_locator'],evidence='published averages')
  (vin if c else lat).append(d)
 assert (len(vin),len(lat))==(7,16)
 idle=vin[0];v=vin[1:]
 for x in vin:
  for y in ['B','R']:
   x[y+'_minus_idle']=x[y]-idle[y];x[y+'_pct_N']=100*x[y+'_minus_idle']/x['N']
 out('levels',vin+[{**x,**{k:None for k in idle if k not in x}} for x in lat])
 def floor(level,seq,y):
  hi=max(seq,key=lambda x:x[y]);lo=min(seq,key=lambda x:x[y])
  shares=[(100*abs(i[y]-j[y])/(i['N']+j['N']),i['key']+'@'+i['host'],j['key']+'@'+j['host']) for i,j in combinations(seq,2)]
  r,p,q=max(shares)
  bounds.append(dict(level=level,y=y,n=len(seq),low=lo[y],high=hi[y],span=hi[y]-lo[y],minimax_W=(hi[y]-lo[y])/2,minimax_pct_N=r,p=p,q=q))
 def fold(x,y,donors,method,agg='mean'):
  val=(mean if agg=='mean' else median)([u[y] for u in donors]);e=val-x[y]
  d=dict(edition='VIN' if x['C'] else 'LAT',host=x['host'],key=x['key'],state=x['state'],target=y,method=method,agg=agg,donors='|'.join(sorted(u['key']+'@'+u['host'] for u in donors)),n=len(donors),estimate=val,reported=x[y],err=e,abs_W=abs(e),share_N=100*abs(e)/x['N'])
  folds.append(d);return d
 for y in ['B','R']:
  for tag,a in [('VIN_all',vin),('VIN_run',v),('VIN_plain',v[:3]),('VIN_mix',v[3:])]:floor(tag,a,y)
  for x in v:
   for tag,a in [('idle',[idle]),('pooled',[t for t in v if t!=x]),('drop_k',[t for t in v if t['active']!=x['active']]),('state',[t for t in v if t!=x and t['state']==x['state']]),('same_k_other_state',[t for t in v if t!=x and t['active']==x['active']])]:fold(x,y,a,tag)
 assert [v[2][k]-v[0][k] for k in ['R','R_working_only']]==[D('31.860'),D('-8.253')]
 for h in ['both','CML','CMA']:
  for s in ['all','LLM_QLoRA','VLM_DDP']:
   floor(h+'_'+s,[x for x in lat if (h=='both' or x['host']==h) and (s=='all' or x['state']==s)],'B')
 orig={(t['condition'],t['host'],t['regime'],t['model']):t for t in rows(P/'results/means/loo.csv')}
 for x in lat:
  if x['host']=='CML':
   z,=[u for u in lat if u['key']==x['key'] and u['host']=='CMA']
   pairs.append(dict(key=x['key'],state=x['state'],**{k+'_CMA_minus_CML':z[k]-x[k] for k in ('N','G','B')}))
  pool=[u for u in lat if u['key']!=x['key']]
  for tag,a in [('same_host',[t for t in pool if t['state']==x['state'] and t['host']==x['host']]),('other_host',[t for t in pool if t['state']==x['state'] and t['host']!=x['host']]),('host_pooled',[t for t in pool if t['host']==x['host']]),('both_by_family',[t for t in pool if t['state']==x['state']]),('global',pool)]:
   for agg in ['mean','median']:
    t=fold(x,'B',a,tag,agg)
    if tag in ('same_host','other_host'):
     j=orig.pop((x['key'],x['host'],tag,agg))
     assert j['donors']==t['donors'] and D(j['prediction_W'])==t['estimate'] and D(j['error_W'])==t['err'] and D(j['abs_share_N_pct'])==t['share_N']
 assert not orig and len(pairs)==8
 out('pairs',pairs);out('bounds',bounds);out('folds',folds)
 groups=collections.defaultdict(list)
 for x in folds:
  for host in (['both',x['host']] if x['edition']=='LAT' else [x['host']]):
   for state in ['all',x['state']]:groups[x['edition'],x['target'],x['method'],x['agg'],host,state].append(x)
 for (edition,y,method,agg,host,state),ts in groups.items():
  mae=mean(i['abs_W'] for i in ts);bias=mean(i['err'] for i in ts);worst=max(ts,key=lambda i:i['abs_W'])
  pr.append(dict(edition=edition,y=y,method=method,agg=agg,host=host,state=state,n=len(ts),MAE=mae,bias=bias,worst=worst['abs_W'],worst_key=worst['key']+'@'+worst['host'],abs_pct_N=mean(i['share_N'] for i in ts),cancellation_W=mae-abs(bias),positive=sum(i['err']>0 for i in ts),negative=sum(i['err']<0 for i in ts)))
 out('summary',pr)
 print('23 levels, 8 pairs, 64 donor lists and values confirmed,',len(folds),'arithmetic comparisons')
if __name__=='__main__':run()
