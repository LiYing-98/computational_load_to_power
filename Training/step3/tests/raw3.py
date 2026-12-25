"""独立检查 NLR 归档与缓存，不提取日志至文件系统。"""
import hashlib,zipfile,io,csv
import argparse
from pathlib import Path
import numpy as np,pandas as pd
ap=argparse.ArgumentParser();ap.add_argument('--repo',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
a=ap.parse_args()
R=a.repo.resolve();O=a.out.resolve();D=R/'Training/step1'
rows=pd.read_csv(D/'sources/nlr_map.csv').set_index('file_hash',verify_integrity=True)
archive=R/'CPU/step2/01_data/raw/dataset.zip'
with archive.open('rb') as fp: sha=hashlib.file_digest(fp,'sha256').hexdigest()
out=[]
with zipfile.ZipFile(archive) as z:
 for name in sorted(z.namelist()):
  if '/training_' not in name or not name.endswith('.log'):continue
  raw=z.read(name);h=hashlib.sha256(raw).hexdigest();r=rows.loc[h]
  selected=r.job_id in (10742981,10742766,10742992,10742982,10743000)
  if selected:
   df=pd.read_csv(io.BytesIO(raw),sep=r'\s+',comment='#',header=None,usecols=[0,2,3,4,5],engine='c')
   t=pd.to_datetime(df.iloc[:,0],format='%Y-%m-%d_%H:%M:%S.%f').to_numpy(dtype='datetime64[us]').astype('int64')
   with np.load(D/'.runtime/nlr'/(r.cache_id+'.npz'),allow_pickle=False) as ref:
    assert np.array_equal(ref['t'],t) and np.array_equal(ref['v'][:,:4],df.iloc[:,1:].to_numpy()),(r.job_id,r.channel)
  out.append(dict(run_id='N'+str(r.job_id),channel=r.channel,sha256=h,bytes=len(raw),identity='PASS',point_values='PASS' if selected else '仅核身份',rows=r.rows,archive_sha256=sha))
assert len(out)==len(rows)==len({r['sha256'] for r in out})
(O/'audit').mkdir(exist_ok=True,parents=True)
pd.DataFrame(out).to_csv(O/'audit/raw_archive.csv',index=False,encoding='utf-8-sig')
print(len(out),sum(r['point_values']=='PASS' for r in out))
