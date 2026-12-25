"""离线读取，两个时间域分别截取并积分。"""
import numpy as np,pandas as pd
from pathlib import Path
from types import SimpleNamespace as NS
import hashlib,os,csv,itertools
from collections import defaultdict
EPS=1e-7
def wq(x,w,q):
 ok=w>0
 if not ok.any():return np.array(q)*np.nan
 x=x[ok];w=w[ok];i=x.argsort();z=w[i].cumsum()
 return x[i[np.searchsorted(z,np.array(q)*z[-1]).clip(0,len(i)-1)]]
def bounds(k):
 if not len(k):return np.array([],int),np.array([],int)
 ix=np.r_[0,np.flatnonzero(k[1:]!=k[:-1])+1,len(k)]
 return ix[:-1],ix[1:]
def segments(k):
 a,b=bounds(k);return a[k[a]],b[k[a]]
def prefix(x):return np.r_[0,x.cumsum()]
def avg(e,w):return e/w if w>1e-9 else np.nan
def rawdata(rec,root):
 streams=[]
 if rec['source']=='S01':
  p=root/'Training/step1/.runtime/nlr'
  for a in rec['streams']:
   file=p/(a['cache_id']+'.npz')
   assert hashlib.sha256(file.read_bytes()).hexdigest()==a['array_sha256']
   with np.load(file,allow_pickle=False) as z:t=z['t'];v=z['v'][:,:4].astype(float)
   assert np.isfinite(v).all() and np.all(np.diff(t)>0)
   streams.append((t,v,a['channel']=='nvml'))
  start=max(t[0] for t,v,g in streams)
  return [((t-start)/1e6,v*.001 if g else v,g) for t,v,g in streams]
 a=rec['curve']
 assert np.isfinite(a).all() and np.all(np.diff(a[:,0])>0)
 return [(a[:,0]-a[0,0],a[:,1:],True)]
class Trace:
 def __init__(self,rec,streams,cut=None):
  self.info=rec; self.s=rec['source']=='S01'; self.key=rec['run_id']
  self.isB=cut is not None
  if self.isB:
   streams=[(t[t<=cut],v[t<=cut],g) for t,v,g in streams]
  self.end=T=min(t[-1] for t,v,g in streams)
  self.test_start=max(t[t.searchsorted(T/2)] for t,v,g in streams)
  self.n=n=sum(g for t,v,g in streams)
  knots=[np.array([0,T])]
  if self.s:
   knots.extend([np.arange(0,T,1.),np.array([.1,.2,.8,.9])*T])
   if T>900:knots.append(np.array([900.]))
  knots.extend(t[(t>0)&(t<T)] for t,v,g in streams)
  edge=self.e=np.unique(np.concatenate(knots));x=edge[:-1];w=self.w=np.diff(edge);mid=self.mid=x+.5*w
  self.ok=np.ones(len(w),bool)
  P=np.zeros_like(w);K=np.zeros_like(w);ds=[];self.channels=[];cv=[];cardvar=[]
  for j,(t,v,g) in enumerate(streams):
   dt=np.diff(t);d=np.median(dt);i=t.searchsorted(x,'right')-1
   assert i.min()>=0 and i.max()<len(dt)
   valid=(v>=0).all(axis=1)
   good=(dt<=3*d+1e-9)&(valid[1:]&valid[:-1] if g else (np.diff(v[:,[0,2]],axis=0)>=0).all(1))
   self.ok&=good[i]
   self.channels.append(dict(channel=j,kind='NVML' if g else 'RAPL-mask',samples=len(t),first_s=t[0],last_s=t[-1],median_s=d,p95_s=np.quantile(dt,.95),max_s=dt.max(),bad_intervals=(~good).sum(),duplicate_read=np.mean((v[1:]==v[:-1]).all(1))))
   if g:
    ds.append(d);y=v.sum(1);slope=(np.diff(y)/dt)[i]
    P+=y[i]+slope*(mid-t[i]);K+=slope
  self.p=P/n;self.slope=K/n;self.dt=max(ds);self.p95=max(c['p95_s'] for c in self.channels if c['kind']=='NVML')
  self.v=w*self.ok;self.V=prefix(self.v);self.J=prefix(self.p*self.v)
  self.sec=self.V[-1];self.mu=self.J[-1]/self.sec
  self.q=wq(self.p,self.v,[.05,.5,.95])
  self.block=np.cumsum(~self.ok)
  self.g0,self.g1=segments(~self.ok)
  if not self.isB:
   # Individual cards and synchronous sum, on identical elementary time support.
   for t,v,g in streams:
    if not g:continue
    for col in v.T:
     a=np.interp(mid,t,col);m=np.dot(a,self.v)/self.sec
     var=np.dot((a-m)**2,self.v)/self.sec
     cv.append(var**.5/m);cardvar.append(var**.5)
   self.card_cv=float(np.mean(cv));self.cv=(np.dot((self.p-self.mu)**2,self.v)/self.sec)**.5/self.mu
   self.cancel=avg(self.cv*self.mu*n,sum(cardvar))
 def integ(self,t):
  t=np.clip(t,0,self.end);i=(self.e.searchsorted(t,'right')-1).clip(0,len(self.w)-1)
  z=(t-self.e[i])*self.ok[i]
  return self.V[i]+z,self.J[i]+z*(self.p[i]+.5*self.slope[i]*(z-self.w[i]))
 def sums(self,a,b):
  v,e=self.integ(a);w,f=self.integ(b);return w-v,f-e
 def mask(self):
  a,b=segments(self.ok);return self.e[a],self.e[b]
 def part(self,l,h):
  return np.maximum(0,np.minimum(self.e[1:],h)-np.maximum(self.e[:-1],l))*self.ok
 def grid(self,d):
  edges=np.arange(0,self.end+1e-8,d)
  w,e=self.integ(edges);w=np.diff(w)
  return np.divide(np.diff(e),w,out=np.full_like(w,np.nan),where=w>d-1e-6)
