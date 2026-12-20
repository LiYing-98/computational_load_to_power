from common5 import *
import itertools
def setup():
 assert not (R/'scope/lock.json').exists()
 refs={x['reference_id']:x for x in read('../step3/parameters/whole.csv')}
 prior={x['target_id'].split('_')[0]:x for x in read('../step4/scope/targets_v1.csv')if x['target']=='C0'}
 assert len(refs)==67 and len(prior)==104
 dirs={};links=[]
 def register(d,origin,ref='',case='',**conf):
  z=dict(boundary='AC_input',platform='',gpu_sku='',installed_gpus='',active_gpus='',cpu_sku='',sockets='',dimm_count='',memory_GB='',policy='',deployment_id='',service_mode='',planned_level='',unit='node',board='',cooling='',psu='',instances='',excluded='')
  z.update(conf)
  key=tuple(str(x).lower().strip()for x in z.values())
  if key not in dirs:dirs[key]=dict(group_id=f'T{len(dirs)+1:03}',**z,step3_refs='',step4_group='',case_ids='',source_scope='',priority=2)
  t=dirs[key]
  for field,x in [('step3_refs',ref),('step4_group',d),('case_ids',case),('source_scope',origin)]:
   if x and x not in t[field].split():t[field]=(t[field]+' '+x).strip()
  if case or (d and prior[d]['priority']=='1'):t['priority']=1
  links.append(dict(group_id=t['group_id'],step4_group=d,step3_ref=ref,case_id=case,source=origin))
 for i,x in prior.items():
  for k in x['reference_id'].split()or ['']:
   r=refs.get(k,{});p=x['platform'];dep=x['deployment_id']
   gpu=r.get('accelerator','');n=r.get('cards','');mode=dep if dep in ('online_timed','online_finite','offline_batch')else''
   if p=='Kestrel':gpu='H100 SXM';n='4'
   if ' × 'in p and not k:gpu,n=p.split(' × ');p=gpu
   if p=='ML.ENERGY H100':gpu='H100'
   reason=x['reason']if x['applicability']=='separate'else '普通无卡对照'if i=='D099'else''
   register(i,'upstream',k,platform=p,gpu_sku=gpu,installed_gpus=n,cpu_sku=r.get('cpu')or x['cpu_model'],sockets=r.get('cpu_count')or x['sockets'],memory_GB=r.get('dram_GB',''),policy=r.get('policy')or x['policy'],deployment_id=dep,service_mode=mode,unit=r.get('unit','node'),board=r.get('board',''),cooling=r.get('cooling',''),psu=r.get('psu',''),excluded=reason)
 for q in read('examples/planning_cases.csv'):
  n=q['installed_gpus'];a=q['active_gpus'];p=q['gpu_or_platform']
  register('','case',case=q['case_id'],platform=p,gpu_sku=p if q['count_unit']=='node'else'',installed_gpus=n,active_gpus=a,cpu_sku=q['cpu_sku'],sockets=q['sockets'],unit=q['count_unit'],boundary=q['boundary'],service_mode=q['service_mode'],deployment_id=q['model'],instances=q['instances'],planned_level='→'.join(s for s in (q['from_req_s'],q['to_req_s'])if s),excluded='柜级'if q['count_unit']=='rack'else'参与数大于实装'if n and a and int(a)>int(n)else'')
 assert {r['step3_ref']for r in links if r['step3_ref']}==set(refs)
 out('scope/mapping.csv',links);out('scope/groups.csv',dirs.values())
 ts=[]
 for x,m,c,(j,a,b) in itertools.product(dirs.values(),'PKX','BR',[('0','','S0'),('1','','S1'),('2','','S2'),('01','S0','S1'),('12','S1','S2'),('02','S0','S2'),('22','S2','S2')]):
  reason=x['excluded']or ('离线不定义在线就绪' if x['service_mode']=='offline_batch' and 'S1'in [a,b] else '')
  ts.append(dict(x,target_id=x['group_id']+'_'+m+'_'+c+j,quantity=c+j,usage_mode=m,from_state=a,to_state=b,applicable=not reason,exclusion=reason))
 out('scope/targets_v1.csv',ts,header('targets_v1'))
 splits=[]
 for j,(name,mode,rule)in enumerate([('level','K','同部署留整档，其余档训练'),('adjacent','K','相邻两档同时留出，差按配对只算一次'),('low','K','最低计划正负荷档标定，其他档测试'),('chronological','K','按时间前段开发，至少五窗后留出，1、3、5 窗同时比较，回顾另列'),('cross_session','K','完整会话隔离，先标定后测试'),('cross_deployment','K','整部署隔离，分部署常量无供体拒绝'),('host','P','整机留出并排除来源重复'),('family','P','整实验来源族留出'),('mechanism','X','同窗诊断和历史端点，不进入事前评价')]):
  splits.append(dict(split_id='S%02d'%j,experiment_id=name,use_mode=mode,regime=name,role='rule',weight='各主机等权；另报按窗和可核时长',rule=rule,exclusion='同父窗、共基准和重叠任务不得跨折；未见组不得硬填'))
 out('scope/splits_v1.csv',splits,header('splits_v1'))
 files=['scope/'+k for k in ['targets_v1.csv','splits_v1.csv','groups.csv','mapping.csv','protocol.md']]
 data=dict(locked_at=now(),sha256={f:sha(f)for f in files},groups=len(dirs),targets=len(ts),applicable=sum(x['applicable']for x in ts),input_entries=67,prior_groups=104,cases=20)
 save('scope/lock.json',data);print(data)
if __name__=='__main__':setup()
