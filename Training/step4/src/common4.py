"""Scoped paths and common I/O. All clocks in seconds, four-GPU power before group multiplier."""
import csv,hashlib,json,sys,argparse,os
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
import pandas as pd
S=Path(__file__).resolve().parents[1]
def cli():
 a=argparse.ArgumentParser()
 a.add_argument('--out',type=Path,default=Path('.'));a.add_argument('--repo',type=Path,default=Path('../..'))
 x=a.parse_args();O=x.out.resolve();R=x.repo.resolve()
 assert O==S or S in O.parents
 (O/'figures').mkdir(exist_ok=True,parents=True)
 sys.path.insert(0,str(R/'Training/step3/revision/src'))
 return R,O,R/'Training/step3'
def read(p):
 with p.open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rows,cols=None):
 p.parent.mkdir(parents=True,exist_ok=True)
 df=rows if isinstance(rows,pd.DataFrame) else pd.DataFrame(rows,columns=cols)
 df.to_csv(p,encoding='utf-8-sig',index=False,lineterminator='\n',float_format='%.12g')
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def group(t,k='run_id'):
 d=defaultdict(list)
 for z in t:d[z[k]].append(z)
 return d
def graphics():
 import matplotlib as mpl
 mpl.use('Agg')
 import matplotlib.pyplot as plt
 from matplotlib.font_manager import fontManager,FontProperties
 f=Path('C:/Windows/Fonts/msyh.ttc')
 if f.exists():fontManager.addfont(f);mpl.rcParams['font.family']=FontProperties(fname=str(f)).get_name()
 else:mpl.rcParams['font.family']=['Noto Sans CJK SC','DejaVu Sans']
 mpl.rcParams.update({'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#aab9c9','axes.titlelocation':'left','axes.titleweight':'bold','font.size':10,'axes.labelcolor':'#233e54','axes.titlecolor':'#103853','text.color':'#103853','xtick.color':'#31536a','ytick.color':'#31536a','axes.grid':True,'axes.axisbelow':True,'grid.alpha':.24,'savefig.dpi':155})
 return plt
def jobs(D):
 return {r['run_id']:r for r in read(D/'revision/results/jobs.csv') if r['quality']!='PASS_LIMITED'}
def aggregate(q,a):
 return float(np.mean(q[a])) if len(q) else np.nan
def summarize(df,keys,vals,paired=False):
 out=[]
 for ix,g in df.groupby(keys,dropna=False):
  for col in vals:
   v=g[col].dropna()
   if not len(v):continue
   gain=paired or col.startswith('gain')
   tol=1e-9 if 'kWh' in col else 1e-5
   out.append(dict(zip(keys,ix))|dict(metric=col,n=len(v),mean=v.mean(),median=v.median(),q25=v.quantile(.25),q75=v.quantile(.75),worst_abs=v.abs().max(),worst_run=g.loc[v.abs().idxmax(),'run_id'],min_gain=v.min() if gain else None,worst_loss_run=g.loc[v.idxmin(),'run_id'] if gain and v.min() < -tol else '',wins=(v>tol).sum() if gain else None,ties=(v.abs()<=tol).sum() if gain else None,losses=(v< -tol).sum() if gain else None,card_h_weighted=np.average(v,weights=g.loc[v.index,'card_h']) if 'card_h' in g else None))
 return out
