"""Offline paired energy audit, raw public artifacts not redistributed. Run from Node/step4."""
from common4 import *
import numpy as np
from datetime import timezone
from urllib.parse import quote
cache=R/'.runtime/newpairs';root=R/'newpairs'
root.mkdir(exist_ok=True)
def write(k,rows):
 cols=header(k) if (R/'templates'/(k+'.csv')).exists() else ()
 out(root/(k+'.csv'),rows,cols)
W=[];H=[];D=[];P=[];S=[];L=[];C=[];T=[];V=[]
repos={'J1':('pradyut7903/18742_cstates','5ebcffb6dc0157fdfb018e570bbab95c3e1d535e'),
       'J3':('la23156/energytrackerlocal','a84cb2c433c5d6bb5a71e744f0a7ccd020413189'),
       'J4':('gmmrr/greenlab-model-compression','ca774dede5da6c350ad78f4ed538b8e00e339b9a'),
       'J5':('Blackbol/llm-energy-bench','ed24249c0e4e180275398cc5cfef7379dc6a2c33600091ccaf2531fa1be21035')}
repos['J2']=repos['J1']
def base(s):return cache/repos[s][0].split('/')[-1]
def meta(s,desc,locator,notes):
 repo,rev=repos[s]
 S.append(dict(source_id=s,family_id='JCloud'if s in('J1','J2')else s,study_id=s,version=rev,url=f'https://github.com/{repo}/tree/{rev}',locator=locator,accessed_date='2026-12-20',evidence_type=desc,license='根目录未见总许可，原件仅本地取证'if s!='J5'else '仓库 LICENSE，未复制原件',hash=rev,location_status='选件已取',notes=notes))
def readj(p):return json.loads(p.read_bytes())
def host(s,platform,cpu,qty,cores,gpu,n,port,detail,**kw):
 H.append(dict(source_id=s,platform=platform,host_id=s+'H',node_unit='node',cpu_model=cpu,sockets_installed=qty,physical_cores_per_socket=cores,gpu_model=gpu,gpu_installed=n,host_evidence_id=s,host_id_quality=detail,CPU_port=port,**kw))
def win(s,block,dep,code,state,reason,lo,hi,power,kind,meter,stat,private_time=False,**kw):
 h=H[-1];assert h['source_id']==s and hi>lo and power>0
 z=dict(window_id=code,source_id=s,host_id=h['host_id'],session_id=block,run_id=code,block_id=block,deployment_id=dep,
        state=state,state_quality='原报有限',state_proof=kind,from_ts=''if private_time else round(lo,6),to_ts=''if private_time else round(hi,6),duration_s=round(hi-lo,6),covered_s=round(hi-lo,6),stat=stat,meter_class=meter,CPU_port=h['CPU_port'],CPU_scope='双封装'if s=='J1'else '顶层0+1'if s=='J2'else '单一package通道',DRAM_scope='不另加，独立域待核',cpu_raw_value=round(power,9),raw_unit='W',CPU_mean_W='',cpu_proxy_W=round(power,9),status='exploratory',reason=reason,**kw)
 from meter4 import annotate
 annotate(z,h)
 W.append(z);return z
def pair(src,a,b,grade,kind,diff,reason,gap,valid=True,**kw):
 assert a['source_id']==b['source_id']==src
 p=dict(pair_id=src+'P%04d'%(len(P)+1),source_id=src,host_id=a['host_id'],run_block_id=a['block_id'],baseline_id=a['window_id'],from_window_id=a['window_id'],to_window_id=b['window_id'],pair_grade=grade,pair_kind=kind,meter_class=a['meter_class'],state_quality='原报有限',valid_controls=valid,can_dC01=False,can_dC12=False,can_dC02=False,can_dC22=False,proxy_delta_W=round(diff,8),time_gap_s=round(gap,6) if gap is not None else '',reason=reason,dependency_group=a['block_id'],**kw)
 from meter4 import normalize_pair
 normalize_pair(p,a,b)
 P.append(p);return p
def compare(s,cond,ref,run,dt0,dt1,n,kind,why,*,anchor,**kw):
 from meter4 import pair_boundary
 related=[w for w in W if w['source_id']==s and w['block_id']==anchor['block_id'] and w['window_id']!=anchor['window_id']]
 assert related and anchor['source_id']==s
 units={pair_boundary(anchor,w) for w in related}
 unit,gap=next(iter(units)) if len(units)==1 else ('','同一组的计量范围不一致')
 if gap:why+='；'+gap
 C.append(dict(source_id=s,condition=cond,baseline_W=round(ref,7),active_W=round(run,7),change_W=round(run-ref,7) if unit else '',baseline_s=round(dt0,5),active_s=round(dt1,5),n=n,unit=unit,kind=kind,reason=why,**kw))
def socket(w,j,port,power,notes,energy=None):
 D.append(dict(row_id=w['window_id']+'S'+str(j),window_id=w['window_id'],time_s=w['duration_s'],counter_name=port,socket_id=j,domain='package'if w['source_id']!='J2'else '顶层候选',meter_port=w['CPU_port'],unit='W',value=round(power,9),read_status='时窗汇总',clock='source epoch',notes=notes,delta_J=''if energy is None else round(energy,9)))
