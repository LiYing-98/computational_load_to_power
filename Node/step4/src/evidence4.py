"""One-way links to frozen inputs. No implicit permission from earlier stages."""
from common4 import *
import fitz
def inputs(f):return json.loads((R/'inputs'/f).read_bytes())
def join(tab,ds=('idle','newpairs','kestrel')):return [x for d in ds for x in read(d+'/'+tab+'.csv')]
date='2026-12-20'
refs=read('../step3/results/step4_interface.csv')
ref={x['reference_id']:x for x in refs}
aud={x['reference_id']:x for x in read('audit/interface_upstream.csv')}
seeds=read('scope/seed_map.csv')
targets=read('scope/targets_v1.csv')
dirs={x['seed_id']:x['target_id'][:4] for x in targets if x['seed_id'] and x['cohort']=='方向'}
def searches():
 import html
 rows=join('search',('idle','newpairs'));raw=[]
 stock={x['key']:x for x in read('../step3/evidence/sources.csv')}
 rev={x['seed_id']:x for x in read('../step3/evidence/seed_review.csv')}
 for k,v in inputs('web_search.json').items():
  for i,q in enumerate(v['queries']):
   sid=seeds[int(k[4:])+i]['seed_id'] if k.startswith('seed')else ''
   rnd=1 if sid else (3 if k in 'log newTP rdy cred nrel dom newpaper recheck zeus'.split() else 2)
   reason='候选检索，批次链接不等于逐一核实，采信见来源表'
   if sid:
    m=stock.get(sid,{});p=R/'../step3/evidence/raw'/sid;txt='';status='无正文';hash=''
    if p.is_file():
     hash=sha(p);assert hash==m['sha256']
     b=p.read_bytes()
     if b.startswith(b'%PDF'):
      with fitz.open(stream=b,filetype='pdf')as pdf:txt=' '.join(page.get_text()for page in pdf)
     else:txt=html.unescape(re.sub('<[^>]+>',' ',b.decode('utf8','ignore')))
     status='上游缓存文本复筛，不含图片OCR'
    terms='|'.join(sorted(set(x.lower()for x in re.findall(r'\bRAPL\b|PkgWatt|powercap|package power|CPU package|CPU功耗|封装功耗|处理器功耗',txt,re.I))))
    reason='无该实装及部署同机封装状态窗' if sid in dirs else '共享或非服务器，需先拆分计量'
    raw.append(dict(seed_id=sid,group=dirs.get(sid,''),url=rev[sid]['source_url'],sha256=hash,read=status,page_http=rev[sid]['status'],keywords=terms,manual_check='第64页CPU功耗上限，非待机实测'if sid=='CN13'else'',reference=rev[sid]['finding'],gap=reason))
   rows.append(dict(search_id='W_'+k+'_'+str(i),round=rnd,target_id=dirs.get(sid,k),search_date=date,language='中英'if re.search('[一-龥]',q)else'en',channel='web 组合检索或定位',query=q,url=' | '.join(v['urls']),source_id=sid,resolution=reason,next_action='匹配实装、逐路和状态事件'))
 assert len(raw)==60
 out('evidence/seed_audit.csv',raw)
 for i,x in enumerate(inputs('github_checks.json')['search']):
  rows.append(dict(search_id='G'+str(i),round=3,search_date=date,channel='GitHub',query=x['repository']+' '+x['query'],url=' | '.join(x['urls']),resolution=x['res'],next_action='核对实测期版本'))
 out('audit/code_checks.csv',inputs('github_checks.json')['read'])
 for i,x in enumerate(inputs('cpu_spec.json')):
  rows.append(dict(search_id='SKU'+str(i),round=3,search_date=date,channel='厂商产品规格',query=x['name']+' specifications',url=x['url'],resolution='标称参数，非功率观测'))
 notes=[
 ('S01','https://hotcarbon.org/assets/2025/paper-11.pdf','tp newTP cred','182个文件含185项，9个正值，过滤前计数、实装及共享未知'),
 ('S02','https://arxiv.org/pdf/2609.29707v2#page=5','bw','v2 表III，未获三次单窗或后台时段，项目页版本差异见code_checks'),
 ('S03','https://ml.energy/','ml zeus','H100 有顶层编号，无名称拓扑映射，数据卡不能补足旧后端'),
 ('S04','https://hotcarbon.org/assets/2025/paper-1.pdf','llmco','未关联到可回读的同机逐封装及状态配对'),
 ('S05','https://arxiv.org/pdf/2604.09048v1','llmco','未得到完整三情景逐窗数据及其活动窗证据'),
 ('S09','https://data.nlr.gov/submissions/312','nlr nsite rawN log nrel','按日志定位主机，原始空闲无法同机回连，采集版本缺'),
 ('S10','https://arxiv.org/pdf/2610.14571v1','llmco','146 W 缺主机/计量边界和同一时间窗的独立证明')]
 for k,u,b,n in notes:rows.append(dict(search_id='R_'+k,round=3,search_date=date,channel='CPU/step3 追查及原文定位',query=b,url=u,source_id=k,resolution=n,next_action='保留原补证计划；未发信'))
 for k,u,n in [('OP','https://arxiv.org/pdf/2611.22160','第8页脚注7和表VI，见OR01–08'),('OT','https://zenodo.org/records/19468082','子集文件及授权见orfeo/fingerprints，API无主机键')]:
  rows.append(dict(search_id='R_'+k,round=3,search_date=date,channel='原文与数据集追溯',query='ORFEO dgx005 turbostat NVIDIA API',url=u,source_id=k,resolution=n))
 out('evidence/search.csv',rows,header('search'))
