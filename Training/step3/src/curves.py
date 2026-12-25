"""锁参时不传评分对象。所有函数返回相对焦耳原函数，可解析裁切及扣除缺口。"""
from traces import *
from diagnostics import spectrum
def square(t,p):
 u=(t-p.phi)/p.T
 return p.PL*(t-p.phi)+(p.PH-p.PL)*p.T*(np.floor(u)*p.D+np.minimum(u%1,p.D))
def stairs(edges,powers):
 if not len(powers):raise ValueError()
 e=prefix(np.diff(edges)*powers)
 def F(t):
  i=np.clip(np.searchsorted(edges,t,'right')-1,0,len(powers)-1)
  return e[i]+(t-edges[i])*powers[i]
 return F
def drawn(c,p,seed,horizon):
 # Separate streams for earlier and later periods, prefix invariant to horizon extension.
 rng=np.random.default_rng(seed);lo=max(0,p.phi)
 j=rng.integers(len(c.T),size=int(np.ceil(lo/min(c.T)))+2)
 k=np.random.default_rng(seed+100).integers(len(c.T),size=int(np.ceil(max(0,horizon-p.phi)/min(c.T)))+2)
 idx=np.r_[j[::-1],k];T=c.T[idx];D=c.D[idx]
 hi=np.r_[p.phi-np.cumsum(c.T[j])[::-1],p.phi+prefix(c.T[k])[:-1]]
 edges=np.r_[np.column_stack((hi,hi+T*D)).ravel(),hi[-1]+T[-1]]
 return stairs(edges,np.tile([p.PH,p.PL],len(idx))),np.median(T),np.median(D)
def overlap(y,F,l,h):return F(np.clip(y,l,h))-F(l)
def exposed(x,F):
 a,b=x.e[x.g0],x.e[x.g1];J=prefix(F(b)-F(a))
 def E(t):
  if len(a)==0:return F(t)
  n=b.searchsorted(t,'right');i=np.minimum(n,len(a)-1)
  return F(t)-J[n]-np.where((n<len(a))&(t>a[i]),F(t)-F(a[i]),0)
 return E
def sections(x,r):
 a=x.e[r.i];b=x.e[r.j]
 def part(l,h):
  left=np.maximum(a,l);right=np.minimum(b,h);u=right>left
  return (right[u]-left[u]).sum(),(x.integ(right[u])[1]-x.integ(left[u])[1]).sum(),left[u],right[u]
 return part(0,min(x.end,300)),part(max(300,x.end-60) if not x.isB else x.end,x.end)
def fixed(p):
 return lambda t:square(t,p)
def historical(x,r,flag):
 cuts=np.unique(np.r_[0,x.end*.1,x.end*.9,x.end,x.e[r.i] if flag else [],x.e[r.j] if flag else []])
 left,right=cuts[:-1],cuts[1:];m=(left+right)/2
 k=np.digitize(m,[x.end*.1,x.end*.9])
 if flag:k=np.where(np.searchsorted(x.e[r.i],m)>np.searchsorted(x.e[r.j],m),3,k)
 w,e=x.sums(left,right)
 power=np.empty(len(k))
 for j in np.unique(k):
  use=k==j;power[use]=avg(e[use].sum(),w[use].sum()) if w[use].sum()>1e-8 else x.mu
 return stairs(cuts,power)
