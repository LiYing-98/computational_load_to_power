"""Offline, local, read-only parameter search. Separate channels, no fuzzy cross-state fallback."""
import argparse
from decimal import Decimal, InvalidOperation
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
from common3 import *
from b_evidence import admission,by_reference
from accounting import count,number,require,unique_ids,strict,Invalid,STRICT_FACTS

def yes(x):return x is True or str(x).lower() in ("true","yes")

def key(x):
 return re.sub('[^a-z0-9一-龥]','',str(x).lower()).replace('nvidia','').replace('amdinstinct','')
def vals(x):return '' if x is None else str(x).strip()

# Unit-bearing fields have fixed scales. An optional unit must agree exactly.
CAPACITIES = {'psu_W':'W','dram_GB':'GB'}
RACK_FIELDS = ('node_count','npu_per_node')
COUNTS = ('units_on','cards_per_node','total_cards','cpu_count','dimms','ssd','hdd','psu',*RACK_FIELDS)
DECIMAL = re.compile(r'[+]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?')

def quantity(field, value):
 """Exact filter value. Text matching must never be a fallback for numbers."""
 text=vals(value)
 unit=CAPACITIES.get(field)
 if unit and text.endswith(unit):
  text=text[:-len(unit)].strip()
 require(DECIMAL.fullmatch(text) is not None, 'invalid numeric value or unit for '+field)
 try:
  n=Decimal(text.replace(',',''))
 except InvalidOperation as exc:
  raise Invalid('invalid numeric value for '+field) from exc
 require(n.is_finite() and (n>0 or (n==0 and field in ('ssd','hdd','units_on'))), 'out of range '+field)
 if field in COUNTS:
  require(n<=sys.maxsize and n==n.to_integral_value(), 'integer count required for '+field)
 return n
def certified(r):
 return strict({**r,**{f:yes(r.get(f)) for f in STRICT_FACTS}}) and not yes(r.get("estimate"))

def database():
 whole=read('evidence/observations.csv')
 require(all(not yes(x.get('synthetic')) and 'synthetic'not in x['reference_id'].lower()for x in whole),'fixture in production')
 parts=read('parameters/non_gpu.csv')
 require(all(not yes(b.get('synthetic')) and 'synthetic' not in b['reference_id'].lower() for b in parts),'fixture in production')
 return by_reference(whole,parts)

def valid(q):
 fields=set('case_id target unit boundary state level model accelerator board cpu cooling seed_id note'.split())|{'reference_id','card_ids','power_unit','statistic','physical_config','policy',*COUNTS,*CAPACITIES}
 require(not set(q)-fields,'unsupported or overlapping inputs '+str(sorted(set(q)-fields)))
 for f in ("accelerator","board","reference_id","model","seed_id","physical_config"):
  if f in q:require(bool(key(q[f])),"missing device identity")
 if q.get('unit')=='rack':
  require(not {'cards_per_node','total_cards','card_ids'}.intersection(q),
          'rack counts require node_count and npu_per_node, units_on counts racks only')
 else:
  require(not set(RACK_FIELDS).intersection(q), 'rack fields require unit=rack')
 for f in COUNTS:
  if f in q:q[f]=str(int(quantity(f,q[f])))
 for f in CAPACITIES:
  if f in q:quantity(f,q[f])
 if 'card_ids'in q:
  ids=unique_ids(q['card_ids'])
  require(len(ids)==count(q.get('cards_per_node')),'card coverage')
 if all(q.get(f)for f in ('total_cards','cards_per_node','units_on')):require(int(q['total_cards'])==int(q['units_on'])*int(q['cards_per_node']),'layout inconsistent')
 require(q.get('unit','node')in ('node','rack','enclosure','layout','node_equivalent'),'invalid counting unit')
 require(q.get('power_unit','W')=='W','outputs use W')
 require(q.get('target')in ('N0','N_b','B_b'),'target must be N0, N_b or B_b')
 require(q.get('level','L1') in ('L1','L2','L3'),'invalid level')
