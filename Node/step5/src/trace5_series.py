"""Post-hoc diagnostics of imperfect, already-joined streams. No promoted labels."""
from trace5_sources import *
import numpy as np
UTC=lambda x:dt.datetime.fromtimestamp(x,dt.timezone.utc).isoformat(timespec='milliseconds')
H='N G C B R'.split()
COL=('wall_W','gpu0_W','gpu1_W','rapl_package-0_W','rapl_dram_W')
def vcol(rows,k):return np.array([float(r[k])for r in rows])
def wr(name,rows):
 keys=list(dict.fromkeys(k for r in rows for k in r))
 out('trace/'+name+'.csv',[{k:round(float(v),9) if isinstance(v,(float,np.floating))else v for k,v in r.items()}for r in rows],keys)
def key(id,tag):return 'T5_'+id+'_'+tag

class Trace:
 def __init__(self,id):
  self.id=id;self.exp,self.fn=files[id];raw=self.raw=read(T/self.fn)
  epoch=vcol(raw,'timestamp');elapsed=vcol(raw,'elapsed_s')
  self.t0=round(float(epoch[0]-elapsed[0]),3)
  self.t=np.round(epoch-self.t0,3)
  self.x=np.stack([vcol(raw,k)for k in COL])
  assert np.all(np.diff(self.t)>0) and np.max(abs(elapsed-self.t))<=.011
  self.cad=float(np.median(np.diff(self.t)))
  self.sumerr=max(abs(self.x[1]+self.x[2]-vcol(raw,'gpu_total_W')))
  assert self.sumerr<.011
  # One-to-one joins cannot be reconstructed without wall timestamps.
  self.worst=float(np.min(self.x[0]-self.x[1]-self.x[2]-self.x[3]))
 def compute(self,a,b,delay=0,mask=None,tag=None):
  """Wall samples shifted right by delay. No interpolation over large gaps."""
  t=self.t;tn=t+delay
  edges=np.unique(np.r_[a,b,t[(t>a)&(t<b)],tn[(tn>a)&(tn<b)]])
  start=edges[:-1];end=edges[1:];mid=.5*(start+end);ds=end-start
  g=np.searchsorted(t,mid);n=np.searchsorted(tn,mid)
  def good(index,clock):
   ii=index.clip(1,len(t)-1)
   return (index>0)&(index<len(t))&((clock[ii]-clock[ii-1])<=2*self.cad)
  ok=good(g,t)&good(n,tn)
  # Linear interpolation uses the midpoint on each jointly partitioned segment.
  # RAPL in row i is an interval mean over (t[i-1], t[i]].
  N=np.interp(mid,tn,self.x[0]);A=np.interp(mid,t,self.x[1]);B=np.interp(mid,t,self.x[2])
  C=self.x[3,g.clip(0,len(t)-1)];D=self.x[4,g.clip(0,len(t)-1)]
  ng=ok&np.isfinite(N+A+B)&(N>=0)&(A>=0)&(B>=0)
  ngc=ng&np.isfinite(C)&(C>=0)
  def avg(z,sel=ngc):return float((z[sel]*ds[sel]).sum()/ds[sel].sum()) if sel.any() else float('nan')
  n1,g1=avg(N,ng),avg(A+B,ng)
  n2,g2,c=avg(N),avg(A+B),avg(C)
  d=avg(D,ngc&np.isfinite(D)&(D>=0))
  out=dict(N_W=n2,G_W=g2,C_W=c,B_W=n2-g2,R_W=n2-g2-c,DRAM_W=d,R_less_D_W=n2-g2-c-d,G0_W=avg(A),G1_W=avg(B),
           Npair_W=n1,Gpair_W=g1,Bpair_W=n1-g1,valid_join_NG_s=float(ds[ng].sum()),valid_join_NGC_s=float(ds[ngc].sum()),
           join_NG=float(ds[ng].sum()/(b-a)),join_NGC=float(ds[ngc].sum()/(b-a)))
  if mask is not None:
   for i,duration in enumerate(ds):
    mask.append(dict(mask_key=tag,source_file=self.fn,relative_start_s=start[i],relative_end_s=end[i],duration_s=duration,
        csv_row_left_G=g[i]+1,csv_row_right_GC=g[i]+2,csv_row_left_N=n[i]+1,csv_row_right_N=n[i]+2,NG=bool(ng[i]),NGC=bool(ngc[i]),
        original_sync_verified=False))
  return out
 def quality(self,issues):
  t,x=self.t,self.x;B=x[0]-x[1]-x[2];R=B-x[3]
  r=[z for z in self.raw if 65<=float(z['elapsed_s'])<140]
  m=vcol(r,'vm_a_gpu_mem_mib')
  if self.id not in ('ID','GM'):
   assert min(m)==max(m)==3152 and min(vcol(r,'gpu0_util_pct'))>0
  if self.id=='LL':assert max(vcol(self.raw,'gpu1_util_pct'))==0
  for i in np.where((R<0)|(B<0)|(x[1]>250)|(x[2]>250))[0]:
   issues.append(dict(run=self.exp,locator=self.fn,row=i+2,elapsed_s=t[i],N_W=x[0,i],G0_W=x[1,i],G1_W=x[2,i],C_W=x[3,i],B_W=B[i],R_W=R[i],
                     flag='negative residual'if R[i]<0 else'board sample above nominal TDP',clipped=False))
  return dict(run=self.exp,locator=self.fn,rows=len(t),min_step_s=min(np.diff(t)),median_step_s=self.cad,max_step_s=max(np.diff(t)),
   gaps_gt2median=int(sum(np.diff(t)>2*self.cad)),gpu_total_max_error_W=self.sumerr,missing_values=int(np.isnan(x).sum()),
   negative_R_rows=int(sum(R<0)),negative_B_rows=int(sum(B<0)),min_R_W=min(R),min_B_W=min(B),peak_GPU_W=float(x[1:3].max()),
   peak_package_W=max(x[3]),nonpositive_package=int(sum(x[3]<=0)),mid_min_MiB=min(m),mid_max_MiB=max(m),
   mid_min_util0_pct=min(vcol(r,'gpu0_util_pct')),mid_max_util1_pct=max(vcol(r,'gpu1_util_pct')),
   mid_rows=len(r),adj_equal_wall=int(sum(np.diff(x[0])==0)),origin_utc=UTC(self.t0),raw_wall_timestamps=False)
 def reproduce(self,orig):
  rr=[x for x in self.raw if 30<=float(x['elapsed_s'])<=150]
  result=dict(run=self.exp,raw_locator=self.fn,n_rows=len(rr),elapsed_s='30..150 inclusive')
  vals=[st.mean(float(x[k])for x in rr if not k.startswith('rapl')or 0<=float(x[k])<500)for k in COL]
  vals.append(vals[0]-sum(vals[1:]))
  for k,v in zip(['wall_W','gpu0_W','gpu1_W','rapl_W','dram_W','others_W'],vals):
   result['reported_'+k]=float(orig[k]);result['recalc_'+k]=v;result['error_'+k]=v-float(orig[k])
   assert abs(v-float(orig[k]))<.026 if k=='others_W' else abs(v-float(orig[k]))<.0051,(k,v,orig[k])
  result['B_recalc_W']=vals[0]-vals[1]-vals[2]
  result['R_recalc_W']=vals[-1]+vals[4]
  return result

