from traces import *
from scipy.signal import find_peaks,periodogram,detrend
def spectrum(y,d,t=None):
 good=np.isfinite(y);l,h=segments(good)
 if not len(l) or max(h-l)<15:return dict(reason='连续样本不足')
 k=np.argmax(h-l);a,b=l[k],h[k]
 z=y[a:b];out=dict(first_s=a*d,last_s=b*d,n_grid=len(z),grid_s=d,shortest_s=d*4,longest_s=len(z)*d/3)
 if np.ptp(z)<1e-6:return dict(**out,reason='恒定')
 z=detrend(z);f,v=periodogram(z,fs=1/d,window='hann')
 fft=np.fft.rfft(z,n=2*len(z));ac=np.fft.irfft(fft*fft.conj())[:len(z)];ac/=ac[0]
 p=find_peaks(ac)[0];p=p[(p>=4)&(p<=len(z)//3)]
 use=(f>=3/(len(z)*d))&(f<=.25/d)
 if use.any():
  ix=np.argmax(v*use);out.update(peak_period_s=1/f[ix],peak_share=v[ix]/v.sum())
 if len(p):
  lag=p[np.argmax(ac[p])];out.update(ac_lag_s=lag*d,ac_peak=ac[lag])
 if t:
  for scale,n in zip([.5,1,2],['half','base','double']):
   j=int(round(t*scale/d))
   if 2<=j<=len(z)//3:out['acf_'+n]=ac[j]
 return out
def level(x,a,b):
 u=x.V[b]-x.V[a];return (x.J[b]-x.J[a])/u
def stats(x,l,h,r):
 w=x.part(l,h);pos=w>0
 out={}
 for name,mask in [('low',r.low),('high',r.high),('trans',~(r.low|r.high)),('not_low',~r.low),('not_high',~r.high)]:
  b=pos&mask
  if not b.any():out[name+'_s']=0;continue
  t=w[b];mid=.5*(np.maximum(x.e[:-1][b],l)+np.minimum(x.e[1:][b],h));y=x.p[b]+x.slope[b]*(mid-x.mid[b]);q=wq(y,t,[.05,.5,.95])
  for j,val in zip(['s','W','p05','median','p95','min','max','kWh'],[t.sum(),np.average(y,weights=t),*q,y.min(),y.max(),np.dot(t,y)/3.6e6]):out[name+'_'+j]=val
 sec,eng=x.sums(l,h);out.update(actual_W=avg(eng,sec),gap_s=h-l-sec,valid_s=sec,kWh=eng/3.6e6)
 for name,states in [('three',['low','trans','high']),('up',['low','not_low']),('down',['high','not_high'])]:
  out[name+'_J_error']=sum(out.get(k+'_W',0)*out[k+'_s'] for k in states)-eng
 if 'high_W' in out and 'low_W' in out:
  out['naive_W']=avg(out['high_W']*(sec-out['low_s'])+out['low_W']*out['low_s'],sec)
  out['D_up']=1-out['low_s']/sec;out['D_down']=out['high_s']/sec
 return out

def groups(x,p,limit,add):
 outer=[]
 for k,(a,b) in enumerate(zip(*bounds(p.groups))):
  l,h=p.s[a],p.e[b-1];w,e=x.sums(l,h)
  gaps=np.diff(x.block[p.a[a:b]])>0
  intervals=np.diff(p.s[a:b]);strict=intervals[~gaps]
  ok=p.pairs[a:b-1]
  if b-a>=2:outer.append(l)
  add('groups',limit_s=limit,group_id=k,start_s=l,end_s=h,n=b-a,isolated=b-a==1,censored=sum(p.c[a:b]),gapped=sum(gaps),valid_s=w,gap_s=h-l-w,mean_W=e/w,median_gap_s=np.median(intervals) if len(intervals) else None,continuous_median_s=np.median(strict) if len(strict) else None,median_width_s=np.median(p.e[a:b]-p.s[a:b]),strict_n=sum(ok),strict_median_s=np.median(intervals[ok]) if sum(ok) else None)
 add('outer',limit_s=limit,groups=len(set(p.groups)),dense=len(outer),starts_s='|'.join('%0.6f'%v for v in outer),intervals_s='|'.join('%0.6f'%v for v in np.diff(outer)),median_s=np.median(np.diff(outer)) if len(outer)>1 else None,triage=len(outer)>=4)
def measures(x,r,p,add,primary):
 a,b=r.i,r.j
 dur=x.e[b]-x.e[a];power=level(x,a,b)
 c=best(p);s=shape(x,p)
 depth=np.zeros_like(x.p)
 k=prefix(np.bincount(a,minlength=len(x.p)+1)-np.bincount(b,minlength=len(x.p)+1))[1:-1]>0
 plate=r.base if isinstance(r.base,np.ndarray) else np.full_like(x.p,r.base)
 # Fixed and half-median rules use local P90 for depth as well.
 if r.rule in ('main','relative'):
  for i,j in zip(*bounds(np.floor(x.mid/max(120,10*x.dt)))):
   plate[i:j]=wq(x.p[i:j],x.v[i:j],.9)
 depth[k]=np.maximum(0,plate[k]-x.p[k])
 loss=prefix(depth*x.v)
 q=dict(rule=r.rule,minimum_s=r.floor,count=len(a),short_n=sum(dur<5),above1400=sum(np.minimum.reduceat(np.r_[x.p,0],np.ravel(np.column_stack((a,b))))[::2]>1400) if len(a) else 0,
   freq_per_h=len(a)*3600/x.sec,duration_s=dur.sum(),share=dur.sum()/x.sec,median_depth_W=np.median((loss[b]-loss[a])/dur) if len(a) else None,loss_kWh=loss[-1]/3.6e6,T_s=np.median(c.T) if c else None,D=np.median(c.D) if c else None,**s)
 for scale in (60,900):
  q['max_loss_%d_W'%scale]=np.diff(np.interp(np.arange(0,x.end+scale,scale),x.e,loss)).max()/scale
 # Sensitivity: merge only sequences of deep runs separated solely by an invalid interval.
 aa,bb=r.a,r.b
 if len(aa):
  bridge=(x.e[aa[1:]]-x.e[bb[:-1]]<=.5+EPS)&(x.V[aa[1:]]==x.V[bb[:-1]])
  cut=np.r_[0,np.flatnonzero(~bridge)+1,len(aa)]
  seconds=x.V[bb[cut[1:]-1]]-x.V[aa[cut[:-1]]];good=seconds>=r.floor-1e-8
  q.update(bridge_n=bridge.sum(),merged_n=good.sum(),merged_valid_s=sum(seconds[good]),longest_s=max(dur,default=0),merged_longest_s=max(seconds[good],default=0),all_low_s=sum(x.v[r.low]),merged_all_s=seconds.sum())
  # Log each merged component. No interruption is converted into valid time.
  if primary:
   for i,j in zip(cut[:-1],cut[1:]):
    if j-i<2:continue
    u,v=aa[i],bb[j-1]
    add('bridges',start_s=x.e[u],end_s=x.e[v],fragments=j-i,valid_s=x.V[v]-x.V[u],gap_s=x.e[v]-x.e[u]-(x.V[v]-x.V[u]),energy_kWh=(x.J[v]-x.J[u])/3.6e6)
 add('detection',**q)
 if not primary:
  if r.rule=='local70':
   for m,n in zip(a,b):
    add('local_dips',start_s=x.e[m],end_s=x.e[n],mean_W=level(x,m,n),truncated=m==0 or n==len(x.p) or not x.ok[m-1] or not x.ok[n],minimum_W=x.p[m:n].min(),loss_kWh=(loss[n]-loss[m])/3.6e6)
  return
 for m,n in zip(a,b):
  add('dips',start_s=x.e[m],end_s=x.e[n],duration_s=x.e[n]-x.e[m],mean_W=level(x,m,n),threshold_W=r.th,truncated=m==0 or n==len(x.p) or not x.ok[m-1] or not x.ok[n],block=x.block[m],loss_kWh=(loss[n]-loss[m])/3.6e6)
def diagnose(x,r,q,add):
 cut='B' if x.isB else 'A'
 sel=best(q);diag=shape(x,q)
 add('shape',protocol=cut,span_s=x.end,mean_W=x.mu,valid_s=x.sec,p05=x.q[0],median=x.q[1],p95=x.q[2],**diag)
 for i,c in enumerate(q.chains):
  P=param(x,c);n=len(c.T);half=n//2
  add('chains',protocol=cut,stage_id=c.gid,chain=i,start_s=c.lo,end_s=c.hi,n=n,T_s=P.T,D=P.D,phi_s=P.phi,PH_W=P.PH,PL_W=P.PL,iqr_T=quantile_iqr(c.T),iqr_D=quantile_iqr(c.D),iqr_amp=quantile_iqr(c.amp),T_pre=np.median(c.T[:half]),T_post=np.median(c.T[half:]),D_pre=np.median(c.D[:half]),D_post=np.median(c.D[half:]),end_drift_s=c.hi-c.lo-n*P.T,selected=c is sel)
 if x.isB:return
 for row in x.channels:add('channels',**row)
 for i,(l,h) in enumerate(zip(*x.mask())):add('support',block=i,start_s=l,end_s=h)
 for rule in (['main','relative'] if x.s else ['main'])+['local70','local60','hysteresis']:
  z=r if rule=='main' else getlow(x,rule)
  measures(x,z,q if z is r else packs(x,z),add,z is r)
 for l in ([60,120,180] if x.s else [max(600,10*x.dt)]):groups(x,packs(x,r,l),l,add)
 for j,(l,h) in enumerate(zip(*bounds(q.groups))):
  left,right=q.s[l],q.e[h-1];w,e=x.sums(left,right);cs=[v for v in q.runs if v.gid==j]
  add('stages',stage_id=j,parent_stage='run',level='cluster',start_s=left,end_s=right,valid_s=w,method='onset',waveform='孤立' if h-l==1 else '密集',amplitude_W=np.median(combine(cs).amp) if cs else None,event_count=h-l,complete_cycles=sum(len(v.T) for v in cs),diagnostic='gap' if right-left-w>EPS else 'continuous',stability='有链' if any(len(v.T)>=3 for v in cs) else '不足',phase_reset='按组假设，实际未知',alternative='切换/等待/缺测',limits='时点不证明活动',evidence='groups.csv')
 if not len(q.s):add('stages',stage_id='none',level='run',start_s=0,end_s=x.end,valid_s=x.sec,waveform=diag['shape'],event_count=0,complete_cycles=0,limits='无主体合格谷',evidence='shape.csv')
 for i,(a,b) in enumerate(zip(q.a,q.b)):
  pair=i<len(q.a)-1 and q.groups[i+1]==q.groups[i]
  z=q.a[i+1] if pair else b;ok=pair and q.pairs[i]
  w=x.V[z]-x.V[a];delta=x.e[z]-x.e[a];L=x.e[b]-x.e[a];H=w-L
  tr=x.v[a:z][~(r.high[a:z]|r.low[a:z])].sum()
  add('cycles',stage_id=q.groups[i],level='inner',cycle_id=i,rule='main',anchor_type='low',start_s=x.e[a],end_s=x.e[z],complete=ok,gap_s=delta-w,valid_s=w,censored=q.c[i] or (pair and q.c[i+1]),tH_s=H,tL_s=L,transition_s=tr,unknown_s=0,PH_W=avg(x.J[z]-x.J[b],H),PL_W=level(x,a,b),period_s=delta if ok else None,duty=H/delta if ok else None,energy_kWh=(x.J[z]-x.J[a])/3.6e6,reason='完整' if ok else ('截断或缺口或分辨率或无高态' if pair else '组尾未配对'),evidence='dips.csv',raw_delta_s=delta if pair else None,phi_s=x.e[b] if ok else None)
 d=.5 if x.s else x.dt;grid=x.grid(d)
 add('spectrum',scope='full',**spectrum(grid,d,np.median(sel.T) if sel else None))
 if sel:
  add('spectrum',scope='chain',offset_s=int(np.ceil(sel.lo/d))*d,**spectrum(grid[int(np.ceil(sel.lo/d)):int(sel.hi/d)],d,np.median(sel.T)))
 for label,l,h in [('full',0,x.end),('pre',0,x.end/2),('post',x.end/2,x.end)]:
  add('states',scope=label,start_s=l,end_s=h,**stats(x,l,h,r))
 if x.key=='N10742981':
  use=(q.s>=1190)&(q.e<=1390);s=q.s[use];ends=q.e[use]
  for label,l,h in [('local',1190,1390),('nine',s[0],s[-1]),('bins',1200,1380)]:
   add('states',scope=label,start_s=l,end_s=h,**stats(x,l,h,r))
  for i,(a,b) in enumerate(zip(*bounds(q.groups))):
   if b-a>=2:add('states',scope='group%d'%i,start_s=q.s[a],end_s=q.e[b-1],**stats(x,q.s[a],q.e[b-1],r))
  for i,y in enumerate(grid):add('zoom',t_s=d*i,W=y,bin_s=d)
  
 for scale in (1 if x.s else d,60,900):
  y=x.grid(scale);y=y[np.isfinite(y)]
  if len(y):add('resolution',scale_s=scale,complete=len(y),minimum_W=y.min(),maximum_W=y.max(),swing_W=np.ptp(y),q95_q05=np.ptp(np.quantile(y,[.05,.95])),below=sum(y<r.th))