def epoch(iso):
 return datetime.datetime.fromisoformat(iso[:23].replace(',','.')).replace(tzinfo=timezone(datetime.timedelta(hours=-5))).timestamp()
def load(s,p):
 j=[json.loads(x)for x in p.read_text(encoding='utf8').splitlines()]
 assert all(r['success']for r in j) and len(j)==len({i['request_id']for i in j})==(351 if s=='J1'else 275)
 return j,max(i['arrival_time']+i['completion_time']for i in j)
def part(pkg,low,high,maxgap):
 t,x,y=pkg
 ids=[i for i in range(1,len(t))if t[i-1]>=low and t[i]<=high]
 assert ids and all(0<t[i]-t[i-1]<=maxgap for i in ids)
 start=t[ids[0]-1];end=t[ids[-1]]
 assert (end-start)/(high-low)>=.95
 sums=[sum(r[i]for i in ids)for r in (x,y)]
 assert min(x[i]for i in ids)>0 and min(y[i]for i in ids)>0
 return start,end,[v/(end-start)for v in sums],len(ids)
def research1():
 s='J1'
 meta(s,'服务器双路 RAPL 具名区间功率','results/e5_vllm/{r00,r01,r10,r11}*/rate2, docs/HANDOFF_FROM_4EXP.md §6.2, §7.3','P100。仅 r00 有 pre_conditions.json，不把同仓 V100 的配置复制到这里')
 host(s,'CloudLab P100','Xeon Silver 4114',2,10,'Tesla P100 PCIE 12GB',1,'RAPL package-0_0 与 package-1_1','同实验块内物理拓扑核实，跨块不新增独立主机',threads_per_core=2,governor='powersave',numa=2)
 reason='无服务就绪和队列原始日志，收尾过短，功率列可复核但原始累计量与采集版本不全'
 for p in sorted(base(s).glob('results/e5_vllm/*/rate2')):
  tag=p.parent.name; b='J1'+tag[:3];config=readj(p/'config.json');top=readj(p/'system_info.json')
  assert 'Silver 4114'in top['cpu_model']and re.search(r'Socket\(s\):\s+2',top['cpu_model'])and 'P100'in top['gpu']
  assert top['governor']=='powersave'and config['rapl_interval_ms']==500
  why=reason+('。R10前后C6状态冲突，单列' if tag.startswith('r10') else '')
  for k in ('before','after'):
   cpu=readj(p/('cpuidle_'+k+'.json'))['cpus'];assert len(cpu)==40
   switches={j['disable']for c in cpu.values()for j in c['states'].values()if j['name']=='C6'}
   assert switches=={int('off'in tag and not(tag.startswith('r10') and k=='after'))},(tag,switches)
  lines=(p/'training_output.log').read_text(encoding='utf8').splitlines()
  t0=epoch(lines[0]);done=epoch(next(l for l in lines if 'Done: 351 requests, 351 succeeded'in l))
  req,latest=load(s,p/'vllm_rate2.jsonl')
  assert abs(done-t0-latest)<.2 and 'rate=2.00'in lines[0]
  a=read(p/'rapl_trace.csv'); g=read(p/'gpu_trace.csv')
  t=[float(x['timestamp_s'])for x in a];dts=np.diff(t)
  assert abs(t[0]-t0)<.7 and 9< t[-1]-done<11 and min(dts)>.4 and max(dts)<.65
  cols=[f'power_W_package-{i}_{i}'for i in (0,1)]
  assert all(k in a[0] for k in cols) and 'package-0_0' in (p/'rapl_sampler.log').read_text(encoding='utf8')
  vals=[[float(r[k])for r in a]for k in cols]
  # Use original period-average W, integrate over actual intervals. Separate nominal-dt sensitivity.
  led=t,*[[0]+[w*dt for w,dt in zip(ww[1:],dts)]for ww in vals]
  def get(l,h):
   i=[n for n in range(1,len(t)) if t[n-1]>=l and t[n]<=h]
   return part(led,t[i[0]-1],t[i[-1]],.65)
  conditions=dict(mode='online_timed',model='TinyLlama-1.1B-Chat' if tag.startswith('r00')else 'E5 组，逐次型号待核',engine='OpenAI兼容服务，后端版本待核',gpu_active=1,policy=tag[4:])
  def make(code,state,lo,hi):
   start,end,w,n=get(lo,hi)
   gpu=[float(r['gpu0_util_pct'])for r in g if start+.55<=float(r['timestamp_s'])<=end]
   assert gpu
   z=win(s,b,b+'dep',b+code,state,why,start,end,sum(w),'由客户端发流与全完成日志定位，核对 GPU 利用率','已知双package区间W，非累计原值','时间加权均值',**conditions,plan_rate_req_s=2 if state=='S2'else 0,gpu_util_mean=round(st.mean(gpu),3),gpu_util_max=max(gpu),intervals=n)
   for j in (0,1):socket(z,j,cols[j],w[j],'取完整区间，跳过起点左边界，DRAM单列不加')
   return z
  x=make('R','S2',t0+20,t0+175); y=make('T','post_drain_candidate',done+1,done+8)
  gap=y['from_ts']-x['to_ts']
  pair(s,y,x,'B','B12_candidate',x['cpu_proxy_W']-y['cpu_proxy_W'],why,gap,not tag.startswith('r10'),chronology='S2先于尾窗，数值方向运行减尾窗')
  compare(s,tag,y['cpu_proxy_W'],x['cpu_proxy_W'],y['duration_s'],x['duration_s'],1,'排空后短尾→运行代理',why,anchor=y,drain_s=round(done-t0-180,5),completion_check_s=round(done-t0-latest,6),gpu_util_tail_max=y['gpu_util_max'],gpu_util_run_mean=x['gpu_util_mean'])
  for name,lo,hi in [('early',done+.5,done+4.5),('late',done+5,done+9.5),('chosen',done+1,done+8),('run',t0+20,t0+175)]:
   begin,end,w,n=get(lo,hi)
   V.append(dict(block=b,range=name,seconds=end-begin,mean_W=sum(w),if_nominal_dt_W=st.mean(sum(vals[j][i]for j in (0,1))for i,u in enumerate(t)if begin<u<=end)*.5*n/(end-begin),run_minus_selected_W=x['cpu_proxy_W']-sum(w),discarded_boundary_s=hi-lo-end+begin))
  for i in range(1,len(t)):
   T.append(dict(block=b,t_s=t[i]-t0,dt_s=t[i]-t[i-1],package0_W=vals[0][i],package1_W=vals[1][i],elapsed_from_drain_s=t[i]-done))
 assert len(C)==4
 write('post_drain_sensitivity',V);write('server_intervals',T)