def build():
 for k,v in json.loads((R/'scope/lock.json').read_bytes())['files'].items():assert sha(k)==v
 S,H,W,U,P=[join(x)for x in ('sources','hosts','windows','socket_readings','pairs')]
 W+=read('orfeo/windows.csv');U+=read('orfeo/socket_readings.csv')
 def src(i,f,url,loc,t,hash='',v='原版见定位',lic='依原站，未明确再分发许可仅保留定位和派生数'):
  S.append(dict(source_id=i,family_id=f,study_id=i,version=v,url=url,locator=loc,accessed_date=date,evidence_type=t,license=lic,hash=hash,location_status='已回读数据或原件，来源级别见定位'))
 def host(id,s,platform,c,n,**kw):H.append(dict(host_id=id,source_id=s,platform=platform,cpu_model=c,sockets_installed=n,node_unit='node',host_id_quality=kw.pop('quality','原文单机或节点号，非设备序列号'),host_evidence_id=s,**kw))
 def win(i,s,h,d,st,v,port,reason,**kw):
  z=dict(window_id=i,source_id=s,host_id=h,deployment_id=d,state=st,state_proof=kw.pop('proof',s+' 见locator'),state_quality='原报有限',stat='文献均值',meter_class='其他已知边界',CPU_port=port,CPU_scope='按来源，不推定独立全包',DRAM_scope='不加DRAM，独立性见来源',cpu_raw_value=v,raw_unit='W',status='reported',reason=reason)
  z.update(kw);W.append(z);return z
 def pair(i,a,b,kind,v,reason,grade='E',field='reported_delta_W'):
  assert a['host_id']==b['host_id']
  P.append(dict(pair_id=i,source_id=b['source_id'],host_id=b['host_id'],run_block_id=b['deployment_id'],baseline_id=a['window_id'],from_window_id=a['window_id'],to_window_id=b['window_id'],pair_grade=grade,pair_kind=kind,meter_class=b['meter_class'],state_quality='原报有限',valid_controls=False,can_dC01=False,can_dC12=False,can_dC02=False,can_dC22=False,reason=reason,dependency_group=b['host_id']+'_'+b['deployment_id'],**{field:v}))
 pages={x['study']:x['sha256'] for x in read('audit/page_checks.csv')}
 for r,study in zip(['N01','N02','N03','F03'],['Perlmutter','Perlmutter','vinnana','Frontier']):
  b=ref[r];a=aud[r];s='H'+r
  src(s,study,b['url'],b['locator'],'原表/图',pages[study])
  host(s,s,a['model'],a['cpu'],a['count'],gpu_installed=b['cards']if r!='N03'else'')
  z=win(s,s,s,'','reported_idle',a['C_b_W'],a['meter'],'后台、服务、状态或逐插槽计时证据不全',stat=b['statistic'],CPU_scope=b['CPU_scope'],DRAM_scope=b['DRAM_scope'],reference_id=r)
  if r=='N03':idle=z
  if r=='F03':z['status']='approximate'
 prev={}
 for r in read('audit/vinnana.csv'):
  z=win(r['id'],'HN03','HN03','V'+r['active_GPU'],'training'if r['added_processes']=='0'else'training_mixed',r['CPU_W'],'perf RAPL','训练或混部非服务，时间窗均值',gpu_active=r['active_GPU'],model='Xception',duration_s=r['mean_s'],repeat_count=r['replicates'],added_processes=r['added_processes'])
  pair('PV'+r['id'],idle,z,'training_vs_idle',r['vs_idle_W'],z['reason'])
  if r['vs_training_W']:pair('PM'+r['id'],prev[r['active_GPU']],z,'added_processes',r['vs_training_W'],z['reason'])
  prev[r['active_GPU']]=z
 src('S02','Blackwell','https://arxiv.org/pdf/2609.29707v2#page=5','p5表III，§II及局限；同N09','论文汇总',pages['Blackwell'],'v2')
 host('BW','S02','双RTX PRO 6000','Xeon Platinum 8558',2,c_state='deep idle disabled',gpu_model='RTX PRO 6000',gpu_installed=2,memory_GB=512)
 prev={}
 for b in read('audit/blackwell.csv'):
  q=b['model'].startswith('Q');d='BWQ'if q else'BWG'
  z=win('B'+b['summary_id'],'S02','BW',d,'S2',b['C_W'],'RAPL 10 Hz','汇总无单窗，部分测试后台影响的工况不明',CPU_scope='双封装原报',meter_class='已核实全机封装',DRAM_scope='独立原报',stat='3个300s窗均值，1W精度',duration_s=300,repeat_count=3,background='未逐档排除其他用户',mode='online',model=b['model'],precision='BF16'if q else'MXFP4',engine='vLLM 0.30.0',tp=2 if q else 1,gpu_active=b['model_gpu_count'],plan_rate_req_s=b['req_s'],completed_tok_s=b['output_tokens_per_s'],node_reported_W=b['N_W'],gpu_reported_W=b['G_W'])
  if d in prev:pair('P'+z['window_id'],prev[d],z,'summary_S2_adjacent',float(b['C_W'])-float(prev[d]['cpu_raw_value']),z['reason'],'C')
  prev[d]=z
 src('Kpaper',next(t['family_id']for t in S if t['source_id']=='KNLR312v2'),'https://arxiv.org/pdf/2604.07345#page=34','附录A 与 Fig A.18','跨主机统计',pages['Kestrel'])
 for nm,v,sd in [('idle',64.1,4.8),('stress',338.6,1)]:
  win('Kpaper_'+nm,'Kpaper','','','reported_'+nm,v,'论文 CPU','跨机均值无配对键',raw_unit='W/颗',stat='原报颗均值',SD_W=sd,CPU_scope='单颗',meter_class='其他已知边界')
 src('ML','ML.ENERGY','https://huggingface.co/datasets/ml-energy/benchmark-v3','CPU/step1，audit/mlenergy.csv按id','聚合能量复算',v='V3')
 src('TP','TokenPowerBench','https://github.com/chenxuniu/TokenPowerBench/tree/9a50272213885bd9bba8427e34ebdf345c2204fe','audit/tokenpowerbench.csv 的 locator','原始 JSON',sha('../../CPU/step3/01_sources/raw/S01/snapshot.zip'))
 for s,f in [('ML','mlenergy'),('TP','tokenpowerbench')]:
  for b in read('audit/'+f+'.csv'):
   ml=s=='ML';v=b.get('P_W',b.get('cpu_proxy_W'));w=b['id']
   z=win(w,s,'',b.get('block',''),'S2'if ml else'benchmark_unresolved',b.get('cpu_raw_W',v),'RAPL 编号域','主机缺键；'+(b.get('topology')or b.get('reason')),session_id=b.get('session',''),model=b['model'],gpu_active=b.get('cards',''),duration_s=b['seconds'],stat='稳态J/s'if ml else'过滤后均值',meter_class='代理或部分覆盖'if v else'不可用',engine=b.get('engine',''),batch_size=b.get('batch',''),cpu_proxy_W=v,status='proxy'if v else'invalid',concurrency_cap=b.get('cap',''))
   for k in ('J0','J1','J2')if ml else('P0','P1'):
    U.append(dict(row_id=w+'_'+k,window_id=w,counter_name=k,socket_id='',domain='zone '+k[-1],value=b[k],unit=k[0],read_status='隔离'if (ml and k=='J1')or not v else'仅代理',notes=z['reason']))
 src('OP','ORFEO','https://arxiv.org/pdf/2611.22160#page=9','§V脚注7 / 表VI / 附录A','能量密度反折',sha('.runtime/h100/infra.pdf'),'v1')
 src('OT','ORFEO','https://zenodo.org/records/19468082','19458325 / 19455902，2026-03-02，见orfeo/fingerprints.csv','原始时序列块',sha('orfeo/fingerprints.csv'),'2026-03-02','CC BY 4.0，抽样与聚合')
 host('O5','OP','ORFEO XE9680','Xeon Platinum 8480+',2,gpu_model='H100 80GB',gpu_installed=8,dimm_count=16,memory_GB=1024,quality='dgx005，论文脚注与遥测同节点名，不能定位同一作业')
 prev={}
 for b in read('parameters/orfeo_serving.csv'):
  d=b['model'];z=win(b['id'],'OP','O5',d+'_'+b['active'],'S2',b['CPU_Wh'],'CPU RAPL','能量密度反折，不能定位该场次实际计时与各路原值',raw_unit='Wh/1000 generated tokens',model=d,gpu_active=b['active'],completed_tok_s=b['output_tok_s'],engine='vLLM',duration_plan_s=900,users=20,cpu_est_W=b['CPU_est_W'],status='estimate',stat='取整后的能量密度和速率')
  if d in prev:pair('P'+b['id'],prev[d],z,'joint_gpu_deployment',float(z['cpu_est_W'])-float(prev[d]['cpu_est_W']),'部署联合变化与取整误差','E','estimated_delta_W')
  prev[d]=z
 spec={x['name']:x for x in inputs('cpu_spec.json')}
 for h in H:
  c=h['cpu_model'];a=spec.get(c.removeprefix('Intel '));n=h.get('sockets_installed')
  if not a:continue
  h.update(cpu_model_raw=h.get('cpu_model_raw')or c,cpu_model=a['name'],spec_url=a['url'],physical_cores_per_socket=a['cores'],tdp_per_socket_W=a['TDP_W'],processor_base_power_W=a['base_power_W'],base_GHz_per_socket=a['GHz'],base_GHz_node=a['GHz'],base_GHz_node_note='频率不按路数相加，异构大小核不合并')
  if n:h.update(physical_cores_total=int(n)*a['cores'],tdp_total_W=int(n)*a['TDP_W'])
 from meter4 import annotate,normalize_pair
 hh={x['host_id']:x for x in H}
 ww={x['window_id']:annotate(x,hh.get(x.get('host_id'),{}))for x in W}
 for p in P:
  normalize_pair(p,ww[p['from_window_id']],ww[p['to_window_id']])
  if p.get('other_delta_W','')!='':p['estimated_delta_W' if p['source_id']=='IPOLICY' else 'reported_delta_W']=p['other_delta_W']
 for x in S:
  if not x.get('license'):x['license']='未核，未纳入数据，仅保留公开定位'
 for coll,t in zip((S,H,W,U,P),('sources','hosts','windows','socket_readings','pairs')):
  ct=Counter(x[header(t)[0]]for x in coll);assert max(ct.values())==1,(t,ct.most_common(3))
  out('evidence/'+t+'.csv',coll,header(t));print(t,len(coll))
if __name__=='__main__':searches();build()
