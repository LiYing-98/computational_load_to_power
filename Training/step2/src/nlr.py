"""Step2. Raw synchronized-support integration. All clocks expressed relative to the latest start."""
from common import *
import re,itertools,sys
C=L/'.runtime/nlr'
def mean(x,w):
 return float(np.dot(x,w)/w.sum()) if w.sum()>0 else np.nan
def quant(x,w,p=(.05,.5,.95)):
 i=np.argsort(x);s=w[i].cumsum()
 return x[i[np.searchsorted(s,s[-1]*np.array(p))]]
def groups(k):
 cut=np.r_[0,1+np.flatnonzero(k[1:]!=k[:-1]),len(k)]
 return cut[:-1],cut[1:]
def rolling_candidates(values,good):
 if len(values)<90 or good.mean()<.9:return {}
 v=np.where(good,values,0.);w=good.astype(float)
 def calc(x):
  y=np.where(good,x-np.mean(x[good]),0.)
  f=np.fft.rfft(y,n=2*len(y));r=np.fft.irfft(f*f.conj())[:len(y)]
  return r/r[0] if r[0]>0 else r*0
 a=calc(v)
 mu=np.convolve(v,np.ones(61),'same')/np.maximum(1,np.convolve(w,np.ones(61),'same'))
 b=calc(v-mu)
 peak=np.flatnonzero((a[1:-1]>a[:-2])&(a[1:-1]>a[2:]))+1
 peak=peak[(peak>=3)&(peak<=len(a)//4)]
 if not len(peak):return {}
 d=peak[np.argmax(a[peak])]
 def cor(part,mask):
  k=mask[:-d]&mask[d:]
  return np.corrcoef(part[:-d][k],part[d:][k])[0,1] if k.sum()>3 else np.nan
 h=len(v)//2
 return dict(candidate_s=d,acf=a[d],double_acf=a[d*2],detrend_acf=b[d],first_half_r=cor(v[:h],good[:h]),last_half_r=cor(v[h:],good[h:]),paired_bins=np.sum(good[d:]&good[:-d]))
def dojob(tables,idx,old,runmeta):
 job=idx.job_id.iloc[0];run='N'+str(job);n=int(idx.node_count.iloc[0]);ll=idx.workload.iloc[0].startswith('llama')
 cfg=runmeta.config_id;task='LoRA' if ll else 'SD'
 lo=idx.t0_us.max();hi=idx.t1_us.min();T=(hi-lo)/1e6
 assert n==idx.host_id.nunique() and len(idx)==2*n and T>900
 info=dict(run_id=run,config_id=cfg,task=task,n=n)
 def add(name,**row):tables[name].append({**info,**row})
 streams={};knots=[np.array([0,T,.1*T,.2*T,.8*T,.9*T,900.]),np.arange(0,T,1.)]
 for a in idx.itertuples():
  file=C/(a.cache_id+'.npz');assert sha(file)==a.array_sha256
  with np.load(file,allow_pickle=False) as z:tu=z['t'];x=z['v'][:,:4]
  assert len(tu)==a.rows and np.all(np.diff(tu)>0) and np.isfinite(x).all()
  t=(tu-lo)/1e6;dt=np.diff(tu);ratio=dt/np.median(dt)
  gpu=a.channel=='nvml'
  ok=((x[:-1]>=0)&(x[1:]>=0)).all(1) if gpu else (np.diff(x[:,[0,2]],axis=0)>=0).all(1)
  streams[a.host_id,gpu]=(t,x,ratio,ok,dt,a)
  knots.append(t[(t>0)&(t<T)])
  add('channels',channel_id=a.cache_id,node_id=a.host_id,original_file_sha256=a.file_hash,raw_ref=a.member_path,cache_sha256=a.array_sha256,scope='4 GPU' if gpu else 'RAPL 0+2 proxy',sensor_read_ns=a.sensor_read_ns_median,raw_unit='mW' if gpu else 'uJ',channel=a.channel,interval_s=np.median(dt)/1e6,max_gap_s=dt.max()/1e6,excess_intervals=int((ratio>3).sum()),invalid_count=int((~ok).sum()),raw_rows=a.rows,left_cut_s=-t[0],right_cut_s=t[-1]-T,unchanged=a.unchanged_ratio,clock='local us, offset unknown',refresh='未知',sharing='未知',topology_verified=False)
 edges=np.unique(np.concatenate(knots));t=edges[:-1];dt=np.diff(edges);mid=t+dt*.5
 G=np.zeros_like(t);CPU=G.copy();left=G.copy();legacy=G.copy()
 slow=np.zeros(len(t),dtype='int16')
 g3=np.ones_like(t,dtype=bool);v3=g3.copy();v2=g3.copy()
 nodes={};top=np.zeros(len(t))
 for (host,gpu),(ts,x,ratio,ok,du,a) in streams.items():
  i=np.searchsorted(ts,t,side='right')-1
  eligible=ok[i]&(ratio[i]<=3)
  v3&=eligible;v2&=ok[i]&(ratio[i]<=2)
  if gpu:
   g3&=eligible
   factor=(mid-ts[i])/(ts[i+1]-ts[i])
   y=x*.001;node=np.zeros_like(G)
   for j in range(4):
    z=y[i,j]+(y[i+1,j]-y[i,j])*factor
    node+=z;slow+=z<350.
   G+=node;top+=np.interp(t,ts,y.sum(1))
   left+=y.sum(1)[i];legacy+=((y[1:].sum(1)+y[:-1].sum(1))*.5)[i]
   native=(y[1:]+y[:-1])/2
  else:
   native=np.diff(x[:,[0,2]],axis=0)/du[:,None]
   node=native.sum(1)[i];CPU+=node
  nodes[host,gpu]=node
  for j in range(native.shape[1]):
   u=np.maximum(0,ts[:-1]);v=np.minimum(T,ts[1:]);w=np.maximum(v-u,0)*ok*(ratio<=3)
   p=native[:,j]
   if gpu:p=np.interp((u+v)/2,ts,y[:,j])
   add('devices',node_id=host,channel_id=a.cache_id,device=('GPU'+str(j) if gpu else 'top'+str(j*2)),valid_s=w.sum(),native_W=mean(p,w),native_kWh=np.dot(w,p)/3.6e6,peak_interval_W=np.max(p[w>0]))
 G/=n;CPU/=n;left/=n;legacy/=n
 w=dt*v3;sec=w.sum();m=mean(G,w);c=mean(CPU,w)
 assert sec>=.95*T and abs(mean(legacy,w)-old.mean_W)<1e-5
 bg,eg=groups(v3)
 for j,(a,b) in enumerate(zip(bg,eg)):
  add('mask',mask_id=run+'-3',block=j,valid=bool(v3[a]),start_s=t[a],end_s=edges[b],seconds=edges[b]-t[a])
 add('audit',streams=len(idx),host_count=n,origin_local=pd.Timestamp(lo,unit='us'),spread_left_s=(lo-idx.t0_us.min())/1e6,spread_right_s=(idx.t1_us.max()-hi)/1e6,span_s=T,valid_s=sec,gap_s=T-sec,gaps=int(sum(~v3[bg])),old_W=old.mean_W,replicated_W=mean(legacy,w),linear_W=m,linear_minus_old_W=m-old.mean_W,left_W=mean(left,w),gpu_only_W=mean(G,dt*g3),old_cpu_W=old.cpu_proxy_W,proxy_W=c,mean_card_W=m/4,peak_concurrent_node_mean_W=top[v3].max()/n,peak_location_s=t[np.argmax(np.where(v3,top,-1))],nodes_seen=idx.host_id.nunique(),intervals=len(dt))
 for k,mask in [(2,v2),(3,v3)]:
  q=dt*mask
  for threshold in [.95,.99]:
   add('sensitivity',gap_factor=k,required=threshold,valid_s=q.sum(),coverage=q.sum()/T,eligible=q.sum()>=T*threshold,mean_W=mean(G,q),CPU_proxy_W=mean(CPU,q))
 loc=np.where(mid<.1*T,0,np.where(mid<.9*T,1,2))
 widths=[('full',0,T),('inner80',.1*T,.9*T),('inner60',.2*T,.8*T),('first900',0,900.)]
 for host in sorted(idx.host_id.unique()):
  for position,mask in [('full',v3),('early',loc==0),('middle',loc==1),('late',loc==2)]:
   q=w*mask;h=nodes[host,False];g=nodes[host,True]
   add('nodes',host_id=host,position=position,mask_id=run+'-3',valid_s=q.sum(),proxy_W=mean(h,q),G4_W=mean(g,q),proxy_kWh=np.dot(h,q)/3.6e6,G4_kWh=np.dot(g,q)/3.6e6,peak_same_node_W=np.max(g[q>0]),node_id_scope='源标识，非独占证明')
 nodes.clear()
 q05,median,q95=quant(G,w)
 # Each layer separately partitions the valid support. Split at every gap.
 rules={'relative':(np.digitize(G,[.5*median,.9*median]),['deep','transition','high'],.5*median),
        'fixed':(np.digitize(G,[1400,2240]),['deep','transition','high'],1400.),
        'position':(loc,['early','middle','late'],None)}
 pred={'whole':np.full_like(G,m)}
 counts={'whole':1}
 for rule,(k,names,threshold) in rules.items():
  layer='position' if rule=='position' else 'power'
  labels=np.where(v3,k,-1);start,end=groups(labels)
  valid=labels[start]>=0
  begin=start[valid];stop=end[valid];kind=labels[begin]
  dur=edges[stop]-edges[begin]
  e=np.add.reduceat(G*w,start)[valid];cpu_e=np.add.reduceat(CPU*w,start)[valid]
  lows=np.add.reduceat(w*(slow==4*n),start)[valid];shares=np.add.reduceat(w*slow/(4*n),start)[valid]
  assert abs(dur.sum()-sec)<1e-6 and abs(e.sum()/sec-m)<1e-6
  significant=np.zeros_like(k,dtype=bool)
  ivals=np.r_[0,(~valid).cumsum()][np.flatnonzero(valid)]
  last=None
  for j,(a,b,z) in enumerate(zip(begin,stop,kind)):
   leftcut=a==0 or not v3[a-1];rightcut=b==len(dt) or not v3[b]
   label=names[z];start_s=t[a];end_s=edges[b];d=dur[j];power=e[j]/d
   # Preserve all connected runs, including transients.
   if d>0:
    add('intervals',window_id=run+'-full',layer=layer,rule_id=rule,interval_id=f'{run}-{rule}-{j}',label=label,start_s=start_s,end_s=end_s,valid_s=d,energy_kWh=e[j]/3.6e6,mean_W=power,left_censored=leftcut,right_censored=rightcut,evidence_level='候选',CPU_W=cpu_e[j]/d)
   if z==0 and rule!='position':
    if d>=5:significant[a:b]=True
    prev=last is not None and ivals[last]==ivals[j]
    bounds=[0.,T*.1,T*.9,T];pieces=[max(0,min(end_s,s2)-max(start_s,s1)) for s1,s2 in zip(bounds,bounds[1:])]
    add('dips',window_id=run+'-full',dip_id=f'{run}-{rule}-{j}',rule_id=rule,threshold_W=threshold,start_s=start_s,end_s=end_s,duration_s=d,relative_start=start_s/T,position=['early','middle','late'][loc[a]],early_s=pieces[0],middle_s=pieces[1],late_s=pieces[2],depth_W=threshold-power,mean_W=power,energy_kWh=e[j]/3.6e6,start_gap_s=start_s-t[begin[last]] if prev else None,gap_after_previous_s=start_s-edges[stop[last]] if prev else None,censored=leftcut or rightcut,interval_censored=not prev,all_cards_lt350_s=lows[j],card_time_lt350_share=shares[j]/d,synchronized_devices='跨机条件对齐',evidence_path='nlr/channels.csv')
    last=j
  if rule=='fixed':
   # Only retain deep plateaus at least five seconds long and position means otherwise.
   key=np.where(significant,3,loc)
   assert key.max()<=3
   pred['dips']=np.array([mean(G,w*(key==z)) if np.any(w*(key==z)>0) else 0 for z in range(4)])[key]
   counts['dips']=int(np.sum(np.diff(key)!=0)+1)
  if rule=='position':
   pred['position']=np.array([mean(G,w*(loc==z)) for z in range(3)])[loc];counts['position']=3
  for win,a,b in widths:
   if win!='full' and rule=='position':continue
   window=run+'-'+win
   base=(mid>=a)&(mid<b)&v3
   q=dt*base;total=q.sum();joules=np.dot(q,G)
   if rule=='relative':
    qlo,qmed,qhi=quant(G,q) if win!='full' else (q05,median,q95)
    add('jobs',window_id=window,window_kind=win,start_s=a,end_s=b,span_s=b-a,valid_s=total,coverage=total/(b-a),missing_s=b-a-total,mask_id=run+'-3',eligible=total>=.95*(b-a),mean_W=joules/total,p05_W=qlo,p50_W=qmed,p95_W=qhi,proxy_W=mean(CPU,q),node_kWh=joules/3.6e6,group_kWh=n*joules/3.6e6,group_W=n*joules/total,per_card_W=joules/total/4,local_time_basis='latest common start')
   for z,label in enumerate(names):
    iz=(kind==z)&(edges[stop]>a)&(t[begin]<b)
    lengths=np.minimum(b,edges[stop[iz]])-np.maximum(a,t[begin[iz]])
    iv=ivals[iz];sp=np.diff(np.maximum(a,t[begin[iz]]))[np.diff(iv)==0]
    sel=base&(k==z);weight=dt[sel];value=G[sel];energy=np.dot(weight,value);seconds=weight.sum()
    if seconds>0 and win=='full':p=quant(value,weight)
    else:p=[None]*3
    add('states',window_id=window,window_kind=win,layer=layer,rule_id=rule,label=label,count=len(lengths),valid_s=seconds,window_s=total,time_share=seconds/total,mean_W=energy/seconds if seconds else None,p05_W=p[0],p50_W=p[1],p95_W=p[2],energy_kWh=energy/3.6e6,energy_share=energy/joules,longest_s=max(lengths,default=None),median_duration_s=np.median(lengths) if len(lengths) else None,median_start_gap_s=np.median(sp) if len(sp) else None,mean_contribution_W=energy/total,CPU_proxy_W=mean(CPU[sel],weight),all_cards_low_s=weight[slow[sel]==4*n].sum(),threshold_W=threshold,evidence_path='nlr/mask.csv')
 assert all(abs(mean(v,w)-m)<1e-6 for v in pred.values())
 curve(tables,info,T,edges,G,w,CPU,pred,counts,slow)

def curve(tables,info,T,edges,G,w,CPU,pred,counts,slow):
 run=info['run_id'];mask=run+'-3';n=info['n']
 def add(k,**d):tables[k].append({**info,**d})
 sec=w.sum();total=np.dot(G,w)
 # All second / minute boundaries are present among knots, including the partial tail.
 grid=np.r_[np.arange(0,T,1.),T]
 i=np.searchsorted(edges,grid[:-1])
 s=np.add.reduceat(w,i)
 def reduce(x):return np.add.reduceat(w*x,i)
 e=reduce(G);c=reduce(CPU);sim=reduce(slow==n*4)
 d={k:reduce(v) for k,v in pred.items()}
 full=(np.diff(grid)>=1-1e-9)&(s>=.95-1e-9)
 val=e/np.maximum(s,1e-10)
 one=val[full]
 add('rhythm',**rolling_candidates(val[:-1],full[:-1]),good_1s=len(one),mean_W=mean(one,s[full]),sd_W=np.sqrt(mean((one-mean(one,s[full]))**2,s[full])),retained_s=s[full].sum(),retained_share=s[full].sum()/T,all_low_s=sim.sum(),min_second_W=one.min(),peak_second_W=one.max(),mean_ratio=one.max()/mean(one,s[full]))
 if run=='N10742795':
  for j in range(600,630):add('seconds',start_s=j,valid_s=s[j],mean_W=val[j] if s[j]>0 else None,eligible=full[j],proxy_W=c[j]/s[j] if s[j]>0 else None)
 for origin in (0,30):
  support={}
  for bs in (60,900):
   starts=np.arange(origin,T,bs,dtype=np.int64);end=np.minimum(starts+bs,T)
   def red(x):return np.add.reduceat(x,starts)
   duration=red(s);raw=red(e);cpu=red(c);low=red(sim)
   tails=end-starts<bs-1e-9;ok=(~tails)&(duration>=bs*.95-1e-7)
   support[bs]=(starts,end,duration,raw,ok,tails)
   if bs==60:
    minute=ok;minute_s=duration;minute_e=raw
    matched=np.zeros_like(minute)
   else:
    for h in np.where(ok)[0]:
     slic=slice(h*15,h*15+15)
     assert abs(np.sum(minute_s[slic])-duration[h])<1e-6 and abs(np.sum(minute_e[slic])-raw[h])<1e-4
     if np.all(minute[slic]):matched[slic]=True
    jointly=np.array([matched[h*15] for h in range(len(starts))])
    assert sum(matched)==15*sum(jointly)
  for bs,common in [(60,matched),(900,jointly)]:
   starts,end,duration,raw,ok,tails=support[bs]
   actual=raw/np.where(duration>0,duration,np.nan)
   allsum=sum(duration[ok])
   add('retention',origin_s=origin,scale_s=bs,span_s=T,full_n=int(sum(~tails)),eligible_n=sum(ok),common_n=sum(common),valid_s=sec,kept_s=allsum,kept_kWh=raw[ok].sum()/3.6e6,retained_span=allsum/T,retained_valid=allsum/sec,lead_s=origin,lead_valid_s=s[:origin].sum(),lead_kWh=e[:origin].sum()/3.6e6,tail_s=sum(end[tails]-starts[tails]),tail_valid_s=duration[tails].sum(),tail_kWh=raw[tails].sum()/3.6e6,low_coverage_s=duration[(~ok)&(~tails)].sum(),low_coverage_kWh=raw[(~ok)&(~tails)].sum()/3.6e6,peak_ratio=actual[ok].max()/mean(actual[ok],duration[ok]) if ok.sum()>1 else None)
   simsec=np.add.reduceat(sim,starts);cp=np.add.reduceat(c,starts)
   for rep,v in d.items():
    vals=np.add.reduceat(v,starts)
    calc=vals/np.where(duration>0,duration,np.nan);delta=calc-actual
    for j in range(len(starts)):
     add('bins',window_id=run+'-full',mask_id=mask,representation=rep,rule_id='observed',scale_s=bs,origin_s=origin,bin_start_s=starts[j],bin_end_s=end[j],valid_s=duration[j],is_tail=tails[j],kept=ok[j],common=common[j],actual_W=actual[j],reconstructed_W=calc[j],delta_W=delta[j],actual_kWh=raw[j]/3.6e6 if duration[j]>0 else None,reconstructed_kWh=vals[j]/3.6e6 if duration[j]>0 else None,reason='tail' if tails[j] else ('coverage' if not ok[j] else ''),all_low_s=simsec[j],CPU_proxy_W=cp[j]/duration[j] if duration[j]>0 else None)
    for mode,sel in [('native',ok),('matched',common)]:
     if not sel.any():continue
     b=delta[sel];weight=duration[sel];u=actual[sel];p=calc[sel];q=starts[sel]
     add('simplification',window_id=run+'-full',mask_id=mask,representation=rep,rule_id=mode,scale_s=bs,origin_s=origin,bins_kept=len(b),valid_s=weight.sum(),retained_share=weight.sum()/sec,tail_s=sum(end[tails]-starts[tails]),tail_kWh=raw[tails].sum()/3.6e6,segment_count=counts[rep],weighted_mae_W=mean(abs(b),weight),max_abs_error_W=abs(b).max(),peak_bias_W=max(p)-max(u),sum_abs_error_kWh=np.dot(abs(b),weight)/3.6e6,worst_bin_ref=q[np.argmax(abs(b))],peak_actual_s=q[np.argmax(u)],peak_reconstructed_s=q[np.argmax(p)],peak_actual_W=max(u),net_full_window_J=v.sum()-total,extra_information={'whole':'均值','position':'首中尾均值','dips':'首中尾、连续深谷>=5s位置及谷均值'}[rep],limitation='事后重构')
def main(o):
 index=read('index',C);assert not index.duplicated(['job_id','host_id','channel']).any()
 old=read('nlr/jobs').query("phase=='observed'").set_index('run_id')
 meta=read('nlr/runs').set_index('run_id')
 tables=defaultdict(list)
 with zipfile.ZipFile(Z) as z:
  md=pd.read_csv(z.open('01_aggregated_datasets/training/metadata.csv'))
  assert md.slurmid.is_unique and set(md.slurmid)<=set(index.job_id)
  raw=[x for x in z.namelist() if '/training_' in x and x.endswith('.log')]
  assert len(raw)==len(index)==598
  keys=set(index.file_hash)
  for f in raw:keys.remove(hashlib.sha256(z.read(f)).hexdigest())
  assert not keys
  inv=[dict(member=p,bytes=z.getinfo(p).file_size,sha256=hashlib.sha256(z.read(p)).hexdigest()) for p in sorted(z.namelist()) if p.endswith(('.json','.md','.csv','.py','.ipynb')) and not p.startswith('.git/')]
  write('nlr/metadata_index',inv,o)
  write('nlr/metadata',md,o)
 for job,q in index.groupby('job_id'):
  r='N'+str(job);dojob(tables,q,old.loc[r],meta.loc[r])
  print(r,len(tables['intervals']),flush=True)
 for k,rows in tables.items():write('nlr/'+k,rows,o)
if __name__=='__main__':main(outdir())
