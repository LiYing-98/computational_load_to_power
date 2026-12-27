"""Step6 public evidence audit. Offline by default. No extraction or execution of outside code."""
from base import *
from pathlib import Path
import csv,zipfile,hashlib,io,json,math,re,collections
import pandas as pd
import numpy as np
import pyarrow.parquet as pq
D=B/'.runtime/sources'
U=T/'step1'; V=T/'step2'; N=R/'Node'
DX=O/'.runtime/sources'
H='r103u17 r103u21 r104u29 r104u33 r105u09 r105u15'.split()
def butter():
 DX.mkdir(exist_ok=True,parents=True)
 with zipfile.ZipFile(D/'BT1_runs') as z:
  x=pd.read_csv(z.open('butter_e_metadata.csv'))
 a=x[['run_id','experiment_id','slurm_job_id','host_name','is_gpu']].copy()
 a.insert(0,'row_id',np.arange(1,len(a)+1))
 a['start_utc']=pd.to_datetime(x.start_time,utc=True,format='mixed')
 a['end_utc']=pd.to_datetime(x.update_time,utc=True,format='mixed')
 a['duration_s']=(a.end_utc-a.start_utc).dt.total_seconds()
 visible=x.run_data.apply(lambda s:json.loads(s)['gpus'])
 assert visible.map(str).isin(['[0, 1]','[]']).all()
 a['active_gpu_hint']=visible.map(len)
 assert (a.is_gpu*2==a.active_gpu_hint).all() and a.run_id.is_unique
 a['listed_pair']=a.host_name.isin(H).astype(int)
 def conflicts(f):
  f=f.sort_values('start_utc');q=f.start_utc.to_numpy(dtype='datetime64[us]');v=f.end_utc.to_numpy(dtype='datetime64[us]')
  return pd.Series(np.searchsorted(q,v,'left')-np.searchsorted(np.sort(v),q,'right')-1,index=f.index)
 a['overlap_other_bt_runs']=0
 good=a[a.duration_s>0]
 a.loc[good.index,'overlap_other_bt_runs']=pd.concat([conflicts(g) for _,g in good.groupby('host_name')]).reindex(good.index)
 a['strategy']=x.run_data.apply(lambda s:json.loads(s).get('strategy'))
 a.to_csv(DX/'bt_join.csv',index=False,date_format='%Y-%m-%dT%H:%M:%S.%fZ')
 print(a.groupby(['listed_pair','is_gpu']).agg({'duration_s':['size','min','max'],'slurm_job_id':'nunique','host_name':'nunique','overlap_other_bt_runs':['sum','max']}).to_string(),flush=True)
 return a

import io,struct,zlib
def member(month,power=True):
 tail=D/('EJOB_tailpower' if power else 'EJOB_taililo')
 adj=int(load(tail.with_suffix('.info'))['ranged'].split()[1].split('-')[0])
 with zipfile.ZipFile(io.BytesIO(tail.read_bytes())) as z:
  m=next(v for v in z.infolist() if v.filename.endswith(f'2022{month:02d}_0.parquet' if power else month+'.parquet'))
 d=D/('EJOB_m'+str(month)+'power' if power else 'EJOB_'+month+'ilo')
 assert m.header_offset+adj==int(load(d.with_suffix('.info'))['ranged'].split()[1].split('-')[0])
 raw=d.read_bytes();i,j=struct.unpack_from('<HH',raw,26)
 assert m.filename==raw[30:30+i].decode() and m.compress_type==8
 x=zlib.decompress(raw[30+i+j:30+i+j+m.compress_size],-15)
 assert zlib.crc32(x)==m.CRC and len(x)==m.file_size
 return pq.ParquetFile(io.BytesIO(x))

def iso(t):
 return t.strftime('%Y-%m-%dT%H:%M:%S.%fZ')
def target(a):
 bt=a[a.is_gpu.eq(1)].copy()
 jid=set(bt.slurm_job_id)
 hosts=set(bt.host_name)
 slurm=[];sched=[];index=[]
 for m in (9,10,11):
  p=member(m)
  keys=['job_id','nodelist','start_time_tz','end_time_tz','state_simple','nodes_used','gpus_requested','partition']
  fields=['node_energy_total_watt_hours','gpu0_energy_total_watt_hours','gpu1_energy_total_watt_hours','node_energy_avg_watts_array','gpu_energy_avg_watts_array','gpu_energy_timeseries_gpu_array','gpu_energy_timeseries_node_array','gpu_energy_timeseries_timestamp_array','gpu_energy_timeseries_watts_array']
  v=p.read(columns=keys+fields).to_pandas()
  for k in ['start_time_tz','end_time_tz']:v[k]=pd.to_datetime(v[k],utc=True)
  slurm.append(v.loc[v.job_id.isin(jid)].copy())
  s=v.loc[v.nodes_used.gt(0)&(v.end_time_tz>v.start_time_tz),keys].explode('nodelist')
  sched.append(s[s.nodelist.isin(hosts)].copy());index.append(dict(month=m,parent_rows=len(v),candidate_rows=len(slurm[-1]),on_named_hosts=len(sched[-1])))
  del v,s
 sched=pd.concat(sched);by_host={h:q for h,q in sched.groupby('nodelist')}
 jobs=pd.concat(slurm).sort_values('job_id')
 assert jobs.job_id.is_unique and set(jobs.job_id)==jid
 ans=[];plots=[];kclock=[]
 with zipfile.ZipFile(D/'BT1_energy') as z,(DX/'eg_n.csv').open('w',newline='',encoding='utf8') as fn,(DX/'eg_g.csv').open('w',newline='',encoding='utf8') as fg:
  nw=csv.writer(fn);gw=csv.writer(fg)
  for w in [nw,gw]:w.writerow(['job','host','utc','channel','W'])
  for row in jobs.itertuples():
   j=row.job_id;t0=row.start_time_tz;t1=row.end_time_tz
   m=bt[bt.slurm_job_id.eq(j)]
   h=m.host_name.iloc[0]
   assert m.host_name.nunique()==1
   y=pd.read_csv(z.open(f'butter_e_energy/{j}.csv'))
   assert y.timestamp.str.endswith('Z').all()
   ny=pd.to_datetime(y.timestamp.str[:-1]).dt.tz_localize('America/Denver').dt.tz_convert('UTC')
   ng=(ny>=t0)&(ny<t1)&(y.node==h)
   if row.gpu_energy_timeseries_timestamp_array is None:ts=[];dev=[];power=[];gs=[]
   else:ts=row.gpu_energy_timeseries_timestamp_array;dev=row.gpu_energy_timeseries_gpu_array;power=row.gpu_energy_timeseries_watts_array;gs=row.gpu_energy_timeseries_node_array
   assert len(ts)==len(dev)==len(power)==len(gs)
   gy=pd.DatetimeIndex(ts).tz_localize('America/Denver').tz_convert('UTC')
   gg=(gy>=t0)&(gy<t1)&(np.asarray(gs,dtype='object')==h)
   mot=by_host[h];busy=mot[(mot.job_id!=j)&(mot.start_time_tz<t1)&(mot.end_time_tz>t0)]
   issues=[]
   if row.nodes_used!=1 or list(row.nodelist)!=[h] or not y.node.eq(h).all() or set(gs)-{h}:issues.append('host')
   if row.gpus_requested!=2 or set(dev)!={0,1}:issues.append('pair')
   if not ng.any() or not gg.any():issues.append('empty')
   if len(busy):issues.append('cojob')
   if not pd.notna(t0) or not pd.notna(t1) or not t1>t0:issues.append('time')
   ok=int(not issues)
   n0=int((pd.to_datetime(y.timestamp,utc=True).between(t0,t1,inclusive='left')).sum())
   g0=int(((gy-pd.Timedelta(hours=6)>=t0)&(gy-pd.Timedelta(hours=6)<t1)).sum())
   ans.append(dict(job=j,host=h,start_utc=iso(t0),end_utc=iso(t1),state=row.state_simple,ok=ok,reason='+'.join(issues),gpus_requested=row.gpus_requested,other_parents=len(busy),run_count=len(m),runs_covered=int((m.start_utc.ge(t0)&m.end_utc.le(t1)).sum()),n_rows=len(ny),g_rows=len(gy),n_utc_unadjusted=n0,g_utc_unadjusted=g0,n_clipped=int(ng.sum()),g_clipped=int(gg.sum()),n_start_delay_s=(ny.min()-t0).total_seconds(),g_start_delay_s=(gy.min()-t0).total_seconds() if len(gy) else None,n_wh=row.node_energy_total_watt_hours,g0_wh=row.gpu0_energy_total_watt_hours,g1_wh=row.gpu1_energy_total_watt_hours))
   def fmt(t):
    return np.datetime_as_string(t.to_numpy(dtype='datetime64[us]'),unit='us',timezone='UTC')
   nw.writerows(zip([j]*len(ny),[h]*len(ny),fmt(ny[ng]),['N']*len(ny),y.watts.to_numpy()[ng]))
   gw.writerows(zip([j]*len(gy),[h]*len(gy),fmt(gy[gg]),np.asarray(dev)[gg],np.asarray(power)[gg]))
 df=pd.DataFrame(ans)
 df.to_csv(O/'audit/sources/jobs.csv',index=False,encoding='utf-8-sig')
 table('audit/sources/partitions.csv',index)
 print(df.groupby(['ok','reason','state']).size(),df[['n_rows','g_rows','n_clipped','g_clipped','runs_covered','n_start_delay_s','g_start_delay_s']].agg(['min','max','sum']).to_string(),flush=True)
 return df

