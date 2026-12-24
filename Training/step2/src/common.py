from pathlib import Path
import argparse,hashlib,zipfile,shutil,io,csv,json
import pandas as pd,numpy as np
from collections import defaultdict
S=Path(__file__).resolve().parents[1];L=S.parent/'step1';R=S.parents[1];K=S/'Training_step2_kit'
Z=R/'CPU/step2/01_data/raw/dataset.zip'
def outdir():
 p=argparse.ArgumentParser();p.add_argument('--out',default='.')
 o=Path(p.parse_args().out).resolve()
 assert o.is_relative_to(S)
 return o
def read(x,base=L):
 return pd.read_csv(base/(x+'.csv'),low_memory=False,keep_default_na=False)
def write(x,y,root,templates=False):
 f=root/(x+'.csv');f.parent.mkdir(parents=True,exist_ok=True)
 a=pd.DataFrame(y)
 if templates:
  cols=list(read(x,K/'templates').columns);a=a.reindex(columns=cols+[c for c in a.columns if c not in cols])
 a.to_csv(f,index=False,float_format='%.13g',lineterminator='\n')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def priors(o):
 u=read('data/runs');assert u.run_id.is_unique
 lookup=dict(zip(u.run_id,u.source_id))
 sub=dict(zip(u.run_id,u.family_id))
 for key in read('node/cooling').key:lookup[key]=sub[key]='S02'
 for key in ['BNL_resnet1','BNL_resnet2']:
  assert key in (L/'node/literature.csv').read_text(encoding='utf8') or key in (L/'node/contrasts.csv').read_text(encoding='utf8')
  lookup[key]=sub[key]='S13'
 def ref(x,d=lookup):return '|'.join(sorted({d[t] for t in x.split('|')}))
 checks=[]
 for table,idcol,refs in [('data/windows','window_id',['run_id']),('results/temporal','trace_id',['run_id']),('results/contrasts','contrast_id',['left_ref','right_ref']),('results/power_stats','stat_id',['support_ref'])]:
  a=pd.read_csv(L/(table+'.csv'),dtype=str,keep_default_na=False)
  b=a[[]].copy();b['source_row']=np.arange(len(a))+2;b[idcol]=a[idcol];b['original_source_id']=a.source_id
  for c in refs:
   b[c]=a[c];b[c+'_source']=a[c].map(ref)
  allrefs=a[refs].apply('|'.join,axis=1);b['source_id']=allrefs.map(ref);b['families']=allrefs.map(lambda t:ref(t,sub));b['support_n']=allrefs.str.count(r'\|')+1
  assert (b.source_id.ne('')&(a.source_id.eq('')|a.source_id.eq(b.source_id))).all()
  assert b.source_row.is_unique and len(b)==len(a)
  write('prior/map_'+table.split('/')[-1],b,o)
  checks.append(dict(table=table,original=len(a),missing_before=a.source_id.eq('').sum(),missing_after=b.source_id.eq('').sum(),unique_keys=a[idcol].nunique(),supplemented=len(b),multiple=b.source_id.str.contains(r'\|').sum(),original_sha256=sha(L/(table+'.csv'))))
 write('prior/relink',checks,o)
 z=u.query("source_id=='S04'")[['run_id','original_job_id','session_id','attempt_id','cluster_id','config_id']]
 z['independent_job_verified']='未知，缺调度链';write('prior/s04_units',z,o)
 rows=[]
 for source,q in u.groupby('source_id'):
  rows.append(dict(source_id=source,rows=len(q),source_job_keys=q.original_job_id.nunique(),session_keys=q.session_id.replace('',np.nan).nunique(),board_keys=q.hardware_id.replace('',np.nan).nunique(),known_independent_jobs='',reason='作业键、会话与尝试不保证独立，见分支复用证据'))
 write('prior/counts',rows,o)
 print(checks)
if __name__=='__main__':priors(outdir())
