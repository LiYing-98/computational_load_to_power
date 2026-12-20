from pathlib import Path
import sys,unittest,json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from lookup import ask
from common5 import read,out,yes
from ledger5 import fingerprint,valid_split
class Study(unittest.TestCase):
 def test_queries(self):
  rows=read('examples/planning_cases.csv');res=[]
  def check(q,**expected):
   a=ask(q)[0];observed={k:a[k] for k in expected}
   res.append(dict(inputs=json.dumps(q,ensure_ascii=False),expected=json.dumps(expected,ensure_ascii=False),actual=json.dumps(observed,ensure_ascii=False),passed=observed==expected))
   self.assertEqual(expected,observed)
  x=dict(rows[-4],case_id='not-a-key',review_note='invalid')
  check(x,value_W=31.0)
  for key,wrong in [('active_gpus',2),('gpu_or_platform','B200'),('boundary','AC_input'),('source_id','bad'),('model','new'),('TP',2),('precision','BF16'),('platform','different'),('power_cap_W',1),('instances',2),('host_id','unknown'),('from_req_s',3),('to_req_s',4),('use_mode','P')]:
   check(dict(x,**{key:wrong}),value_W=None)
  for k in ['-1','1.4','inf','NaN',True]:
   check(dict(x,count=k),status='非法输入')
  check(dict(x,from_req_s=8,to_req_s=4),value_W=-31)
  check(dict(x,target='cutB22',from_req_s=8,to_req_s=4),value_W=31)
  check(dict(x,count=200,hours=1),total_kW=None,energy_MWh=None)
  check(dict(x,count=200,hours=1,allow_scenario=True),total_kW=6.2,energy_MWh=.0062)
  z=rows[6]
  self.assertEqual([a['total_kW']for a in ask(z)],[69.49654,36.34324])
  check(dict(z,instances=2),value_W=None);check(dict(z,allow_scenario=False),value_W=None)
  check(dict(z,nodes_per_rack=4),value_W=18171.62)
  check(dict(z,memory_GB=2),value_W=None)
  q=dict(use_mode='P',target='N',gpu_or_platform='Lab',installed_gpus=4,active_gpus=2,boundary='AC_input',to_state='S2',allow_scenario=True)
  c=dict(installed=4,active=2,G_active_group_W=500,inactive_W=[30,40],Bt=360,same_boundary=True)
  check(dict(q,components=c),status='条件情景',value_W=930)
  check(dict(q,components=dict(c,inactive_W=[70])),value_W=None)
  check(dict(q,components=dict(c,dB=1)),value_W=None)
  check(dict(q,components=c,allow_scenario=False),value_W=None)
  out('tests/query_results.csv',res)
 def test_live_registry(self):
  for component in ['B','R']:
   for mode in ['P','K']:
    for state in ['S0','S1','S2']:
     k=component+state[-1];key='fake'
     r=dict(record_id=key,target_id=k,state=state,component=component,policy='test',source_id='s',version='v',host_id='test',evidence_id='mock',provenance='derived',verified_NG=True,verified_C=True,value_W=37.,boundary='AC_input',gpu_sku='fake',installed_gpus=4,active_gpus=2,transfer_basis='mock',sockets=2,cpu_sku='cpu',deployment_id='m',service_mode='online',planned_level=8,validated_past=True,calibration_ref='fake')
     e=dict(scope='planning'if mode=='P'else'local',record_id=key,status='approved',revision=1,reviewer='synthetic',fingerprint=fingerprint(r))
     q=dict(use_mode=mode,target=k,to_state=state,policy='test',boundary='AC_input',installed_gpus=4,active_gpus=2,gpu_or_platform='fake',host_id='test',sockets=2,cpu_sku='cpu',deployment_id='m',service_mode='online',to_req_s=8,calibration_ref='fake')
     reg=dict(records=[r],events=[e])
     self.assertIsNone(ask(q)[0]['value_W']);self.assertEqual(ask(q,reg)[0]['value_W'],37.)
     reg['events'].append(dict(e,status='revoked',revision=2));self.assertIsNone(ask(q,reg)[0]['value_W'])
 def test_planning_split(self):
  x=dict(regime='P',train_parent=['a'],test_parent=['b'],train_host=['a'],test_host=['a'])
  self.assertFalse(valid_split(x));self.assertFalse(valid_split(dict(x,held_level='host')))
  self.assertTrue(valid_split(dict(x,test_host=['b'],held_level='host')))
 def test_delivery(self):
  ws=read('parameters/conditions.csv');self.assertEqual(sum(x['source']=='J3'and x['component']=='B'for x in ws),159)
  self.assertFalse(any(x['key']in ('L5-F04','L5-N04','L5-F14')for x in ws))
  self.assertEqual(sum(x['source_id']=='J3'for x in read('parameters/changes.csv')),132)
  self.assertEqual(len(read('validation/all_targets.csv')),5502)
  self.assertEqual(len(read('examples/planning_cases.csv')),20)
  for r in read('results/mixed.csv'):self.assertAlmostEqual(float(r['kW'])*8/1000,float(r['MWh_8h']))
if __name__=='__main__':unittest.main()
