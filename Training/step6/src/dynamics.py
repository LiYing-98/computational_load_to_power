"""Descriptive only. Time/energy diagnostics, no fitted model and no calibrated labels."""
from exposure import *
assert (B/'audit/visual.md').is_file()
def probe():
 r=pd.read_csv(O/'audit/exposure_keys.csv').query('reason=="sample_probe"').merge(pd.read_parquet(C/'base0.parquet'),on='row_id')
 r['author_final']=r.author_final.astype(int)
 q=pd.read_parquet(C/'base900.parquet')
 x=pd.read_parquet(C/'base.parquet')
 x['B']=x.N-x.G;x['s']=(x.e-x.l)/u;x['bs']=x.s*x.B
 w=x.sort_values(['row_id','B']);keys=w.groupby('row_id').s
 f=keys.cumsum()/keys.transform('sum')
 d=pd.DataFrame(index=r.row_id)
 for p in (5,25,50,75,95):d['p'+str(p).zfill(2)]=w[f>=p/100].drop_duplicates('row_id').set_index('row_id').B
 d['min_W']=x.groupby('row_id').B.min();d['max_W']=x.groupby('row_id').B.max()
 d['negative_s']=x[x.B<0].groupby('row_id').s.sum().reindex(d.index,fill_value=0)
 med=x.row_id.map(d.p50);assert med.notna().all()
 x['sign']=np.select([(x.B>med)&(x.B>=med+.10*med.abs()),(x.B<med)&(x.B<=med-.10*med.abs())],[1,-1],0)
 g=((x.row_id.diff()!=0)|(x.sign.diff()!=0)|(x.l!=x.e.shift())).cumsum()
 z=x.groupby(g).agg(row_id=('row_id','first'),sign=('sign','first'),seconds=('s','sum'),Ws=('bs','sum'))
 for k,b in [('high',1),('low',-1)]:
  a=z[(z.sign==b)&(z.seconds>=60)].groupby('row_id')
  for name,y in [('n',a.size()),('s',a.seconds.sum()),('max_s',a.seconds.max()),('kWh',a.Ws.sum()/3.6e6)]:d[k+'_'+name]=y.reindex(d.index,fill_value=0)
 full=q[q.covered]
 for k,fq in [('first',full[full.i==0]),('later',full[full.i>0]),('tail',q[q.phase=='tail'])]:
  sm=fq.groupby('row_id')[['valid_s','B_kWh']].sum(min_count=1)
  d[k+'_s']=sm.valid_s;d[k+'_kWh']=sm.B_kWh;d[k+'_W']=sm.B_kWh*3.6e6/sm.valid_s
 d['delta_first_later_W']=d.first_W-d.later_W
 d['full_count']=full.groupby('row_id').size().reindex(d.index,fill_value=0)
 d['range_q_W']=(full.groupby('row_id').B_W.max()-full.groupby('row_id').B_W.min()).where(d.full_count>=2)
 y=r.merge(d,on='row_id')
 y['slot']='within'
 put(y.drop(columns=['run_id','experiment_id','reason','slot','i','phase']),P/'variation.csv')
 cols=['B_W','p05','p50','p95','range_q_W','delta_first_later_W','negative_s','high_n','low_n']
 groups={'all':y,'author':y[y.author_final==1],'not_author':y[y.author_final==0],'no_negative':y[y.negative_s==0],'has_negative':y[y.negative_s>0],'completed_author':y[(y.state=='COMPLETED')&(y.author_final==1)]}
 groups.update(dict(list(y.groupby('state'))));details=[];by=[];sums=[]
 for k,t in groups.items():
  rec=dict(scope=k,runs=len(t),parents=t.job.nunique(),codes=t.host.nunique(),blocks=t.block.nunique(),duration_s=t.duration_s.sum(),valid_s=t.valid_s.sum(),B_kWh=t.B_kWh.sum(),negative_s=t.negative_s.sum(),negative_runs=(t.negative_s>0).sum(),q_runs=(t.full_count>0).sum(),covered_windows=t.full_count.sum(),q_change_gt50=(t.range_q_W>50).sum(),q_n=t.range_q_W.count())
  for h in ('high','low'):
   rec[h+'_runs']=(t[h+'_n']>0).sum()
   for suffix in ('n','s','kWh'):rec[h+'_'+suffix]=t[h+'_'+suffix].sum()
   if len(t):rec[h+'_time_pct']=100*rec[h+'_s']/rec['valid_s']
  sums.append(rec)
  for c in cols:
   b=t[c].dropna()
   if len(b):details.append(dict(scope=k,variable=c,n=len(b),mean=b.mean(),p05=b.quantile(.05),p25=b.quantile(.25),median=b.median(),p75=b.quantile(.75),p95=b.quantile(.95),minimum=b.min(),maximum=b.max()))
 put(pd.DataFrame(sums),P/'support.csv');put(pd.DataFrame(details),P/'distribution.csv')
 for h,t in y.groupby('host'):
  by.append(dict(host=h,runs=len(t),parents=t.job.nunique(),blocks=t.block.nunique(),p05=t.B_W.quantile(.05),median=t.B_W.median(),p95=t.B_W.quantile(.95),mean_W=t.B_W.mean(),seconds=t.valid_s.sum()))
 put(pd.DataFrame(by),P/'hosts.csv')
 out=[]
 for step in [60,900,3600]:
  grid0=pd.read_parquet(C/f'base{step}.parquet')
  assert abs(y.B_kWh.sum()-grid0.B_kWh.sum())<1e-7
  for k,b in [('entire',grid0),('covered',grid0[grid0.covered]),('full_gap',grid0[(grid0.phase!='tail')&~grid0.covered]),('first',grid0[grid0.covered&(grid0.i==0)]),('later',grid0[grid0.covered&(grid0.i>0)]),('short',grid0[(grid0.phase=='tail')&(grid0.i==0)]),('tail',grid0[(grid0.phase=='tail')&(grid0.i>0)])]:
   t=y[y.row_id.isin(b.row_id)]
   out.append(dict(step_s=step,subset=k,rows=len(b),runs=len(t),parents=t.job.nunique(),codes=t.host.nunique(),blocks=t.block.nunique(),seconds=b.valid_s.sum(),B_kWh=b.B_kWh.sum(min_count=1),negative=(b.B_W<0).sum(),no_support=b.B_W.isna().sum(),min_W=b.B_W.min(),max_W=b.B_W.max(),median_W=b.B_W.median()))
 put(pd.DataFrame(out),P/'scales.csv')
 shift=[]
 for kind in ['one','early','late']:
  for qn in [0,900]:
   q1=pd.read_parquet(C/f'base{qn}.parquet');q2=pd.read_parquet(C/f'{kind}{qn}.parquet')
   assert q1[['row_id','i','duration_s']].equals(q2[['row_id','i','duration_s']])
   m=q1.covered&q2.covered
   # For paired deltas require both complete, not merely similar coverage.
   b=(q1.valid_s==q1.duration_s)&(q2.valid_s==q2.duration_s)&m
   delta=q2.B_W[b]-q1.B_W[b]
   shift.append(dict(scenario=kind,grid_s=qn,eligible=int(q2.covered.sum()),valid_s=q2.valid_s.sum(),both95=m.sum(),both100=b.sum(),signed_W=delta.mean(),abs_W=delta.abs().mean(),p95_abs_W=delta.abs().quantile(.95),max_abs_W=delta.abs().max(),worst_row=q1.loc[delta.abs().idxmax(),'row_id'] if b.any() else None,worst_i=q1.loc[delta.abs().idxmax(),'i'] if b.any() else None))
 put(pd.DataFrame(shift),P/'shifts.csv')
 # Post hoc check for plateaus after reading F06, count only within uninterrupted support.
 mark=((x.row_id.diff()!=0)|(x.G.diff()!=0)|(x.l!=x.e.shift())).cumsum()
 seg=x.groupby(mark).agg(row_id=('row_id','first'),G_W=('G','first'),start=('l','min'),end=('e','max'),length_s=('s','sum'))
 longest=seg.loc[seg.groupby('row_id').length_s.idxmax()].copy()
 longest['over1h']=longest.length_s>=3600
 put(longest.merge(y[['row_id','author_final','state']],on='row_id'),P/'plateau.csv')
 print(sums[0],int(longest.over1h.sum()))
 print(y[y.row_id.isin([18296,55830,47934,47996])][['row_id','author_final','B_W','range_q_W','p05','p95']])
 print(pd.DataFrame(shift).to_string(index=False))
if __name__=='__main__':probe()
