"""The same synthetic identities traverse production entry points, never a live file."""
import sys,json,unittest,itertools
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lookup import ask,batch,normalize,fixed,read,out,save,sha,yes
from combine5 import project
from bridge5 import demand_fields
from synthetic5 import fixture,query,event,record,sign

def encoded(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def as_csv(q):
 return {k:(encoded(v) if isinstance(v,(dict,list)) else str(v)) for k,v in q.items() if v is not None}

class Approval(unittest.TestCase):
 def test_lifecycle(self):
  rows=[];cases=[];before=sha('parameters/registry.json')
  def check(label,q,reg,value=None,formal=False,direct=False,split=False,residual=False):
   t=fixed()[q['target_id']];a=ask(q,reg)[0];b,=batch([as_csv(q)],reg)
   s=project(t,q,reg);h=demand_fields(s,t,{})
   self.assertEqual(a,b,label)
   expected=(value,formal,direct,split,residual)
   self.assertEqual((a['value_W'],a['formal'],a['direct'],a['split'],a['residual']),expected,(label,a))
   self.assertEqual((s['predicted_W'] if formal else s['conditional_W'],s['formal'],bool(s['direct']),bool(s['split']),bool(s['residual'])),expected,label)
   self.assertEqual((h['predicted_W'] if formal else h['conditional_W'],h['can_plan'] or h['can_use_calibration'],h['formal_direct'],h['formal_split'],bool(h['formal_residual'])),expected,label)
   self.assertEqual(h['can_plan'],formal and q['use_mode']=='P')
   self.assertEqual(h['can_use_calibration'],formal and q['use_mode']=='K')
   self.assertEqual((a['status'],a['reason']),(h['decision_status'],h['reason']))
   rows.append(dict(test=label,target=t['target_id'],expected=encoded(expected),single=encoded(a),batch=encoded(b),scored=encoded(s),handoff=encoded(h),status=a['status'],reason=a['reason'],passed=True))
   cases.append(deepcopy(dict(label=label,request=q,registry=reg)))
   return a
  for mode in ('P','K'):
   q=query(mode);reg=fixture(q);scope=reg['events'][0]['scope']
   check(mode+'空登记',q,dict(records=[],events=[]))
   check(mode+'新增待审',q,dict(reg,events=[]))
   check(mode+'批准',q,reg,37,True,True)
   check(mode+'重复导入',q,{k:v+v for k,v in reg.items()},37,True,True)
   for n,label in [(1,'同版冲突'),(2,'撤销')]:
    check(mode+label,q,dict(reg,events=reg['events']+[event(reg['records'][0],scope,n,'revoked')]))
   for k in ('sources','evidence','checks'):check(mode+'缺失'+k,q,dict(reg,**{k:[]}))
   for k,v in [('revision',0),('scope','bad'),('fingerprint','bad'),('reviewer','')]:
    check(mode+'审批异常'+k,q,dict(reg,events=[dict(reg['events'][0],**{k:v})]))
   for k,v in [('version','v2'),('source_id','oops'),('family_id','X'),('evidence_id','bad'),('unit','W/柜'),('gpu_or_platform','bad'),('cpu_sku','bad'),('policy','bad'),('installed_gpus',3),('memory_GB',7),('sockets',5)]:
    check(mode+'请求冲突'+k,dict(q,**{k:v}),reg)
   z=deepcopy(reg);z['records'][0]['value_W']=38;check(mode+'改值未签',q,z)
   z=deepcopy(reg);z['evidence'][0]['to']['N_W']+=1;check(mode+'改测量未签',q,z)
   for k,v in [('board','SXM'),('psu',3),('unit','W/柜'),('count_unit','rack'),('version','v9'),('host_id','other')]:
    if mode=='P' and k=='host_id':continue
    check(mode+'重签'+k,q,fixture(q,[dict(record(q),**{k:v})]))
   wrong=dict(q,platform='other');check(mode+'冲突平台',wrong,fixture(wrong))
   with self.assertRaises(ValueError):project(fixed()['T002_'+mode+'_B0'],q,reg)
   for k,v in [('policy','other'),('source_id','other'),('boundary','DC_input'),('unit','W/柜'),('start',6),('installed_measured',True),('deployment_id','other')]:
    z=deepcopy(reg);z['evidence'][0]['to'][k]=v;z['events']=[sign(z,z['records'][0],scope)]
    check(mode+'重签端点'+k,q,z)
   z=deepcopy(reg);z['evidence'][0]['verified_NG']=False;z['events']=[sign(z,z['records'][0],scope)]
   check(mode+'未核实底表',q,z)
   wrong=dict(q,to_req_s=5);check(mode+'S0非法到达率',wrong,fixture(wrong))
   wrong=dict(query(mode,'B2'),batch=2);check(mode+'在线混用批量',wrong,fixture(wrong))
   for section,k,v in [('top','route','residual'),('top','target_id','T123_P_B0'),('top','component','R'),('to','verified_NG',False),('to','to_req_s',1),('to','batch',8),('to','time_scale_s',900),('proof','version','other'),('proof','source_id','other')]:
    j=query(mode,'B2');z=fixture(j);o=z['evidence'][0]
    part={'top':o,'to':o['to'],'proof':z['checks'][0]}[section]
    part[k]=v
    z['events']=[sign(z,z['records'][0],scope)]
    check(mode+'重签'+section+k,j,z)
   if mode=='P':
    check('多个有效候选',q,fixture(q,[record(q),record(q,ident='alt')]))
    z=deepcopy(reg);z['checks'][0]['held_host']='U';z['events']=[sign(z,z['records'][0],scope)];check('迁移留出同机',q,z)
   else:
    for k,v in [('host_id',''),('host_id','V'),('calibration_ref','unknown'),('target_parent','early'),('target_reading','b'),('time_scale_s',900),('target_start',4)]:
     check('K缺失或冲突'+k+str(v),dict(q,**{k:v}),reg)
    z=deepcopy(reg);z['checks'][0]['end']=20;z['records'][0]['validated_past']=True;z['events']=[sign(z,z['records'][0],scope)]
    check('K重签晚于目标20>10',q,z)
    large=dict(q,count=1000,hours=8760)
    a=check('K千台禁用',large,reg);self.assertIsNone(a['total_kW']);self.assertIsNone(a['energy_MWh'])
    a=check('K千台比例',dict(large,allow_scenario=True),reg,37);self.assertEqual(a['status'],'条件情景');self.assertAlmostEqual(a['energy_MWh'],324.12)
   for target in ('B1','B2','B01','B02','B12','B22','R22','R0'):
    j=query(mode,target);z=fixture(j);is_b=target.startswith('B')
    check(mode+target+'已审',j,z,37,True,is_b,False,not is_b)
    if '2' in target:
     for k,v in [('precision','FP32'),('TP',2),('engine_version','v2'),('deployment_id','other'),('input_tokens_plan',256),('output_tokens_plan',1),('to_req_s',7),('batch',2),('model','fake'),('active_gpus',0),('engine_version','')]:
      check(mode+target+'错'+k+str(v),dict(j,**{k:v}),z)
    if len(target)>2:
     z['evidence'][0].pop('from');z['events']=[sign(z,z['records'][0],scope)]
     check(mode+target+'缺起点',j,z)
    if not is_b:
     z=fixture(j);z['evidence'][0]['to'].pop('C_W');z['events']=[sign(z,z['records'][0],scope)]
     check(mode+target+'缺封装',j,z)
  q=query()
  for d,s in [(False,True),(True,False),(True,True)]:
   reg=fixture(q,[record(q,route=r,ident=r) for r,v in [('direct',d),('split',s)] if v])
   check('独立路线'+str((d,s)),q,reg,37,True,d,s)
   if s:
    reg['evidence'][-1]['to'].pop('C_W');reg['events'][-1]=sign(reg,reg['records'][-1],'planning')
    check('分项缺C'+str(d),q,reg,37 if d else None,d,d)
  q=query('P','B2');q.pop('to_req_s');q.update(service_mode='offline_batch',batch=2)
  check('离线批量',q,fixture(q),37,True,True)
  check('离线批量错',dict(q,batch=4),fixture(q))
  self.assertEqual(sha('parameters/registry.json'),before)
  save('.runtime/tests52/approval_inputs.json',cases)
  out('.runtime/tests52/approval.csv',rows)
 def test_bidirectional(self):
  v=read('evidence/bw_windows.csv');cases=read('examples/planning_cases.csv');rows=[]
  def verify(q,z):
   x=ask(q)[0];self.assertEqual(x['value_W'],z,q);self.assertFalse(x['observed_event']);self.assertIsNone(x['guaranteed_cut_W']);self.assertIsNone(x['delay_s'])
   rows.append(dict(request=encoded(q),expected=z,actual=x['value_W'],status=x['status'],reason=x['reason'],evidence=x['keys'],observed=x['observed_event'],passed=True))
  def value(p,c):return float(p['N_W'])-float(p['G_W'])-(float(p['C_W']) if c=='R' else 0)
  for dep in ('BWQ','BWG'):
   w=[x for x in v if x['deployment_id']==dep]
   for c in 'BR':
    for a in w:
     j=dict(next(x for x in cases if x['model']==a['model']),target=c+'2',from_state='',from_req_s='',to_req_s=a['plan_req_s'])
     verify(j,value(a,c))
    for a,b in itertools.permutations(w,2):
     j=dict(j,from_state='S2',from_req_s=a['plan_req_s'],to_req_s=b['plan_req_s'])
     d=value(b,c)-value(a,c)
     for t,y in [('d',d),('cut',-d)]:verify(dict(j,target=t+c+'22'),y)
  self.assertEqual(len(rows),180)
  x=cases[16]
  for k,v in [('version','v1'),('from_req_s',''),('to_req_s',''),('to_req_s',4),('target_id','T129_X_B22'),('evidence_id','bad'),('deployment_id','BWQ'),('target_id','bogus'),('unit','W/柜')]:verify(dict(x,**{k:v}),None)
  t=fixed()['T128_X_B22'];s=project(t,dict(x,target_id=t['target_id']),dict(records=[],events=[]))
  for keys in [('08','04'),('04','04'),('04','16')]:
   with self.assertRaises(ValueError):demand_fields(dict(s,keys='|'.join('S02_v2_G'+k for k in keys)),t,{r['window_id']:r for r in read('evidence/bw_windows.csv')})
  from ledger5 import change
  self.assertEqual(change(4,4),dict(delta=0,cut=0))
  out('revision/tests/bidirectional.csv',rows)
  out('examples/reverse_queries.csv',[dict(x,target='cutB22',from_req_s=8,to_req_s=4,review_note='回降 +31 W'),dict(cases[18],target='cutB22',from_req_s=16,to_req_s=8,review_note='回降 −18 W')])
 def test_full_denominator(self):
  reg=json.loads((Path(__file__).resolve().parents[1]/'parameters/registry.json').read_bytes())
  scored={r['target_id']:r for r in read('validation/all_targets.csv')}
  bridge={r['target_id']:r for r in read('results/step6_interface.csv') if r['row_type']=='demand'}
  maps=read('validation/target_map.csv')
  self.assertEqual(set(scored),set(fixed()));self.assertEqual(set(bridge),set(fixed()))
  summaries=[]
  for m in maps:
   i=m['target_id'];t=fixed()[i];q=json.loads(m['request_json'])
   if not yes(t['applicable']):self.assertEqual(bridge[i]['value_type'],'not_applicable');continue
   a=ask(q,reg)[0];b,=batch([as_csv(q)],reg);s=scored[i];h=bridge[i]
   self.assertEqual(a,b)
   self.assertEqual(a['formal'],yes(s['formal']));self.assertEqual(a['can_plan'],yes(h['can_plan']))
   self.assertEqual(a['status'],h['decision_status'])
   self.assertEqual(a['reason'],s['reason']);self.assertEqual(a['keys'],h['record_keys'])
   if a['value_W'] is not None:self.assertAlmostEqual(a['value_W'],float(h['diagnostic_W'] or h['predicted_W'] or h['conditional_W']))
   summaries.append(dict(target_id=i,answer=a['status'],formal=a['formal'],keys=a['keys'],passed=True))
  self.assertEqual(len(summaries),sum(yes(r['applicable']) for r in fixed().values()))
  out('revision/tests/entry_consistency.csv',summaries)
