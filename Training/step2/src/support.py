"""Fold second-bin energy into common 60/900-second support, analytical edge cuts."""
from common import *
o=outdir()
get=lambda k:pd.read_csv(o/'nlr'/(k+'.csv'))
a=get('audit');blocks=get('mask');channels=get('channels')
ref=get('bins').query("representation=='whole' and origin_s==0 and scale_s==900 and common")
result=[]
for row in a.itertuples():
 r=row.run_id;T=row.span_s;lo=pd.Timestamp(row.origin_local).value//1000
 m=blocks[(blocks.run_id==r)&(blocks.valid)]
 grid=np.r_[np.arange(0,T),T]
 u=np.unique(np.r_[grid,m.start_s,m.end_s]);d=np.diff(u);mid=(u[:-1]+u[1:])/2
 keep=np.searchsorted(m.start_s.values,mid)>np.searchsorted(m.end_s.values,mid)
 g=np.zeros(len(u))
 for f in channels[(channels.run_id==r)&(channels.channel=='nvml')].channel_id:
  with np.load(L/'.runtime/nlr'/(f+'.npz')) as data:
   t=(data['t']-lo)/1e6;y=data['v'][:,:4].sum(1)/(1000*row.n)
   k=np.minimum(len(t)-2,np.searchsorted(t,u,'right')-1)
   g+=np.r_[0,np.cumsum(np.diff(t)*(y[1:]+y[:-1])/2)][k]+(u-t[k])*(y[k]+np.interp(u,t,y))/2
 ii=np.searchsorted(u,grid[:-1])
 w=np.add.reduceat(keep*d,ii);e=np.add.reduceat(keep*np.diff(g),ii)
 assert abs(sum(e)/sum(w)-row.linear_W)<1e-6
 ok=(w>=.95-1e-8)&(np.diff(grid)>=1-1e-8);inside=np.zeros(len(ok),bool)
 b=ref[ref.run_id==r]
 strict=0
 for y in b.itertuples():
  sl=slice(int(y.bin_start_s),int(y.bin_end_s));inside[sl]=True
  strict+=int(ok[sl].all())
  assert abs(e[sl].sum()/3.6e6-y.actual_kWh)<1e-8
 mask=ok&inside;total=w[mask].sum();energy=e[mask].sum()
 for span in [1,60,900]:
  ix=np.arange(0,len(w),span)
  dur=np.add.reduceat(w*mask,ix);en=np.add.reduceat(e*mask,ix)
  select=dur>0
  mean=energy/total
  pw=en[select]/dur[select]
  result.append(dict(run_id=r,scale_s=span,common_900=len(b),all_900_seconds_pass=strict,eligible_reduced_bins=len(pw),one_second_kept=mask.sum(),valid_s=total,share_of_original_valid=total/row.valid_s,share_of_span=total/T,mean_W=mean,valid_kWh=energy/3.6e6,peak_bin_W=pw.max(),peak_ratio=pw.max()/mean if len(pw)>1 else None,sd_W=np.average((pw-mean)**2,weights=dur[select])**.5,one_s_tail_s=T-int(T),one_s_tail_valid_s=w[-1] if T>int(T) else 0,one_s_tail_kWh=e[-1]/3.6e6 if T>int(T) else 0))
write('prior/common_seconds',result,o)
print('Matched second support rows',len(result))
