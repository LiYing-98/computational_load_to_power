"""NLR training branch. Uses no upstream executables; times in integer us until integration."""
from extract import *
from collections import defaultdict
import argparse, shutil
from itertools import combinations
def csvout(out,name,df):
 p=out/(name+'.csv');p.parent.mkdir(exist_ok=True,parents=True)
 pd.DataFrame(df).to_csv(p,index=False,float_format='%.12g',lineterminator='\n')
def wstat(x,w):
 good=(w>0)&np.isfinite(x); x,w=x[good],w[good]
 if not len(x):return {}
 m=np.average(x,weights=w);v=np.average((x-m)**2,weights=w)**.5
 ix=np.argsort(x);q=x[ix][np.searchsorted(w[ix].cumsum(),w.sum()*np.array([.05,.25,.5,.75,.95]))]
 return dict(mean_W=m,sd_W=v,cv_pct=v/m*100 if m>1 and len(x)>2 else None,min_W=x.min(),max_W=x.max(),**dict(zip(('p05_W','p25_W','p50_W','p75_W','p95_W'),q)))
def bins(x,w,dt,lo,hi,size):
 # w has shape len(x)+1. Integrals evaluated on the bin edges without filling missing support.
 edge=np.arange(lo,hi+1,size*1000000,dtype=np.int64)
 if len(edge)<2:return np.array([]),np.array([])
 def integral(v):return np.diff(np.interp(edge-lo,w-lo,np.r_[0,np.cumsum(v*dt)]))
 sec=integral(1); ene=integral(x)
 return np.divide(ene,sec,out=np.full(len(sec),np.nan),where=sec>=size*.95-1e-7),sec
