"""Independent raw file route. No import from research scripts, no use of npz cache."""
from pathlib import Path
import pandas as pd, numpy as np,io,zipfile,csv,hashlib,argparse
S=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--out',default='.')
o=Path(parser.parse_args().out).resolve();assert o.is_relative_to(S)
def get(name):return pd.read_csv(o/(name+'.csv'),low_memory=False)
jobs=get('nlr/jobs'); files=get('nlr/channels')
ref=get('nlr/bins').query("origin_s==0 and representation=='whole'")
runs=jobs.query("window_kind=='full'").set_index('run_id')
out=[]
with zipfile.ZipFile(S.parents[1]/'CPU/step2/01_data/raw/dataset.zip') as archive:
 names=[x for x in archive.namelist() if '/training_' in x and x.endswith('.log')]
 for k,q in runs.iterrows():
  lines=[x for x in names if '_slurmid_'+k[1:]+'_' in x]
  assert len(lines)==q.n*2
  streams=[]
  for fn in lines:
   b=archive.read(fn)
   assert hashlib.sha256(b).hexdigest() in set(files[files.run_id==k].original_file_sha256)
   a=pd.read_csv(io.BytesIO(b),sep=r'\s+',header=None,comment='#',usecols=[0,2,3,4,5])
   us=a[0].str.replace('_','T').to_numpy('datetime64[us]').astype('int64')
   gpu='nvml_' in fn
   x=a[[2,3,4,5] if gpu else [2,4]].sum(axis=1).to_numpy(dtype=float)
   diff=np.diff(us);ok=(diff<=3*np.quantile(diff,.5))
   if not gpu:ok&=np.diff(x)>=0
   streams.append((gpu,us,x,ok))
  lo=max(u[0] for g,u,x,m in streams);hi=min(u[-1] for g,u,x,m in streams)
  breaks=sorted((max(lo,u[j]),min(hi,u[j+1])) for g,u,x,m in streams for j in np.where(~m)[0] if u[j+1]>lo and u[j]<hi)
  blocks=[];head=lo
  for a,b in breaks:
   if head<a:blocks.append((head-lo,a-lo))
   head=max(head,b)
  if head<hi:blocks.append((head-lo,hi-lo))
  bins=ref[ref.run_id==k]
  starts=np.r_[0.,bins.bin_start_s.to_numpy()];ends=np.r_[(hi-lo)/1e6,bins.bin_end_s.to_numpy()]
  seconds=np.zeros(len(starts));gpu_j=seconds.copy();cpu_j=seconds.copy()
  parts=[]
  for a,b in blocks:
   x=np.maximum(a/1e6,starts);y=np.minimum(b/1e6,ends)
   ix=np.where(y>x)[0];parts.extend(zip(ix,x[ix],y[ix]))
  idx,s,e=map(np.array,zip(*parts));np.add.at(seconds,idx,e-s)
  for gpu,u,x,ok in streams:
   t=(u-lo)/1e6
   if gpu:
    x=x/1000
    total=np.r_[0.,np.cumsum(np.diff(t)*(x[:-1]+x[1:])/2)]
    def integral(ts):
     i=np.minimum(len(t)-2,np.searchsorted(t,ts,side='right')-1)
     return total[i]+(ts-t[i])*(x[i]+np.interp(ts,t,x))/2
    np.add.at(gpu_j,idx,integral(e)-integral(s))
   else:
    np.add.at(cpu_j,idx,(np.interp(e,t,x)-np.interp(s,t,x))/1e6)
  row=dict(run_id=k,streams=len(lines),support_blocks=len(blocks),seconds=seconds[0],err_s=seconds[0]-q.valid_s,four_W=gpu_j[0]/q.n/seconds[0],err_W=gpu_j[0]/q.n/seconds[0]-q.mean_W,err_cpu_W=cpu_j[0]/q.n/seconds[0]-q.proxy_W,max_bin_s=max(abs(seconds[1:]-bins.valid_s)),max_bin_J=max(abs(gpu_j[1:]/q.n-bins.actual_kWh*3.6e6)))
  out.append(row)
  if len(out)%10==0:print(k,len(out),flush=True)
a=pd.DataFrame(out);(o/'reproducibility').mkdir(exist_ok=True)
a.to_csv(o/'reproducibility/raw_review.csv',index=False)
print(a.iloc[:,4:].abs().max())
assert len(a)==46 and a.streams.sum()==598 and a.err_s.abs().max()<1e-6 and a.err_W.abs().max()<1e-5 and a.err_cpu_W.abs().max()<1e-5 and a.max_bin_s.max()<1e-6 and a.max_bin_J.max()<.001