def matches(q,r,allow=False):
 if q['unit']!=r['unit']:return False
 if q['boundary']not in ('as_reported',r['N_port']):return False
 if q['state']!=r['state']and not(q['state']=='S0'and r.get('confirmed_state')=='S0'):return False
 if q['target']=='N0' and not (q['state']=='S0'and certified(r)):return False
 for f in ['seed_id','reference_id','model','cpu','cpu_count','dram_GB','cooling','cards_per_node','dimms','ssd','hdd','psu','psu_W','statistic','physical_config','policy',*RACK_FIELDS]:
  t=q.get(f);v=r.get('cards'if f=='cards_per_node'else f)
  if not vals(t):continue
  if f in CAPACITIES or f in COUNTS:
   try:
    if quantity(f,v)!=quantity(f,t):return False
   except Invalid:
    return False  # unknown or unparseable inventory must not satisfy a filter
   continue
  if key(t)!=key(v)and not(allow and f in ('model','seed_id')and q.get('accelerator')and q.get('cards_per_node')):return False
 acc=key(q.get('accelerator',''));board=key(q.get('board',''))
 if acc and '子型待核' not in acc:
  a=key(r['accelerator']);b=key(r['board'])
  if not (acc==a or (a in ('a100','h100')and acc==a+'40gb'and '40gb'in b)or(a=='h100'and acc=='h10080gb'and'80gb'in b)or (acc in ('h100','a100','v100')and re.fullmatch(acc+'[0-9]+gb',a))):return False
 if '子型待核'in acc and (not q.get('seed_id')or 'ascend'not in key(r['accelerator'])and '昇腾'not in r['accelerator']):return False
 if board and board!=key(r['board']) and not (board in ('pcie','hgx','sxm4','sxm5','oam') and key(r['board']).startswith(board)):return False
 return True