def fit(x,r,q,add):
 lab='B' if x.isB else 'A'
 models={};c=best(q)
 def put(name,F,cost,why='',p=None,chain=None,rule='main',seed=None,extra=None):
  label=x.key+'-'+lab+'-'+name
  fields={} if not p else dict(T_s=p.T,D=p.D,PH_W=p.PH,PL_W=p.PL,phi_s=p.phi)
  if chain:
   fields.update(T_iqr_s=quantile_iqr(chain.T),D_iqr=quantile_iqr(chain.D),drift=chain.T.sum()-len(chain.T)*p.T)
  row=dict(param_id=label,protocol=lab,method=name,rule=rule,stage_id='run',level='inner' if p else 'run',start_s=0,end_s=x.end,data_cutoff_s=x.end,anchor='high' if p else 'origin',n_cycles=len(chain.T) if chain else 0,parameter_count=cost,transition_rule='非入选低段归高，重算' if p else '按有效时间均值',limits=why,evidence='shape.csv',feasible=F is not None,seed=seed,**fields)
  if extra:row.update(extra)
  add('parameters',**row)
  if F is not None:models[name]=NS(F=F,p=p,count=cost,id=label,why=why,rule=rule)
 put('M0',lambda t:x.mu*t,1,extra=dict(base_W=x.mu))
 hd,tl=sections(x,r)
 def endpoint(tail,name):
  a,j=hd[:2];b,k=tl[:2] if tail else (0,0)
  base=avg(x.J[-1]-j-k,x.sec-a-b)
  if not np.isfinite(base):base=x.mu
  y=j/a if a else base;z=k/b if b else base
  def F(t):
   out=base*t+(y-base)*np.minimum(t,a)
   if b:out=out+(z-base)*np.clip(t-x.end+b,0,b)
   return out
  put(name,F,1+2*int(a>0)+2*int(b>0),'仅等效矩形',extra=dict(base_W=base,head_s=a,tail_s=b,head_W=y,tail_W=z))
 endpoint(not x.isB,'M1')
 if not x.isB:
  endpoint(False,'M1_noTail')
  put('H3',historical(x,r,False),3,'历史三段')
  put('Hdip',historical(x,r,True),4+len(r.i)*2,'历史实测谷时点')
 if c:
  p=param(x,c)
  put('M2',fixed(p),5,'全域单一固定相位',p,c)
  for i in [1,2,3]:
   z=NS(**vars(p));z.phi+=i*p.T/4
   put('phase'+str(i),fixed(z),5,'预设偏移',z,c)
  if np.ptp(c.T)>1e-8 or np.ptp(c.D)>1e-8:
   seed=20261225+int(''.join(v for v in x.key if v.isdigit()))*1000
   put('M3',('random',p,c,seed),3+2*len(c.T),'同一联合经验分布，20次均线',p,c,seed=seed)
  else:put('M3',None,0,'无离散')
 else:
  for name in ('M2','M3'):put(name,None,0,'无三个连续合格间隔')
 alt=best(packs(x,getlow(x,'local70')))
 if alt:
  p=param(x,alt);put('M2L',fixed(p),5,'探索性短谷敏感性',p,alt,'local70')
 else:put('M2L',None,0,'局部规则无链',rule='local70')
 multi(x,q,put,add,lab)
 return models
def multi(x,q,put,add,lab):
 blocks=[];power=x.J[-1];sec=x.sec
 for a,b in zip(*bounds(q.groups)):
  if b-a<2:continue
  l=q.s[a];h=q.e[b-1];w,e=x.sums(l,h)
  cs=[c for c in q.chains if c.gid==q.groups[a]]
  blocks.append(NS(l=l,h=h,mu=e/w,cs=cs,g=q.groups[a]));power-=e;sec-=w
 if not blocks:
  if shape(x,q)['shape']=='阶段变化':
   w,e=x.integ(x.end/2);m=e/w;n=(x.J[-1]-e)/(x.sec-w)
   put('M4',stairs(np.array([0,x.end/2,x.end]),np.array([m,n])),3,'半窗切换，末段延续',extra=dict(first_W=m,base_W=n))
  else:put('M4',None,0,'无密集段或半窗变化')
  return
 base=power/sec if sec>1e-6 else x.mu
 starts=np.array([b.l for b in blocks]);width=np.median([b.h-b.l for b in blocks])
 period=np.median(np.diff(starts)) if len(starts)>=4 else None
 shared=param(x,combine(q.chains)) if q.chains else None
 for shared_flag in ([False,True] if shared and sum(bool(b.cs) for b in blocks)>1 else [False]):
  label='M4share' if shared_flag else 'M4'
  rules=[];count=1+2*len(blocks)+(4 if shared_flag else 0)
  for b in blocks:
   p=None
   if b.cs:
    p=param(x,combine(b.cs));count+=1 if shared_flag else 5
    if shared_flag:p=NS(**(vars(shared)|dict(phi=p.phi)))
    f=fixed(p)
   else:
    f=lambda t,w=b.mu:w*t
    count+=1
   rules.append((b.l,b.h,f))
   add('phase_rules',method=label,protocol=lab,stage_id=b.g,start_s=b.l,end_s=b.h,base_W=base,stage_W=b.mu,T_s=p.T if p else None,PH_W=p.PH if p else None,PL_W=p.PL if p else None,D=p.D if p else None,phi_s=p.phi if p else None,outer_T=period,typical_width_s=width)
  def make(rules):
   def func(t):
    z=base*t
    for l,h,F in rules:
     z=z+overlap(t,F,l,h)-base*np.clip(t-l,0,h-l)
    if x.isB and period:
     l,h,F=rules[-1];w=min(width,period);next_l=l+period
     while next_l<x.end:next_l+=period
     u=np.maximum(0,t-next_l)
     z=z+np.floor(u/period)*(F(l+w)-F(l)-base*w)
     y=np.minimum(u%period,w);z=z+F(l+y)-F(l)-base*y
    return z
   return func
  why='组界可见' if not x.isB else ('外间距顺推' if period else '外间隔不足，后段退回主体')
  put(label,make(rules),count,why,extra=dict(base_W=base,episode_count=len(blocks),outer_s=period))