def research2():
 s='J2'
 meta(s,'双路 V100 服务器 RAPL 累计微焦','raw_traces/VLLM_c6{off,on}_trial{1..3}，scripts/remote/run_vllm_experiment.sh L59–72、107–164，README','脚本 C3、C6 同时开关，先后配对，均为 S2')
 host(s,'CloudLab V100','Xeon E5-2667 v4',2,8,'Tesla V100 SXM2 16GB',4,'intel-rapl:0 与 :1 顶层','README 标示同机，逐路只给数字 ID',threads_per_core=2)
 reason='C3+C6 联动，顶层域缺 name 文件，非需求变化'
 temp=[];points=[];seen={};orders=[]
 for p in sorted(base(s).glob('raw_traces/VLLM_*')):
  tag=p.name;policy,trial=tag.split('_')[1:];block='J2'+trial;ch=block+policy;byp=defaultdict(dict)
  req,last=load(s,p/'vllm_results.jsonl')
  for line in (p/'rapl_trace.txt').read_text().splitlines():
   u,n,v=map(int,line.split());assert n not in byp[u];byp[u][n]=v
  for when in ('pre','post'):
   cc=readj(p/f'cstate_{when}.json')['cpus'];assert len(cc)==32 and all(x[k]['disabled']==int(policy=='c6off') for x in cc.values() for k in ('C3','C6'))
  times=sorted(k for k,v in byp.items() if set(v)=={0,1})
  assert times==sorted(byp)[:len(times)] and len(byp)-len(times)<=1
  t=[(i-times[0])/1000 for i in times]
  assert len(req)==275 and abs(t[-1]-last)<1
  power=tuple([[0]+[(byp[y][j]-byp[x][j])/1e6 for x,y in zip(times,times[1:])]for j in (0,1)])
  assert min(min(x[1:]) for x in power)>0
  start,end,w,n=part((t,*power),20,85,.8)
  row=win(s,block,ch+'dep',ch,'S2',reason,times[0]/1000+start,times[0]/1000+end,sum(w),'每轮275个成功请求，截取内部20–85秒','顶层域代理','共同窗总能量/时长',mode='online_timed',model='TinyLlama-1.1B-Chat',engine='vLLM 0.19.0',gpu_active=4,tp=4,precision='float16',plan_rate_req_s=3,policy=policy,prompt_tokens_plan='32–256随机词',output_tokens_plan='max_tokens 64–192')
  for j in (0,1):socket(row,j,'intel-rapl:'+str(j),w[j],'原能量微焦按实测时差算功率，0/1 为域号',w[j]*(end-start))
  for i in range(1,len(t)):points.append(dict(window_id=ch,end_elapsed_s=t[i],delta_s=t[i]-t[i-1],domain0_delta_J=power[0][i],domain1_delta_J=power[1][i],inside=t[i-1]>=start and t[i]<=end))
  temp.append(dict(trial=trial,policy=policy,requests=len(req),duration_s=t[-1],last_completion_s=last,paired_intervals=n,absent_tail_ticks=len(byp)-len(times),selected_s=end-start,lost_boundary_s=65-end+start,whole_monitor_W=sum(map(sum,power))/t[-1],selected_W=sum(w),latency_s=st.mean(r['completion_time']for r in req)))
  seen[policy,trial]=row;orders.append((times[0],policy))
 assert [p for t,p in sorted(orders)]==['c6off','c6on']*3
 for trial in ('trial1','trial2','trial3'):
  x,y=seen['c6off',trial],seen['c6on',trial]
  pair(s,x,y,'E','policy_only',y['cpu_proxy_W']-x['cpu_proxy_W'],reason,y['from_ts']-x['to_ts'],False)
  compare(s,trial,x['cpu_proxy_W'],y['cpu_proxy_W'],x['duration_s'],y['duration_s'],1,'运行态 C3+C6 禁用→启用',reason,anchor=x)
 write('policy_trials',temp);write('server_counter_deltas',points)

