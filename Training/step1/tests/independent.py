"""Independent spot checks: raw ZIP text, interval exclusion union + separate trapezoid sums."""
import numpy as np, pandas as pd, io, csv, os, re, hashlib, sys, zipfile,json
from pathlib import Path
from datetime import datetime
def read(path):return list(csv.DictReader(open(path,encoding='utf-8-sig')))
def check(root):
 path=root/'nlr'; Z=zipfile.ZipFile('../../CPU/step2/01_data/raw/dataset.zip')
 jobs=[a for a in read(path/'jobs.csv') if a['phase']=='observed']
 ix=read(root/'sources/nlr_map.csv')
 raw=[p for p in Z.namelist() if '/training_' in p and p.endswith('.log')]
 jobset={s.split('_slurmid_')[1].split('_')[0] for s in raw}
 assert len(raw)==len(ix)==len({a['file_hash'] for a in ix})
 assert {a['run_id'][1:] for a in jobs}==jobset
 result=[]
 # Matched files selected by slurm id, no cache. Use microseconds from a clock of day and date ordinal.
 for k in ['10742766','10742842','10742933','10742951']:
  lines=[s for s in raw if '_'+k+'_' in s];sources=[]
  for fn in lines:
   body=Z.read(fn)
   assert hashlib.sha256(body).hexdigest() in {a['file_hash'] for a in ix if a['job_id']==k}
   data=np.loadtxt(io.BytesIO(body),dtype='S30',usecols=(0,2,3,4,5))
   t=np.array([datetime.fromisoformat(s.decode().replace('_','T')) for s in data[:,0]],dtype='datetime64[us]').view('i8')
   x=data[:,1:].astype('int64');delta=t[1:]-t[:-1];bad=delta>3*np.percentile(delta,50)
   g='nvml_' in fn
   if g:v=(x.sum(axis=1)[1:]+x.sum(axis=1)[:-1])/2000
   else:
    a=x[1:,0]-x[:-1,0];b=x[1:,2]-x[:-1,2];bad|=(a<0)|(b<0);v=(a+b)/delta
   sources.append((g,t,v,bad))
  begin=max(t[0] for _,t,_,_ in sources);end=min(t[-1] for _,t,_,_ in sources)
  gaps=sorted((max(t[i],begin),min(t[i+1],end)) for _,t,_,bad in sources for i in np.where(bad)[0] if t[i]<end and t[i+1]>begin)
  a=begin;blocks=[]
  for left,right in gaps:
   if a<left:blocks.append((a,left))
   a=max(a,right)
  if a<end:blocks.append((a,end))
  sec=sum(b-a for a,b in blocks)/1e6
  joules=[0.,0.]
  for g,t,v,bad in sources:
   sums=np.r_[0,np.cumsum((t[1:]-t[:-1])*np.where(bad,0,v)/1e6)]
   for a,b in blocks:
    s,e=np.interp([a-begin,b-begin],t-begin,sums)
    joules[int(g)]+=e-s
  ref=next(j for j in jobs if j['run_id']=='N'+k)
  result.append(dict(job_id=k,streams=len(lines),blocks=len(blocks),seconds=sec,delta_s=sec-float(ref['valid_s']),GPU_W=joules[1]/sec,delta_G_W=joules[1]/sec-float(ref['G_group_W']),delta_C_node_W=joules[0]/(len(lines)//2)/sec-float(ref['cpu_proxy_W']),delta_G_kWh=joules[1]/3600000-float(ref['G_kWh'])))
 for r in result:
  assert abs(r['delta_s'])<1e-5 and abs(r['delta_G_W'])<1e-4 and abs(r['delta_C_node_W'])<1e-4 and abs(r['delta_G_kWh'])<1e-7,r
 wt=[]
 for s in read(path/'power_stats.csv'):
  if s['scope']!='observed' or s['target']!='G4':continue
  a=[j for j in jobs if j['config_id']==s['group_key'] and j['eligible']=='True']
  err=sum(float(j['G_kWh'])*3600000/int(j['n']) for j in a)/sum(float(j['valid_s']) for j in a)-float(s['time_weighted_W'])
  eq=sum(float(j['G_group_W'])/int(j['n']) for j in a)/len(a)-float(s['mean_W'])
  assert max(abs(err),abs(eq))<1e-5
  wt.append(max(abs(err),abs(eq)))
 # Paper independently transcribed from HTML v1 T1/T2, not PDF parser.
 expected=[[5152,3930,.91,7.20],[3171,1353,1.18,4],[2090,795,1.51,6.17],[1798,342,2.64,5],[24632,62669,.39,5],[12480,31751,.39,5],[5784,12262,.47,3],[3202,5091,.63,2],[1432,2277,.63,1]]
 assert [[float(a[c]) for c in ['duration_s','epoch_s','epoch_count','evaluations']] for a in read(path/'paper.csv')]==expected
 contrasts=read(path/'contrasts.csv')
 for c in contrasts:
  assert abs(float(c['p1_W'])-float(c['p0_W'])-float(c['delta_W']))<1e-5
  if c['e1_kWh']:
   assert abs(float(c['e1_kWh'])-float(c['e0_kWh'])-float(c['delta_kWh']))<1e-7
 return dict(nlr_raw=result,raw_jobs=len(jobset),raw_members=len(raw),configuration_weights=len(wt),max_weight_error_W=max(wt),contrasts=len(contrasts),paper_values=36)
if __name__=='__main__':
 root=Path(sys.argv[1]);o=check(root);print(o);(root/'audit').mkdir(exist_ok=True)
 (root/'audit/independent_nlr.json').write_text(json.dumps(o,indent=2))
