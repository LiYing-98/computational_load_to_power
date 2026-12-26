"""Rebuild SD events from calibrated traces. Alternative independent test starts at published valley bounds."""
from common4 import *
R,O,D=cli()
import raw
M=raw.setup(R); J=jobs(D); U=O/'results/mechanism'
def stats(t):
 L=t.L_s.mean();H=t.H_s.mean();PH=t.high_J.sum()/t.H_s.sum();PL=t.low_J.sum()/t.L_s.sum()
 return dict(H_s=H,L_s=L,T_s=H+L,D=H/(H+L),PH_W=PH,PL_W=PL,amplitude_W=PH-PL,mean_W=(PH*H+PL*L)/(H+L))
def collect():
 ep=[];pairs=[];audit=[]
 for k,h in J.items():
  if h['task']!='SD':continue
  x=raw.load(O,k,R);x.q=M.wq(x.p,x.v,[.05,.5,.95]);x.block=np.cumsum(~x.ok)
  low=M.getlow(x,'local70');i,j=low.i,low.j
  left=x.e[i];right=x.e[j]
  clipped=(i==0)|(j==len(x.ok))|~x.ok[np.maximum(i-1,0)]|~x.ok[np.minimum(j,len(x.ok)-1)]
  for rule,limit in [('all60',60),('short60',60),('short120',120),('short_clean',60)]:
   keep=np.ones(len(i),bool) if rule=='all60' else right-left<5
   if rule=='short_clean':keep &= ~clipped
   ids=np.where(keep)[0];chunks=np.split(ids,np.nonzero(np.diff(left[ids])>limit)[0]+1)
   chunks=[c for c in chunks if len(c)>=10]
   a=dict(run_id=k,cards=4*x.n,rule=rule)
   for m,c in enumerate(chunks):
    cc=c[:-1];nn=c[1:];good=(~clipped[cc])&(~clipped[nn])&(x.block[i[cc]]==x.block[i[nn]])
    span=right[c[-1]]-left[c[0]]
    ep.append(dict(**a,episode=m+1,start_s=left[c[0]],end_s=right[c[-1]],span_s=span,n=len(c),truncated=clipped[c].sum(),qualified_adjacent=good.sum(),card_count=4*x.n*len(c)))
    if rule!='all60':continue
    for b,n,ok in zip(cc,nn,good):
     if not ok:continue
     u=i[b];w=j[b];v=i[n];l=x.e[w]-x.e[u];g=x.e[v]-x.e[w]
     assert min(l,g)>0
     L=x.J[w]-x.J[u];H=x.J[v]-x.J[w]
     pairs.append(dict(**a,episode=m+1,block=x.block[u],start_s=x.e[u],end_low_s=x.e[w],next_s=x.e[v],L_s=l,H_s=g,T_s=g+l,low_J=L,high_J=H,PL_W=L/l,PH_W=H/g,half='first' if x.e[u]<x.end*.5 else 'second',inside11_12=11<=g<=12,closure_J=L+H-(x.J[v]-x.J[u])))
   audit.append(dict(**a,n_events=len(ids),n_episodes=len(chunks),n_in=sum(map(len,chunks)),dt_s=x.dt,n_cut=clipped[ids].sum(),valid_s=x.sec,span_s=x.end))
 return pd.DataFrame(ep),pd.DataFrame(pairs),pd.DataFrame(audit)
ep,pairs,obs=collect()
write(U/'episodes.csv',ep);write(U/'adjacent.csv',pairs);write(U/'coverage.csv',obs)
assert len(pairs)==9577 and pairs.inside11_12.sum()==9458
z=[];dr=[];counts=[]
for (k,c),t in pairs.groupby(['run_id','cards']):
 q=stats(t);u=dict(run_id=k,cards=c,n=len(t),n_band=t.inside11_12.sum(),median_H_s=t.H_s.median(),median_L_s=t.L_s.median(),median_T_s=t.T_s.median(),min_H_s=t.H_s.min(),max_H_s=t.H_s.max(),sd_H=t.H_s.std(),sd_L=t.L_s.std(),sd_T=t.T_s.std(),**q)
 z.append(u)
 f=t[t.half=='first'];s=t[t.half=='second']
 y=dict(run_id=k,cards=c,n_first=len(f),n_second=len(s))
 if len(f) and len(s):
  t1=stats(f);t2=stats(s)
  for name in t1:
   y['first_'+name]=t1[name];y['second_'+name]=t2[name];y['delta_'+name]=t2[name]-t1[name]
  y['delta_H_median']=s.H_s.median()-f.H_s.median();y['delta_L_median']=s.L_s.median()-f.L_s.median()
 else:y['reason']='一半没有合格相邻对'
 dr.append(y)
