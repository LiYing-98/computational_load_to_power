"""Eagle support diagnostic only. No calibrated label, parameter or fitted value."""
from base import *
import numpy as np, pandas as pd
D=O/'.runtime/sources';C=O/'.runtime/intervals';P=O/'results/diagnostic';u=1000000
def us(t):return pd.to_datetime(t,utc=True,format='ISO8601').to_numpy('datetime64[us]').astype('i8')
def put(df,path):
 p=O/path;p.parent.mkdir(exist_ok=True,parents=True)
 df.to_csv(p,index=False,encoding='utf-8-sig',float_format='%.10f',lineterminator='\n')
def eligibility():
 jobs=pd.read_csv(O/'audit/sources/jobs.csv')
 r=pd.read_csv(D/'bt_join.csv').query('is_gpu==1').merge(pd.read_csv(D/'bt_qc.csv'),on='row_id',validate='1:1')
 r=r.rename(columns=dict(slurm_job_id='job')).merge(jobs[['job','host','start_utc','end_utc','ok','state']],on='job',suffixes=('','_job'),validate='m:1')
 assert len(r)==15869 and r.row_id.is_unique
 r['a']=us(r.start_utc);r['b']=us(r.end_utc)
 assert (r.b>r.a).all()
 r['reason']=np.select([r.ok!=1,r.host!=r.host_name,(r.a<us(r.start_utc_job))|(r.b>us(r.end_utc_job)),r.overlap_other_bt_runs>0],['parent_mapping','host','outside','overlap'],'sample_probe')
 # Correlated trial or parent job = indivisible. Build on all records, before QC.
 par={j:j for j in r.job.unique()}
 def root(j):
  while j!=par[j]:j=par[j]
  return j
 for js in r.loc[r.experiment_id.duplicated(False)].groupby('experiment_id').job:
  a=js[1].tolist()
  for k in a[1:]:
   l,m=sorted([root(a[0]),root(k)]);par[m]=l
 r['block']=r.job.map(root)
 put(r[['row_id','run_id','experiment_id','job','host','state','start_utc','end_utc','block','reason','author_final']],'audit/exposure_keys.csv')
 print(r.reason.value_counts(),r.block.value_counts().iloc[:3],flush=True)
 return r[r.reason=='sample_probe'].sort_values(['job','a'])
def streams():
 src={}
 info=[]
 for tag in 'ng':
  d=pd.read_csv(D/('eg_'+tag+'.csv'),dtype={'channel':str})
  d['t']=us(d.utc);assert np.isfinite(d.W).all() and (d.W>0).all()
  assert (d.groupby('job').host.nunique()==1).all()
  for (j,h,k),b in d.groupby(['job','host','channel']):
   b=b.sort_values('t');rep=b.duplicated('t',keep=False)
   v=b.loc[rep].groupby('t').W.nunique()
   b=b.drop_duplicates('t').copy();b.loc[b.t.isin(v[v>1].index),'W']=np.nan
   t=b.t.to_numpy();w=b.W.to_numpy(float)
   dt=np.diff(t)/u;src.setdefault(j,{})[k]=(t,w)
   info.append(dict(job=j,host=h,channel=k,distinct=len(t),duplicate_rows=int(rep.sum()-len(v)),conflict_stamps=int((v>1).sum()),repeat_values=int((np.diff(w)==0).sum()),min_dt_s=dt.min(),median_dt_s=np.median(dt),p95_dt_s=np.percentile(dt,95),max_dt_s=dt.max(),over120=int((dt>120).sum()),over60=int((dt>60).sum()),min_W=np.nanmin(w),max_W=np.nanmax(w)))
  k=d.sort_values(['job','channel','t']).groupby(['job','channel']).t.diff()/u
  assert k[k>0].mode().tolist()==[60.]
 table('audit/exposure_clock.csv',info);return src
def intersect(s,shift=0,cap=120):
 a=[(s[k][0]+(shift*u if k!='N' else 0),s[k][1]) for k in ('N','0','1')]
 z=np.unique(np.concatenate([x for x,_ in a]));valid=np.ones(len(z)-1,bool);m=[]
 for t,v in a:
  i=np.searchsorted(t,z[:-1],'right')-1
  valid&=(i>=0)&(i<len(t)-1)&(np.diff(t,append=t[-1])[i]<=cap*u)&np.isfinite(v[i]);m.append(v[i])
 return z[:-1][valid],z[1:][valid],m[0][valid],(m[1]+m[2])[valid]
