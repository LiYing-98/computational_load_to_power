"""Inspect a bounded slice of the original ORFEO telemetry. No log-to-run assignment from the footnote alone."""
from common4 import *
import fitz,io
import pyarrow.parquet as pq,pyarrow.compute as pc
import pandas as pd
D=R/'.runtime/h100'
class Chunks(io.RawIOBase):
 def __init__(self,k):
  self.pos=0;self.chunks=[(0,b'PAR1')]
  for f in [D/(k+('.meta'if k=='turbo'else'.footer')),*D.glob(k+'*.data')]:
   rec=json.loads(f.with_suffix(f.suffix+'.meta.json').read_bytes())
   a,b,self.n=map(int,re.findall(r'\d+',rec['content_range']))
   assert b-a+1==f.stat().st_size and rec['sha256']==sha(f)
   if f.suffix=='.data':assert rec['requested']==f'bytes={a}-{b}'
   self.chunks.append((a,f.read_bytes()))
 def tell(self):return self.pos
 def readable(self):return True
 def seekable(self):return True
 def seek(self,n,whence=0):
  self.pos=[n,self.pos+n,self.n+n][whence]
  return self.pos
 def read(self,n=-1):
  if n<0:n=self.n-self.pos
  for a,b in self.chunks:
   if a<=self.pos and a+len(b)>=self.pos+n:
    start=self.pos-a;self.pos+=n;return b[start:start+n]
  raise ValueError((self.pos,n))
def paper():
 d=fitz.open(D/'infra.pdf');s=d[7].get_text().replace('\n',' ')
 assert all(t in s for t in ('dgx005','20 concurrent users','15 minutes','RAPL','two Xeon Platinum 8480+'))
 assert 'XE9680'in d[10].get_text()
 tab=d[8].get_text().split('System\n',1)[1].splitlines()
 data=[]
 for name,n in zip(['GPT-OSS-120B','Llama-4-Scout-17B','Qwen3-VL-235B-Thinking'],(3,3,2)):
  assert name==tab.pop(0)
  for _ in range(n):
   act,idle,tps,u,g,ig,c,r,sys,facility=[float(tab.pop(0))for _ in range(10)]
   assert act+idle==8 and abs(g+ig+c+r-sys)<.026
   conv=lambda v:round(v*tps*3.6,6)
   data.append(dict(id='OR%02d'%(1+len(data)),model=name,active=int(act),inactive=int(idle),duration_plan_s=900,concurrent_users=20,output_tok_s=tps,gpu_usage_pct=u,G_act_Wh=g,G_inactive_Wh=ig,CPU_Wh=c,R_Wh=r,N_Wh=sys,denominator='1000 generated tokens',CPU_est_W=conv(c),CPU_lo_W=round(max(0,c-.005)*(tps-.005)*3.6,6),CPU_hi_W=round((c+.005)*(tps+.005)*3.6,6),GPU_est_W=conv(g+ig),node_est_W=conv(sys),rounding_gap_W=conv(sys-c-g-ig-r),reference='arXiv 2611.22160v1 §V p8, Table VI p9, Appendix A p11',sha256=sha(D/'infra.pdf'),note='按同窗生成速率和能量归一分母反折，条件估算；末位半单位传播不是置信区间'))
 out('parameters/orfeo_serving.csv',data)
 rows=[]
 for (model,),g in groups(data,'model').items():
  for a,b in zip(g,g[1:]):
   rows.append(dict(model=model,from_id=a['id'],to_id=b['id'],from_cards=a['active'],to_cards=b['active'],CPU_change_W=b['CPU_est_W']-a['CPU_est_W'],low_W=b['CPU_lo_W']-a['CPU_hi_W'],high_W=b['CPU_hi_W']-a['CPU_lo_W'],node_change_W=b['node_est_W']-a['node_est_W'],limit='同时改变并行及吞吐，不代表固定部署调节量'))
 out('validation/orfeo_changes.csv',rows)
 print([(x['id'],round(x['CPU_est_W'],2))for x in data])
def frame(k,groups):
 f=pq.ParquetFile(Chunks(k),pre_buffer=False)
 cols=['timestamp','host','package','cpu','package_power_watt','busy_percent']if k=='turbo'else['timestamp','host','index','name','utilization_gpu','memory_used']
 tables=[]
 for j in groups:
  t=f.read_row_group(j,columns=cols,use_threads=False)
  sub=t.filter(pc.starts_with(t['host'],'dgx005'))
  if not sub.num_rows:print('node code not found',k,pc.unique(t['host']).to_pylist()[:20])
  tables.append(sub.to_pandas())
 return pd.concat(tables,ignore_index=True)
