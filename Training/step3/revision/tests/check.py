"""Reintegrate native channels without the production time mesh or event score functions."""
import sys,os,hashlib,csv,json,argparse
from pathlib import Path
import numpy as np
from collections import Counter,defaultdict
Z=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Z/'src'))
from baseline import rows,sha
from raw import cli
def integ(streams):
 end=min(t[-1] for t,v,g in streams);bad=[]
 for t,v,g in streams:
  dt=np.diff(t);fail=(dt>3*np.median(dt)+1e-9)
  if g:
   valid=(v>=0).all(1);fail|=~valid[:-1]|~valid[1:]
  else:fail|=(np.diff(v[:,[0,2]],axis=0)<0).any(1)
  bad.extend((max(0,t[h]),min(end,t[h+1])) for h in np.flatnonzero(fail) if t[h]<end and t[h+1]>0)
 cursor=0;valid=[]
 for a,b in sorted(bad)+[(end,end)]:
  if a>cursor:valid.append((cursor,a))
  cursor=max(cursor,b)
 # Each stream independently, inserting only support endpoints.
 a,b=np.array(valid).T;J=0.;seconds=(b-a).sum()
 for t,v,g in streams:
  if not g:continue
  en=0.;p=v.sum(axis=1)
  for l,h in valid:
   i=t.searchsorted(l,'right');j=t.searchsorted(h)
   y=np.r_[np.interp(l,t,p),p[i:j],np.interp(h,t,p)]
   en+=np.trapezoid(y,np.r_[l,t[i:j],h])
  J+=en
 return J,seconds