def research3():
 s='J3'
 meta(s,'单台桌面双测点且有预热后零发流基线','README.md Hardware under test, sensors.py L80–94, run_bench.py L79–120, data/{full_run,rerun_7b}/{windows,cpu,gpu,meter_decoded}.csv, analyze.py L60–116','原作者换机位重测最后模型，按其 results.csv 仅采用重测，原轮留在敏感性表')
 host(s,'桌面 PC Windows 11','Core i7-14700F',1,'','RTX 5070 Ti 16GB',1,'LibreHardwareMonitor /intelcpu/0/power/0','同机实验叙述与单个CPU Package通道，缺独立拓扑',memory_GB=48)
 reason='台式机。同步预热后静置，缺引擎队列和其他请求日志，缺独立拓扑'
 checks=[];alltrial=[];basekeys=[];predict=[]
 raw=read(base(s)/'results.csv')
 assert len(raw)==180
 for run,folder in enumerate(['full_run','rerun_7b']):
  p=base(s)/'data'/folder;meta3=readj(p/'run_meta.json')
  assert meta3['config']['lhm_cpu_sensor']=='/intelcpu/0/power/0'
  cpu=read(p/'cpu.csv');t,v=[np.array([float(x[f])for x in cpu])for f in ('ts','cpu_pkg_w')]
  assert min(np.diff(t))>0 and max(np.diff(t))<1 and min(v)>0
  gpu=read(p/'gpu.csv');gt,gj=[np.array([float(x[f])for x in gpu])for f in ('ts','gpu_energy_mj')]
  assert min(np.diff(gt))>0 and max(np.diff(gt))<.5 and min(np.diff(gj))>=0
  gl=np.array([float(i['gpu_w'])for i in gpu])
  meters=read(p/'meter_decoded.csv')
  valid=[(float(i['ts']),float(i['wall_w']))for i in meters if i['wall_w'] and 30<=float(i['wall_w'])<=800]
  mt,meter=np.array(valid).T
  smooth=np.array([st.median(meter[max(i-1,0):i+2])for i in range(len(meter))])
  def hold(tt):return smooth[np.clip(np.searchsorted(mt,tt,side='right')-1,0,len(smooth)-1)]
  grid=np.arange(max(mt.min(),gt.min()),min(mt.max(),gt.max()),.1)
  swref=np.interp(grid,gt,gl+np.interp(gt,t,v))
  lag=max((np.corrcoef(swref,hold(grid+i/10))[0,1],i/10)for i in range(81))[1]
  models=groups(read(p/'windows.csv'),'model')
  for i,((model,),records) in enumerate(models.items()):
   source=[r for r in raw if r['model']==model and r['run']==folder]
   use=bool(source)
   assert use or folder=='full_run' and model=='qwen2.5:7b'
   assert len(records)==31 and records[0]['kind']=='idle'
   block=f'J3b{run}{i}';dep=block+'dep';samples=[]
   for j,l in enumerate(records):
    assert not l['error']
    lo,hi=float(l['t_start']),float(l['t_end'])
    assert min(t[0],gt[0])<=lo and max(t[0],gt[0])<=lo and min(t[-1],gt[-1])>=hi
    # Piecewise-linear instantaneous power at exact trial boundaries, no extrapolation.
    knots=np.r_[lo,t[(t>lo)&(t<hi)],hi];vv=np.interp(knots,t,v)
    w=float(np.sum(np.diff(knots)*(vv[1:]+vv[:-1])/2)/(hi-lo))
    alt=float(np.mean(np.interp(np.arange(lo,hi,.1),t,v)))
    gw=float(np.diff(np.interp([lo,hi],gt,gj))[0]/1000/(hi-lo))
    wallcalc=st.mean(hold(np.arange(lo,hi,.1)+lag))
    mcov=float(sum((mt>=lo+lag)&(mt<hi+lag))/((hi-lo)*2))
    if j==0:bw=w;bt=hi;bg=gw;idlecalc=wallcalc;icov=mcov
    wall=net=sw=err=''
    if use and j:
     row,=[x for x in source if x['prompt_id']==l['prompt_id'] and int(float(x['rep']))==int(l['rep'])]
     assert abs(float(row['cpu_pkg_avg_w'])-alt)<.00051,(model,l['prompt_id'])
     assert abs(float(row['gpu_energy_j'])-gw*(hi-lo))<.0008
     assert float(row['meter_lag_s'])==lag and abs(float(row['wall_idle_w'])-idlecalc)<.00051
     wall=float(row['wall_avg_w'])if row['wall_avg_w']else ''
     if wall!='':
      assert abs(wall-wallcalc)<.00051,(wallcalc,wall)
      net=wall-float(row['wall_idle_w']);sw=gw-bg+w-bw;err=sw-net
    gap=max(0,lo-bt);code=block+'W%02d'%j
    item=dict(window_id=code,model=model,run=folder,used=use,kind=l['kind'],prompt=l['prompt_id'],rep=l['rep'],category=l['category'],duration_s=hi-lo,gap_s=gap,within300=bool(j and gap<=300),cpu_W=w,grid10_W=alt,grid_diff_W=alt-w,gpu_W=gw,wall_W=wall,meter_lag_s=lag,valid_frames_fraction=mcov,idle_valid_frames_fraction=icov,wall_change_W=net,cpu_change_W=w-bw if j else '',gpu_change_W=gw-bg if j else '',components_change_W=sw,components_minus_wall_change_W=err,load_s=l['load_s'],iterations=l['iterations'])
    alltrial.append(item)
    if not use:continue
    key=win(s,block,dep,code,'S2'if j else 'ready_candidate',reason,lo,hi,w,'同步请求循环'if j else '预热请求返回后等5秒，再保持30秒，未发起本地请求','已知封装软件通道','边界线性插值后梯形积分',model=model,precision=source[0]['quant'],engine='Ollama 0.40.13',gpu_active=1,mode='finite_closed_loop',task=l['prompt_id'],requests=l['iterations'],rep=l['rep'])
    socket(key,'0','CPU Package',w,'软件传感器号，按时长积分')
    if not j:
     y=key;basekeys.append(y)
    else:
     samples.append(item)
     if gap<=300:pair(s,y,key,'B','B12_candidate',w-bw,reason,gap)
   if not use:continue
   sel=[r for r in samples if r['within300']];n=len(sel)
   avg=st.mean(r['cpu_W']for r in sel)
   compare(s,model,bw,avg,bt-float(records[0]['t_start']),st.mean(r['duration_s']for r in sel),n,'持模静置→有限请求代理',reason,anchor=y,full30_change_W=st.mean(r['cpu_change_W']for r in samples),spread_prompt_W=max(r['cpu_W']for r in sel)-min(r['cpu_W']for r in sel),active_avg_full30_W=st.mean(r['cpu_W']for r in samples))
   # Test repeat blocks 1,2 after calibration using only rep0. The idle record is not used as an input.
   for x in [r for r in samples if int(r['rep'])>0]:
    for method in ('constant','prompt'):
     training=[r for r in samples if int(r['rep'])==0 and(method=='constant'or r['prompt']==x['prompt'])]
     assert len(training)==(10 if method=='constant'else 1)
     pred=st.mean(r['cpu_W']for r in training)
     yhat=pred-x['cpu_W']
     cal=' '.join(r['window_id']for r in training)
     predict.append(dict(evaluation_id='J3_finite_K',fold_id=block,prediction_id='J3K%04d'%len(predict),model_id='J3_'+method,mode='K',target='C2_proxy',host_id='J3H',dependency_group=block,case_id=x['window_id'],truth_W=x['cpu_W'],prediction_W=pred,error_W=yhat,donor_ids=cal,calibration_windows=cal,test_window_ids=x['window_id'],training_manifest='newpairs/desktop_windows.csv',available=True,reason='首轮提示复测，仅探索同一台PC',calibration_s=sum(r['duration_s']for r in training)))
 assert len(basekeys)==6 and len(predict)==240
 write('desktop_windows',alltrial)
 write('predictions',predict);scores=[]
 for (method,),rr in groups(predict,'model_id').items():
  err=[r['error_W']for r in rr]
  scores.append(dict(method=method,mode='K',hosts=1,deployments=6,n=len(rr),calibration_N=60,calibration_s=sum(r['duration_s']for r in alltrial if r['used']and r['rep']=='0'),coverage=1,MAE=st.mean(map(abs,err)),bias=st.mean(err),P90=pct(map(abs,err),.9),max_abs=max(map(abs,err)),note='同机后两轮，复用首轮，任务为原提示复测，不含新提示或新主机'))
 write('desktop_metrics',scores)
 bymodel=[]
 for (model,fold),rows in groups(predict,'model_id','fold_id').items():
  err=[abs(r['error_W'])for r in rows]
  bymodel.append(dict(method=model,fold=fold,n=len(err),MAE=st.mean(err),MAPE_pct=100*st.mean(abs(r['error_W']/r['truth_W'])for r in rows),max_abs=max(err),worst_window=rows[err.index(max(err))]['case_id']))
 write('desktop_K_by_model',bymodel)
 trials=[x for x in alltrial if x['used']and x['kind']=='trial']
 diffs=[]
 for gap in (60,120,180,300,600,None):
  rr=[x for x in trials if gap is None or x['gap_s']<=gap]
  d=[x['cpu_change_W'] for x in rr]
  diffs.append(dict(max_gap_s=gap if gap is not None else 'all',windows=len(d),shared_baselines=len({r['model']for r in rr}),mean=st.mean(d),minimum=min(d),median=st.median(d),maximum=max(d),negative=sum(v<0 for v in d)))
 write('desktop_sensitivity',diffs)
 checks=[r for r in alltrial if r['used'] and r['wall_W']!=''and r['kind']=='trial']
 assert len(checks)==178
 result=[]
 for subset,vv in [('within300',[x for x in checks if x['within300']]),('within300_95',[x for x in checks if x['within300'] and min(x['valid_frames_fraction'],x['idle_valid_frames_fraction'])>=.95]),('all',checks)]:
  for method in ['gpu_change_W','components_change_W']:
   err=[x[method]-x['wall_change_W']for x in vv]
   worst=max(range(len(err)),key=lambda k:abs(err[k]))
   result.append(dict(subset=subset,method=method,n=len(vv),hosts=1,deployments=6,MAE=st.mean(map(abs,err)),bias=st.mean(err),P90=pct(map(abs,err),.9),max_abs=max(map(abs,err)),worst=vv[worst]['window_id'],note='X，仅同窗实测分项与作者墙表净增量的差异，余项未知，不作节点预测'))
 write('wall_comparison',result)