def crop(r,s):
 l,e,n,g=s
 a=r.a.to_numpy();b=r.b.to_numpy();assert (a[1:]>=b[:-1]).all()
 # Split parent intervals at each observed start & last epoch.
 t=np.unique(np.r_[a,b,l,e]);i=l.searchsorted(t[:-1],'right')-1;j=a.searchsorted(t[:-1],'right')-1
 ok=(i>=0)&(j>=0)&(t[:-1]<e[i])&(t[:-1]<b[j])
 return pd.DataFrame(dict(row_id=r.row_id.to_numpy()[j[ok]],l=t[:-1][ok],e=t[1:][ok],N=n[i[ok]],G=g[i[ok]]))
def grid(r,x,step):
 a=r.a.to_numpy();b=r.b.to_numpy();wide=(b-a) if not step else step*u
 count=np.ones(len(a),int) if not step else ((b-a+wide-1)//wide)
 j=np.repeat(np.arange(len(a)),count);idx=np.arange(len(j))-np.repeat(count.cumsum()-count,count)
 left=a[j]+idx*(wide if step else 0);right=b[j] if not step else np.minimum(b[j],left+wide)
 l=x.l.to_numpy();e=x.e.to_numpy()
 assert (l[1:]>=e[:-1]).all()
 def diff(v):
  val=np.r_[0.,np.cumsum((e-l)*v,dtype=float)]
  def f(q):
   k=l.searchsorted(q,'right')-1
   return np.where(k<0,0,val[k]+(np.minimum(e[k],q)-l[k])*v[k])
  return f(right)-f(left)
 dt=diff(np.ones(len(l)));assert ((dt>=0)&(dt<=right-left)).all()
 ne=diff(x.N.to_numpy());ge=diff(x.G.to_numpy());sec=np.where(dt>0,dt,np.nan)
 duration=(right-left)/u
 y=pd.DataFrame(dict(row_id=r.row_id.to_numpy()[j],i=idx,duration_s=duration,valid_s=dt/u,N_W=ne/sec,G_W=ge/sec,B_W=(ne-ge)/sec,B_kWh=np.where(dt>0,(ne-ge)/3.6e12,np.nan)))
 y['phase']=np.select([duration<step,idx==0],['tail','first'],'later') if step else 'run'
 y['covered']=(duration==step)&(dt>=.95*step*u) if step else (dt>=.95*(right-left))
 return y
def run():
 C.mkdir(parents=True,exist_ok=True)
 r=eligibility();src=streams()
 configs=[('base',0,120),('one',0,60),('early',-60,120),('late',60,120)]
 for tag,shift,cap in configs:
  a=[];gs={q:[] for q in ([0,60,900,3600] if tag=='base' else [0,900])}
  for j,z in r.groupby('job'):
   x=crop(z,intersect(src[j],shift,cap));a.append(x)
   for q in gs:gs[q].append(grid(z,x,q))
  for q in gs:
   df=pd.concat(gs[q],ignore_index=True)
   if tag=='base' and q!=60:put(df,P/('q%d.csv'%q if q else 'runs.csv'))
   df.to_parquet(C/f'{tag}{q}.parquet',index=False)
   print(tag,q,len(df),int(df.covered.sum()),df.valid_s.sum(),flush=True)
  if tag=='base':
   x=pd.concat(a,ignore_index=True)
   x.to_parquet(C/'base.parquet',index=False)
   assert not (x.e<=x.l).any()
   assert abs((x.e-x.l).sum()/u-df.valid_s.sum())<1e-5
   # Only masks, never redistribute the raw source readings.
   maps={k:hashlib.sha256(t[['l','e']].to_numpy(dtype='<i8').tobytes()).hexdigest() for k,t in x.groupby('row_id')}
   t=r[['row_id','job','host']].copy();t['mask_sha256']=t.row_id.map(maps)
   put(t,'audit/exposure_masks.csv')
if __name__=='__main__':run()