def mixed_model(id):
 if id=='ID':return 'idle control'
 if id=='GM':return 'GEMM control'
 if id=='LL':return 'OPT-1.3B'
 return 'OPT-1.3B + GEMM'

def team():
 s={r['exp_id']:r for r in read(T/'T_summary.csv')}
 assert {i for i,r in s.items()if 'GPU-LLM'in str(r)}=={'S-GPU-LLM',*(f'CG-I{i}'for i in range(1,5))}
 runs={i:Trace(i)for i in files}
 deployments=[];windows=[];pairs=[];issues=[];quality=[];original=[];panels=[];sensitivity=[];corr=[];masks=[];baselines=[]
 for id,t in runs.items():
  orig=s[t.exp];mixed=id.startswith('I')and id!='ID'
  dep='T5D_'+id
  deployments.append(dict(deployment_id=dep,host_id=HOST,engine_version='Transformers, version unknown'if id=='LL'or mixed else'control',
   model=mixed_model(id),precision='fp16 LLM'if mixed or id=='LL'else'',instances='1 LLM + 1 GEMM'if mixed else'1 task'if id!='ID'else'',
   active_gpu_ids='logical 0+1'if mixed else'logical 0'if id!='ID'else'none for benchmark',
   inactive_gpu_states='retained in G, power measured'if not mixed else'',placement='A cuda:0 B cuda:1'if mixed else'cuda:0'if id!='ID'else'',
   affinity='cpuset '+orig['vm_a_cores']+(' / '+orig['vm_b_cores']if mixed else'')+' logical CPUs',
   background='unknown',service_mode='stress mix'if mixed else'sequential offline'if id=='LL'else'control',
   length_policy='prompt truncate 512, generate up to 128, sample T=0.7 top_p=0.9'if id=='LL'or mixed else'',
   evidence='data/summary.csv '+t.exp+' + run_*experiments.py + workload_gpu_llm.py defaults',memory_limit=orig['vm_a_mem']+'/'+orig['vm_b_mem']))
  quality.append(t.quality(issues));original.append(t.reproduce(orig))
  role='offline_active_candidate'if id=='LL'else'reported_idle'if id=='ID'else'mixed_control'if mixed else'GEMM_control'
  why='实验台合并表缺墙表时标、校时、供电范围与物理卡号。'+('同机混部'if mixed else'非 LLM 运行'if id in ('ID','GM')else'无请求事件或完成质量')
  account={}
  spans={'pre':(5,25),'run':(65,140),'post':(155,175),'author':(30,150),'early':(30,65),'exit':(150,170),
         'full_record':(float(t.t[0]),float(t.t[-1])),'trim':(70,135),'minute':(75,135),'untrimmed':(50,140)}
  for label,(a,b)in spans.items():
   k=key(id,label)
   vals=t.compute(a,b,mask=masks,tag=k)
   assert vals['join_NGC']>.99
   account[label]=vals
   panels.append(dict(mask_key=k,run_id=t.exp,segment=label,start_s=a,end_s=b,duration_s=b-a,**vals,
    **{v+'_Wh':vals[v+'_W']*vals['valid_join_NGC_s']/3600 for v in H},role='X_only'))
   if label in ('pre','run','post'):
    state=role if label=='run'else'quiet_'+label
    w=dict(window_id=k,source_id=FAMILY,family_id=FAMILY,host_id=HOST,deployment_id=dep,session_id='T5_'+UTC(t.t0)[:10],run_id='T5_'+t.exp,
      block_id='T5_'+t.exp,state=state,start_utc=UTC(t.t0+a),end_utc=UTC(t.t0+b),duration_s=b-a,
      channel_ids='T5_N|T5_G0|T5_G1|T5_C|T5_D',evidence_grade='X_proxy',eligible_B=False,eligible_R=False,
      exclusion=why,raw_locator=t.fn+' '+str(a)+'..'+str(b)+' s',model=mixed_model(id),level='X_proxy',unit='W',
      statistic='linear NG + preceding-interval C on joined timestamps',boundary='B = wall − (logical GPU0 + GPU1), R = B − package-0, X only',
      installed_gpus=2,active_gpus=(2 if mixed else 1)if label=='run'and id!='ID'else'',
      G_scope='nvidia-smi logical 0+1, no UUID',C_scope='RAPL package-0, 1 socket by README',
      dram_scope='RAPL dram, retained in R',joined_mask=k,**vals,candidate_identity_W=vals['B_W']-vals['C_W']-vals['R_W'])
    windows.append(w)
   for lag in [-2,-t.cad,0,t.cad,2]:
    v=t.compute(a,b,delay=lag)
    sensitivity.append(dict(mask_key=k,wall_shift_s=lag,mask_rule='shift wall then repartition within bounds',**v,
     **{f'join_NGC_pass{p}':v['join_NGC']>=p/100 for p in (90,95,99)},official_sync=False,
     dB_W=v['B_W']-vals['B_W'],dR_W=v['R_W']-vals['R_W']))
  # Signed chronological contrasts. Do not encode actual demand-response events.
  for a,b in [('pre','run'),('run','post'),('pre','post')]:
   delta={f'delta{k}_W':account[b][k+'_W']-account[a][k+'_W']for k in H}
   assert abs(delta['deltaN_W']-delta['deltaG_W']-delta['deltaB_W'])<1e-9
   assert abs(delta['deltaB_W']-delta['deltaC_W']-delta['deltaR_W'])<1e-9
   pairs.append(dict(pair_id=key(id,a+'_'+b),contrast='X_'+a+'_'+b,host_id=HOST,deployment_id=dep,
    from_window=key(id,a),to_window=key(id,b),from_state=role if a=='run'else'quiet_'+a,to_state=role if b=='run'else'quiet_'+b,
    event_direction='time order',observed_event=False,shared_baseline_id=key(id,'pre'if a=='pre'else'post'),
    validity_mask='joined only '+key(id,a)+'|'+key(id,b),**delta,cutB_W=-delta['deltaB_W'],cutR_W=-delta['deltaR_W'],
    direction='仪表误差与同步未核，方向不判定',eligibility='X_proxy',reason=why))
  for part in H+['DRAM','R_less_D']:
   front,run,back=[account[z][part+'_W']for z in ('pre','run','post')]
   base=front+(back-front)*(102.5-15)/(165-15)
   ds=[run-front,run-back,run-base]
   baselines.append(dict(id=id,component=part,pre_W=front,run_W=run,post_W=back,drift_W=back-front,
     run_minus_pre_W=ds[0],run_minus_post_W=ds[1],run_minus_interp_W=ds[2],nominal_reversal=min(ds)<0<max(ds),
     constant_pre_error_W=-ds[0],constant_pre_error_pct_of_run_N=-100*ds[0]/account['run']['N_W'],direction_confirmed=False))
  for lag in (-2,-t.cad,0,t.cad,2):
   for stride in (5,15):
    vals=[t.compute(a,a+stride,lag)for a in range(65,140,stride)]
    for sub in ('C','G'):
     u=[x[sub+'_W']for x in vals];v=[x['R_W']for x in vals]
     corr.append(dict(id=id,shift_s=lag,stride_s=stride,n_correlated_bins=len(u),shared_subtrahend=sub,
        pearson=st.correlation(u,v)if st.pstdev(u)>0 and st.pstdev(v)>0 else'',
        R_span_W=max(v)-min(v),R_less_D_span_W=max(x['R_less_D_W']for x in vals)-min(x['R_less_D_W']for x in vals)))
 for name,rows in [('quality',quality),('anomalies',issues),('author_check',original),('segments',panels),('offset',sensitivity),
                   ('coupling',corr),('intervals',masks),('baseline',baselines)]:wr(name,rows)
 return deployments,windows,pairs,runs