for (rule,k,c),g in ep.groupby(['rule','run_id','cards']):
 counts.append(dict(rule=rule,run_id=k,cards=c,episodes=len(g),med_n=g.n.median(),med_span=g.span_s.median(),med_product=g.n.median()*c,med_length_product=g.span_s.median()*c))
q=pd.DataFrame(z);w=pd.DataFrame(counts);write(U/'parameters.csv',q);write(U/'drift.csv',dr);write(U/'counts.csv',w)
summ=ep.groupby(['rule','cards']).agg(jobs=('run_id','nunique'),episodes=('n','size'),median_n=('n','median'),median_card_product=('card_count','median'),median_span_s=('span_s','median')).reset_index()
write(U/'sensitivity.csv',summ)
print('pairs',pairs.groupby('cards').inside11_12.agg(['size','sum']));print(summ.tail(15).to_string(index=False))
sp=defaultdict(set)
for r in read(O/'audit/splits.csv'):
 if r['role']=='train':sp[r['split_id']].add(r['run_id'])
def donors(k,protocol,t):
 key=protocol+'-'+k if protocol!='block' else 'block-S01-H100-'+str(J[k]['active_cards'])
 assert key in sp,key
 a=sp[key];assert k not in a and a
 return t[t.run_id.isin(a)]
def ids(g):return '|'.join(sorted(g.run_id))
def predict(h,l,hp,lp):
 return dict(H_s=h,L_s=l,T_s=h+l,D=h/(h+l),PH_W=hp,PL_W=lp,amplitude_W=hp-lp,mean_W=(hp*h+lp*l)/(h+l))
def fit(pool,base,share):
 high=pool if share>=1 else base;powh=pool if share>=2 else base
 est=predict(high.H_s.mean(),base.L_s.mean(),powh.PH_W.mean(),base.PL_W.mean())
 return est,dict(width_donors=ids(base),gap_donors=ids(high),PH_donors=ids(powh),PL_donors=ids(base))
rows=[];size=[]
for k,j in J.items():
 if j['task']!='SD':continue
 c=int(j['active_cards'])
 for protocol in ['same','pool','block']:
  hist=donors(k,protocol,q)
  for share in ([0,1,2] if protocol=='same' else [0]):
   y=dict(run_id=k,protocol=protocol,cards=c,method=['independent','share_H','share_H_PH'][share],n_history=len(hist),n_truth=int((q.run_id==k).sum()))
   if not len(hist):rows.append(y|dict(status='no_history'));continue
   est,mem=fit(donors(k,'pool',q),hist,share);y.update(mem);y.update(est)
   if not y['n_truth']:rows.append(y|dict(status='no_target_chain'));continue
   truth=q[q.run_id==k].iloc[0]
   y.update({'ae_'+a:abs(est[a]-truth[a])*(100 if a=='D' else 1) for a in est})
   rows.append(y|dict(status='ok'))
  for rule,t in w.groupby('rule'):
   h=donors(k,protocol,t)
   for name,val,factor in [('count','med_n','med_product'),('length_s','med_span','med_length_product')]:
    y=dict(run_id=k,cards=c,rule=rule,protocol=protocol,metric=name,n_history=len(h),donors=ids(h),target_observed=int(k in set(t.run_id)))
    if len(h):
     a=h[val].mean();b=h[factor].mean()/c
     y.update(direct=a,inverse=b)
     if y['target_observed']:
      v=t[t.run_id==k][val].iloc[0]
      y.update(actual=v,ae_direct=abs(v-a),ae_inverse=abs(v-b),gain=abs(v-a)-abs(v-b))
    size.append(y)
f=pd.DataFrame(rows);g=pd.DataFrame(size)
write(U/'fit.csv',f);write(U/'scale.csv',g)
write(U/'scale_summary.csv',summarize(g.rename(columns={'metric':'quantity'}),['protocol','rule','quantity'],['ae_direct','ae_inverse','gain']))
sub=f[f.status=='ok'].copy()
base=sub[sub.protocol.eq('same')&sub.method.eq('independent')].set_index('run_id')
cols=[i for i in sub if i.startswith('ae_')]
for col in cols:sub['gain_'+col]=sub.run_id.map(base[col])-sub[col]
write(U/'paired.csv',sub);write(U/'summary.csv',summarize(sub,['protocol','method'],cols+['gain_'+i for i in cols]))
print('n',len(q),q[['H_s','L_s','T_s','mean_W']].describe().round(3));print(sub.groupby(['protocol','method'])[cols].mean().round(4).to_string())
print(pd.DataFrame(dr).filter(regex='^delta_').abs().describe().loc[['count','50%','max']].round(4).to_string())
print(g[g.rule.eq('short60')].groupby(['protocol','metric'])[['ae_direct','ae_inverse','gain']].mean())