def research4():
 s='J4'
 meta(s,'EnergiBridge 计数序列与程序阶段记录','experiments/llm_quantization_main_360_v3/{idle_baseline,dry_runs,run_table.csv,pre_experiment_checks.json}，RunnerConfig.py L21–23、87–163、375，REPORT.md §1','取五块的首个预试，不把 360 个正式作业与其隔多个干预的空闲作差')
 host(s,'Ollama / Inspect 试验平台','','','','NVIDIA 型号未披露','','EnergiBridge PACKAGE_ENERGY (J)','同实验目录和相邻事件，缺机器号和插槽清单。跨轮不按多机统计')
 reason='同实验块先后窗，缺硬件身份、背景及加载边界。短预试含生命周期开销'
 z=base(s)/'experiments/llm_quantization_main_360_v3'
 ab=[]
 for i,r in enumerate(readj(z/'pre_experiment_checks.json')):
  k='J4r'+str(i+1)
  idle=z/r['idle_baseline_dir'];pilot=z/r['dry_runs_dir']/'gemma2_9b-instruct-q4_K_M_mmlu'
  m=readj(pilot/'llm_metrics.json');assert m['inspect_returncode']==0 and m['sample_limit']==10
  def extract(p,j):
   a=read(p/'energibridge.csv')
   ep=[int(q['Time'])/1000 for q in a];c=[float(q['PACKAGE_ENERGY (J)'])for q in a]
   assert ep[0]==ep[1] and min(np.diff(ep[1:]))>0 and max(np.diff(ep))<.4 and min(np.diff(c))>0
   dt=ep[-1]-ep[1];power=(c[-1]-c[1])/dt
   row=win(s,k,k+'dep'if j else '',k+str(j),'pilot_mixed'if j else 'reported_idle',reason,ep[1],ep[-1],power,'预试十题'if j else '独立idle_baseline阶段，无试题','单列封装累计量，实装范围未知','同步去首个重时戳后差分',mode='finite_pilot'if j else 'no_questions',model=m['model']if j else '',engine='Ollama',precision='Q4_K_M' if j else '',counter_J=c[-1]-c[1])
   socket(row,'','PACKAGE_ENERGY (J)',power,'未证逐路，不推定插槽号',c[-1]-c[1])
   ab.append(dict(window_id=row['window_id'],unit=row['display_unit'],retained_s=dt,readings=len(a),duplicate_ts=1,dropped_J=c[1]-c[0],power_W=power,including_duplicate_W=(c[-1]-c[0])/dt,program_s=m['run_time_s']if j else 120))
   return row
  y=extract(idle,0);x=extract(pilot,1);gap=x['from_ts']-y['to_ts']
  assert 0<gap<1 and abs(datetime.datetime.fromisoformat(r['idle_started_at']).timestamp()-y['from_ts'])<1
  pair(s,y,x,'E','idle_to_pilot',x['cpu_proxy_W']-y['cpu_proxy_W'],reason,gap,False)
  compare(s,k,y['cpu_proxy_W'],x['cpu_proxy_W'],y['duration_s'],x['duration_s'],1,'原报空闲→预试全过程',reason,anchor=y)
 write('counter_sensitivity',ab)
 basis,={x['unit'] for x in ab}
 assert basis=='W/通道'
 formal=read(z/'run_table.csv')
 assert len(formal)==len({r['__run_id']for r in formal})==360
 table=[]
 for (model,task),items in groups(formal,'model','benchmark').items():
  assert len(items)==20 and all(x['__done']=='DONE'for x in items)
  power=[float(x['cpu_energy_j'])/float(x['run_time_s'])for x in items]
  table.append(dict(model=model,task=task,n=len(items),mean_W=st.mean(power),median_W=st.median(power),std_W=st.stdev(power),min_W=min(power),max_W=max(power),source_id=s,unit=basis,note='原报正能量差之和/程序时长，非同窗核验，不与预试基线配对'))
 write('greenlab_descriptive',table)


