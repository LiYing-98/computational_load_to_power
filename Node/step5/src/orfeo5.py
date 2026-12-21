"""X only. Common support from original sensor timestamps, separately by target."""
import json
import numpy as np
import pandas as pd
from common5 import R,groups,header,out,read,sha
from orfeo_mask5 import align,roll,gate,periods,intervals
from orfeo_maskaudit5 import Audit,START
ref=pd.Timestamp(START)
def fmt(k):return (ref+pd.Timedelta(seconds=k)).isoformat()
def output(name,v):out('orfeo/'+name+'.csv',v,header(name)if(R/'templates'/(name+'.csv')).exists()else ())
W=[];A=[];SS=[];CC=[];HH=[];DD=[];masks=[];diag=[];agg=[];cross=[];rr=[];neg=[];pert=[];substitute=[]
def paper():
 import fitz
 from meters5 import H
 p=fitz.open(H/'infra.pdf');s=' '.join(p[7].get_text().split());assert all(x in s for x in ['whole-node energy from IPMI','dgx005','RAPL','15 minutes','20 concurrent users'])
 assert 'XE9680'in p[10].get_text()
 a=p[8].get_text().split('System\n',1)[1].splitlines()
 tab=read('../step4/parameters/orfeo_serving.csv')
 for i,r in enumerate(tab):
  if a[0]==r['model']:a.pop(0)
  keys='active inactive output_tok_s gpu_usage_pct G_act_Wh G_inactive_Wh CPU_Wh R_Wh N_Wh'.split()
  x,y,t,u,g,j,c,o,n,fac=[float(a.pop(0))for _ in range(10)]
  assert [x,y,t,u,g,j,c,o,n]==[float(r[k])for k in keys]and x+y==8 and r['sha256']==sha(H/'infra.pdf')
  d={};q=3.6*t
  for key,v,k in [('N',n,1),('G',g+j,1+int(y>0)),('C',c,1),('B',n-g-j,2+int(y>0)),('R',n-g-j-c,3+int(y>0)),('Other',o,1),('Gactive',g,1),('Ginact',j,int(y>0)),('PUEtotal',fac,1)]:
   d[key+'_W']=round(q*v,6)
   d[key+'_lo']=round(3.6*(t-.005)*(v-.005*k),6);d[key+'_hi']=round(3.6*(t+.005)*(v+.005*k),6)
  assert d['Other_lo']<=d['R_hi']and d['Other_hi']>=d['R_lo']
  key='O5'+r['id'];DD.append(dict(deployment_id=key,host_id='dgx005',model=r['model'],service_mode='20 concurrent, 900s',inactive_gpu_states='reported idle' if y else 'none',active_gpu_ids='n='+str(int(x)),evidence='Table VI'))
  W.append(dict(window_id=key,source_id='O5P',family_id='ORFEO',host_id='dgx005',deployment_id=key,session_id='unknown',run_id=r['id'],block_id='TableVI',state='S2_reported',duration_s=900,completed_tok_s=t,installed_gpus=8,active_gpus=int(x),model=r['model'],channel_ids='dgx005-P',statistic='3.6 × Wh/1k generated × tok/s',boundary='IPMI_table',closure_W=round(d['R_W']-d['Other_W'],6),evidence_grade='conditional_inversion',eligible_B=False,eligible_R=False,exclusion='共用生成分母假设；无可回连的分路时间证据，不能配到3月2日',raw_locator='p9 VI '+r['id'],**d))
 for (model,),v in groups(W,'model').items():
  for a,b in zip(v,v[1:]):
   d={}
   for k in 'NGCBR':
    d['delta'+k+'_W']=round(b[k+'_W']-a[k+'_W'],6);d[k+'_lo']=round(b[k+'_lo']-a[k+'_hi'],6);d[k+'_hi']=round(b[k+'_hi']-a[k+'_lo'],6)
   A.append(dict(pair_id=a['window_id']+'-'+b['window_id'],contrast='card_deployment',host_id='dgx005',deployment_id=a['deployment_id']+'|'+b['deployment_id'],from_window=a['window_id'],to_window=b['window_id'],from_state=a['state'],to_state=b['state'],observed_event=False,model=model,from_cards=a['active_gpus'],to_cards=b['active_gpus'],eligibility='X',reason='变卡数、部署和吞吐，非同部署调档',**d))
 CC.append(dict(channel_id='dgx005-P',host_id='dgx005',source_id='O5P',quantity='N/G/C',meter_kind='IPMI/NVML/RAPL',native_unit='Wh/1k',gap='timestamp and topology',verified=False))
 SS.append(dict(source_id='O5P',study_id='ORFEO',family_id='ORFEO',title='ORFEO inference',version='v1',url='https://arxiv.org/pdf/2611.22160#page=9',locator='pp8,9,11',accessed='2026-12-20',license='paper; numbers only',original_unit='Wh/1000',data_level='published',input_sha256=sha(H/'infra.pdf')))