def shape(x,sec):
 good=np.isfinite(x)
 if good.sum()==0:return {}
 m=np.average(x[good],weights=sec[good]);sd=np.average((x[good]-m)**2,weights=sec[good])**.5
 z=dict(bin_n=int(good.sum()),missing_n=int((~good).sum()),mean_W=m,sd_W=sd,peak_bin_W=np.nanmax(x),peak_over_mean=np.nanmax(x)/m,energy_kWh=np.nansum(x*sec)/3.6e6,valid_s=sec[good].sum())
 if len(x)>=20 and good.mean()>.95:
  a=len(x)//5
  z.update(early_W=np.nanmean(x[:a]),late_W=np.nanmean(x[-a:]),low_bins=int((x<.5*np.nanmedian(x)).sum()))
  if len(x)>=50:
   # FFT of centered observations, zero weights in missing bins. Pair support recorded below.
   data=np.where(good,x-m,0.);fft=np.fft.rfft(data,n=2*len(x));r=np.fft.irfft(abs(fft)**2)[:len(x)]
   if r[0]>0:
    peaks=np.flatnonzero((r[1:-1]>r[:-2])&(r[1:-1]>r[2:]))+1
    peaks=peaks[(peaks>=3)&(peaks<=len(x)//4)]
    if len(peaks):
     k=peaks[np.argmax(r[peaks])];z.update(local_peak_lag_bins=k,acf=r[k]/r[0],acf_pairs=(good[k:]&good[:-k]).sum())
 return z
def analyse(out):
 out=Path(out);tables=defaultdict(list)
 z=zipfile.ZipFile(Z)
 idx=pd.read_csv(CACHE/'index.csv',dtype={'job_id':str})
 md=pd.read_csv(z.open(D+'metadata.csv'),dtype={'slurmid':str}).set_index('slurmid')
 assert md.index.is_unique
 assert set(md.index)<=set(idx.job_id) and not idx.duplicated(['job_id','channel','host_id']).any()
 assert not idx.nonpositive_dt.sum() and not idx[idx.channel=='nvml'].nonfinite.sum()
 idx['metadata_key']=idx.job_id.where(idx.job_id.isin(md.index))
 idx['aggregate_key']=idx.job_id.map(md.path_save)
 idx['repeat']=idx.job_id.map(md.repeat)
 idx['paper_locator']=np.where(idx.workload.str.startswith('llama'),'§2.2 / T1','§2.2 / T2')
 idx['match_status']=np.where(idx.aggregate_key.notna(),'ID+规模+任务','仅原始')
 idx['counts_for_analysis']='按作业一次';idx['reason']=np.where(idx.aggregate_key.notna(),'同一原始作业派生','发布处理脚本跳过扩散1节点')
 idx['origin_row']='member_path 中花括号为主机代号，可按 file_hash 唯一定位'
 csvout(out,'sources/nlr_map',idx)
 csvout(out,'sources/nlr_artifacts',pd.read_csv(CACHE/'aggregates.csv'))
 (out/'sources').mkdir(exist_ok=True)
 shutil.copyfile('../../CPU/step2/00_protocol/upstream_license_and_citation.md',out/'sources/NLR_NOTICE.md')
 for job,q in idx.groupby('job_id'):
  n=int(q.node_count.iloc[0]);ll=q.workload.iloc[0].startswith('llama');task='LoRA' if ll else 'SD'
  run='N'+job;cfg=f'{task}-{n:02}';lo=int(q.t0_us.max());hi=int(q.t1_us.min());dur=(hi-lo)*1e-6
  assert q.host_id.nunique()==n and len(q)==2*n and dur>0
  streams={}; published=job in md.index
  if published:
   r=md.loc[job];assert r.nodes==n and r.model==q.workload.iloc[0]
   curve=pd.read_parquet(io.BytesIO(z.read('01_aggregated_datasets/'+r.path_save)))
   grid=lo+np.rint(curve.index.values*1e6).astype('int64')
   off=np.zeros(len(grid)); core=np.zeros(len(grid))
  for a in q.itertuples():
   path=CACHE/(a.cache_id+'.npz')
   assert sha(path)==a.array_sha256
   with np.load(path) as dat:t,v=dat['t'],dat['v']
   assert np.isfinite(v[:,:4]).all()
   g=a.channel=='nvml';d=np.diff(t);med=np.median(d)
   if g:
    x=v[:,:4]*.001;y=(x[:-1]+x[1:])*.5;left=x[:-1];ok=(x[:-1]>=0).all(axis=1)&(x[1:]>=0).all(axis=1)
    official=x.sum(axis=1)
   else:
    diff=np.diff(v[:,[0,2]],axis=0);y=diff/d[:,None];left=y;ok=(diff>=0).all(axis=1)
    official=np.nansum(v[:,4:8],axis=1)
    if published:core+=np.interp(grid*1000.,t*1000.,np.nansum(v[:,[5,7]],axis=1))
   if published:off+=np.interp(grid*1000.,t*1000.,official)
   streams[a.host_id,g]=(t,y,left,ok,d/med,a)
  row=dict(run_id=run,config_id=cfg,task=task,n=n,span_s=dur,hosts=n,max_start_spread_s=(lo-q.t0_us.min())/1e6,max_end_spread_s=(q.t1_us.max()-hi)/1e6,metadata=published,aggregate_key=q.aggregate_key.iloc[0])
  if published:
   err=off-curve['power[W]'].to_numpy()
   row.update(official_rows=len(off),expected_rows=(hi-lo)//200000+1,max_abs_W=abs(err).max(),MAE_W=abs(err).mean(),official_mean_W=curve['power[W]'].mean(),included_core_W=core.mean())
  tables['aggregate_check'].append(row)
  tables['runs'].append(dict(run_id=run,source_id='S01',family_id='NLR312',original_job_id=job,attempt_id='a1',config_id=cfg,host_group='|'.join(sorted(q.host_id.unique())),session_id=job,run_state='有界记录，完成状态未证',workload='LLM' if ll else '扩散',training_method='LoRA' if ll else '扩散训练',model_id='Llama-2 70B' if ll else 'Stable Diffusion v2',dataset_id='SCROLLS GovReport' if ll else 'LAION-400M-filtered',num_nodes=n,gpus_active=4*n,gpus_installed=n*4,gpu_sku='H100',cpu_sku='EPYC 9554 平台参考',microbatch=1 if ll else None,global_batch=n*4 if ll else None,grad_accum=1 if ll else None,dp=n*4 if ll else None,tp=1 if ll else None,pp=1 if ll else None,offload='ZeRO-3 参数及状态至CPU，论文' if ll else '未知',data_pipeline='PyTorch，线程与存储未知',cluster_id='Kestrel',origin_ref='sources/nlr_map.csv#'+job,notes='同编号一次，未见重启标记。卡数按平台和四路日志，独占与真更新次数未知',observed_s=dur,local_start=pd.Timestamp(lo,unit='us'),local_end=pd.Timestamp(hi,unit='us')))
  # Construct exact interval intersections across all channels; no multiplication of wall time.
  edge=np.unique(np.concatenate([np.array([lo,hi])]+[t[(t>lo)&(t<hi)] for t,*_ in streams.values()]))
  u=edge[:-1];dt=np.diff(edge)/1e6
  G=np.zeros(len(u));C=G.copy();L=G.copy();valid=np.ones(len(u),bool);strict=valid.copy();gonly=valid.copy()
  mids=[]
  for (host,g),(t,y,left,ok,ratio,a) in streams.items():
   ii=np.searchsorted(t,u,side='right')-1
   valid&=(ok&(ratio<=3))[ii];strict&=(ok&(ratio<=2))[ii]
   if g:gonly&=(ok&(ratio<=3))[ii];G+=y.sum(axis=1)[ii];L+=left.sum(axis=1)[ii]
   else:C+=y.sum(axis=1)[ii]
   # Native scope for every device and every board group, independent from other nodes.
   w=np.maximum(0,np.minimum(hi,t[1:])-np.maximum(lo,t[:-1]))/1e6*ok*(ratio<=3)
   for j in range(y.shape[1]+1):
    ch=(('GPU' if g else 'top')+str(j)) if j<y.shape[1] else ('G4' if g else 'Cproxy')
    x=y[:,j] if j<y.shape[1] else y.sum(axis=1)
    st=wstat(x,w);sec=w.sum();wid=f'{run}-{host}-{ch}';m=st.get('mean_W',np.nan)
    tables['windows'].append(dict(window_id=wid,run_id=run,host_id=host,hardware_id='Kestrel',channel_id=ch,device_set=ch,scope='节点原流交作业共同跨度',phase='observed',phase_basis='非事件',timebase='local common start',t0_s=0,t1_s=dur,valid_s=sec,coverage=sec/dur,mask_id=wid+'-3x',sample_interval_s=a.median_s,measure_kind='NVML mW 梯形' if g else '双顶层或单域 µJ差分',evidence_type='逐卡遥测' if g else '条件代理',energy_kWh=m*sec/3.6e6,energy_basis='仅有效段',eligible_target='GPU' if g else 'CPU proxy',reason='无整机或更新事件',raw_locator=a.cache_id,**st))
    if g and j<4:mids.append(m)
  gpu_only=wstat(G/n,dt*gonly)
  tables['gpu_only'].append(dict(run_id=run,config_id=cfg,valid_s=(dt*gonly).sum(),coverage=(dt*gonly).sum()/dur,G_kWh=np.sum(dt*gonly*G)/3.6e6,**gpu_only))
  for phase,frac,mask in [('observed',0,valid),('inner80',.1,valid),('inner60',.2,valid),('strict',0,strict)]:
   aa=lo+round((hi-lo)*frac);bb=hi-round((hi-lo)*frac)
   w=mask*np.maximum(0,np.minimum(bb,edge[1:])-np.maximum(aa,u))/1e6;sec=w.sum()
   cov=sec/((bb-aa)/1e6)
   if not sec:raise ValueError(run)
   gw=G/n;cw=C/n;st=wstat(gw,w);ct=wstat(cw,w)
   common=dict(run_id=run,config_id=cfg,task=task,n=n,phase=phase,t0_s=(aa-lo)/1e6,t1_s=(bb-lo)/1e6,span_s=(bb-aa)/1e6,valid_s=sec,coverage=cov,eligible=cov>=(.99 if phase=='strict' else .95))
   stats=dict(**common,**st,G_group_W=st['mean_W']*n,per_card_W=st['mean_W']/4,cpu_proxy_W=ct['mean_W'],cpu_sd_W=ct['sd_W'],G_kWh=st['mean_W']*n*sec/3.6e6,proxy_kWh=ct['mean_W']*n*sec/3.6e6,left_G4_W=np.average(L/n,weights=w),card_range_W=np.ptp(mids) if phase=='observed' else None)
   tables['jobs'].append(stats)
   for label,val,sx in [('GPU',G,st),('CPUproxy',C,ct)]:
    key=run+'-'+phase+'-'+label
    tables['windows'].append(dict(window_id=key,run_id=run,hardware_id='Kestrel',channel_id=label,device_set=str(n)+' nodes',scope='作业全组，跨机日志时钟条件对齐',phase=phase,phase_basis='按经过时间，非事件',timebase='local common start',t0_s=common['t0_s'],t1_s=common['t1_s'],valid_s=sec,coverage=cov,mask_id=run+'-'+phase,sample_interval_s=q.median_s.median(),measure_kind='同窗加总',evidence_type='条件派生',mean_W=sx['mean_W']*n,energy_kWh=sx['mean_W']*n*sec/3.6e6,energy_basis='有效段',eligible_target=label if common['eligible'] else '',reason='日志钟未校准',raw_locator=job))
   if phase not in ('observed','inner80'):continue
   med=st['p50_W']
   low=gw<med*.5
   stats.update(low_threshold_W=med*.5,low_time_share=w[low].sum()/sec,low_energy_share=(gw[low]*w[low]).sum()/(st['mean_W']*sec),all_GPU_mean_W=gpu_only['mean_W'] if phase=='observed' else None)
   if phase=='observed':
    for part in range(10):
     s1=aa+round((bb-aa)*part/10);s2=aa+round((bb-aa)*(part+1)/10)
     wt=mask*np.maximum(0,np.minimum(s2,edge[1:])-np.maximum(s1,u))/1e6
     tables['deciles'].append(dict(run_id=run,config_id=cfg,decile=part+1,valid_s=wt.sum(),G4_W=np.average(gw,weights=wt),cpu_proxy_W=np.average(cw,weights=wt),time_share=wt.sum()/sec,G_energy_share=np.sum(wt*gw)/(st['mean_W']*sec)))

   for size in [1,60,900]:
    pair=[]
    for channel,x in [('GPU4',gw),('CPUproxy',cw)]:
     vec,s=bins(x,edge,mask*dt,aa,bb,size);pair.append(vec)
     sm=shape(vec,s)
     tables['temporal'].append(dict(trace_id=f'{run}-{phase}-{channel}-{size}',run_id=run,config_id=cfg,scope='按节点均摊',channel_id=channel,phase=phase,scale=str(size)+'s',bin_origin=common['t0_s'],start_s=common['t0_s'],end_s=common['t1_s'],coverage=sm.get('valid_s',0)/common['span_s'],peak_resolution_s=size,window_ref=run+'-'+phase+('-GPU' if channel=='GPU4' else '-CPUproxy'),status='可描述' if sm else '无合格完整箱',reason='尾箱与覆盖不足95%的箱排除',**sm))
    if phase=='observed' and len(s):
     if size==1:
      good=np.isfinite(pair[0])&np.isfinite(pair[1]);stats['sync_r_1s']=np.corrcoef(pair[0][good],pair[1][good])[0,1] if good.sum()>3 else None
     if size>=60 or job in ('10742766','10742795','10742933','10742951'):
      tables['curves'].extend(dict(run_id=run,config_id=cfg,scale_s=size,bin_start_s=i*size,valid_s=s[i],G4_W=a,CPUproxy_W=b) for i,(a,b) in enumerate(zip(*pair)))
  print(run,cfg,round(cov,5),round(row.get('max_abs_W',0),4),flush=True)
 for k,v in tables.items():csvout(out,'nlr/'+k,v)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',default='.');analyse(p.parse_args().out)