def research9():
 import zipfile
 s='J9'
 host(s,'Lenovo LOQ 15IRX10 / Windows 11','Core i7-13650HX',1,14,'RTX 5050 8GB',1,'原报 RAPL package，100ms','每实验同一元数据标记，缺独立插槽清单，不将模型计为硬件',memory_GB=16)
 why='笔记本。初检静置时持模状态未知。仅分段净能量与基线，缺时间戳和原始计数'
 rows=[];items=[]
 with zipfile.ZipFile(cache/'repair.zip')as z:
  for i,n in enumerate(sorted(x for x in z.namelist()if x.endswith('experiment_metadata.json'))):
   meta9=json.loads(z.read(n));dev=meta9['hardware'];met=meta9['measurement']
   assert 'i7-13650HX'in dev['cpu']and 'RTX 5050'in dev['gpu']and dev['power_source']=='AC only'
   assert met['cpu_energy_method']=='rapl_measured'and met['cpu_sampling_interval_ms']==100
   ref=met['idle_baseline']['cpu_watts']
   model=n.split('/')[1];code=s+'b'+str(i);block=[]
   seen=set()
   for raw in z.read(n.replace('experiment_metadata.json','raw_attempts.jsonl')).splitlines():
    if not raw.strip():continue
    r=json.loads(raw);g=r['generation'];e=g['energy'];dt=g['generation_time_seconds']
    assert r['experiment_id']==meta9['experiment_id']and e['cpu_energy_method']=='rapl_measured'and dt>0
    assert r['attempt_id']not in seen and abs(e['cpu_kwh']+e['gpu_kwh']-e['total_kwh'])<1e-8
    seen.add(r['attempt_id'])
    J=e['cpu_kwh']*3.6e6
    block.append(dict(block_id=code,model=model,problem=r['problem_id'],attempt=r['attempt_id'],number=r['attempt_number'],duration_s=dt,net_J=J,net_W=J/dt,ref_W=ref,reconstructed_W=ref+J/dt,prompt=g['prompt_tokens'],generated=g['generated_tokens']))
   assert len(set(v['problem']for v in block))==30
   rows.extend(block)
   dur=sum(v['duration_s']for v in block);net=sum(v['net_J']for v in block)/dur
   simple=st.mean(v['net_W']for v in block)
   equal=st.mean(st.mean(v['net_W']for v in vv)for vv in groups(block,'problem').values())
   for j,(val,dt,state)in enumerate([(ref,60,'preflight_idle'),(ref+net,dur,'finite_generation_aggregate')]):
    key=win(s,code,code+'dep'if j else '',code+str(j),state,why,0,dt,val,'逐尝试神经生成时段合并'if j else'数据字典初检静置60秒','原报RAPL，缺计数序列','基线加生成净J/生成总时长'if j else '原报均值',private_time=True,model=model if j else '',engine='Transformers',mode='finite_multiturn'if j else 'no_load_reported',precision=meta9['model']['quantization']if j else '')
    key['covered_s']=''
    if j:key.update(cpu_raw_value=net*dur/3.6e6,raw_unit='kWh_net')
    socket(key,'','RAPL package',val,'作者净能量恢复均值，非原始读数'if j else '作者报告基线')
    D[-1].update(clock='缺绝对时间',read_status='重建值'if j else '报告值')
    if not j:y=key
   pair(s,y,key,'E','reported_idle_to_generation',net,why,None,False)
   compare(s,model,ref,ref+net,60,dur,len(block),'原报静置→生成片段合并',why,anchor=y,attempt_equal_change_W=simple,problem_equal_change_W=equal,change_if_idle_high20=net-.2*ref,change_if_idle_low20=net+.2*ref)
 assert len(rows)==530
 write('repairtax_generation',rows)