def series(v,col,allow_missing=False):
 z=v.sort_values('timestamp');t=(z.timestamp-ref).dt.total_seconds().to_numpy();x=z[col].to_numpy(dtype=float)
 assert np.all(np.diff(t)>0)and (allow_missing or np.isfinite(x).all())
 return t,x
def slots(h,t,name,w):
 grid,mid,dt,ok,_=t
 i=np.flatnonzero(np.diff(np.r_[False,ok,False].astype(int)))
 for x,y in zip(grid[i[::2]],grid[i[1::2]]):
  masks.append(dict(mask_id=h+name,start_s=x,end_s=y,utc_day='2026-03-02',duration_s=y-x,within='intersect [start,end) of each window',unit='s'))
def corr(x,y):
 s=pd.concat([x,y],axis=1).dropna()
 return round(float(s.iloc[:,0].corr(s.iloc[:,1])),6)if len(s)>3 and min(s.std())>1e-8 else None
def block(h,c,n,z,ip,audit):
 # Keep the acquisition date before grouping or indexing the GPU frame array.
 def today(frame):
  if frame.empty:return frame
  return frame[(frame.timestamp>=ref)&(frame.timestamp<ref+pd.Timedelta(days=1))]
 c,n,z,ip=map(today,(c,n,z,ip))
 isdg=h.startswith('dgx');nh=8 if isdg else 2;de=h+'-unk'
 HH.append(dict(host_id=h,host_proof='ORFEO FQDN + model; inventory match' if isdg else 'FQDN; four names vs three in appendix',family_id='ORFEO',site='AREA',platform='Dell XE9680'if isdg else 'V100 host SKU unresolved',count_unit='node',gpu_sku=z.name.iloc[0],installed_gpus=nh,physical_gpu_ids='index only 0..'+str(nh-1),cpu_sku='8480+'if isdg else '',installed_sockets=2,physical_socket_ids='0|1 (package)',memory_GB=1024 if isdg else '',dimm_count=16 if isdg else '',topology_source='p11 class + telemetry'))
 DD.append(dict(deployment_id=de,host_id=h,service_mode='unresolved',evidence='no request join'))
 assert set(map(int,z['index'].unique()))==set(range(nh))and not z.duplicated(['timestamp','index']).any()
 zz=z.groupby('timestamp').agg(G=('power_draw','sum'),util=('utilization_gpu','max'),temp=('temperature_gpu','mean'),lowmem=('memory_used','min'),cards=('power_draw','count')).reset_index()
 assert (zz.cards==nh).all()
 fn=n[n.name=='fan'].copy();fn['time']=fn.timestamp.dt.floor('s');fn=fn.groupby('time').agg(timestamp=('timestamp','mean'),v=('v','sum'),n=('count','sum')).reset_index();assert (fn.n==(32 if isdg else 6)).all();fn['val']=fn.v/fn.n
 def take(k):
  samples=n[n.name=='System_Board_'+k];assert (samples['count']==1).all()
  return series(samples,'value')
 ng={'N':take('Pwr_Consumption'),'G':series(zz,'G')}
 ct={}
 for i,rows in c.groupby('package'):
  if i not in ('0','1','-'):raise ValueError('Unexpected CPU domain '+str(i))
  if i=='-' and rows.timestamp.duplicated().any():
   continue  # diagnostic rejected, raw unchanged
  ct['C'+i if i!='-'else 'Sum']=series(rows,'package_power_watt',allow_missing=True)
 for k in ('C0','C1'):
  ct.setdefault(k,(np.array([]),np.array([])))
 tr={**ng,**ct};ex={'RPM':series(fn,'val'),'inlet':take('Inlet_Temp'),'outlet':take('Exhaust_Temp'),'gpuC':series(zz,'temp')}
 ticks=periods({**tr,**ex})
 for k,(t,x)in {**tr,**ex}.items():
  valid=np.isfinite(x);values=x[valid]
  change=t[1:][(x[1:]!=x[:-1])&valid[1:]&valid[:-1]];gap=np.diff(t)
  CC.append(dict(channel_id=h+'-'+k,source_id={'G':'O5G','gpuC':'O5G','C0':'O5C','C1':'O5C','Sum':'O5C'}.get(k,'O5N'),host_id=h,physical_device_id=k,quantity=k,meter_kind='NVML' if k in ['G','gpuC']else 'turbostat'if k in ct else 'IPMI sensor',native_unit='RPM'if k=='RPM'else'C'if k in ex else 'W',clock_source='UTC',sample_ms=round(ticks[k]*1000,2) if k in ticks else '',n=len(x),min=float(min(values)) if len(values) else '',max=float(max(values)) if len(values) else '',median_change_s=round(np.median(np.diff(change)),5)if len(change)>1 else '',max_gap_s=round(max(gap),5) if len(gap) else '',verified=False,gap='内部实际刷新、校时及误差精度未给出；改变间隔非刷新率'))
 a=align(ng);b=align(tr,scheduled=True);slots(h,a,'NG',60);slots(h,b,'NGC',60)
 if b.check is not None:slots(h,b.check,'NGCcheck',60)
 gu=np.zeros(86400);gu[:]=np.nan;gu[ng['G'][0].astype(int)]=zz.util
 pa=roll(a);pb=roll(b)
 environmental=roll(align({**ng,**ex}));env=environmental.where(environmental.sec>=57)
 base=pa.where(pa.sec>=57)
 for key in ['RPM','outlet','inlet','gpuC']:
  for k in ['G','B']:
   values=[]
   for lag in range(11):
    x=env[k].diff();y=env[key].diff().shift(-lag)
    values.append((lag,corr(x[:720-lag],y[:720-lag]),corr(x[721:],y[721:])))
   best=max(values,key=lambda v:abs(v[1])if v[1]!=None else -1)
   for lag,d,e in values:cross.append(dict(host=h,x=k,y=key,lag_min=lag,train=d,holdout=e,chosen=lag==best[0] and best[1]!=None))
 if len(ip):
  from meters5 import D
  ip=ip.pivot(index='timestamp',columns='psu_id',values='value')
  assert 'contributions of all the PSUs' in json.loads((D/'ipmi').read_bytes())['metadata']['description']
  zero=ip['0'].dropna().sort_index();tz=(zero.index-ref).total_seconds().to_numpy()
  CC.append(dict(channel_id=h+'-PSU0',source_id='O5I',host_id=h,quantity='N_alt',meter_kind='IPMI instantaneous power',native_unit='W',clock_source='UTC',n=len(tz),verified=False,gap='AC/DC calibration unresolved, id0 aggregate'))
  for k,v in [('NG',ng),('NGC',tr)]:
   z2=align(dict(v,P0=(tz,zero.to_numpy())),scheduled=(k=='NGC'),check=False)
   slots(h,z2,k+'alt',60)
   m2=roll(z2);m2=m2[m2.sec>=57]
   assert np.isfinite(m2.P0).all()
   for i,x in m2.iterrows():substitute.append(dict(host=h,mask_id=h+k+'alt',utc=fmt(i*60),seconds=x.sec,board=x.N,psu0=x.P0,G=x.G,B_board=x.B,B_psu0=x.P0-x.G,delta_W=x.P0-x.N,R_board=x.R if k=='NGC'else'',R_psu0=x.P0-x.G-x.C if k=='NGC'else''))
  for j in ip.columns:
   v=ip[j].dropna().sort_index();y=np.interp(ng['N'][0],(v.index-ref).total_seconds(),v)
   rr.append(dict(host=h,psu_id=j,avg=v.mean(),bias_vs_board=(y-ng['N'][1]).mean(),MAE=np.mean(abs(y-ng['N'][1])),verdict='Zenodo id=0 整机汇总，禁止再加1和2，和主板列分开'))
 audit.measure(h,ng,tr,a,b,diag)
 for w in [60,900]:
  q,y=(pa,pb)if w==60 else (roll(a,w),roll(b,w))
  for i,(v,x)in enumerate(zip(q.itertuples(),y.itertuples(),strict=True)):
   start=i*w;ob=x.sec>0;key=h+'_'+str(w)+'_'+str(start);mv=gu[start:start+w];status='unknown'
   ext=dict(RPM=environmental.RPM[i],inlet_C=environmental.inlet[i],exhaust_C=environmental.outlet[i],thermal_support_s=environmental.sec[i])if w==60 else {}
   W.append(dict(window_id=key,source_id='O5N',family_id='ORFEO',host_id=h,deployment_id=de,session_id='UTC0302',run_id=h+'-day',block_id=h+'_'+str(start//900),state=status,start_utc=fmt(start),end_utc=fmt(start+w),duration_s=w,valid_NG_s=v.sec,valid_NGC_s=x.sec,coverage_NG=v.sec/w,coverage_NGC=x.sec/w,mask_NG=h+'NG',mask_NGC=h+'NGC'if ob else'',N_NG_W=v.N,G_NG_W=v.G,B_NG_W=v.B,N_NGC_W=x.N if ob else '',G_NGC_W=x.G if ob else'',B_NGC_W=x.B if ob else'',C_NGC_W=x.C if ob else'',R_NGC_W=x.R if ob else'',closure_W=x.closure_W if x.check_sum_s else'',check_sum_s=x.check_sum_s,mask_sum=h+'NGCcheck' if x.check_sum_s else '',C_check_W=x.C_check_W if x.check_sum_s else '',Sum_check_W=x.Sum_check_W if x.check_sum_s else '',check_status='overlap' if x.check_sum_s else 'missing' if start%10800<900 else 'unscheduled',sum_channel_id=h+'-Sum' if x.check_sum_s else '',pass95_NG=gate(v.sec,w),pass95_NGC=gate(x.sec,w),channel_ids='|'.join(h+'-'+k for k in (tr if ob else ng) if k!='Sum'),evidence_grade='X_raw_integral',eligible_B=False,eligible_R=False,exclusion='IPMI全路、物理ID、时钟及事件待核',raw_locator=h+'@'+str(start),installed_gpus=nh,statistic='intersection trapezoid',boundary='System_Board_Pwr_Consumption',max_util_pct=np.nanmax(mv),gpu_frames=int(np.isfinite(mv).sum()),B_Wh=v.B*v.sec/3600,R_Wh=x.R*x.sec/3600 if ob else'',**ext))
 for w in [1,60,900]:
  for label,t in [('NG',a),('NGC',b)]:
   df=roll(t,w);df=df[gate(df.sec,w)];key='B'if label=='NG'else'R'
   if df.empty:
    agg.append(dict(host=h,mask=label,width=w,n=0,valid_s=0,check_sum_s=0 if key=='R' else ''))
    continue
   if w==1:
    for idx,row in df[df[key]<0].iterrows():
     neg.append(dict(host=h,mask=label,utc=fmt(int(idx)),valid_s=row.sec,**{q+'_W':row[q]for q in 'NGCBR'if q in row}))
   if w==60 and key=='R':
    res=[min(np.diff(np.unique(np.round(x[np.isfinite(x)],4))),default=None)
         for _,x in (ng['N'],ng['G'],ct['C0'],ct['C1'])]
    # A constant track supplies no observed display step for the perturbation.
    if None in res:
     pert.append(dict(host=h,note='无可辨显示步长，未验证半刻度扰动'))
    for sign in ([-1,0,1] if None not in res else []):
     xx=np.where(df.G>=df.G.median(),sign,-sign)
     zz=np.where(df.C>=df.C.median(),sign,-sign)
     gn=df.G+xx*max(.01*nh,res[1])/2;cn=df.C+zz*sum(res[2:])/2;nn=df.N-xx*res[0]/2;rn=nn-gn-cn
     pert.append(dict(host=h,sign=sign,assume_N_W=res[0],assume_G_W=max(.01*nh,res[1]),assume_C_W=sum(res[2:]),r_RG=corr(rn,gn),r_RC=corr(rn,cn),max_change_W=(rn-df.R).abs().max(),note='按显示步长假设半刻度，放大共享扣项耦合，非仪表误差界'))
   agg.append(dict(host=h,mask=label,width=w,n=len(df),valid_s=df.sec.sum(),N=np.average(df.N,weights=df.sec),G=np.average(df.G,weights=df.sec),B=np.average(df.B,weights=df.sec),C=np.average(df.C,weights=df.sec)if key=='R'else'',R=np.average(df.R,weights=df.sec)if key=='R'else'',negative=int((df[key]<0).sum()),minimum=df[key].min(),median=df[key].median(),maximum=df[key].max(),sd=df[key].std(),B_common_gap_max=(df.B-pa.B.loc[df.index]).abs().max()if w==60 and key=='R'else'',cpu_check_max=df.closure_W.abs().max()if key=='R' and df.check_sum_s.sum() else'',check_sum_s=df.check_sum_s.sum()if key=='R'else''))
def main():
 from meters5 import D,H,generate,hosts,fq
 from extend5 import cpu,span
 generate();paper()
 for k,f,i in [('N','sensor','19454147'),('G','nv','19455902'),('C','turbo','19458325'),('I','ipmi','19453924')]:
  p=D/'ipmi'if k=='I'else H/(f+'.json');j=json.loads(p.read_bytes())
  SS.append(dict(source_id='O5'+k,study_id='ORFEO',family_id='ORFEO',url='https://zenodo.org/records/'+i,doi='10.5281/zenodo.'+i,title=j['metadata']['title'],license=j['metadata'].get('license',{}).get('id','check record'),version=i,accessed='2026-12-20',locator=f+' 2026-03-02 '+(str(span())if k=='C'else 'all rows'),data_level='parquet',original_unit='W',input_sha256=sha(H/'turbo.meta')if k=='C'else sha(D/(f+'.parquet')),notes='C refer to page fingerprints and offsets in inputs'))
 z,n,ip=[pd.read_parquet(D/(k+'_quick.parquet'))for k in ['nv','sensor','ipmi']];c=cpu()
 audit=Audit()
 for h,f in zip(hosts,fq):block(h,*[x[x.host==f]for x in [c,n,z,ip]],audit)
 audit.finish(W,masks)
 for name,v in zip('windows pairs sources hosts deployments channels intervals sensitivity summary lag psu negatives perturb substitute'.split(),[W,A,SS,HH,DD,CC,masks,diag,agg,cross,rr,neg,pert,substitute]):output(name,v)
 print('ORFEO',len(W),len(masks))
if __name__=='__main__':main()