def main(R,O):
 T=R/'Training';S=T/'step3';B=O/'results';A=O/'audit';A.mkdir(exist_ok=True,parents=True)
 audit=[];review=[];zooms=[]
 def check(k,name,z,ref,tol,unit,evidence,task='R02',basis='独立路径'):
  d=abs(z-ref)
  audit.append([f'ROOT{len(audit)+1:05}',task,k,name,basis,z,ref,unit,tol,d,'PASS' if d<=tol else 'FAIL',evidence])
 # Program boundary cases. Do not import counterfactual implementation for actual measurements.
 import omit
 from types import SimpleNamespace
 def dummy(intervals,dur,gap=()):
  p=np.full(dur,2600.);ok=np.ones(dur,bool)
  for a,b in intervals:p[a:b]=600.
  for a,b in gap:ok[a:b]=False
  def integ(t):
   t=np.clip(t,0,dur);return np.interp(t,np.arange(dur+1),np.r_[0,ok.cumsum()]),np.interp(t,np.arange(dur+1),np.r_[0,(p*ok).cumsum()])
  def sums(a,b):
   v,j=integ(a);w,k=integ(b);return w-v,k-j
  return SimpleNamespace(key='synthetic',n=1,J=np.r_[0,(p*ok).cumsum()],part=lambda a,b:np.clip(np.minimum(np.arange(1,dur+1),b)-np.maximum(np.arange(dur),a),0,None)*ok,end=dur,p=p,ok=ok,integ=integ,sums=sums,dt=1.,e=np.arange(dur+1),s=True,w=np.ones(dur),mid=np.arange(dur)+.5)
 def syn(key,y,z,unit='W'):check('构造',key,y,z,1e-8,unit,'tests/check.py',basis='解析值')
 x=dummy([(119,121)],920);a=np.array([119.]);b=a+2
 t=np.r_[np.arange(0,920,60),920]
 v,j=omit.change(x,a,b,np.array([2600.]),t)
 syn('跨分钟各1秒',max(abs(np.diff(j)[1:3]/60-2000/60)),0)
 syn('其余分钟无改变',abs(np.diff(j)[3:]).max(),0)
 syn('孤立',int(omit.isolation(x,a,b,60)[0]=='isolated'),1,'布尔')
 syn('孤立谷刻钟',j[-1]/900,4000/900);syn('有效时长',x.sums(0,920)[0],920,'s')
 syn('尾箱独立',omit.windows(x,900,0,.95)[2][-1],20,'s')
 a=np.arange(0,900,20);b=a+2;x=dummy(zip(a,b),900)
 _,j=omit.change(x,a,b,np.full(45,2600.),np.array([0,900]))
 syn('45次重复',j[-1]/900,200);syn('单箱',int(omit.windows(x,900,0,.95)[4]['common'].sum()),1,'箱')
 syn('密集',int((omit.isolation(x,a,b,60)=='cluster').sum()),45,'次')
 x=dummy([(120,129)],300,[(124,125)]);r=SimpleNamespace(i=np.array([120,125]),j=np.array([124,129]),low=x.p<1400)
 m=SimpleNamespace(i=[],j=[],low=x.p<1400)
 t=omit.support(x,r,'local70',m,r,[(np.arange(300),np.tile(x.p[:,None]/4,(1,4)),True)])
 syn('长谷缺口两侧均剔除',(t[5]=='gap_cut').sum(),2,'段')
 syn('一分钟常值无偏',dummy([],60).integ(60)[1]/60,2600)
 # Audit historical measurements.
 index=rows(B/'observations.csv');jobs={r['run_id']:r for r in rows(B/'jobs.csv')};runs={r['run_id']:r for r in rows(S/'results/runs.csv') if r['quality']!='PASS_LIMITED'}
 check('R01','独立目视',len({r['run_id'] for r in index if r['viewed_state']=='实际查看'}),168,0,'份','results/observations.csv','R01')
 for task,n in {'SD':25,'LoRA':21,'full':34,'lora':41,'qlora':47}.items():
  check(task,'主层',sum(r['task']==task for r in runs.values()),n,0,'份','../results/runs.csv','R00')
 check('X04','受限另列',sum(r['quality']=='PASS_LIMITED' for r in jobs.values()) if 'quality' in next(iter(jobs.values())) else len(set(jobs)-set(runs)),129,0,'份','results/jobs.csv','R00')
 obs=defaultdict(list)
 for r in rows(S/'results/observed.csv'):
  if r['protocol']=='A' and float(r['origin_s'])==0 and int(r['scale_s'])==60:obs[r['run_id']].append(r)
 maps=defaultdict(list)
 for i in rows(T/'step1/sources/nlr_map.csv'):maps['N'+i['job_id']].append(i)
 curves=defaultdict(list)
 with (T/'step2/survey/x04_curves.csv').open(encoding='utf-8-sig',newline='') as f:
  reader=csv.reader(f);next(reader)
  for r in reader:curves[r[0]].append(list(map(float,r[1:6])))
 events=defaultdict(list);errors=defaultdict(list);score=defaultdict(list);native=defaultdict(list)
 for r in rows(B/'omit/events.csv'):events[r['run_id'],r['rule']].append(r)
 for rule,p in [('local70','local_dips'),('main','dips')]:
  for r in rows(S/('results/'+p+'.csv')):native[r['run_id'],rule].append(r)
 for r in rows(B/'omit/affected.csv'):errors[r['run_id'],r['family'],int(r['scale_s'])].append(r)
 for r in rows(B/'omission.csv'):
  if float(r['origin_s'])==0 and float(r['threshold'])==.95 and r['reference']!='stage_mean' and r['scope']=='all_valid':score[r['run_id']].append(r)
 probes=defaultdict(list)
 for r in rows(T/'step1/nlr/curves.csv'):
  if r['scale_s']=='1' and r['G4_W']:probes[r['run_id']].append(r)
 for k,r in runs.items():
  n=int(r['cards'])//4
  if k.startswith('N'):
   streams=[]
   for i in maps[k]:
    with np.load(T/'step1/.runtime/nlr'/(i['cache_id']+'.npz'),allow_pickle=False) as z:t=z['t'];v=z['v'][:,:4].astype(float)
    g=i['channel']=='nvml';streams.append((t,v/1000 if g else v,g))
   start=max(t[0] for t,v,g in streams);streams=[((t-start)/1e6,v,g) for t,v,g in streams]
  else:
   z=np.array(curves[k]);streams=[(z[:,0]-z[0,0],z[:,1:],True)]
  J,w=integ(streams)
  meters=sum(float(t['valid_s'])*float(t['actual_W'] or 0) for t in obs[k])
  check(k,'逐流梯形与分钟求和',J/3.6e6,n*meters/3.6e6,3e-6,'kWh组','../results/observed.csv','R08')
  check(k,'共同有效覆盖',w,float(r['valid_s']),2e-5,'秒','../results/runs.csv','R08')
  check(k,'组功率换算',J/w,float(jobs[k]['group_mean_W']),.00005,'W','results/jobs.csv','R08')
  check(k,'单卡换算',J/w/n/4,float(r['mean_W'])/4,.00005,'W','../results/runs.csv','R08')
  for rule in ['local70','main']:
   old=native[k,rule];new=events[k,rule]
   check(k,rule+'数量',len(new),len(old),0,'谷','results/omit/events.csv')
   if old and new:
    check(k,rule+'端点最大差',max(abs(float(t[f])-float(u[f])) for t,u in zip(old,new) for f in ['start_s','end_s']),0,2e-6,'秒','results/omit/events.csv')
    check(k,rule+'均值差',max(abs(float(t['mean_W'])-float(u['observed_W'])) for t,u in zip(old,new)),0,2e-5,'W','results/omit/events.csv')
  for t in score[k]:
   fam=t['family'];axis=int(t['scale_s']);err=errors[k,fam,axis]
   pred=sum(float(h['delta_Wh']) for h in err)
   check(k,fam+str(axis)+'有符号',pred,float(t['delta_kWh'])*1000,2e-6,'Wh','results/omit/affected.csv')
   check(k,fam+str(axis)+'绝对',sum(abs(float(h['delta_Wh'])) for h in err),float(t['abs_kWh'])*1000,2e-6,'Wh','results/omit/affected.csv')
   if fam in ['quiet120','short60','long60']:target=0.
   else:
    target=0.
    for h in events[k,'main' if fam=='main_long' else 'local70']:
     if h['reason']!='eligible':continue
     if fam=='local_long' and h['size']!='long':continue
     if fam not in ('local_long','main_long') and (h['size']!='short' or (fam!='local_short' and h['near60']!=fam)):continue
     target+=(float(h['median_W'])-float(h['observed_W']))*float(h['duration_s'])/3600
   check(k,fam+str(axis)+'事件积分',pred,target,2e-6,'Wh','results/omit/events.csv')
  if probes[k] or k=='N10742981':
   with np.load(O/'.runtime/mesh'/(k+'.npz')) as z:
    e=z['e'];p=z['p'];s=z['slope'];valid=z['ok']
   def section(a,b):
    i=e.searchsorted(a,'right')-1;j=e.searchsorted(b);lo=np.maximum(e[i:j],a);hi=np.minimum(e[i+1:j+1],b);width=(hi-lo)*valid[i:j]
    return width.sum(),np.dot(p[i:j]+s[i:j]*.5*(lo+hi-e[i:j]-e[i+1:j+1]),width)
   if probes[k]:
    dd=[];legacy=[];piece=np.zeros(len(p))
    for t,y,g in streams:
     if g:
      ix=np.searchsorted(t,(e[1:]+e[:-1])/2,'right')-1
      piece+=(y[ix]+y[ix+1]).sum(axis=1)/(2*n)
    v0=np.r_[0,np.cumsum(piece*np.diff(e)*valid)]
    for t in probes[k]:
     a=float(t['bin_start_s']);dt,u=section(a,a+1)
     if dt>1e-6:
      dd.append((abs(u/dt-float(t['G4_W'])),a))
      val=np.diff(np.interp([a,a+1],e,v0))[0]/dt
      legacy.append(abs(val-float(t['G4_W'])))
    check(k,'按原相邻点均值重建Step1秒表',max(legacy),0,.001,'W','../../step1/nlr/curves.csv','R01')
    review.append([k,len(dd),max(dd)[1],max(dd)[0],np.mean([g[0] for g in dd]),max(legacy)])
   if k in ('N10742933','N10742981','N10742795'):
    base=2040 if k=='N10742933' else 1200
    aa=[section(t,t+.5) for t in np.arange(base,base+120,.5)]
    y=[v/u for u,v in aa if u>1e-7]
    z=[section(t,t+60) for t in (base,base+60)]
    zooms.append([k,base,sum(q[0] for q in aa),len(y),min(y),max(y),*(v/u for u,v in z),abs(z[0][1]/z[0][0]-z[1][1]/z[1][0])])
   if k=='N10742981':
    vv=[section(float(a),a+.5) for a in np.arange(1200,1320,.5)]
    zz=[j/t for t,j in vv];old=[float(u['W']) for u in rows(S/'results/zoom.csv') if 1200<=float(u['t_s'])<1320]
    check(k,'0.5秒积分',max(abs(np.array(zz)-old)),0,.00001,'W','../results/zoom.csv','R01')
    print('zoom',min(zz),max(zz),sum(i[0] for i in vv),[(b/a) for a,b in [section(1200,1260),section(1260,1320)]],flush=True)
 omit.emit(A/'seconds.csv','run_id valid_bins max_at_s linear_vs_step1_W MAE_W reproduced_step1_max_error_W',review)
 omit.emit(A/'zoom.csv','run_id start_s valid_s n_half_second min_W max_W minute1_W minute2_W delta_W',zooms)
 with (A/'check_root.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow('test_id task object_key check basis recomputed expected units tolerance delta status evidence'.split());w.writerows(audit)
 failed=[r for r in audit if r[-2]!='PASS']
 print('checks',len(audit),'failed',len(failed),failed[:4]);assert not failed
if __name__=='__main__':main(*cli())