def query(q,db=None,analogy=False):
 q={k:v for k,v in q.items()if vals(v)}
 q.setdefault('unit','node');q.setdefault('level','L3'if q.get('model') or q.get('reference_id')else'L2'if q.get('cpu')else'L1')
 valid(q)
 db=database()if db is None else [dict(r,**admission(r)) for r in db]
 if q['unit']=='layout':
  require('total_cards'in q and not q.get('units_on'),'layout requires total_cards and unspecified count of powered nodes')
  ans=[]
  for n in ([int(q['cards_per_node'])]if q.get('cards_per_node')else [4,8]):
   if int(q['total_cards'])%n:continue
   branch=dict(q,unit='node',cards_per_node=n,units_on=int(q['total_cards'])//n)
   feasible=[r['reference_id']for r in db if matches(dict(branch,boundary='as_reported'),r)and r['reference_type']=='试验'] if q.get('state')and q.get('boundary')else[]
   for z in query(branch,db,analogy):
    z.update(layout='每台'+str(n)+'张，假定全部开机。硬件例证 '+(' '.join(feasible) or '待核')+'，例证未必同测点',requested_unit='layout')
    ans.append(z)
  require(ans,'total_cards is incompatible with the proposed layout')
  return ans
 base={**q,'requested_unit':q['unit'],'power_unit':'W/'+q['unit'],'method':'拒绝无依据回退','reference_id':'','grade':'D','value_kind':'missing','mid_W':'','low_W':'','high_W':'','lower_exclusive_W':'','subtotal_kW':'','lower_exclusive_kW':'','source_id':'','donor_id':'','can_use_N0':False,'can_connect_gpu':False,'match_status':'无匹配','evidence_type':'缺证','missing':'','next':'实装板型、数量与同态全路输入','limits':'无厂商参数或同条件观测时保留空白','input_json':json.dumps(q,ensure_ascii=False,sort_keys=True)}
 def fail(reason,nextf):
  return [dict(base,missing=reason,next=nextf)]
 if not q.get('state')or not q.get('boundary'):return fail('缺目标状态或测点','同时提供 state 与 boundary')
 if not any(q.get(f)for f in ('reference_id','seed_id','model','accelerator','physical_config')):return fail('不能无条件查询全局平均','型号或装卡身份')
 if q.get('total_cards') and not(q.get('cards_per_node')and q.get('units_on')):return fail('总卡数不能代替每机装卡数','用layout枚举或指定装卡和开机台数')
 if q.get('unit')!='node' and q['target']=='B_b':return fail('共享或外置系统不按单机扣卡','提供可分计功率域')
 hit=[r for r in db if matches(q,r)]
 used=False
 if not hit and analogy and not q.get('reference_id') and q['target']=='N_b'and q.get('board')and q.get('cards_per_node')and q.get('accelerator'):
  hit=[r for r in db if matches(q,r,True) and r['grade'] in ('A','B')and not yes(r.get('estimate'))];used=True
 t=q['target'];ans=[]
 for r in hit:
  k=r['reference_id'];v=r.get('N_b_W','');kind=r.get('value_kind','point');grade=r['grade'];strict_ok=certified(r)
  if t=='N_b' and (kind=='missing' or r.get('state')=='static_model'):continue
  if t=='N0' and not strict_ok:continue
  if t=='B_b':
   if not (r.get('B_method')in ('T1','T2') and yes(r.get('can_derive_B'))and r.get('B_b_W')):
    if r.get('B_method')=='T3' and r.get('B_summary_W'):
     ans.append(dict(base,method='T3 仅说明',reference_id=k,source_id=r['source_id'],reported_boundary=r['N_port'],summary_only_W=r['B_summary_W'],evidence_type='汇总作差',missing='未证共同有效时间权重',next='同时间戳的全卡与整机功率',limits=r['limitations'],url=r['url'],locator=r['locator'],match_status='有算术差，无可靠B'))
    continue
   v=r['B_b_W'];kind='point';grade='A'
  if t=='N0':kind='point';grade='A'
  partial=not q.get('reference_id')and not (q.get('physical_config')and q['boundary']!='as_reported')
  z=dict(base,method='M0 条件分支'if not used else'显式同卡跨机型类比',reference_id=k,source_id=r['source_id'],donor_id=k if used else'',reported_boundary=r['N_port'],resolved_state=r['state'],grade='C' if used or(partial and grade=='A')else grade,value_kind=kind,mid_W=v,planning_W=round(float(v)) if v else '',evidence_type='类比'if used else r['evidence_type'],limits=r['limitations'],url=r['url'],locator=r['locator'],statistic=r['statistic'],resolved_config=' / '.join(str(r.get(f,''))for f in ('model','accelerator','board','cards','cpu','cpu_count','dram_GB','cooling')),can_use_N0=strict_ok and not used,can_connect_gpu=yes(r.get('can_connect_gpu'))and not used,match_status='显式跨型号情景'if used else'仅按已给字段筛选，核实完整配置后使用'if partial else'指定记录',next='核实每台实装、CPU、内存与策略'if partial else'全卡同步功率及CPU域')
  if r.get('unit')=='rack':
   nodes=vals(r.get('node_count'));per_node=vals(r.get('npu_per_node'))
   z.update(node_count=nodes,npu_per_node=per_node,racks_on=q.get('units_on',''),
            count_basis='计算柜，units_on 为开机柜数，已含柜内所有节点，不含完整超节点',
            resolved_config=f"{r['model']} / {nodes or '未知'} 个计算节点 / 每节点 {per_node or '未知'} 个加速器 / {r['accelerator']} / {r.get('cooling','')}",
            next='核对每柜计算节点数、每节点加速器数与互联柜、CDU 计量范围')
  if t=='B_b':
   z.update(method='M0 '+r['B_method']+' 同机同步推导',grade='A',evidence_type='同步推导',can_derive_B=True)
  if t=='N_b':
   for f in ['low_W','high_W','lower_exclusive_W','upper_exclusive_W']:z[f]=r.get(f,'')
  if kind!='point':z.update(missing='无中心值',next='原报同状态的定窗整机均值')
  if 'units_on'in q:
   for name,col in [('mid_W','subtotal_kW'),('lower_exclusive_W','lower_exclusive_kW'),('low_W','low_kW'),('high_W','high_kW')]:
    if z.get(name):z[col]=round(float(z[name])*int(q['units_on'])/1000,7)
  z.update(subtotal_type='单分支假定同配，互斥情景不可相加')
  ans.append(z)
 if not ans and t=='B_b' and analogy and q['state']=='reported_idle' and q.get('reference_id'):
  for row in read('parameters/estimates.csv'):
   if row.get('B_method')!='T4' or row.get('unit')!='W/node' or row.get('state')!=q['state']:continue
   if row['target']!='B_b' or row['value_kind'] not in ('point','bound'):continue
   for r in hit:
    if row['reference_id']!=r['reference_id'] or row['boundary']!=r['N_port']:continue
    z=dict(base,reference_id=r['reference_id'],donor_id=row['parameter_id'],grade='C' if row['value_kind']=='point' else 'D',value_kind=row['value_kind'],mid_W=row['mid_W'],lower_exclusive_W=row['lower_exclusive_W'],method='显式 T4 条件差额',source_id=row['source_id'],reported_boundary=row['boundary'],evidence_type=row['evidence_type'],url=r['url'],locator=r['locator'],match_status='仅作条件压力试算',limits=row['condition']+'。假设界不能当作实测约束。',next='同机同态全卡同步计量',resolved_config=r['model']+' / '+r['accelerator']+' × '+r['cards'])
    if q.get('units_on'):
     for src,dst in [('mid_W','subtotal_kW'),('lower_exclusive_W','lower_exclusive_kW')]:
      if z[src]:z[dst]=round(float(z[src])*int(q['units_on'])/1000,8)
    ans.append(z)
 if not ans:
  info={'GL10':'只有运行窗','GL11':'只有运行窗','GL06':'缺带交换与供电范围的整柜空闲表','CN21':'缺独立外置机箱输入测量','CN20':'缺实装MTT S4000空闲整机资料','GL12':'未核MI300X整机，不能代用MI300A','GL02':'DGX本机全卡状态和同步AC缺证'}
  nxt='全卡状态、主机空闲和全部供电通道'if t=='N0'else '同窗全卡板级与整机输入'if t=='B_b'else '对应实装机型的同态输入记录'
  ans=fail(info.get(q.get('seed_id'),'无匹配状态、测点和实装证据，禁止异态代用'),nxt)
  if t=='B_b' and hit and (q.get('reference_id') or any(x.get('B_method') in ('T1','T2') for x in hit)):
   gaps=sorted(set(r['B_gap'] for r in hit if r.get('B_gap')))
   if gaps:ans[0].update(missing=' / '.join(gaps),can_derive_B=False)
  if q.get('state')=='S1':ans[0].update(next='就绪且无请求的整机与全部卡同窗记录')
 if key(q.get('accelerator',''))=='b200':
  a=[x for x in read('inputs/node2/analysis_parameters.csv') if x['normalized']=='B200'and x['state']=='S0'and x['mid_W']]
  for z in ans:z['S0_card_context_only']=' | '.join(x['parameter_id']+' '+str(round(float(x['mid_W']),4))+' W/卡'for x in a)+'。非整机或S1，禁止填入目标。'
 return ans
def cli():
 p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--json');g.add_argument('--input');p.add_argument('--output');p.add_argument('--analogy',action='store_true')
 a=p.parse_args();data=database()
 queries=read(a.input)if a.input else [json.loads(a.json,parse_float=str)]
 res=[r for q in queries for r in query(q,data,a.analogy)]
 if a.output:
  f=(Path.cwd()/a.output).resolve()
  require(f.is_relative_to(R)and f.suffix.lower()=='.csv'and (f.is_relative_to(R/'results')or not f.exists()),'write a new CSV in step3 or use results/')
  out(f,res);print(len(queries),'queries',len(res),'branches')
 else:print(json.dumps(res,ensure_ascii=False,indent=2))
if __name__=='__main__':cli()