def util():
 deps=[];windows=[];summary=[];gaps=[];profile=[]
 model='Qwen3-Coder-480B-A35B-Instruct'
 for i,cap in enumerate(['uncapped','300 W/GPU','900/600/300 W per GPU, ~10 s','two middle cycles 900/600/300 W per GPU'],1):
  name=f'K{i}.csv';raw=read(T/name);id=f'T5_K{i}'
  assert set(raw[0])==set('time stream_name phase rms_voltage dc_offset_voltage rms_current dc_offset_current real_power apparent_power reactive_power power_factor sequence_number'.split())
  assert {r['phase']for r in raw}=={'phase_a'}
  streams=[f'karman{x}'for x in (1,2,3)]
  frames=groups(raw,'time');ms=np.array([int(v[0])for v in frames],dtype=np.int64)
  assert np.all(np.diff(ms)>0)and all(len(f)==3 and {v['stream_name']for v in f}==set(streams)for f in frames.values())
  z=np.array([[float(x['real_power'])for x in sorted(f,key=lambda x:x['stream_name'])]for f in frames.values()])
  err=abs(vcol(raw,'real_power')-vcol(raw,'apparent_power')*vcol(raw,'power_factor'))
  assert np.isfinite(z).all()and np.all(z>=0)
  y=z.sum(axis=1)
  ds=np.diff(ms);ok=ds<=2*1000/60
  for n in np.where(~ok)[0]:gaps.append(dict(id=id,start_ms=ms[n],stop_ms=ms[n+1],gap_ms=ds[n],reason='超过两倍标称周期'))
  avg=lambda p:float(np.average(.5*(p[1:]+p[:-1])[ok],weights=ds[ok]))
  effective=ds[ok].sum()/1000;dur=(ms[-1]-ms[0])/1000
  summary.append(dict(id=id,file=name,policy=cap,rows=len(raw),three_stream_points=len(ms),duration_s=dur,
   effective_s=effective,coverage=effective/dur,gaps=sum(~ok),min_ms=min(ds),median_ms=np.median(ds),max_ms=max(ds),max_P_minus_Spf_W=max(err),
   **{k+'_W':avg(z[:,j])for j,k in enumerate(streams)},PDU_W=avg(y),unweighted_W=y.mean(),
   PDU_energy_Wh=avg(y)*effective/3600,recorded_min_W=min(y),recorded_max_W=max(y),missing_G=True,missing_C=True))
  # Only derived 5 s bins. Mask recoverable from [first,last] minus pdu_gaps.csv.
  sec=(ms-ms[0])/1000
  for a in range(0,math.ceil(dur),5):
   b=min(dur,a+5)
   left=np.maximum(a,sec[:-1]);right=np.minimum(b,sec[1:])
   m=ok&(right>left)
   dtc=right[m]-left[m]
   profile.append(dict(id=id,start_s=a,end_s=b,valid_s=dtc.sum(),PDU_W=np.average(np.interp((left[m]+right[m])/2,sec,y),weights=dtc)))
  U=profile[-math.ceil(dur/5):];assert abs(sum(p['PDU_W']*p['valid_s']for p in U)-avg(y)*effective)<1e-5
  dep=f'T5KDEP{i}'
  deps.append(dict(deployment_id=dep,host_id=B200,engine_version='vLLM default batch',model=model,
   service_mode='simulated up to 1000 requests/min',power_cap_policy=cap,evidence='KREADME.md L106–140'))
  windows.append(dict(window_id=id+'_snapshot',source_id=LAB,family_id=LAB,host_id=B200,deployment_id=dep,session_id=id+'_session',
   run_id=id+'_recording',block_id=id+'_recording',state='PDU_snapshot',start_utc=UTC(ms[0]/1000),end_utc=UTC(ms[-1]/1000),duration_s=dur,
   channel_ids='T5_K1|T5_K2|T5_K3',evidence_grade='X_PDU_only',eligible_B=False,eligible_R=False,exclusion='PDU 入口归属未核，缺 G 与 C',
   raw_locator=name,model=model,level='X_PDU_only',unit='W',statistic='recording mean after gaps > 2 nominal cycles removed',
   boundary='3-stream PDU AC sum, not node N',installed_gpus=8,active_gpus='',G_scope='caps only',C_scope='missing',PDU_W=avg(y),N_W='',G_W='',C_W='',B_W='',R_W=''))
 wr('pdu',summary);wr('pdu_gaps',gaps);wr('pdu_5s',profile)
 return deps,windows