def discovery():
 meta('J5','公开案例，工况摘要','README Idle CPU Power (RAPL)，benchmarks','主机调整前后空闲13.43与10.31 W，仅作政策线索。无法从同一区间的CPU与内存分量重建态差')
 for j,url,loc,note in [
 ('J6','https://github.com/Maximo101/Local-LLM-Benchmark','README','Idle W属GPU，CPU列缺配对空闲'),
 ('J7','https://huggingface.co/datasets/ejhusom/llm-inference-energy-consumption','数据卡','未核到可配对的封装列'),
 ('J8','https://huggingface.co/datasets/iBlessi/rtx-5080-llm-power-efficiency','数据卡','GPU级Idle，缺配对CPU实测'),
 ('J9','https://zenodo.org/records/24347642','Emon, Abdul Gofran. RepairTax-530. DATA_DICTIONARY.md §2, measurement.idle_baseline，raw_data/*/experiment_metadata.json 和 raw_attempts.jsonl','笔记本同实验前置静置与生成。净能量可恢复口径，缺逐秒原件和状态证明'),
 ('J10','https://zenodo.org/records/24104019','Zenodo元数据','L4负荷线索，尚未确立CPU边界'),
 ('J11','https://www.hikunpeng.com/developer/techArticles/20250602-1?envFlag=1','检索线索','未核到同机加速器推理前后CPU原始日志'),
 ('J12','https://bbs.huaweicloud.com/blogs/511256','检索线索','未核到同机加速器推理前后CPU原始日志')]:
  S.append(dict(source_id=j,family_id=j,study_id=j,url=url,locator=loc,accessed_date='2026-12-20',evidence_type='候选',location_status='未纳入',notes=note))
 next(r for r in S if r['source_id']=='J9').update(license='CC BY 4.0',hash=sha(cache/'repair.zip'),doi='10.5281/zenodo.24347642',location_status='已取',evidence_type='实验基线和逐次净能量')
 def log(j,k,channel,query,h=0):
  r=next(x for x in S if x['source_id']==j)
  L.append(dict(search_id='JS%03d'%(1+len(L)),round=k,target_id='B',search_date='2026-12-20',language='zh'if j in ['J11','J12']else'en',channel=channel,query=query,url=r['url'],source_id=j,resolution='仅探索'if j=='J9'or j in repos and j!='J5'else'线索',new_hosts=h,new_pairs=0,exclusion_reason=r['notes'],next_action='核对原始脚本与状态'if k<3 else '补同机身份、队列与封装证明'))
 for i in ['J1','J2']:log(i,1,'GitHub','"energy" "vLLM" "CPU power" in:readme',1)
 for i in ['J3','J4']:log(i,1,'GitHub','"LLM" "CPU package" "NVML" in:readme',int(i=='J3'))
 log('J5',1,'GitHub','"llm" "RAPL" "idle" in:readme')
 log('J6',1,'web','site:github.com vLLM "idle" "rapl" benchmark inference power data LLM traces idle CPU energy')
 log('J7',1,'Hugging Face API','inference-energy')
 log('J8',1,'Hugging Face API','LLM_power')
 log('J9',1,'Zenodo API','"LLM" AND "RAPL"')
 log('J9',2,'Zenodo zip','idle_baseline, generation.energy.cpu_kwh',1)
 log('J9',3,'字典与元数据','RAPL net, 60s quiescent')
 log('J10',1,'Zenodo API','"CPU" AND "vLLM" AND "power"')
 log('J11',1,'web','国产大模型推理 服务器 CPU 功耗 RAPL 空闲 CPU功率 GPU 推理 测试')
 log('J12',1,'web','大模型 推理 能耗 CPU package 功率 空载 负载 测量 鲲鹏 昇腾 海光 vLLM GitHub')
 for j,what in [('J1','rapl_trace, cpuidle before/after, vllm_rate2, training_output'),('J2','raw_traces VLLM c6off c6on / rapl_trace.txt'),('J3','windows.csv, cpu.csv, gpu.csv, meter_decoded.csv'),('J4','idle_baseline, dry_runs, energibridge.csv')]:
  log(j,2,'Git树与原始数据',what)
  log(j,3,'追溯脚本及测量条件',next(r['locator'] for r in S if r['source_id']==j))