def telemetry():
 import numpy as np
 v=frame('turbo',range(3));g=frame('nv',range(21))
 assert v.host.nunique()==g.host.nunique()==1 and set(v.host)==set(g.host)
 a=g.groupby('timestamp').agg(n=('index','nunique'),activity=('utilization_gpu','max'),lo=('memory_used','min'),hi=('memory_used','max'))
 assert (a.n==8).all()and len(a)*8==len(g)
 a['gap']=a.index.to_series().diff().dt.total_seconds()
 a['nonzero']=a.activity>0
 h=a.resample('min').agg(dict(n='count',activity='max',lo='min',hi='max',gap='max',nonzero='sum'))
 h.columns=['complete_GPU_frames','max_util_pct','min_card_mem_MiB','max_card_mem_MiB','max_gap_s','active_samples']
 assert h.active_samples.max()<30 and len(h)==1440
 out('orfeo/GPU_daily.csv',h.reset_index().to_dict('records'))
 t=h.index[0];x=v[v.package_power_watt.notna()].copy();x['sec']=(x.timestamp-t).dt.total_seconds()
 traces={k:q.sort_values('sec') for k,q in x.groupby('package')}
 assert set(traces)=={'0','1','-'}
 sv=[];raw=[];win=[]
 for i in range(15):
  lo=i*60;hi=lo+60;grid=np.unique(np.r_[lo,x.sec[(x.sec>lo)&(x.sec<hi)],hi])
  mid=(grid[1:]+grid[:-1])/2;dt=np.diff(grid)
  good=np.ones(len(dt),bool)
  for key in ('0','1','-'):
   s=traces[key].sec.to_numpy()
   assert np.all(np.diff(s)>0)
   ix=np.searchsorted(s,mid)
   good&=(ix>0)&(ix<len(s))&(s[ix.clip(max=len(s)-1)]-s[ix-1]<=2)
  support=dt[good].sum()
  def avg(k,col):
   z=traces[k];val=np.interp(grid,z.sec,z[col])
   return round(float(((val[1:]+val[:-1])*.5*dt)[good].sum()/support),6)
  assert support>=57
  ww=[avg(k,'package_power_watt')for k in ('0','1','-')]
  curr=round(sum(ww[:2]),6);ts=h.index[i];id='OT%02d'%(i+1)
  sv.append(dict(window_id=id,utc=ts,effective_s=support,lost_s=60-support,CPU0_W=ww[0],CPU1_W=ww[1],total_W=curr,summary_W=ww[2],diff_W=round(curr-ww[2],6),busy_pct=avg('-','busy_percent'),**h.iloc[i].to_dict()))
  win.append(dict(window_id=id,source_id='OT',host_id='O5',session_id='March02',block_id='OT15',deployment_id='OT_unknown',state='gpu_resident_unresolved',state_quality='未知',state_proof='NV8均占显存，未取得可配对的会话和就绪事件',mode='X',from_ts=ts,to_ts=ts+pd.Timedelta(seconds=60),duration_s=60,covered_s=support,stat='逐路线性积分，共同掩码',meter_class='其他已知边界',CPU_port='turbostat package_power_watt',CPU_scope='package 0+1，排除汇总',DRAM_scope='不加RAMWatt',cpu_raw_value=curr,raw_unit='W',status='observed_unknown_state',reason='无请求/驻留/业务身份，未配对'))
  for j,k in enumerate(('0','1','-')):
   raw.append(dict(window_id=id,row_id=id+'_'+k,time_s=support,wall_time=ts,counter_name='package_power_watt',socket_id=k,domain='summary'if j==2 else'package',meter_port='turbostat',unit='W',value=ww[j],read_status='核查用，不累加'if j==2 else'有效',clock='UTC',notes='共同覆盖加权均值'))
 out('orfeo/minutes.csv',sv);out('orfeo/windows.csv',win,header('windows'));out('orfeo/socket_readings.csv',raw,header('socket_readings'))
 manifest=[]
 for p in sorted(D.glob('*.meta.json')):
  meta=json.loads(p.read_bytes());f=p.with_name(p.name[:-10]);assert f.stat().st_size>0 and sha(f)==meta['sha256']
  manifest.append(dict(file=f.name,**meta))
 out('orfeo/fingerprints.csv',manifest)
 print(h.active_samples.max(),h.active_samples.sum(),len(a),h.max_util_pct.eq(0).sum(),h.max_gap_s.max(),min(r['total_W']for r in sv),max(r['total_W']for r in sv),max(abs(r['diff_W']) for r in sv),sum(r['effective_s']for r in sv))
if __name__=='__main__':paper();telemetry()
