"""One request or CSV batch. The note and case number are never decision features."""
import sys,json,math,re,argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
from common5 import *
from ledger5 import scale,valid_config,account,grants,number
from functools import lru_cache
@lru_cache(None)
def db(name):return read(name)
def normalize(req):
 q={k:v for k,v in req.items()if v!=None and v!='' and k!='review_note'}
 for k in ('count','installed_gpus','active_gpus','sockets','instances','nodes_per_rack','memory_GB','dimm_count','active_nodes','fleet'):
  if k in q:
   if not re.fullmatch('[0-9]+',str(q[k])):raise ValueError(k)
   q[k]=int(q[k])
 for k in ('hours','to_req_s','from_req_s'):
  if k in q:
   if isinstance(q[k],bool):raise ValueError(k)
   q[k]=float(q[k])
 q.setdefault('count',1);q.setdefault('count_unit','node')
 if not valid_config(q)or q['count_unit']not in ('rack','node')or q.get('use_mode')not in ('P','K','X'):raise ValueError()
 if 'fleet'in q and q['fleet']!=q['count']:raise ValueError()
 if q.get('active_nodes',0)>q.get('count') or 'active_nodes'in q and q['count_unit']!='node':raise ValueError()
 return q
def bwpoint(q,rate):
 if q.get('source_id')!='S02'or q.get('boundary')!='BMC_IPMI'or q.get('count_unit','node')!='node':return
 if q.get('gpu_or_platform')!='RTX PRO 6000 Blackwell'or q.get('cpu_sku')not in ('Xeon Platinum 8558','Intel Xeon Platinum 8558')or q.get('sockets')!=2 or q.get('installed_gpus')!=2:return
 dep=[r for r in db('evidence/bw_deployments.csv') if r['model']==q.get('model')]
 if len(dep)!=1:return
 supported=dict(host_id='BW',memory_GB=512,service_mode='online',platform='RTX PRO 6000 Blackwell',**{k:dep[0][k] for k in ('engine_version','precision','TP','power_cap_W','deployment_id')})
 if any(str(q.get(k,v))!=str(v)for k,v in supported.items()):return
 if set(q)-set(supported)-set(db('examples/planning_cases.csv')[0])-{'hours','active_nodes','target_id'}or 'instances'in q:return
 if any(k in q for k in ('policy','dimm_count','cooling','power_limit_W','board','other_workload')):return
 hits=[r for r in db('evidence/bw_windows.csv')if r['model']==q.get('model') and int(r['active_gpus'])==q.get('active_gpus')and float(r['plan_req_s'])==rate and q.get('deployment_id',r['deployment_id'])==r['deployment_id']]
 if len(hits)==1:return hits[0]