def manifest():
 rec=[]
 for j,(repo,rev) in repos.items():
  if j=='J2':continue
  for path in sorted(base(j).rglob('*')):
   n=path.relative_to(base(j)).as_posix()
   if n.startswith(('.git/','agentic_experiments/'))or n=='index.txt'or not path.is_file():continue
   if j=='J5' and n!='README.md':continue
   rec.append(dict(source_id='J2' if j=='J1'and n.startswith(('raw_traces/','scripts/remote/'))else j,local=path.relative_to(cache).as_posix(),url=f'https://raw.githubusercontent.com/{repo}/{rev}/{quote(n)}',sha256=sha(path),size=path.stat().st_size))
 rec.append(dict(source_id='J9',local='repair.zip',url='https://zenodo.org/api/records/24347642/files/RepairTax-530_Zenodo_Deposit.zip/content',sha256=sha(cache/'repair.zip'),size=(cache/'repair.zip').stat().st_size))
 return rec

def finish():
 discovery()
 hh={i['host_id']:i for i in H};ww={i['window_id']:i for i in W}
 assert len(hh)==len(H)==5 and len(ww)==len(W)==220 and len(P)==83 and len(D)==234
 assert len(set(i['pair_id']for i in P))==len(P)
 for v in W:
  assert hh[v['host_id']]['source_id']==v['source_id']
  assert abs(sum(d['value']for d in D if d['window_id']==v['window_id'])-v['cpu_proxy_W'])<1e-6
 for v in P:
  x,y=ww[v['from_window_id']],ww[v['to_window_id']]
  assert x['block_id']==y['block_id']==v['run_block_id']and x['host_id']==y['host_id']==v['host_id']
  assert abs(y['cpu_proxy_W']-x['cpu_proxy_W']-v['proxy_delta_W'])<1e-6
  assert not any(v[k]for k in v if k.startswith('can_'))
 for r in read(root/'predictions.csv'):
  assert r['test_window_ids']not in r['donor_ids'].split()
  assert all(ww[w]['to_ts']<ww[r['test_window_ids']]['from_ts']for w in r['donor_ids'].split())
 for k,rows in [('hosts',H),('windows',W),('pairs',P),('sources',S),('socket_readings',D),('search',L),('contrasts',C)]:
  write(k,rows)
  print(k,len(rows))
if __name__=='__main__':
 files=manifest()
 if (root/'input_manifest.csv').exists():
  assert {x['local']:x['sha256']for x in files}=={x['local']:x['sha256']for x in read(root/'input_manifest.csv')},'Raw artifact missing or changed'
 else:write('input_manifest',files)
 research1();research2();research3();research4();research9();finish()