def quality(a):
 q=pd.read_csv(D/'BT1_config')
 q.columns=q.columns.str.strip()
 q=q[q.HOSTNAMES.isin(a.loc[a.is_gpu.eq(1),'host_name'])].copy()
 assert len(q)==46 and q.HOSTNAMES.is_unique and q.GRES.str.strip().eq('gpu:v100:2').all()
 with zipfile.ZipFile(D/'BT1_qc') as z:
  c=pd.read_csv(z.open('runs_with_standardized_energy.csv'))
 assert c.run_id.is_unique and c.run_id.eq(c['run_id.1']).all() and c['filter'].eq(False).all()
 chk=c.merge(a,on='run_id',validate='1:1',suffixes=('_c','_a'))
 assert len(chk)==len(c) and chk.node.eq(chk.host_name).all() and chk.slurm_job_id_c.eq(chk.slurm_job_id_a).all()
 assert chk.is_gpu_c.eq(chk.is_gpu_a).all()
 frame=a[['row_id']].copy()
 frame['author_final']=a.run_id.isin(c.run_id).astype(int)
 frame.to_csv(DX/'bt_qc.csv',index=False)
 print('QC',len(c),c.is_gpu.sum(),len(q))
 return frame

def inspect_ilo():
 """NLR 288 published node sample check. Select dates on Slurm coverage, before considering W."""
 q=pd.read_csv(O/'audit/sources/jobs.csv');x={}
 for r in q[q.ok==1].itertuples():
  start=pd.Timestamp(r.start_utc).tz_convert('America/Denver').floor('D')
  end=pd.Timestamp(r.end_utc).tz_convert('America/Denver').floor('D')
  for d in pd.date_range(start,end,freq='D'):x.setdefault(d.strftime('%Y%m%d'),set()).add(r.host)
 u=set(q.loc[q.ok==1,'host']);days=[]
 while u:
  dt=max(sorted(x),key=lambda d:len(x[d]&u))
  days.append(dt);u-=x[dt]
 n=pd.read_csv(DX/'eg_n.csv');n=n[n.job.isin(q.loc[q.ok==1,'job'])].copy()
 n['ts']=pd.to_datetime(n.utc,utc=True).dt.tz_convert('America/Denver').dt.tz_localize(None)
 n['day']=n.ts.dt.strftime('%Y%m%d');records=[]
 for d in days:
  tb=member(d,False)
  q0=tb.read(columns=['dv','ts','vl'])
  import pyarrow.compute as pc,pyarrow as pa
  y=q0.filter(pc.is_in(q0.column('dv'),value_set=pa.array(sorted(x[d])))).to_pandas()
  a=n[n.day==d].merge(y,left_on=['host','ts'],right_on=['dv','ts'],how='left',validate='many_to_one')
  for h,m in a.groupby('host'):
   k=m[m.vl.notna()];eq=k.vl.eq(k.W)
   records.append(dict(local_day=d,host=h,jobs=m.job.nunique(),bt_rows=len(m),ilo_same_time=len(k),equal_watts=int(eq.sum()),missing=int(m.vl.isna().sum()),different=int((~eq).sum()),max_abs_W=(k.vl-k.W).abs().max() if len(k) else None))
 v=pd.DataFrame(records)
 print('288 iLO',v.host.nunique(),v.sum(numeric_only=True).to_dict(),flush=True)
 table('audit/sources/ilo.csv',records)
 return v