def edge_test(x,r,add):
 hd,tl=sections(x,r)
 for label,sides in [('head',[hd]),('tail',[tl]),('both',[hd,tl])]:
  tt=sum(b[0] for b in sides);ee=sum(b[1] for b in sides)
  ref=avg(x.J[-1]-ee,x.sec-tt)
  for name,l,h in [('all',0,x.end),('first900',0,min(x.end,900)),('tail900',900*np.floor(x.end/900),x.end),('end60',max(0,x.end-60),x.end)]:
   w,e=x.sums(l,h);time=en=0.
   for a,b,left,right in sides:
    lo,hi=np.maximum(left,l),np.minimum(right,h)
    use=hi>lo
    du,j=x.sums(lo[use],hi[use]);time+=du.sum();en+=j.sum()
   err=time*ref-en
   add('edges',omit=label,scope=name,start_s=l,end_s=h,valid_s=w,overlap_s=time,observed_kWh=e/3.6e6,replacement_W=ref,error_kWh=err/3.6e6,bias_W=avg(err,w))
def arrangement(x,lab,origin):
 cut=x.end/2 if lab=='B' else 0
 def make(scale):
  l=np.arange(origin,x.end,scale,dtype=float);h=np.minimum(l+scale,x.end)
  w,e=x.sums(l,h)
  return NS(l=l,h=h,w=w,e=e,actual=np.divide(e,w,out=np.full_like(w,np.nan),where=w>1e-8),after=l>=cut,cross=(l<cut)&(h>cut),tail=h-l<scale-1e-6,scale=scale)
 m,g=make(60),make(900)
 for a in [m,g]:a.sel={}
 for rate in [.95,.99]:
  use=m.after&~m.tail&(m.w>=60*rate-EPS)
  gg=np.pad(use,(0,len(g.l)*15-len(use))).reshape(-1,15).all(axis=1)&g.after&~g.tail
  name='shift30' if origin else ('common' if rate==.95 else 'cov99')
  if origin and rate==.99:continue
  m.sel[name]=np.repeat(gg,15)[:len(m.l)];g.sel[name]=gg
  if rate==.95 and not origin:
   m.sel['native']=use;g.sel['native']=g.after&~g.tail&(g.w>=900*rate-EPS)
   for a in [m,g]:a.sel['tail']=a.after&a.tail&(a.w>1e-7)
 return m,g
def metrics(y,z,w):
 d=y-z
 return dict(error_mae_W=np.dot(abs(d),w)/sum(w),peak_bias_W=max(y)-max(z),swing_error_W=np.ptp(y)-np.ptp(z),energy_bias_kWh=np.dot(d,w)/3.6e6,abs_bin_kWh=np.dot(abs(d),w)/3.6e6)
def period_diag(x,r,q,lab,model):
 if not model.p:return {}
 c=best(q);p=model.p
 if not c:return {}
 # A: chain. B: longest uninterrupted same-rule chain with both endpoints in scoring half.
 pieces=[]
 for chain in q.runs:
  use=np.where(x.e[chain.u]>=(x.end/2 if lab=='B' else 0))[0]
  if len(use)>=3:pieces.append((chain,use))
 if not pieces:return {}
 c,ids=max(pieces,key=lambda pair:len(pair[1]))
 high=x.e[c.z[ids]]
 dev=(high-p.phi+p.T/2)%p.T-p.T/2
 return dict(period_error_s=p.T-np.median(c.T[ids]),duty_error=p.D-np.median(c.D[ids]),phase_drift_s=(high[-1]-high[0])-(len(ids)-1)*p.T,phase_med_abs_s=np.median(abs(dev)))
def heldout(x,m,add):
 import copy
 t=copy.copy(x)
 t.ok=x.ok&(x.e[:-1]>=x.test_start)
 t.v=x.w*t.ok;t.V=prefix(t.v);t.J=prefix(t.v*t.p);t.sec=t.V[-1];t.block=np.cumsum(~t.ok)
 t.g0,t.g1=segments(~t.ok)
 for a,b in zip(*t.mask()):add("heldout_mask",start_s=a,end_s=b)
 lo=t.ok&(t.p<m.th);a,b=segments(lo)
 keep=t.e[b]-t.e[a]>=m.floor-1e-8
 high=t.ok&(t.p>=(2240 if x.s else .9*m.base))
 label=NS(i=a[keep],j=b[keep],floor=m.floor,high=high)
 # No end exclusion based on the held-out horizon.
 t.isB=True
 return t,packs(t,label)
