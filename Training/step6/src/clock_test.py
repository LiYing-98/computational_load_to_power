"""Post-hoc sensitivity. Compare only the common interior for which 295 still has data."""
from exposure import *
def run():
 z=eligibility();a=streams();ss=[]
 for j,r in z.groupby('job'):
  l,e,n,g=intersect(a[j],-21600,120)
  if not len(l):continue
  x=crop(r,(l,e,n,g))
  if len(x):ss.append(grid(r,x,900))
 t=pd.concat(ss,ignore_index=True);q=pd.read_parquet(C/'base900.parquet')
 d=q[q.valid_s==900].merge(t[t.valid_s==900],on=['row_id','i'],suffixes=('','_Z'),validate='1:1')
 assert (d.N_W-d.N_W_Z).abs().max()<1e-7
 d=d.merge(z[['row_id','host','job','author_final']],on='row_id')
 d['change_W']=d.B_W_Z-d.B_W
 put(d[['row_id','i','host','job','author_final','B_W','B_W_Z','change_W']],P/'alternative.csv')
 res=[]
 for k,y in [('paired',d),('owner',d[d.author_final==1]),('no_negative_either',d[(d.B_W>=0)&(d.B_W_Z>=0)])]:
  v=y.change_W.abs()
  res.append(dict(scope=k,runs=y.row_id.nunique(),codes=y.host.nunique(),jobs=y.job.nunique(),n=len(y),n_base_full=(q.valid_s==900).sum(),neg_local=(y.B_W<0).sum(),neg_Z=(y.B_W_Z<0).sum(),median_local_W=y.B_W.median(),median_Z_W=y.B_W_Z.median(),mean_signed_W=y.change_W.mean(),median_abs_W=v.median(),mean_abs_W=v.mean(),p95_abs_W=v.quantile(.95),max_abs_W=v.max(),max_row=y.loc[v.idxmax(),'row_id'],max_i=y.loc[v.idxmax(),'i']))
 put(pd.DataFrame(res),P/'clock_test.csv')
 print(res[0])
if __name__=='__main__':run()
