from common4 import *
seeds=read('../step3/scope/scope_v1.csv');whole=read('../step3/parameters/whole.csv')
refs=read('../step3/results/step4_interface.csv')
assert len(seeds)==60 and len(refs)==len(whole)==67
assert {r['reference_id']for r in whole}=={r['reference_id']for r in refs}
matrix={}
def add(cohort,seed,ref,platform,cpu,n,policy,dep,priority,appl,reason):
 key=(seed,platform,cpu,n,policy,dep)
 if key in matrix:matrix[key]['reference_id']+=' '+ref;return
 matrix[key]=dict(cohort=cohort,seed_id=seed,reference_id=ref,platform=platform,cpu_model=cpu,sockets=n,policy=policy,deployment_id=dep,priority=priority,applicability=appl,reason=reason)
for s in seeds:
 k=s['seed_id'];scope=s['scope_hint']
 a=[r for r in whole if r['seed_id']==k]
 for r in a or [{}]:
  add('方向',k,r.get('reference_id',''),s['model_or_family'],r.get('cpu',''),r.get('cpu_count',''),r.get('policy','') or ('CPU深睡' if r.get('reference_type')=='厂商工具' else ''),'',s['priority'],'server'if scope=='server'else 'separate',dict(server='按实装封装审核，缺型号或实装数保留缺口',integrated='APU共域',external='外置箱缺主机身份',shared='共享计量或整柜未拆节点')[scope])
for r in whole:
 if r['seed_id']:continue
 k=r['reference_id']
 for dep in (['Qwen3.8-27B BF16 TP2','gpt-oss-20b MXFP4 TP1'] if k=='N09'else['']):
  add('既有案例','',k,r['model'],r['cpu'],r['cpu_count'],r['policy'],dep,1,'server'if r['scope']=='one_server'else 'separate','继承主机方向，未证同机不得合并实测')
for dep in ['online_timed','online_finite','offline_batch']:
 add('历史CPU','','','Kestrel','EPYC 9554','2','',dep,1,'server','按会话核对，同型号不保证同机')
for m in ['ML.ENERGY H100','TokenPowerBench']:
 add('历史CPU','','',m,'','','','',1,'server','先审计域和主机')
for r in read('examples/planning_cases.csv'):
 if r['case_id']in ('P15','P09','P10'):continue
 dep=' '.join(r[x] for x in ('engine','model','deployment','gpu_active','service_instances','task_count')if r[x])
 add('规划需求','', '',r['platform']or (r['gpu']+' × '+r['gpu_installed']),r['cpu_model'],r['sockets'],r['policy'],dep,1,'server','事前配置情景，空白非通配符')
allrows=[]
for i,x in enumerate(matrix.values(),1):
 for t,fr,to in [('C0','','S0'),('C1','','S1'),('C2','','S2'),('dC01','S0','S1'),('dC12','S1','S2'),('dC02','S0','S2'),('dC22','S2','S2')]:
  y=dict(x,target_id='D%03d_'%i+t,from_state=fr,to_state=to,target=t,meter_scope='all_installed_packages')
  if x['deployment_id']=='offline_batch'and 'S1' in (fr,to):y.update(applicability='separate',reason='离线任务无在线就绪定义')
  allrows.append(y)
out('scope/targets_v1.csv',allrows,header('targets_v1'))
out('scope/seed_map.csv',[dict(**x,configurations=sum(v['seed_id']==x['seed_id']for v in matrix.values()),refs=' '.join(r['reference_id']for r in whole if r['seed_id']==x['seed_id']))for x in seeds])
print(len(matrix),len(allrows),Counter(x['cohort']for x in matrix.values()),Counter(x['applicability']for x in allrows))
lock=R/'scope/lock.json'
data={k:sha(k)for k in ('scope/targets_v1.csv','scope/seed_map.csv','scope/protocol.md','examples/acceptance.json','examples/planning_cases.csv','src/scope4.py')}
if lock.exists():assert json.loads(lock.read_bytes())['files']==data
else:save(lock,dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),files=data))
