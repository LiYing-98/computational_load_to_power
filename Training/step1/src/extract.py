"""NLR v2 raw log ingest only. Never run anything from the archive."""
from pathlib import Path
import zipfile, re, csv, hashlib, io, json, sys
import numpy as np,pandas as pd
from seal import sha
Z=Path('../../CPU/step2/01_data/raw/dataset.zip')
CACHE=Path('.runtime/nlr')
D='01_aggregated_datasets/training/'
def collect():
 CACHE.mkdir(parents=True,exist_ok=True)
 assert sha(Z)==json.load(open('../../CPU/step2/01_data/archive_receipt.json'))['sha256']
 inv=pd.read_csv('../../CPU/step2/01_data/archive_inventory.csv').set_index('member')
 records=[]; sums=[]
 with zipfile.ZipFile(Z) as z:
  for fn in z.namelist():
   match=re.fullmatch(r'00_raw_datasets/training_(.+?)/(\d+)node/(rapl|nvml).*slurmid_(\d+)_node_(.+)\.log',fn)
   if not match and not ((fn.startswith(D) or fn in ['01_aggregated_datasets/utilities.py','README.md','02_analysis_scripts/01_training_and_fine_tuning.ipynb']) and not fn.endswith('/')):continue
   raw=z.read(fn)
   assert len(raw)==inv.loc[fn,'bytes']
   h=hashlib.sha256(raw).hexdigest()
   if not match:
    sums.append(dict(member=fn,sha256=h,bytes=len(raw)));continue
   task,n,ch,job,host=match.groups();host='K'+hashlib.sha256(host.encode()).hexdigest()[:12]
   key=job+'_'+host+'_'+ch
   fn=fn.split('_node_')[0]+'_node_{'+host+'}.log'
   a=pd.read_csv(io.BytesIO(raw),sep=r'\s+',comment='#',header=None)
   assert a.shape[1]==10
   t=pd.to_datetime(a[0],format='%Y-%m-%d_%H:%M:%S.%f').to_numpy('datetime64[us]').astype('int64')
   vals=a.iloc[:,2:].to_numpy(dtype=float)
   dt=np.diff(t);v=vals[:,:4]
   np.savez(CACHE/(key+'.npz'),t=t,v=vals)
   rec=dict(source_id='S01',archive_version='312.v2',workload=task,node_count=int(n),job_id=job,attempt_id='a1',host_id=host,channel=ch,member_path=fn,file_hash=h,cache_id=key,rows=len(t),t0_us=t[0],t1_us=t[-1],median_s=np.median(dt)/1e6,max_s=max(dt)/1e6,nonpositive_dt=int(sum(dt<=0)),nonfinite=int((~np.isfinite(vals)).sum()),min_raw=v.min(),max_raw=v.max(),sensor_read_ns_median=a[1].median(),counter_decrease=int((np.diff(v[:,[0,2]],axis=0)<0).sum()) if ch=='rapl' else None,unchanged_ratio=(np.diff(v,axis=0)==0).mean(),array_sha256=sha(CACHE/(key+'.npz')))
   records.append(rec)
   if len(records)%100==0:print(len(records),flush=True)
 pd.DataFrame(sums).to_csv(CACHE/'aggregates.csv',index=False)
 pd.DataFrame(records).to_csv(CACHE/'index.csv',index=False)
if __name__=='__main__':collect()