def catalogue(R):
 S=R/'Training/step2'
 a=pd.read_csv(S.parent/'step1/sources/nlr_map.csv')
 j=pd.read_csv(S/'nlr/jobs.csv').query("window_kind=='full'")
 channels=[]
 for r in j.itertuples():
  s=a[a.job_id==int(r.run_id[1:])]
  assert len(s)==2*r.n and s.host_id.nunique()==r.n and s.node_count.eq(r.n).all()
  channels.append(dict(source='S01',run_id=r.run_id,task=r.task,config=r.config_id,n=r.n,hardware='H100',method=r.task,quality='full',streams=s.to_dict('records'),span=r.span_s,mean=r.mean_W,valid=r.valid_s))
 a=pd.read_csv(S/'survey/x04_curves.csv').groupby('run_id')
 for r in pd.read_csv(S/'extension/quality.csv').itertuples():
  channels.append(dict(source='X04',run_id=r.run_id,task=r.method,config=r.model,n=1,hardware=r.gpu_type,method=r.method,quality=r.quality,curve=a.get_group(r.run_id).iloc[:,1:6].to_numpy(),span=r.span_s,mean=r.mean_W,valid=r.valid_s))
 assert len(set(r['run_id'] for r in channels))==len(channels)
 return channels

def getlow(x,rule):
 q=x.q[1];floor0=5. if x.s else max(5.,2*x.dt)
 if rule=='main' or rule=='relative':
  fixed=x.s and rule=='main'
  base=2800. if fixed else q;th=1400. if fixed else .5*q
  high=2240. if fixed else .9*q
  low=(x.p<th)&x.ok;floor=floor0
 else:
  size=max(120,10*x.dt);k=np.floor(x.mid/size)
  base=np.zeros_like(x.p)
  for a,b in zip(*bounds(k)):
   base[a:b]=wq(x.p[a:b],x.v[a:b],.9)
  th=(.6 if rule=='local60' else .7)*base
  high=.9*base;floor=2*x.dt
  low=(x.p<th)&x.ok
  if rule=='hysteresis':
   reset=np.where(low|(x.p>=.8*base)|~x.ok,np.arange(len(low)),0)
   low=low[np.maximum.accumulate(reset)]&x.ok
 a,b=segments(low)
 keep=x.e[b]-x.e[a]>=floor-1e-8
 return NS(rule=rule,low=low,high=(x.p>=high)&x.ok,th=th,base=base,floor=floor,a=a,b=b,i=a[keep],j=b[keep])