def digest(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def offline_checks():
 # All 1,973 distinct published SMC files, counted once per Git object.
 objects=rows(U/'node/objects.csv')
 unique={x['git_blob']:x for x in objects}
 assert (len(objects),len(unique))==(3366,1973)
 fdir=U/'.runtime/node/blobs'
 fields=collections.Counter()
 for blob,r in unique.items():
  data=(fdir/blob).read_bytes()
  assert sha(data)==r['sha256']
  if Path(r['path']).name.startswith('node_'):
   fields.update(re.findall(rb'"key"\s*:\s*"([^"]+)"',data))
 print('SMC',fields)
 smc=pd.read_csv(U/'node/smc_nodes.csv')
 assert len(smc)==2854 and (smc.decision=='同一轨迹，排除重复').sum()==1072
 assert len(rows(U/'node/aliases.csv'))==5
 src=load(D/'S03_catalog')
 for f,name,n in zip(src['files'],['L22train.csv','L22test.csv','L22metadata.txt'],[116644,4218,None]):
  p=N/'step3/evidence/field/raw'/name
  assert hashlib.md5((p if n else D/'S03_metadata').read_bytes()).hexdigest()==f['computed_md5']
  assert hashlib.md5(p.read_bytes()).hexdigest()==next(m['computed_md5'] for m in load(D/'S03_version1')['files']if m['name']==f['name'])
  if n:
   v=pd.read_csv(p,low_memory=False)
   assert len(v)==n and 'power' in v and 'tot_power' in v
 links=pd.read_csv(U/'node/links.csv')
 assert len(links)==156 and links.full_elapsed_and_power_match.all()
 # All CSV headers and archived X09 octa-GPU power fields.
 prior={r['key']:r for r in rows(S/'audit/external/x09.csv')}
 pkg=V/'.runtime/survey/X09_zip'
 with pkg.open('rb') as fh:assert hashlib.file_digest(fh,'md5').hexdigest()==load(D/'X09_fig')['files'][0]['computed_md5']
 checks=[]
 with zipfile.ZipFile(pkg) as z:
  root=next(i for i in z.namelist() if i.endswith('/LICENSE'))
  assert b'NonCommercial-NoDerivatives 4.0' in z.read(root)
  for f in rows(V/'survey/x09_inventory.csv'):
   body=z.read(f['member'])
   assert sha(body)==f['sha256']
   k=f['member_id'];pr=prior[k]
   cols=next(csv.reader([body.split(b'\n',1)[0].decode('latin1')]))
   missing_n=not any(re.search(r'\b(system|psu|wall|node|server|total) power \[w\]|^(total|psu|system|node|server)_power_w',nm,re.I)for nm in cols)
   assert missing_n
   gpu=0;cpu=None;nvalid=None
   if f['gpu_type'] in ('H100','B200'):
    g=[f'gpu{i}_power_W' for i in range(8)]
    v=pd.read_csv(io.BytesIO(body),usecols=['timestamp','cpu_power_W']+g)
    cpu=int(pd.to_numeric(v.cpu_power_W,errors='coerce').notna().sum())
    gpu=sum(col in v for col in g)
    nvalid=int(v[g].notna().all(axis=1).sum())
    assert cpu==0 and gpu==8
   else:
    assert {'CPU Package Power [W]','GPU Power [W]'}<=set(cols)
    gpu=1
   checks.append(dict(key=k,reference=f['reference'],hardware=f['gpu_type'],status=pr['status'],raw_columns=len(cols),gpu_headers=gpu,eight_present_rows=nvalid,eight_numeric_cpu_rows=cpu,independent_node_column=0,sha256=f['sha256']))
 assert len(checks)==95 and len({x['reference'] for x in checks})==72
 table('audit/sources/x09.csv',checks)
 # ORFEO published host names, no user/account identifiers are exported.
 x=pd.read_parquet(D/'ORFEO_runs',columns=['id_job','nodelist','time_start','time_end','gres_used'])
 assert len(x)==98744 and x.gres_used.isna().all()
 hardware=set(pd.read_csv(N/'step5/revision/orfeo/mask/sampling.csv').host_id)
 base=int(pd.Timestamp('2026-03-02T00:00Z').timestamp())
 y=x[(x.time_start>0)&(x.time_end>x.time_start)&(x.time_start<base+86400)&(x.time_end>base)]
 def hosts(s):
  m=re.fullmatch(r'([a-z]+)\[(\d+)-(\d+)\]',s)
  return {m[1]+str(i).zfill(len(m[2])) for i in range(int(m[2]),int(m[3])+1)} if m else set(s.split(','))
 match=y.nodelist.map(lambda s:bool(hosts(s)&hardware));touched=y.loc[match]
 orfrows=[]
 for kind in ('ipmi','nv','sensor'):
  raw=N/f'step5/.runtime/raw/{kind}.parquet'
  q=pq.ParquetFile(raw);assert digest(raw)==load(raw.with_suffix('.parquet.meta'))['sha256']
  orfrows.append(dict(layer=kind,rows=q.metadata.num_rows,columns='|'.join(q.schema_arrow.names),file_sha256=digest(raw)))
 table('audit/sources/orfeo.csv',orfrows)
 # AcmeTrace power and job samples are deliberately not joined on time.
 acme=[]
 for name in ('seren','kalos'):
  p=U/f'.runtime/survey/S07_trace_{name}'
  q=pd.read_csv(p,usecols=['job_id','type','state','duration'],low_memory=False)
  assert not {'host','node','gpu_id','node_id','device'}&set(pd.read_csv(p,nrows=0).columns)
  ok=q['type'].isin(['Pretrain','SFT'])&q.state.eq('COMPLETED')&q.duration.gt(0)
  acme.append(dict(table=name,scope='all',fields=len(pd.read_csv(p,nrows=0).columns),rows=len(q),distinct_jobs=q.job_id.nunique(),candidate=int(ok.sum()),median_s=None,numeric=None,missing='host and physical allocation'))
 for name in ('GPU_AB_Power','GPU_C_Power','POWER_USAGE'):
  p=D/('S07_'+name)
  q=pd.read_csv(io.BytesIO(p.read_bytes().rsplit(b'\n',1)[0]))
  dt=pd.to_datetime(q.Time,format='mixed',utc=True).diff().dt.total_seconds()
  num=q.iloc[:,1:] if name=='POWER_USAGE' else q[['Sys_Total_Power','PSU_IN_SUM','CPU_Power']]
  acme.append(dict(table=name,scope='first 262144 bytes to final LF',fields=len(q.columns),rows=len(q),distinct_jobs=None,candidate=None,median_s=dt[dt.gt(0)].median(),numeric=int(num.apply(pd.to_numeric,errors='coerce').notna().sum().sum()),missing='job_id'))
 table('audit/sources/acme.csv',acme)
 # Verify RRZE central directory and the few source files highlighted in earlier reviews.
 with zipfile.ZipFile(U/'.runtime/survey/S06_tail') as z:
  paths={e.filename:e for e in z.infolist() if e.filename.startswith('llm/training/') and not e.is_dir()}
  assert len(paths)==240
  with (U/'.runtime/survey/S06_zip').open('rb') as f:
   for r in rows(U/'survey/rrze_directory.csv'):
    e=paths[r['member']];assert e.CRC==int(r['crc32'],16) and e.file_size==int(r['bytes'])
    if r['sha256']:
     f.seek(int(r['offset_bytes']));hdr=f.read(30);i,j=struct.unpack_from('<HH',hdr,26);assert f.read(i).decode()==e.filename;f.read(j);c=f.read(e.compress_size)
     assert sha(zlib.decompress(c,-15) if e.compress_type==8 else c)==r['sha256']
 # New small samples. No notebooks or upstream code executed.
 with zipfile.ZipFile(D/'LISA_runs') as z:
  sl=[pq.ParquetFile(io.BytesIO(z.read(f))) for f in z.namelist() if f.endswith('.parquet')]
  assert len(set(tuple(p.schema_arrow.names)for p in sl))==1
  lisa=sum(p.metadata.num_rows for p in sl)
 hw=pq.ParquetFile(D/'LISA_hw');lisa_hw=hw.metadata.num_rows
 with zipfile.ZipFile(D/'ZBST_runs') as z:
  rl=pd.read_csv(z.open(next(f for f in z.namelist() if f.endswith('/rl_jobs.csv'))))
 part=pd.read_csv(io.BytesIO((D/'IFB_sample').read_bytes().rsplit(b'\n',1)[0]))
 assert part.gpu_power_watts_avg.notna().any()
 zm=pd.read_csv(D/'ZME_log')
 assert 'energy_consumed' in zm and len(zm)==4661
 specs=load(N/'step3/evidence/host_raw/epa.json')
 specfields=['installed_num_dimms_for_typical_or_single_configuration','installed_memory_for_typical_or_single_configuration_gb','typical_or_single_configuration_redundant_power_supply','num_power_supplies_for_typical_or_single_configuration','liquid_cooling_capability_enabled_on_shipment','sert_idle_measurement_watts_typical_or_single_configuration']
 table('audit/sources/specs.csv',[dict(field=k,records=len(specs),nonblank=sum(bool(str(r.get(k,'')).strip()) for r in specs)) for k in specfields])
 info={'smc_files':len(objects),'smc_unique':len(unique),'smc_node_keys':{k.decode():v for k,v in fields.items()},'smc_cmu_links':len(links),'smc_cmu_runs':links.run_id.nunique(),'orfeo_slurm_records':len(x),'orfeo_slurm_ids':x.id_job.nunique(),'orfeo_gres_nonnull':int(x.gres_used.notna().sum()),'orfeo_positive_march2_on_candidates_ids':touched.id_job.nunique(),'orfeo_positive_march2_on_candidates_rows':len(touched),'orfeo_positive_march2_candidate_hosts':len(set().union(*(hosts(s) for s in touched.nodelist))&hardware),'lisa_rows':lisa,'lisa_hardware_rows':lisa_hw,'lisa_slurm_fields':sl[0].schema_arrow.names,'ifb_complete_prefix_rows':len(part),'ifb_gpu_power_filled':int(part.gpu_power_watts_avg.notna().sum()),'zbst_rows':len(rl),'zbst_fields':list(rl.columns),'zme_rows':len(zm),'zme_fields':list(zm.columns),'zme_numeric_consumption':int(pd.to_numeric(zm.energy_consumed,errors='coerce').notna().sum()),'rrze_llm_files':len(paths)}
 save('audit/sources/field_checks.json',info)
 print('field checks',str(info)[:600])
 return info

# Human-adjudicated lineage. A family can contain different releases and shared runs.
catalog="""S01|Kestrel|312.v2 10.7799/3025227|Vercellino 等，NLR|DOE/NLR/ALLIANCE，见 NOTICE|LoRA 与扩散训练|双 EPYC9554，H100×4 参考|无，设施曲线为模拟|四卡 NVML mW|RAPL 0+2 顶层代理|5/10 Hz，未校绝对钟|46 作业、299 机次、62 代号，OEDI8651及镜像同源|原流|四卡+代理|同作业无独立 N|补 46 个作业逐机全路输入与时钟|S01_catalog|Kestrel 312 Vercellino LoRA GPU training dataset BMC PDU ipmi supplementary Kestrel NREL node power measurements synchronized RAPL
VIN|Koszczal|10.2298/CSIS240722023K|Koszczał 等|原文只核表，无再分发|空闲、Xception 单跑及混部|Xeon Silver 4210×2、Quadro RTX5000×4|WT310E，支路待查|四卡逐列|perf/RAPL，封装范围待核|电表10Hz，异源均值|一机7工况，附加进程随档变化|原表1–3|B、R表值差额|无逐次原流和共同掩码|取电表、四卡、双插槽日志和校时|VIN_doi|"Vinnana" Xception WT310E power cloud github experiments dataset
S02|LatifHGX|2507.16781v1，10.1109/TCC.2026.3700971|Latif 等|原文、录用稿与白皮书仅复核|5 QLoRA、3 VLM|HGX H100×8，EPYC9474F 或9534|IPMI 全路未证|原报八卡总量|无|节点20s，各路时基未知|两机16均值，白皮书、录用稿不加样本|表 I–II|B 表值差额|CPU 缺失，双机散热与配置混杂|取两台原始 IPMI、全卡、CPU 与时标|S02_article|Latif HGX cooling benchmarking large language models BNL raw IPMI PDU GPU results dataset power repository GitHub
S04|MLPerfSMC|training_results_v4.0 6fe954378efe4a1a1bd665550b18ff8f26018def|Supermicro，MLCommons|Apache-2.0，另遵 MLPerf 使用规则|模型训练及微调|Xeon8462Y+×2，H100×8|AC、DC 标注分支|缺逐机全卡|缺|time_ms，约2s|AC/DC 共享计时，复用 S03 SMC，另见 audit/mlperf_tree.csv 和 audit/mlperf_logs.csv|原始提交|N 单项|仅 power_reading，物理表与序号未经证实|同一轮次逐机补八卡和封装|S04_index|MLPerf training v6 AC DC power GPU per card H100 PSU log power_measurement smc
S03|CMU_compilation|10.1184/R1/29067572.v1 与 v2|Newkirk 等，CMU、LBNL|CC BY 4.0|9+3 训练项|SMC、Dell、BNL H100|power，tot_power 可能含互连|未列|未列|elapsed_time_min 等处理时间|SMC回连S04，BNL回连S13，Dell辅助序列单列|处理表|N 单项|不能分解或再计验证规模|回原始作业逐节点同步采集记录|S03_catalog|AI Training Node Level Power Draw，两次版本 MD5 和 README
S07|AcmeTrace|6d6ac9c，HF a484f776|上海人工智能实验室|CC BY 4.0|SFT、预训练与其他|Seren、Kalos|Seren IPMI，PSU_IN_SUM|POWER_USAGE 按地址和索引|CPU_Power 无插槽域|样本 IPMI 300s、卡15s|作业表有 node_num、gpu_num 无物理键|作业全表、仪表前缀|候选作业|无作业到机卡映射，传感表无 job_id|补调度分配、训练状态与校准|S07_readme|AcmeTrace training gpu power server job id mapping datasets telemetry
ORFEO|ORFEO|Zenodo 19468082，19453924，19454147，19455902，19462268|Pasianotto、Cozzini、Tosato|CC BY 4.0|HPC 混合负载|7 个 GPU 主机代号|IPMI 支路待核|nvidia_smi.power_draw|部分 IPMI 传感器，Sum 不再加|2026-03-02 UTC，约1–2s|Slurm 只作分配线索，lm_api_usage 不能证明训练|原流与历史同窗|状态未明诊断|无更新事件，gres_used 全空|补模型、训练事件、卡位、独占和时钟|ORFEO_index|ORFEO GPU telemetry data ipmi nvml slurm user jobs archive dataset
X09|Elsayed|10.6084/m9.figshare.31654879.v1 file62953543|Ahmed Abdelaziz、Al-Obaidi、Farag|包内 CC BY-NC-ND 4.0，仅本地核查|训练采样|RTX3060、8×H100/B200|无，System Agent 不是整机|GPU Power [W] 或 gpu0–7_power_W|CPU Package Power [W] 或空 cpu_power_W|单卡约0.093–0.099s，八卡约0.02s|95 文件，72 去重，硬件未追认|原包|仅分域|八卡 CPU 全空，单卡无节点|补独立 N、CPU 域、原始开工时间|X09_fig|site:figshare.com 31654879 high resolution AI training data server power
S13|BNL|2412.08602|Latif 等，BNL|原论文只核查|VQA、ResNet-152|双路 EPYC9354，8×H100|PDU/DCIM，六出口加总未核|缺|缺|S03 60/900s，方法1/5min冲突|仅 S03 BNL 的3组，不与 S02 推定独立|表1及处理表|节点中位数|无同步 G，不能以中位数作平均|补六路及全卡日志和重采样依据|S13_article|BNL eight-GPU training PDU DCIM ResNet VQA 2412.08602
BT1|Eagle|10.25984/2329316，作者 8ff0b207|Tripp 等，NREL|CC BY 4.0，说明代码 MIT|BUTTER-E 训练|Eagle，36 CPUS、V100×2|hpcmon，实核 iLO|外接 EJOB 双卡|设备标记，非功率|分钟快照，Z 按 Denver 本地重释|与 EJOB 和 EGL 按父作业主机时间对齐|运行表与分钟电表|同源诊断|缺传感器刷新、平均时间及同步界|补仪表代表区间、全路、独占、更新日志|BT1_schema|site:openei.org BUTTER-E neural networks node power Watts GPU per-device
S06|RRZE|Zenodo 20083679，52d1f50255e43e7f7d6c7577d1a0efa42009647b|Mayr 等，RRZE|归档 CC BY 4.0|LLaMA3 继续训练|多平台|未见训练 N 原流|运行工具、限值|未获|未获|源码与Zenodo同族，240个训练目录文件|目录、脚本、配置|实验设计|powercap_training_4x.sh 只属脚本|补实跑日志及各路读数|S06_archive|site:github.com/RRZE-HPC training Power energy measurement logs archived HPC performance benchmark
HB|Huber|2508.07706，678012f729ab17313fcd34e7353215dbd6cf1294|Huber 等，RAI-SCC|仓库 BSD 3-Clause；论文只核|ResNet50 等|双路 8368 或9354，A100/H100|未见对应独立服务器输入|参与卡图，闲卡未核|perun 每插槽图|脚本和图表粒度不能等同|作者代码、论文同源|文献及脚本|设计参考|未取同机三路原流，线程默认值不证实际设置|补原始运行、电表、闲卡和进程配置|HB_repo|site:github.com ResNet RAI-SCC perun synchronized profiles energy Huber dataset
HW|configuration|Node/step3 固定版，EPA qifb-fcj2|EPA ENERGY STAR、各厂商、TOP500|事实及原报值核查，不转发|服务器清单与空闲|多平台|配置或 SERT 空闲|未配套|未配套|无同窗|Kestrel 平台说明与 S01 不重计|原始申报、冻结表|配置|无训练更新或同机空闲配对|补资产、内存、互连、风扇、电源铭牌和实测|HW_epa|核查 EPA DIMM 数、内存、冗余电源、液冷、SERT 和 TOP500
KJOB|Kestrel|NLR302 10.7799/3023270|Clark、Selensky、Menear|DOE/NLR/ALLIANCE|Kestrel Slurm|多节点|ConsumedEnergyRaw 派生 Wh|未见逐卡时序|CPU TDP 估计|Mountain 作业起止|覆盖 S01 日历，未另作独立样本|数据卡|排程线索|没有可回接到 312 的逐机 N 原流|补逐资产同步输入而非作业总量|KJOB_card|site:data.nlr.gov Kestrel BMC power PDU iLO training power experiment node CSV IPMI
EJOB|Eagle|NLR295 10.7799/3023273，2022年9–11月分区|Clark、Selensky、Menear|DOE/NLR/ALLIANCE，不再识别匿名主体|BT1 对应 Slurm|V100×2|iLO 作业 Wh，N 时序用 BT1|Ganglia gpu_energy_timeseries_* 数组|CPU_TDP 估值|父作业 *_tz，数组实物 timestamp[us]，当地钟|与 BT1 同作业，EGL 重读|原分区|B 假设性诊断|无传感器同步证书、绝对资产及独占证明|补刷新、相位、同期插槽原流|EJOB_nlr|site:data.nlr.gov Eagle 295 node GPU Power metrics ganglia gpu_energy_timeseries time usage API timestamp
EGL|Eagle|NLR301 10.7799/3015213，288 10.7799/3015211|Struan Clark，NLR|DOE/NREL/ALLIANCE|BT1 同名同窗复查|Eagle 双 GPU|iLO 瞬时，进线覆盖未知|301 有双卡 power_usage_report|仅温度利用率等|约60s，源格式与UTC交叉核对|六机301及全机288与BT1/EJOB重复遥测|目录、原流、288三日|字段与时钟验证|无独立仪表校准，非新作业|确认 iLO 端口、更新时延、软件链|EGL_nlr|site:data.nlr.gov 301 Eagle GPU node metrics period iLO Ganglia sampling interval
IFB|IBM_ado|df04ebe12c5a52696cf0eda5ac88be62d5aaf0f7|IBM Research|Apache-2.0|SFTTrainer 微调|多 GPU|缺|gpu_power_watts_avg 等汇总|cpu_compute_utilization|train_runtime|HF数据卡和CSV同源|CSV前缀|性能线索|样本590行均值有值201行，无逐机 N|补单机分项电表|IFB_card|site:huggingface.co/datasets GPU power data measurements fine-tuning PDU or ipmi AI workloads traces
ZSR|Sidiropoulos|Zenodo21058153|Tasos Sidiropoulos|元数据CC BY4.0，文件受限未申请|vLLM 请求重建|GPU|未证|PowerSensor3、NVML|未证|20Hz、1Hz|重建模型训练不是测量业务|仅目录|排除|被测为服务请求|另核实训练测点|ZSR_archive|LLM finetuning training raw PDU GPU NVML RAPL power data logging repository Zenodo synchronized
ZBP|Shi|Zenodo23585227 v2.2|Haotian Shi|CC BY4.0|算子、NN1/NN2、推理|RTX3090等|未列|GPU-Z board|未列|未核|旧 Z1 的同系列，不加样本|目录及字段说明|算子线索|原测点仅板功率|补独立节点、CPU|ZBP_archive|LLM finetuning training raw PDU GPU NVML RAPL power data logging repository Zenodo synchronized
DIST|StellarLuminosity|Energy/HEAD，arXiv2605.13981|StellarLuminosity|README标注Apache-2.0，仅审阅|蒸馏及评测|多 GPU|无独立 N 方法|nvmlDeviceGetPowerUsage|CodeCarbon / RAPL|默认说明0.5s|阶段能耗工具非数据集|原始记录程序|仪表设计|无可配对节点标签|补原始电表、方法对应作业|DIST_logger|LLM finetuning training raw PDU GPU NVML RAPL power data logging repository Zenodo synchronized
ZME|SAFES|Zenodo22723748|Marco Wagner|CC BY4.0|神经网络训练|各类 GPU|缺|energy_consumed 等汇总|未列|配置级|单个CSV|原表|配置|无逐窗、独立输入|补服务器及多通道|ZME_log|site:zenodo.org server energy power meter NVIDIA-smi GPU training dataset BMC experiments PowerEdge
ZBST|BuildingRL|Zenodo23313222|ByungKi Jeon|CC BY4.0|建筑控制强化学习训练|CPU、GPU|建筑用电非服务器 N|train_gpu_J|train_pkg_J、train_share|train_wall_s|派生统计同源|原包rl_jobs.csv|方法|进程分摊及累计能耗，无独立 N|补原始全路功率和逐卡读数|ZBST_runs|site:zenodo.org 'RAPL' 'NVML' 'external' wall measurements deep learning training GPU CPU Synch
GH|Grace|2605.01938v1|Sameh Abdulah 等|CC BY 4.0，原文审阅|优化器卸载|4 GH200 模组|模组非整机|NVML|hwmon 嵌套域|100ms|继承 Step5 GH|论文方法|设计参考|模组不能当 N|补主机全路和域图|GH_paper|原文 hwmon Grace CPU module NVML offloading
LISA|SURF|Zenodo13685426，旧13625495|Xiaoyu Chu 等|CC BY4.0|HPC、ML 混合|CPU/GPU 多机型|未核|监控说明|监控说明|Europe/Amsterdam，30s|两版同族，timestamp_seconds 勘误|硬件及完整调度文件|配置和调度|作业表无训练事件，6.9 GB 联表未取|补可辨训练事件及独立输入再核|LISA_catalog|site:zenodo.org ORFEO Pasianotto Cozzini slurm_job_table training tasks workload mapping archive machine learning power telemetry"""
def catalogue():
 records={};leads={r['id']:r for r in rows(K/'inputs/leads.csv')}
 for line in catalog.splitlines():
  rec=dict(zip('source_id family source_version upstream license task hardware n_boundary all_gpu cpu_domain clock linkage evidence_grade accepted_targets limitation next_action ref query'.split(),line.split('|'),strict=True))
  key=rec['source_id'];assert key not in records;records[key]=rec
 assert set(leads)<=set(records)
 return records,leads

DATE="2026-12-27"
def inventory(records,leads):
 local={
 'S01':[R/'CPU/step2/01_data/raw/dataset.zip',S/'results/jobs.csv',S/'results/hosts.csv',S/'results/windows.csv',F/'Training/step5/audit/NLR_NOTICE.md'],
 'VIN':[N/'step3/.runtime/hwrev/N03.pdf'],
 'S02':[N/'step5/.runtime/raw/cooling',N/'step5/.runtime/raw/cooling_ieee',N/'step3/evidence/field/raw/SMwhite_nvidia.pdf'],
 'S03':[N/'step3/evidence/field/raw'/fn for fn in ('L22train.csv','L22test.csv','L22metadata.txt','L22b.pdf')]+[U/'node/links.csv',U/'node/kilt.csv'],
 'S04':[U/'node'/fn for fn in ('objects.csv','aliases.csv','smc_nodes.csv','temporal.csv')]+[U/'.runtime/node/ac.json',U/'.runtime/node/dc.json'],
 'S13':[N/'step3/evidence/field/raw/BNL.pdf'],
 'S06':[U/'.runtime/survey/S06_tail',U/'.runtime/survey/S06_zip',U/'survey/rrze_directory.csv'],
 'S07':[U/'.runtime/survey/S07_trace_kalos',U/'.runtime/survey/S07_trace_seren',U/'.runtime/survey/S07_LICENSE'],
 'X09':[V/'.runtime/survey/X09_zip',V/'survey/x09_inventory.csv',S/'audit/external/x09.csv'],
 'ORFEO':[N/'step5/.runtime/raw'/k for k in ['ipmi.parquet','nv.parquet','sensor.parquet']]+[N/'step5/revision/orfeo/mask'/k for k in ['summary.csv','stress_windows.csv.gz','sampling.csv']],
 'HW':[N/'step3/evidence/host_raw/epa.json',N/'step3/evidence/host_sources.csv',F/'Node/step3/README.md'],
 'HB':[W/'补充文献/09_任务到设施用电映射/2025_Huber_Parallel_Neural_Training_Energy_arXiv2508.07706.pdf']}
 imported=[];sources=[];search=[];materials=[]
 # Recheck previous lineage. Do not treat the old team's visit as a new web read.
 transfer={'FIX':'baseline','S01L':'S01','S01P':'S01','HW1':'HW','DUP1':'S01','DUP2':'S01','BT2':'BT1','Z1':'ZBP','HB1':'HB','HN':'S03'}
 for old in rows(F/'Training/step5/audit/sources.csv'):
  i=old['source_id'];now=transfer.get(i,i if i in records else '')
  imported.append(dict(old_id=i,old_version=old['version'],old_access=old['access_date'],url=old['url'],license=old['license'],source_id=now,overlap=old['overlap'],original_limit=old['rejection_reason'],treatment='并入或作同族对照' if now else '仅继承定位和排除理由，未据此认定新标签'))
 table('audit/sources/previous.csv',imported)
 for f in sorted(D.glob('*.info')):
  a=load(f);sid=a['source_id']
  if sid=='ML6':sid='S04'
  if f.stem.startswith('EJOB_') and f.stem.endswith('ilo'):sid='EGL'
  item=f.stem;p=D/item
  assert sid in records
  if a['sha256']:assert p.stat().st_size==a['bytes'] and digest(p)==a['sha256']
  materials.append(dict(source_id=sid,item=item,kind='GET',locator=str(p.relative_to(B).as_posix()) if a['sha256'] else None,accessed=a['accessed'],url=a['url'],status=a['status'],extent=(a['ranged'] or 'entire response') if a['sha256'] else None,bytes=a['bytes'],sha256=a['sha256']))
 for sid,paths in local.items():
  for idx,p in enumerate(paths):
   loc=p.relative_to(R).as_posix() if p.is_relative_to(R) else 'W/'+p.relative_to(W).as_posix()
   scope='directory, partial' if p.name in ('S06_tail','S06_zip') else 'local'
   materials.append(dict(source_id=sid,item=sid+'_local'+str(idx+1),kind='offline',locator=loc,accessed=DATE,url=leads.get(sid,{}).get('entry'),status='verified',extent=scope,bytes=p.stat().st_size,sha256=digest(p)))
 assert len({k['item'] for k in materials})==len(materials)
 table('audit/sources/files.csv',materials)
 for i,a in records.items():
  avail=[k for k in materials if k['source_id']==i and k['sha256']]
  assert avail
  primary=next((m for m in avail if m['item']==a['ref']),avail[0])
  if i in ('S01','VIN','S02','S03','S13','X09','HW'):
   primary=next(m for m in avail if m['kind']=='offline')
  url=leads[i]['entry'] if i in leads else primary['url']
  if i=='S03':url='https://doi.org/10.1184/R1/29067572.v2'
  if i=='ORFEO':url='https://zenodo.org/records/19468082'
  if i=='HW':url='https://data.energystar.gov/api/views/qifb-fcj2.json'
  if i=='EJOB':url='https://data.nlr.gov/submissions/295'
  if i=='EGL':url='https://data.nlr.gov/submissions/301'
  if i=='KJOB':url='https://data.nlr.gov/submissions/302'
  if i=='IFB':url='https://huggingface.co/datasets/ibm-research/LLMFineTuningBench'
  if i=='DIST':url='https://github.com/StellarLuminosity/Energy'
  if i in ('LISA','ZSR','ZME','ZBST','ZBP'):url='https://zenodo.org/records/'+dict(LISA='13685426',ZSR='21058153',ZME='22723748',ZBST='23313222',ZBP='23585227')[i]
  keys=(K/'templates/audit/sources.csv').read_text(encoding='utf-8-sig').strip().splitlines()[0].split(',')
  source={k:a.get(k) for k in keys}
  source.update(access_date=DATE,url=url,artifact_hash=primary['sha256'],artifact_id=primary['item'],material_count=len(avail),roster='lead' if i in leads else 'extended',next_action=a['next_action'],qualified_labels=0)
  sources.append(source)
  failed=[k['item']+'='+str(k['status']) for k in materials if k['source_id']==i and not k['sha256']]
  search.append(dict(date=DATE,channel='公开目录/原件与本地台账' if i in ('S03','HW','S13','GH') else '网页定向查找、公开目录或归档',query=a['query'],source_id=i,access_result=a['evidence_grade']+'。'+a['linkage']+('。受阻入口 '+','.join(failed) if failed else ''),evidence='audit/sources/files.csv#'+i,files_checked='|'.join(k['item'] for k in avail),gap=a['limitation'],next_action=a['next_action'],url=url))
 table('audit/sources.csv',sources);table('audit/search.csv',search)
 return materials
def notice():
 import html
 out=['# 署名、许可与处理范围','本地研究使用。无再识别或外部联系。原始遥测及下载缓存均不进入对外材料。DOI、版本与文件定位见 [来源](../sources.csv) 和 [文件台账](files.csv)。','Charles Tripp、Jordan Perr-Sauer、Erik Bensen、Jamil Gafur、Ambarish Nag、Avi Purkayastha 等，[BUTTER-E](https://doi.org/10.25984/2329316)，NREL / OEDI，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。独立进行时区修正、筛选、同机核验与诊断。作者处理代码仅供核查。','Struan Clark、Matt Selensky、Kevin Menear，[Eagle Jobs](https://doi.org/10.7799/3023273) 及 [Kestrel Jobs](https://doi.org/10.7799/3023270)。DOE/NLR/ALLIANCE。另见 [312 归属与声明](../NLR_NOTICE.md)。','Struan Clark，[Eagle GPU Node Metrics](https://doi.org/10.7799/3015213) 和 [Eagle Node Power Data](https://doi.org/10.7799/3015211)。DOE/NREL/ALLIANCE。目录许可见 [301](https://data.nlr.gov/node/301/license)、[288](https://data.nlr.gov/node/288/license)，按原站保留两类声明。','Isac Pasianotto、Stefano Cozzini、Niccolo Tosato，[ORFEO](https://doi.org/10.5281/zenodo.19468082)，[SC26-W](https://doi.org/10.1109/SCW72768.2026.00200)。Alex C. Newkirk 等，[AI Training Node Level Power Draw](https://doi.org/10.1184/R1/29067572.v2)，[论文](https://doi.org/10.1088/2753-3751/ae2486)。上海人工智能实验室，[AcmeTrace](https://github.com/InternLM/AcmeTrace)。本阶段独立核验公开文件、字段与统计，许可 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。其他来源署名及用途逐项见来源表。']
 for k,k2 in [('EJOB_license','KJOB_license'),('EGL_license','EGL_powerlic')]:
  def terms(n):
   # Preserve mandatory notices from the exact licence attached to these data, not the site's footer.
   p=re.findall(r'<p>(.*?)</p>',(D/n).read_text(),re.DOTALL)
   z=[html.unescape(re.sub(r'<[^>]+>','',s)).strip() for s in p if 'DOE' in s and ('Alliance' in s or 'INDEMNIFY' in s or 'Unless data' in s)]
   assert len(z)==3 and 'DOES NOT' not in z[0] and 'LIABILITY' in z[-1]
   return z
  t=terms(k);assert t==terms(k2)
  out.extend(['## Dataset License ('+('295 / 302' if k=='EJOB_license' else '301 / 288')+')',*t])
 s='\n\n'.join(out)+'\n'
 for f in (O/'audit/sources/NOTICE.md',DX/'NOTICE.md'):f.write_bytes(s.encode())

def coverage(a,jobs,qual,records,info,ilo):
 out=[]
 def add(i,stage,reason,path,runs=None,codes=None,wins=None,hours=None,removed=None,boundary=None,target='screen',state='observed',parent=None,count=None,unit=None,clock=None):
  out.append(dict(family=records[i]['family'],source_id=i,stage=stage,target=target,boundary=boundary or records[i]['n_boundary'],state=state,runs=runs,distinct_hosts=0 if state=='rejected' else None,full_windows=wins,effective_node_h=hours,removed=removed,reason=reason,evidence=path,host_codes=codes,parent_jobs=parent,records=count,record_unit=unit,window_basis=clock))
 for i,r in records.items():
  add(i,'00_identity',r['linkage'],'audit/sources/files.csv#'+i,count=sum(m['source_id']==i and bool(m['sha256']) for m in rows(O/'audit/sources/files.csv')),unit='material')
 ww=pd.read_csv(S/'results/windows.csv')
 t=ww[(ww.scale_s==900)&(ww.origin_s==0)&ww.eligible.eq(1)&ww.is_tail.eq(0)]
 sj=pd.read_csv(S/'results/jobs.csv');sh=pd.read_csv(S/'results/hosts.csv')
 assert len(sj)==46 and sh.host_id.nunique()==62 and len(t)==334
 add('S01','10_G4_proxy','四卡与代理。同窗有效小时计整段，不是 NG','Training/step5/results/windows.csv',len(sj),sh.host_id.nunique(),int(t.nodes.sum()),float((sj.hosts*sj.valid_s).sum()/3600),count=int(sj.hosts.sum()),unit='node-job',clock='G4+C_proxy')
 add('VIN','10_means','不扩成重复试验','results/published.csv',codes=1,count=7,unit='published conditions')
 add('S02','10_means','五组微调及三组 VLM 双机','results/published.csv',codes=2,count=16,unit='published conditions')
 s4=pd.read_csv(U/'node/smc_nodes.csv')
 for port,d in s4.groupby('branch'):
  s=d[~d.decision.str.contains('排除重复')]
  v=d[d.decision=='有效区间']
  for stage,f,drop,why in [('10_files',d,None,'已去五个重复尝试'),('11_unique',s,536,'去同尝试重复轨迹'),('12_span95',v,len(s)-len(v),'按整个计时段95%门，不是刻钟')]:
   add('S04',stage,why,'Training/step1/node/smc_nodes.csv',f.run_id.nunique(),hours=float(f.valid_s.sum()/3600) if stage!='10_files' else None,removed=drop,boundary=port,count=len(f),unit='node curves')
 s3=pd.read_csv(U/'node/kilt.csv')
 for branch,d in s3.groupby('source'):
  add('S03','10_compiled','按原始团队归并；非独立于 S04、S13','Training/step1/node/kilt.csv',len(d),boundary=branch,count=int(d.rows.sum()),unit='rows')
 add('S13','10_report','同源 S03 BNL，未另叠加','Training/step1/node/kilt.csv',3,codes=1,count=611,unit='processed rows')
 for r in rows(O/'audit/sources/acme.csv')[:2]:
  add('S07','10_raw','全任务，按集群','audit/sources/acme.csv',int(r['distinct_jobs']),boundary=r['table'],count=int(r['rows']),unit='scheduler rows')
  add('S07','11_candidate','Pretrain、SFT 完成且时距为正，未匹配机卡','audit/sources/acme.csv',int(r['candidate']),boundary=r['table'],removed=int(r['rows'])-int(r['candidate']),unit='scheduler rows')
 om=pd.read_csv(N/'step5/revision/orfeo/mask/stress_windows.csv.gz')
 for mask,s in om[(om.perturbation=='main')&om.nominal_s.eq(900)].groupby('mask'):
  v=s[s.pass95.eq(1)]
  add('ORFEO','10_historical','历史测点交集。未辨训练，不使用作预测','Node/step5/revision/orfeo/mask/stress_windows.csv.gz',codes=7,wins=len(v),hours=float(v.valid_s.sum()/3600),removed=len(s)-len(v),boundary=mask,count=len(s),unit='historical windows',clock='historical sensor only')
 add('ORFEO','11_schedule','实际有效起止并触及3月2日七个候选代号，缺程序身份','audit/sources/field_checks.json',runs=info['orfeo_positive_march2_on_candidates_ids'],codes=info['orfeo_positive_march2_candidate_hosts'],count=info['orfeo_slurm_records'],unit='all Slurm rows')
 x=pd.read_csv(S/'audit/external/x09.csv')
 add('X09','10_csv','文件不等于独立作业','audit/sources/x09.csv',count=len(x),unit='CSV')
 add('X09','11_unique','按运行内容去重复','audit/sources/x09.csv',count=72,removed=23,unit='CSV')
 for status,d in x[x.status.ne('duplicate')].groupby('status'):
  sel=status=='separate_only'
  add('X09','12_fields','硬件与有效字段分流','Training/step5/audit/external/x09.csv',boundary=status,wins=36 if sel else None,hours=float(d.cpu_joint_s.sum()/3600) if sel else None,count=len(d),unit='CSV',clock='CPU+GPU only' if sel else None)
 n=a[a.is_gpu.eq(1)].copy();n['author']=qual.loc[n.index,'author_final']
 g=n.merge(jobs,left_on='slurm_job_id',right_on='job',suffixes=('','_sched'),validate='many_to_one')
 g['within']=g.start_utc.ge(pd.to_datetime(g.start_utc_sched,utc=True))&g.end_utc.le(pd.to_datetime(g.end_utc_sched,utc=True))
 def step(f,k,why,removed=None):
  add('BT1',k,why,'audit/sources/jobs.csv + .runtime/sources/bt_join.csv',len(f),f.host_name.nunique(),parent=f.slurm_job_id.nunique(),removed=removed,count=int(f.duration_s.sum().round(0)),unit='sum_run_seconds_not_valid_seconds')
 step(a,'10_run','原始运行元数据，不含能耗筛查')
 step(n,'11_gpu','is_gpu=1且可见两卡',len(a)-len(n))
 b=g[g.ok==1];step(b,'12_parent','候选映射，尚未认定绝对时钟',len(g)-len(b))
 c=b[b.within];step(c,'13_contained','子段完整落在有时区的父作业内',len(b)-len(c))
 e=c[c.overlap_other_bt_runs.eq(0)];step(e,'14_disjoint','排除与其他已知运行重叠者',len(c)-len(e))
 step(e[e.author.eq(1)],'15_sensitivity','独立子集，作者输出筛选仅作敏感性',int(e.author.eq(0).sum()))
 assert (len(e),e.host.nunique(),e.job.nunique(),e.author.sum())==(15832,45,312,14503)
 add('EJOB','10_parent','Slurm作业，不与子运行相加','audit/sources/jobs.csv',parent=315,codes=46,count=315,unit='parent')
 add('EJOB','11_paired','同名候选，未经绝对校时','audit/sources/jobs.csv',parent=314,codes=45,count=314,unit='parent',removed=1)
 add('EGL','10_ilo','三天抽核，按当地时间解释，同源复查','audit/sources/ilo.csv',codes=ilo.host.nunique(),count=int(ilo.equal_watts.sum()),unit='matching N readings')
 for k,count,unit in [('HW',446,'EPA records'),('S06',240,'training directory files'),('IFB',info['ifb_complete_prefix_rows'],'prefix rows'),('LISA',info['lisa_rows'],'scheduler records'),('ZBST',info['zbst_rows'],'rl_jobs rows'),('ZME',info['zme_rows'],'rows')]:
  add(k,'10_file',records[k]['limitation'],'audit/sources/files.csv#'+k,count=count,unit=unit)
 for i,r in records.items():
  for st,tar in [('20_NG','B'),('30_NGC','R'),('31_NGproxy','R_proxy')]:
   why=r['limitation'] if tar=='B' else '无合格 NG，'+r['cpu_domain']
   add(i,st,why,'audit/sources.csv#'+i,0,0,0,0,target=tar,state='rejected',parent=0,count=0,unit='accepted',clock='formal 900s')
 assert len(set((r['source_id'],r['stage'],r['target'],r['boundary'])for r in out))==len(out)
 table('audit/coverage.csv',out)
 return out

def report(materials,out):
 text=f"""# 训练功率来源与计量资格复核

**此次新增的关键证据是 Eagle 同一批调度作业的节点快照和双卡数组。** 能恢复采样记录及测点来源。缺少 GPU 对应物理时间的独立依据、传感器内部更新和代表区间、独占及整机供电范围，不能签发正式 B 标签。R 和 R_proxy 也缺同窗封装。保留 B* 假设诊断，不以更少负差或更高拟合度反推时钟。

## 来源与证据层级

2026 年 12 月 27 日处理任务书 13 个入口、11 项扩展，另核[前台账 21 项](../audit/sources/previous.csv)。[台账](../audit/sources.csv)和[检索](../audit/search.csv)均以 source_id 为键。24 是入口数。原始团队和重复关系按 family、linkage 复查，未据此推定独立样本。每项的 artifact_id、artifact_hash 对应[材料台账](../audit/sources/files.csv)中一份主件。表内 {len(materials)} 个文件或访问记录，{sum(bool(m['sha256']) for m in materials)} 个有实物摘要，失败请求不填哈希。可追溯到具体网址、响应范围和本地位置。GET 路径相对本阶段，offline 路径相对研究仓库，W/ 代表仓库上级。README、目录、接口、工具和实际时序证据不互代。原件与遥测不再发布，见[署名与许可](../audit/sources/NOTICE.md)。检索为定向补件，未证明其他资料不存在。

[资格流失](../audit/coverage.csv)共 {len(out)} 行，以 source_id、stage、target、boundary 为键。统计对象见 record_unit。runs 指原始运行、计时尝试或标明的调度记录，parent_jobs 分列父作业。distinct_hosts 仅计已确认资产，未知留空。host_codes 是来源内代号数。full_windows、effective_node_h 按 window_basis 区分，单域与旧传感器交集不算训练 NG。进入正式资格每项均为 0，非声称未取得的上游数据量为 0。不同阶段、端口、运行和副本不得累加。

## Eagle 的四个入口

1. [BUTTER-E](https://doi.org/10.25984/2329316) 实读 64,988 个唯一 run、3,235 个调度号与分钟电表。GPU 子集 15,869 个 run、315 个父作业、46 个主机名。is_gpu、run_data.gpus 的 [0,1]、MirroredStrategy 与设备表交叉核对。46 台均列 CPUS 36、MEMORY 751616 和 2 张 V100，TMP_DISK 分为 36 台 1500000、10 台 2400000。CPUS 字段不作插槽识别，卡可见不证明全时满载。start_time 和 update_time 为作者记录的开始和末次 epoch 时刻，不能证明训练成功结束。
2. [Eagle Jobs](https://doi.org/10.7799/3023273) 的能源增强版本按 ZIP 目录只取 2022 年 9、10、11 月三个分区。校验分区本地文件名、大小及 CRC，再读 Parquet；未以分区校验冒充全包 MD5。[分区](../audit/sources/partitions.csv)共 901,351 条，回连 GPU 父作业 315 个。逐一核单机、主机代号、双卡请求、可见卡号、同主机其他父作业与时间。315 个作业中 314 有两路 GPU，另 1 个无卡样本。未在已取分区发现其他同机父作业重叠，不能排除未公开作业、系统进程或未记录的混用。
3. [时间与身份对照](../audit/sources/jobs.csv)按 job 唯一。*_time_tz 统一 UTC。作者[程序](https://github.com/NatLabRockies/BUTTER-E-Empirical-analysis-of-energy-trends-in-neural-networks-supplementary-code/blob/8ff0b2077501cac6055651e0bed62e5dd6f5fb59/1_join_energy_data.ipynb)明确删除节点快照时间的 Z，并按 Mountain 定位。295 卡数组物理列是无时区 timestamp[us]，与数据卡时区描述有差异。按 Denver 解释，两路候选流首点相对父作业起点分别落在 0–59 和 0–73 秒。按左闭右开裁切保留 885,311 条节点样本、1,770,368 条逐卡样本。ok=1 仅为索引和表内时标可对照，不代表绝对同步。来源可能先按相同的时间假设截取数组，[事件对照](../audit/events_summary.csv)和[时钟反例](../results/diagnostic/clock_test.csv)必须同时看。
4. [六机归档](https://doi.org/10.7799/3015213)涉及五个同名节点的同源回读另见[独立复核](eagle_verify.md)。[全机 iLO](https://doi.org/10.7799/3015211)说明为每分钟瞬时快照。仅按候选父作业时间选覆盖最多尚未触及主机的当地日，同数取较早日。取 10 月 16、24 日及 9 月 26 日，先定日再对瓦数。[三日对照](../audit/sources/ilo.csv)覆盖 45 个有双卡流的代号，112,932 行 BT1 均与 iLO 同名、同刻、同瓦。该结果识别节点数据来源，无新增独立观测。295 的 GPU 报为瞬时瓦数，301 的 Ganglia 字段仅说明卡 0 和卡 1 的 power_usage_report，未给出内部平均窗及同步背书。

合并时只取同父作业、同主机，子段必须完全落在父作业内。15,869 个子运行先剔除缺卡父作业的 1 个，再剔除越界 29 个、已知重叠 7 个，余 15,832 个候选，覆盖 312 个父作业及 45 个代号。父作业终态另列，不能将 TIMEOUT 中的子段当作成功作业。作者标准化表有 14,510 个 GPU run，其中 14,503 个在此子集。只用于敏感性，未采用作者的标准化瓦数或把事后筛查列用于预测。作者 [2_qc](https://github.com/NatLabRockies/BUTTER-E-Empirical-analysis-of-energy-trends-in-neural-networks-supplementary-code/blob/8ff0b2077501cac6055651e0bed62e5dd6f5fb59/2_qc.ipynb) 用运行时长和能量设置筛查，第三项与数据说明措辞存在差异，以实物入表标记为准。假设窗口与秒数单列在[诊断支持](../results/diagnostic/support.csv)。GPU 时间与节点样本的共同代表区间仍待核，不用名义采样间隔冒充刷新周期。

## 其余来源为何未补齐

- S01 的 312.v2 原包和当前目录一致指向组件测量。OEDI 8651 链回 312，作者复用说明同族。302 的 Slurm 卡片有共享计数、CPU TDP 估值和作业电量，不能代替每台 Kestrel 同时输入。46 个训练作业、299 机次只有四卡及 CPU 代理。Vinnana 和 Latif 只做 7+16 个报告条件的逐列差额，对应[原表复核](../results/published.csv)，未将重复和混部扩为样本。
- S04 固定提交的 3,366 个路径按对象回读 1,973 份，节点文件解析出的键仅有起止与 power_reading。两端口分别排除 536 条同尝试重复，保留各 891 条。旧计时段 95% 支持各 768、764 条，不是共同刻钟。[后续提交](../audit/mlperf_tree.csv)与[日志](../audit/mlperf_logs.csv)另核。S03 现为 v2，v1 和 v2 两份 CSV 的 MD5 各自未变，README 已换。SMC 八项仍回到 S04 DC，BNL 三项仍回 S13。power 与含互连分摊的 tot_power 不能混用。S13 中位数与 S02 均值、CPU 配置和端口均不相同。
- [AcmeTrace](../audit/sources/acme.csv) 识别 40,463 条完成且时距为正的预训练或 SFT 记录。另读 IPMI AB/C 和 POWER_USAGE 各自 256 KiB 头段，仅取最后完整换行前的数据。IPMI 约 300 秒，卡表约 15 秒。缺作业分配键。ORFEO 新核 98,744 条 Slurm 记录，93,432 个不同编号，gres_used 全空。3 月 2 日正时距并与七个候选代号相交的有 341 个编号、4 个代号。无参数更新事件，原传感器假设交集即使通过 658 个 NG、55 个 NGC 刻钟也不能转为训练。详见[原件](../audit/sources/orfeo.csv)及[字段](../audit/sources/field_checks.json)。
- X09 复核 95 份表头和成员哈希，去重复后 72 份。八卡两平台各 16 份独特序列，CPU 列无数值。单卡 40 份中 36 份有上一阶段共同刻钟，System Agent 和板卡输入不能替代服务器。见[逐件](../audit/sources/x09.csv)。RRZE 训练目录有 240 个文件，按中央目录复核并回读已有指纹的内容，调控上限不是实测。Huber 的脚本与报告能设计卡数对照，不能补出逐次闲卡和全机输入。EPA 核到[配置列](../audit/sources/specs.csv)但缺训练配对。
- 另读 LISA 343 行硬件表和 1,596,963 条调度记录，未取得训练事件，不下载大体积监控联表。IBM 微调表头段 590 行中平均 GPU 功率 201 行有值。SAFES 为能耗汇总，建筑控制研究的 train_pkg_J 和 train_gpu_J 不能作为服务器 N；GPU-Z、GH200 模组与蒸馏记录器只提供分域。重建用的 vLLM 样本属于服务请求，受限原件未申请。其余新增来源逐项见检索表。
 
## 复核与最小补件

从本阶段运行 `python -B src/sources.py`，只读已保存材料，先核哈希和 ZIP 成员，再生成清单、父子键、校时与覆盖。原流位于本地 .runtime/sources；bt_join.csv 主键 row_id，bt_qc.csv 同键。eg_n.csv、eg_g.csv 的 job、host、utc、channel 可出现重复，保留原顺序交后续审定。本地缓存未提供时按 files.csv 的 URL、范围和摘要核对，不可将缺缓存解释成无样本。每个来源另列最小补证。Eagle 优先核 Ganglia 入库前原始时基和各层转换、每路刷新与测点延迟、同一机箱进线及校准，再取卡位、作业独占和末次更新证据，最后补实装插槽、不重叠域与计数回绕。任何一步未证实都不把 B* 升格为计量标签。
"""
 (O/'reports/sources.md').write_bytes(text.encode())
if __name__=='__main__':
 (O/'audit/sources').mkdir(exist_ok=True,parents=True)
 (O/'reports').mkdir(exist_ok=True,parents=True)
 records,leads=catalogue()
 a=butter();qual=quality(a);notice()
 materials=inventory(records,leads)
 info=offline_checks()
 jobs=target(a)
 ilo=inspect_ilo()
 out=coverage(a,jobs,qual,records,info,ilo)
 report(materials,out)
 print('SOURCES_OK',len(records),len(materials),len(out))
