"""R03. Conditioned on source time interpretations. No fitted labels."""
from visual import *
def write(t,n):put(t,'results/eagle/'+n+'.csv')
def iso(s):return pd.to_datetime(s,utc=True,format='ISO8601')
def tie(q):
 return dict(n=len(q),segments=q.row_id.nunique(),parents=q.job.nunique(),codes=q.host.nunique(),blocks=q.block.nunique())
def valid(q,cols):assert not q.duplicated(cols).any() and q[cols].notna().all().all()
def main():
 assert (B/'audit/visual.md').is_file()
 keys=get('audit/exposure_keys.csv');jobs=get('audit/sources/jobs.csv')
 valid(keys,['row_id']);valid(keys,['run_id']);valid(jobs,['job'])
 assert keys.groupby('experiment_id').block.nunique().max()==1 and keys.groupby('job').block.nunique().max()==1
 keys=keys.merge(jobs[['job','host','start_utc','end_utc']],on=['host','job'],how='left',validate='m:1',suffixes=('','_parent'))
 for k in ['start_utc','end_utc','start_utc_parent','end_utc_parent']:keys[k]=iso(keys[k])
 assert keys.end_utc_parent.notna().all()
 pool=keys.query('reason=="sample_probe"').copy()
 assert (pool.start_utc>=pool.start_utc_parent).all() and (pool.end_utc<=pool.end_utc_parent).all()
 L=get('results/diagnostic/q900.csv');Z=get('results/diagnostic/alternative.csv')
 ky=['row_id','i'];valid(L,ky);valid(Z,ky)
 a=L.merge(pool,on='row_id',validate='m:1')
 assert len(a)==len(L) and (a.covered==((a.duration_s==900)&(a.valid_s>=855))).all()
 assert np.allclose(a.N_W-a.G_W,a.B_W,atol=1e-7,rtol=0,equal_nan=True)
 z=a.merge(Z,on=ky+['host','job','author_final'],validate='1:1',suffixes=('','_alt'))
 assert len(z)==len(Z) and (z.valid_s==900).all()
 z=z.sort_values(ky)
 z['L']=z.B_W;z['Z']=z.B_W_Z;z['delta']=z.Z-z.L
 assert np.allclose(z.L,z.B_W_alt,rtol=0,atol=1e-7) and np.allclose(z.delta,z.change_W,rtol=0,atol=1e-7)
 block=int(z.block.value_counts().idxmax())
 flags=z[ky].copy();flags['paired']=True
 h=a.merge(flags,how='left',on=ky,validate='1:1')
 h['stage']=np.select([h.duration_s<900,~h.covered,h.valid_s<900,h.paired.isna()],['tail_or_short','below855','855_to_lt900','only_L_full'],'both_full')
 h['gap_s']=(h.end_utc_parent-h.start_utc).dt.total_seconds()-(h.i*900+h.duration_s)
 hit=h[h.stage=='only_L_full'];assert (hit.gap_s>=0).all()
 f=[]
 for k,t in h.groupby('stage'):
  f.append(dict(stage=k,**tie(t),L_effective_s=t.valid_s.sum(),neg_L=(t.B_W<0).sum(),no_read=t.B_W.isna().sum(),last6h=(t.gap_s.between(0,21600)).sum(),prior6h=(t.gap_s>21600).sum()))
 assert all(x['last6h']+x['prior6h']==x['n'] for x in f)
 write(pd.DataFrame(f),'support')
 neg=h[h.covered&(h.B_W<0)].merge(z[ky+['Z']],on=ky,how='left')
 write(neg[ky+['job','host','block','state','author_final','valid_s','N_W','G_W','B_W','Z','gap_s','stage']],'negative')
 groups=[('all',pool),('author',pool[pool.author_final==1]),('excluded_author',pool[pool.author_final==0]),('minus_largest',pool[pool.block!=block]),('largest',pool[pool.block==block]),('example',pool[pool.row_id==47934]),*list(pool.groupby('state'))]
 cov=[]
 for k,g in groups:
  s=a[a.row_id.isin(g.row_id)];t=z[z.row_id.isin(g.row_id)]
  cov.append(dict(scope=k,runs=len(g),codes=g.host.nunique(),jobs=g.job.nunique(),blocks=g.block.nunique(),duration_s=s.duration_s.sum(),supported_s=s.valid_s.sum(),nominal_q=(s.duration_s==900).sum(),L95=s.covered.sum(),L95_neg=(s.covered&(s.B_W<0)).sum(),Lfull=(s.valid_s==900).sum(),pair_neg_L=(t.L<0).sum(),pair_neg_Z=(t.Z<0).sum(),coverage_full_pair_of_nominal=len(t)/(s.duration_s==900).sum(),**{'paired_'+n:x for n,x in tie(t).items()}))
 write(pd.DataFrame(cov),'coverage')
 # Verify 301 row identity, report but never splice missing tail windows.
 e=get('audit/events_posthoc.csv');valid(e,ky)
 e=e.merge(h[ky+['job','host','block','B_W','valid_s','gap_s','state','stage']],on=ky+['job','host'],validate='1:1').merge(z[ky+['Z']],on=ky,validate='1:1',how='left')
 ok=e.Z.notna()
 assert len(e)==2899 and (e.valid_s==900).all() and (e.gap_s.between(0,21600)==~ok).all()
 assert np.allclose(e.B_W,e.both_Denver_W,atol=1e-6,rtol=0) and np.allclose(e.Z[ok],e.G_as_Z_W[ok],atol=1e-6,rtol=0)
 e['subset']=np.where(ok,'overlap','301_tail');write(e,'archive_link')
 arc=[dict(subset=k,**tie(v),min_gap_s=v.gap_s.min(),max_gap_s=v.gap_s.max(),mean_delta=v.delta_W.mean(),mean_abs=v.delta_W.abs().mean(),p95_abs=v.delta_W.abs().quantile(.95),net_kWh=v.delta_W.sum()/4000) for k,v in e.groupby('subset')]
 write(pd.DataFrame(arc),'archive')
 # Non-overlapping hours start at the recorded run time. Never bridge missing quarters.
 cols=['row_id','job','host','block','state','author_final']
 q=z[cols+['i','N_W','L','Z','delta']].copy()
 h=q.assign(i=q.i//4).groupby(cols+['i'],as_index=False).agg(L=('L','mean'),Z=('Z','mean'),N_W=('N_W','mean'),count=('delta','size')).query('count==4').copy()
 h['delta']=h.Z-h.L
 pooled=[];loss=[];level=[];peak=[];idx=[];segments=[]
 for dt,b in [(900,q),(3600,h)]:
  b=b.sort_values(ky).reset_index(drop=True)
  b['abs_delta']=b.delta.abs();b['neg_L']=b.L<0;b['neg_Z']=b.Z<0
  for k,g in groups:
   t=b[b.row_id.isin(g.row_id)]
   if not len(t):continue
   for by in ['window','row_id','job','host','block']:
    v=t if by=='window' else t.groupby(by)[['L','Z','delta','abs_delta']].mean()
    pooled.append(dict(step=dt,scope=k,**tie(t),weight=by,units=len(v),L_W=v.L.mean(),Z_W=v.Z.mean(),signed_W=v.delta.mean(),abs_W=v.abs_delta.mean(),p95_abs_W=v.abs_delta.quantile(.95),max_abs_W=v.abs_delta.max(),net_kWh=t.delta.sum()*dt/3.6e6,sum_abs_kWh=t.abs_delta.sum()*dt/3.6e6))
  for code in ['L','Z']:
   g=b.groupby('row_id')[code];m=g.transform('mean');counts=g.transform('size')
   b[code+'_constant']=m;err=m-b[code];b[code+'_error']=err
   # Lower weighted median (every retained grid has equal duration).
   median=g.transform(lambda t: t.quantile(.5,interpolation='lower'))
   sign=np.select([(b[code]>median)&(b[code]>=median+.1*median.abs()),(b[code]<median)&(b[code]<=median-.1*median.abs())],[1,-1],0)
   br=((b.row_id.diff()!=0)|(b.i.diff()!=1)|(pd.Series(sign).diff()!=0)).cumsum()
   bands=b.assign(direction=sign).groupby(br).agg(row_id=('row_id','first'),first=('i','min'),last=('i','max'),n=('i','size'),direction=('direction','first'),mean_W=(code,'mean'))
   bands=bands[bands.direction!=0].copy();bands['clock']=code;bands['step']=dt;bands['energy_kWh']=bands.mean_W*dt*bands.n/3.6e6;segments.append(bands)
   t=b.assign(err=err,abs_e=err.abs(),abs_N_pct=100*err.abs()/b.N_W).groupby('row_id')
   x=t.agg(job=('job','first'),host=('host','first'),block=('block','first'),n=('i','size'),mean_W=(code,'mean'),min_W=(code,'min'),peak_W=(code,'max'),abs_W=('abs_e','mean'),abs_N_pct=('abs_N_pct','mean'),worst_W=('abs_e','max'),net_W=('err','sum'))
   x['span_W']=x.peak_W-x.min_W;x['peak_bias_W']=x.mean_W-x.peak_W;x['net_kWh']=x.net_W*dt/3.6e6;x['sum_abs_kWh']=x.abs_W*x.n*dt/3.6e6
   x['step']=dt;x['clock']=code;x['peak_first_i']=b.loc[g.idxmax(),'i'].to_numpy();x['gap_count']=g.size()*0+t.i.max()-t.i.min()+1-x.n
   assert x.net_kWh.abs().max()<1e-9
   level.append(x.reset_index())
   for k,g0 in groups:
    idx0=x.index.isin(g0.row_id)
    for count in ['one','multiple']:
     u=x[idx0 & ((x.n==1) if count=='one' else (x.n>1))]
     if not len(u):continue
     select=b.row_id.isin(u.index);op=err[select].abs()
     loss.append(dict(step=dt,scope=k,clock=code,support=count,n_runs=len(u),n_windows=len(op),parents=u.job.nunique(),hosts=u.host.nunique(),blocks=u.block.nunique(),has_gaps=(u.gap_count>0).sum(),MAE_time=op.mean(),p95_AE_time=op.quantile(.95),MAE_run=u.abs_W.mean(),p95_MAE_run=u.abs_W.quantile(.95),mean_abs_share_N_pct=u.abs_N_pct.mean(),mean_peak_bias=u.peak_bias_W.mean(),p95_missed_peak=(-u.peak_bias_W).quantile(.95),max_missed_peak=-u.peak_bias_W.min(),worst_peak_run=u.peak_bias_W.idxmin(),max_AE=op.max(),mean_span=u.span_W.mean(),p95_span=u.span_W.quantile(.95),over50=(u.span_W>50).sum(),net_kWh=u.net_kWh.sum(),sum_abs_kWh=u.sum_abs_kWh.sum(),p95_abs_kWh=u.sum_abs_kWh.quantile(.95)))
   for name,direction in [('high',1),('low',-1)]:
    t=bands[bands.direction==direction]
    idx.append(dict(step=dt,clock=code,signal=name,count=len(t),segments=t.row_id.nunique(),windows=t.n.sum(),all_windows=len(b),pct=t.n.sum()/len(b)*100,longest_s=t.n.max()*dt,energy_kWh=t.energy_kWh.sum()))
  write(b,'paired'+str(dt))
  x1=b.groupby('row_id');count=x1.size()
  u=x1[['L','Z']].max();first=b.loc[x1.L.idxmax(),'i'].to_numpy();other=b.loc[x1.Z.idxmax(),'i'].to_numpy()
  same=(b.L.eq(x1.L.transform('max'))&b.Z.eq(x1.Z.transform('max'))).groupby(b.row_id).any()
  for scope,g0 in groups:
   sub=u.index.isin(g0.row_id)&(count>1)
   if sub.sum():
    delta=u.Z[sub]-u.L[sub]
    peak.append(dict(step=dt,scope=scope,runs=sub.sum(),different_first=(first[sub]!=other[sub]).sum(),no_peak_in_common=(~same[sub]).sum(),mean_peak_shift=delta.mean(),mean_abs_change=delta.abs().mean(),p95_abs_change=delta.abs().quantile(.95)))
  # Same-code earlier parents without experimental overlaps. Not a real-time test.
  if dt==900: earlier(b,pool,keys,x1)
 for tag,t in [('weighted',pooled),('loss',loss),('peak',peak),('band_counts',idx)]:write(pd.DataFrame(t),tag)
 write(pd.concat(segments,ignore_index=True),'bands')
 write(pd.concat(level,ignore_index=True),'segments')
 print('Eagle',len(q),len(h),block)
def earlier(b,pool,keys,x1):
 grp=keys.groupby('block').agg(last=('end_utc_parent','max'),end=('end_utc','max'))
 grp['closed']=grp[['last','end']].max(axis=1)
 parents=b.groupby(['host','job','block'],as_index=False)[['L','Z']].mean()
 parents=parents.merge(grp[['closed']],on='block')
 d=b.groupby('row_id')[['L','Z']].mean().merge(pool[['row_id','job','host','block','start_utc']],on='row_id')
 out=[]
 for h,t in d.groupby('host'):
  p=parents[parents.host==h].sort_values('closed')
  for r in t.itertuples():
   v=p[(p.closed<r.start_utc)&(p.block!=r.block)&(p.job!=r.job)]
   out.append(dict(row_id=r.row_id,host=h,job=r.job,block=r.block,donor_parents=len(v),groups=v.block.nunique(),jobs='|'.join(map(str,v.job)),cutoff=r.start_utc,last=v.closed.max(),L=r.L,Z=r.Z,L_prior=v.L.mean(),Z_prior=v.Z.mean(),formal=False))
 d=pd.DataFrame(out);write(d,'donors')
 x=b.merge(d[['row_id','L_prior','Z_prior']],on='row_id').dropna(subset=['L_prior','Z_prior'])
 result=[]
 for code in ['L','Z']:
  err=x[code+'_prior']-x[code]
  m=x.groupby('host')[code].mean()
  result.append(dict(clock=code,**tie(x),eligible_parents=b.job.nunique(),eligible_runs=len(d),time_MAE=err.abs().mean(),bias=err.mean(),parent_MAE=err.abs().groupby(x.job).mean().mean(),max_AE=err.abs().max(),min_host=m.min(),max_host=m.max(),readable_confirmed=0))
 write(pd.DataFrame(result),'prior');print(result)
if __name__=='__main__':main()