def selected(x,r,body=True):
 start,end=x.e[r.i],x.e[r.j]
 if x.s and body:
  start=start.clip(min=300)
  end=np.minimum(end,x.end if x.isB else x.end-60)
 keep=(end-start>=r.floor-1e-8)
 a,b=r.i[keep],r.j[keep]
 left=(a==0)|~x.ok[(a-1).clip(0)]|(start[keep]>x.e[a]+EPS)
 right=(b==len(x.p))|~x.ok[b.clip(max=len(x.p)-1)]|(end[keep]<x.e[b]-EPS)
 if not x.s and body:
  ok=~(left|right);a,b=a[ok],b[ok];start=start[keep][ok];end=end[keep][ok]
  return a,b,start,end,left[ok]|right[ok]
 return a,b,start[keep],end[keep],left|right
def packs(x,r,limit=None):
 a,b,st,en,cens=selected(x,r)
 limit=limit or (60 if x.s else max(600,10*x.dt))
 gid=np.r_[0,np.cumsum(np.diff(st)>limit)] if len(st) else np.array([],int)
 pairs=(np.diff(gid)==0)&~cens[1:]&~cens[:-1]&(np.diff(x.block[a])==0)&(np.diff(st)>=4*x.dt-1e-9)
 high=prefix(r.high*x.v)
 pairs &= (np.diff(high[a])>EPS)
 runs=[]
 for lo,hi in zip(*segments(pairs)):
  idx=np.arange(lo,hi);u=a[idx];v=a[idx+1];z=b[idx]
  T=x.e[v]-x.e[u];L=x.e[z]-x.e[u];H=T-L;ej=x.J[z]-x.J[u];eh=x.J[v]-x.J[z]
  runs.append(NS(gid=int(gid[lo]),i=idx,u=u,z=z,v=v,lo=x.e[u[0]],hi=x.e[v[-1]],T=T,D=H/T,H=H,L=L,PH=eh/H,PL=ej/L,eh=eh,el=ej,amp=eh/H-ej/L))
 return NS(a=a,b=b,s=st,e=en,c=cens,groups=gid,pairs=pairs,runs=runs,chains=[v for v in runs if len(v.T)>=3])
def quantile_iqr(y):return np.subtract(*np.quantile(y,[.75,.25]))
def param(x,c):
 return NS(T=np.median(c.T),D=np.median(c.D),PH=c.eh.sum()/c.H.sum(),PL=c.el.sum()/c.L.sum(),phi=x.e[c.z[0]],lo=c.lo,hi=c.hi)
def best(q):
 return max(q.chains,key=lambda c:len(c.T)) if q.chains else None
def combine(chains):
 return NS(**{k:np.concatenate([getattr(c,k) for c in chains]) for k in 'T D H L eh el PH PL amp z u v'.split()},lo=chains[0].lo,hi=chains[-1].hi)
def shape(x,q):
 c=best(q)
 stable=False;drift=np.nan
 if c is not None:
  n=len(c.T)//2
  if n>=3:
   drift=np.median(c.T[n:])/np.median(c.T[:n])-1
   stable=abs(drift)<=.2 and quantile_iqr(c.T)<=.2*np.median(c.T) and quantile_iqr(c.D)<=.15 and quantile_iqr(c.amp)<=.30*np.median(c.amp)
 v,e=x.integ(x.end/2);m0=e/v;m1=(x.J[-1]-e)/(x.sec-v)
 def share(l,h,w):return np.maximum(0,np.minimum(q.e,h)-np.maximum(q.s,l)).sum()/w
 diff=share(x.end/2,x.end,x.sec-v)-share(0,x.end/2,v)
 nested=sum((np.bincount(q.groups)>=2))>=2
 change=abs(m1-m0)>.1*x.mu or abs(diff)>.10
 if len(x.w)<12:kind='不可判'
 elif nested:kind='多段密集候选'
 elif c is not None:kind='链内规则' if stable else '近似或局部周期'
 elif change:kind='阶段变化'
 elif not len(q.s) and np.ptp(x.q)<=.1*x.q[1]:kind='近稳'
 elif len(q.s)==1:kind='孤立'
 else:kind='不规则或低幅'
 return dict(shape=kind,chain_stable=stable,half_drift=drift,half_W_change=m1-m0,share_change=diff,body_dips=len(q.a),complete=int(sum(q.pairs)),max_chain=max((len(c.T) for c in q.runs),default=0),chains=len(q.chains),strict5=sum(len(c.T)>=5 for c in q.chains),multi=nested)
