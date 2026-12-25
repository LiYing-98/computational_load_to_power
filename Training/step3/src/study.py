from traces import *
from diagnostics import diagnose
import argparse,sys,multiprocessing,concurrent.futures
def worker(args):
 rec,R,mode=args
 raw=rawdata(rec,R);tab=defaultdict(list)
 x=Trace(rec,raw)
 assert abs(x.end-rec['span'])<1e-5 and abs(x.sec-rec['valid'])<1e-5 and abs(x.mu-rec['mean'])<1e-4,(x.key,x.mu,rec['mean'])
 common=dict(source=rec['source'],run_id=x.key,domain='node4_mean' if x.s else 'export4')
 main=rec['quality']!='PASS_LIMITED'
 def add(name,**row):tab[name].append(common|row)
 if mode!='fit':
  add('runs',task=rec['task'],hardware=rec['hardware'],nodes=x.n if x.s else None,cards=4*x.n,method=rec['method'],config_key=rec['config'],quality=rec['quality'],clock_id='relative',basis='NVML线性共同窗' if x.s else '压缩导出线性',sample_median_s=x.dt,sample_p95_s=x.p95,native_refresh_s='未知',span_s=x.end,valid_s=x.sec,gaps_s=x.end-x.sec,coverage=x.sec/x.end,usable_layers='A/B/C' if main else 'A诊断',decision='主层' if main else '受限分列',reason='历史质量分层',evidence='nlr/jobs.csv' if x.s else 'extension/quality.csv',mean_W=x.mu,group_W=x.mu*x.n,group_kWh=x.J[-1]*x.n/3.6e6,card_cv=x.card_cv,group_cv=x.cv,sd_ratio=x.cancel,peak_W=np.max((x.p+abs(x.slope)*x.w/2)[x.ok]),mean_delta=x.mu-rec['mean'])
 l=getlow(x,'main');q=packs(x,l)
 if mode!='fit':diagnose(x,l,q,add)
 if main:
  b=Trace(rec,raw,x.end/2);m=getlow(b,'main');v=packs(b,m)
  if mode!='fit':diagnose(b,m,v,add)
  if mode!='diag':
   from curves import compare
   compare(x,l,q,b,m,v,add)
 return tab
def write(tab,out):
 for k,v in tab.items():
  out.mkdir(exist_ok=True,parents=True)
  f=out/(k+'.csv')
  pd.DataFrame(v).to_csv(f,index=False,encoding='utf-8-sig',float_format='%.12g',lineterminator='\n')
  print(k,len(v),flush=True)
def main(R,O,mode,jobs,only):
 recs=catalogue(R)
 args=[(r,R,mode) for r in recs if not only or r['run_id'] in only]
 tables=defaultdict(list)
 with concurrent.futures.ProcessPoolExecutor(max_workers=jobs) as pool:
  for i,p in enumerate(pool.map(worker,args)):
   for k,v in p.items():tables[k].extend(v)
   if i%10==0:print(i,args[i][0]['run_id'],flush=True)
 write(tables,O/'results')
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('--repo',type=Path,default=Path('../..'));p.add_argument('--out',type=Path,default=Path('.'));p.add_argument('--jobs',type=int,default=3)
 p.add_argument('--mode',default='all');p.add_argument('--only',nargs='*')
 a=p.parse_args();main(a.repo.resolve(),a.out.resolve(),a.mode,a.jobs,a.only)