def ask(req,registry=None):
 ans=dict(case_id=req.get('case_id',''),mode=req.get('use_mode',''),target=req.get('target',''),status='缺证',value_W=None,unit='W/台',total_kW=None,energy_MWh=None,source='',keys='',scope='',missing='',reason='',next_data='',alternative_group='',can_plan=False,can_integrate=False)
 def no(msg,missing='硬件、策略和同窗测量',step='核对物理主机并补全路N、全卡G；R另需全封装C',status='缺证',**kw):return [dict(ans,reason=msg,missing=missing,next_data=step,status=status,**kw)]
 try:q=normalize(req)
 except (ValueError,TypeError,OverflowError):return no('非法模式、数量或配置','有效字段','核查整数台数、路数、时间、参与数≤实装数','非法输入')
 a=q.get;mode=a('use_mode');t=a('target','');unit=a('count_unit');n=a('active_nodes',a('count'));gpu=a('gpu_or_platform','');end=a('to_state');start=a('from_state');allowed=yes(a('allow_scenario'));ans.update(count=n,count_unit=unit,unit='W/柜'if unit=='rack'else'W/台',hours=a('hours'))
 def val(w,k,src,ids,scope,why='',alt=''):
  v=scale(dict(racks=n,bias_W=w,hours=a('hours'))if unit=='rack'else dict(nodes=n,bias_W=w,hours=a('hours')))
  assert v['accepted']
  if mode=='X'and not allowed:v.update(energy_MWh=None,subtotal_kW=v['subtotal_kW']if n==1 else None)
  return dict(ans,value_W=w,status=k,source=src,keys=ids,scope=scope,reason=why,total_kW=round(v['subtotal_kW'],12) if v['subtotal_kW']!=None else None,energy_MWh=round(v['energy_MWh'],12) if v['energy_MWh']!=None else None,alternative_group=alt,can_plan=k=='事前估计')
 targets={'B0','B1','B2','R0','R1','R2','N'}|{p+s for p in ('dB','dR','cut','cutB','cutR')for s in ('01','02','12','22')}
 if t not in targets or end not in ('S0','S1','S2','reported_idle') or not a('boundary'):return no('目标、状态或边界无效','target/to_state/boundary','按字典填写','非法输入')
 if a('service_mode')=='offline_batch'and'S1'in(start,end):return no('离线批量没有在线就绪状态','状态定义','直接测02','不适用')
 if t!='N':
  s=t[-2:]if len(t)>2 else t[-1]
  states=('S'+s[0],'S'+s[-1])if len(s)==2 else(None,'S'+s)
  if t.startswith('cut'):states=states[::-1]
  if (start,end)!=states:return no('目标与前后状态不符','目标定义','核对符号','非法输入')
 if unit=='rack':
  if not (mode=='P'and allowed and gpu in ('Atlas 900 A3','Atlas 900 A3 SuperPoD')and end=='reported_idle'and t=='N'and a('boundary')=='AC_input'):return no('柜级不能代替单机或混合倍率','柜级独立输入')
  if set(q)-{'case_id','use_mode','target','gpu_or_platform','to_state','count','count_unit','hours','nodes_per_rack','allow_scenario','boundary'}:return no('有未匹配的机柜配置字段')
  options=[]
  for r in db('parameters/rack.csv'):
   count=int(r['node_count'])
   if a('nodes_per_rack',count)!=count or any(k in q for k in ('installed_gpus','active_gpus','model','cpu_sku','sockets','policy')):continue
   options.append(val(float(r['N_b_W']),'条件情景','Huawei FTPA',r['reference_id'],f'{count} 计算节点/柜，220 V，工具空闲，按柜计一次','只选一项，未知配置不选默认','A3_rack'))
  return options or no('未命中所给柜级方案')
 if a('instances',1)>1 or a('other_workload'):return no('未验证同机共存，不能叠加基载','共同部署、并跑负荷','执行 E8，按物理机记一次')
 if mode=='X':
  x=bwpoint(q,a('to_req_s'))
  if x and t in ('B2','R2','dB22','dR22','cutB22','cutR22'):
   field=t[-3 if len(t)>2 else 0]+'_W';w=float(x[field]);ids=x['window_id'];status='原报参考'
   if len(t)>2:
    y=bwpoint(q,a('from_req_s'))
    if not y or y==x:return no('缺唯一同部署起点或两档相同')
    w=w-float(y[field]);ids=y['window_id']+'|'+ids
    if t.startswith('cut'):w=-w
    status='原报端点差'
   return [val(w,status,'S02',ids,'IPMI，双卡原报，X复算','均值端点，非实际动作；扩台仅比例情景')]
  return no('未命中唯一原报条件，禁止改用同型均值','来源、物理边界、部署、档位')
 if t.startswith('cut'):return no('缺少停止、排空、恢复或真实降档事件','干预后状态、队列、时限、延迟','测E5/E6及同会话往返')
 if mode=='K' and (not a('host_id')or not a('calibration_ref')):return no('无法定位独立且早于目标的标定；仅N、G不支持R','host_id/calibration_ref、目标前校准时刻、R需可信C','保留同部署独立标定，按时序另测')
 if t=='N' and allowed and isinstance(a('components'),dict):
  d=a('components')
  if d.get('same_boundary')is not True or a('installed_gpus')!=d.get('installed')or not a('installed_gpus')or a('active_gpus')!=d.get('active'):return no('需明确同一边界与配置')
  z=account(d)
  if z['accepted']:return [val(z['Nt'],'条件情景','显式分项',z['path'],'调用者给定输入，仅核算','不代表事前精度')]
  return no(z['reason'])
 if t=='N':return no('缺目标全卡绝对W及配套B，或完整基准路径','G及B；相对值另需同定义实测参考W','核实未参与卡与绝对参考，再选择一条完整路径')
 if t in ('B0','R0','B1','R1','B2','R2'):
  reg=registry if registry!=None else json.loads((R/'parameters/registry.json').read_bytes())
  job=dict(q,component=t[0],state=end,gpu_sku=gpu,planned_level=a('to_req_s'),target_id=a('target_id',t))
  hits=grants(reg['records'],reg['events'],job,'local' if mode=='K'else 'planning')
  hits=[r for r in hits if all(str(q[k])==str(r.get(k))for k in ('precision','TP','power_cap_W','engine_version','board','psu')if k in q)]
  if mode=='K':hits=[i for i in hits if i.get('calibration_ref')==a('calibration_ref')and i.get('validated_past')is True]
  if len(hits)>1:return no('存在多个候选，未选择','唯一策略与部署')
  if hits:
   r=hits[0];return [val(r['value_W'],'事前估计'if mode=='P'else'标定估计',r['source_id'],r['record_id'],r['version'])]
 if a('active_gpus')!=None and a('installed_gpus')and a('active_gpus')<a('installed_gpus')and not a('model'):return no('未参与卡不可漏计，缺部署或同态全卡功率','所有卡状态、部署和功率','核实每个物理卡号和计量口径')
 if 'S1'in(start,end):return no('零到达不足以认定在线待机','预热、就绪、零排队与在途、背景任务','测E1/E5并与测点同步')
 if 'B200'in gpu:return no('个别平台整机下界不能推出差额下界，缺同窗全卡上界','匹配的N、G；R另需C',source='N06 仅线索')
 if 'Ascend'in gpu:return no('厂商工具只有整机且子型待核，不能给B','准确NPU选件、插槽和全卡空闲','确认子型并独立测N与G',source='HW06–14 仅线索')
 missing=[k for k in ('cpu_sku','sockets','policy','installed_gpus')if a(k)==None]
 if end=='S2':missing.extend(k for k in ('model','active_gpus','deployment_id','service_mode')if not a(k))
 return no('无跨机验证或缺精确部署，拒绝借同型平均值','、'.join(missing+['同状态全路N与全卡G']+(['全封装C']if 'R'in t else [])))
if __name__=='__main__':
 p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--input');g.add_argument('--json');p.add_argument('--output');args=p.parse_args()
 cases=read(args.input)if args.input else [json.loads(args.json)]
 data=[a for q in cases for a in ask(q)]
 if args.output:out(args.output,data)
 else:print(json.dumps(data,ensure_ascii=False,indent=2))