def compare(x,r,q,b,m,v,add):
 edge_test(x,r,add)
 alt=getlow(x,'local70');aq=packs(x,alt)
 for lab,fitx,fr,fp in [('A',x,r,q),('B',b,m,v)]:
  models=fit(fitx,fr,fp,add)
  if lab=='B':
   add('cutoffs',cut_s=x.end/2,fit_end_s=b.end,score_start_s=x.test_start,threshold_W=m.th,min_s=m.floor)
   x,q=heldout(x,m,add)
  # B parameters already locked. Only support and scoring receive full observation.
  for origin in (0,30):
   windows=arrangement(x,lab,origin)
   for g in windows:
    scale=g.scale;denom=x.end/(2 if lab=='B' else 1)
    for scenario,k in g.sel.items():
     add('coverage',protocol=lab,scale_s=scale,origin_s=origin,scenario=scenario,n_bins=sum(k),valid_s=g.w[k].sum(),coverage=g.w[k].sum()/denom,tail_n=sum(g.tail&g.after),cross_n=sum(g.cross),reason='无合格箱' if not sum(k) else '单箱' if sum(k)==1 else '多箱')
    for i in range(len(g.l)):
     if not (g.after[i] or g.cross[i]):continue
     add('observed',protocol=lab,origin_s=origin,scale_s=scale,start_s=g.l[i],end_s=g.h[i],valid_s=g.w[i],cross=g.cross[i],tail=g.tail[i],actual_W=g.actual[i],used='|'.join(k for k,v0 in g.sel.items() if v0[i]))
   base={}
   for name,z in models.items():
    sim=name=='M3'
    if origin and name.startswith('phase'):continue
    extra=period_diag(x,r,q if z.rule=='main' else aq,lab,z) if not sim and not (lab=='B' and z.rule=='local70') else {}
    if sim:
     _,p,c,seed=z.F
     Fs=[exposed(x,drawn(c,p,seed+k,x.end)[0]) for k in range(20)]
    else:Fs=[exposed(x,z.F)]
    for g in windows:
     scale=g.scale
     ys=np.array([np.divide(E(g.h)-E(g.l),g.w,out=np.full_like(g.w,np.nan),where=g.w>1e-7) for E in Fs]);y=ys.mean(axis=0)
     for scenario,k in g.sel.items():
      key=x.key+'-'+lab+'-'+scenario+'-'+str(scale)
      if not k.any():continue
      val=metrics(y[k],g.actual[k],g.w[k]);mae=val['error_mae_W']
      if name=='M0':base[key]=mae
      shared=dict(protocol=lab,method=name,scale_s=scale,support_id=key,scenario=scenario,n_bins=sum(k),valid_s=g.w[k].sum(),coverage=g.w[k].sum()/denom,baseline='M0',complexity=z.count,feasible=True,reason=z.why,evidence='windows.csv')
      add('scores',**shared,**val,improvement_W=base[key]-mae,**extra)
      if sim and scenario in ['common','native']:
       for j,yy in enumerate(ys):
        stats=metrics(yy[k],g.actual[k],g.w[k])
        add('sim_scores',**shared,seed=seed+j,**stats,improvement_W=base[key]-stats['error_mae_W'])
     for i in np.where(g.after&(g.w>1e-7))[0]:
      uses='|'.join(k for k,v0 in g.sel.items() if v0[i])
      if not uses and not g.tail[i]:continue
      key=x.key+'-'+lab+'-'+('shift30' if origin else 'common' if g.sel['common'][i] else 'tail' if g.tail[i] else 'native')+'-'+str(scale)
      add('windows',support_id=key,scale_s=scale,origin_s=origin,bin_start_s=g.l[i],bin_end_s=g.h[i],valid_s=g.w[i],tail=g.tail[i],method=name,protocol=lab,param_id=z.id,seed='mean20' if sim else None,actual_W=g.actual[i],reconstructed_W=y[i],actual_kWh=g.e[i]/3.6e6,reconstructed_kWh=y[i]*g.w[i]/3.6e6,scored=uses,reason='single' if len(g.l)==1 else '',evidence='observed.csv')
      if sim and not origin:
       for j,yy in enumerate(ys):add('sim_windows',support_id=key,start_s=g.l[i],seed=seed+j,reconstructed_W=yy[i])
