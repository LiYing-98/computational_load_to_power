import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common5 import *
class Bounds(unittest.TestCase):
 def test_anchors(self):
  d=read('revision/blackwell/calibration_errors.csv')
  w={r['window_id']:r for r in read('evidence/bw_windows.csv')}
  old=[[19.125,33.5,16.125,17.125],[14.75,30.5,13.125,12.875],[19.125,29.5,10.75,13.25],[22.625,26.25,15.5,12.875],[29.375,33.5,23,21.125]]
  for i,rate in enumerate([1,2,4,8,16]):
   for j,(k,mode) in enumerate([('B','separate'),('B','pooled'),('R','separate'),('R','pooled')]):
    z=[x for x in d if x['quantity']==k and x['operator']==mode and int(x['rate'])==rate]
    self.assertEqual(len(z),8);self.assertEqual({x['test']for x in z},{i for i,x in w.items() if int(x['plan_req_s'])!=rate})
    for x in z:
     v=[float(r[k+'_W']) for r in w.values() if int(r['plan_req_s'])==rate and (mode=='pooled' or r['deployment_id']==x['deployment'])]
     self.assertEqual(sum(v)/len(v)-float(w[x['test']][k+'_W']),float(x['error_W']))
    self.assertAlmostEqual(st.mean(float(x['abs_error_W']) for x in z),old[i][j])
  for r in read('revision/blackwell/bounds.csv'):
   v=[float(x['R_W'])-float(x['DRAM_W']) if r['quantity']=='net' else float(x[r['quantity']+'_W']) for x in w.values() if x['deployment_id']==r['deployment']]
   self.assertEqual(max(v)-min(v),2*float(r['minimax_AE_W']))
   self.assertEqual((max(v)+min(v))/2,float(r['constant_W']))
 def test_rounding(self):
  from decimal import Decimal as D
  inputs={r['window_id']:r for r in read('revision/orfeo/rounding/inputs.csv')}
  points={}
  for p in read('revision/orfeo/rounding/points.csv'):
   i,h,k=p['window_id'],p['assumption'],p['component'];r=inputs[i]
   signs=({'N_Wh':1,'G_act_Wh':-1,'G_inactive_Wh':-1,**({'CPU_Wh':-1} if k=='R' else {})} if h=='subtract' else {'R_Wh':1,**({'CPU_Wh':1} if k=='B' else {})})
   b=[]
   for sign,label in [(-1,'lo_W'),(1,'hi_W')]:
    e=sum(s*D(r[c])+sign*(D('.005') if c!='G_inactive_Wh' or int(r['inactive']) else D(0)) for c,s in signs.items())
    b.append(float(e*D('3.6')*(D(r['output_tok_s'])+sign*D('.005'))));self.assertAlmostEqual(b[-1],float(p[label]))
   points[i,h,k]=b
  self.assertEqual(len(points),32);positive=Counter()
  for r in read('revision/orfeo/rounding/differences.csv'):
   h,k=r['assumption'],r['component'];a,b=(points[r[c],h,k] for c in ('from_key','to_key'))
   self.assertAlmostEqual(b[0]-a[1],float(r['lo_W']));self.assertAlmostEqual(b[1]-a[0],float(r['hi_W']))
   positive[h,k]+=int(b[0]>a[1])
  self.assertEqual((positive['subtract','B'],positive['subtract','R'],positive['Other','R']),(3,1,4))
