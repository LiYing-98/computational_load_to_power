"""Synthetic edge tests, never mixed into inputs or observations."""
import sys,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from effects import portion
from nlr import groups,mean,curve
from collections import defaultdict
def measured(n,g,c,clock,installed,measured,top):
 if n is None or not clock or not installed or installed!=measured or g is None:return None,None
 b=n-g
 return b,b-c if top and c is not None else None
def windows(times,values,limit=4):
 if np.any(np.diff(times)<=0):raise ValueError
 return [(a,b,y-x) for a,b,x,y in zip(times,times[1:],values,values[1:]) if b-a<=limit and y>=x]
def count(step,base,skips):
 if step<base or skips is None or step-base<skips:return None
 return step-base-skips
def identity(src,keys):
 if len(keys)!=len(set(keys)) or not set(src)<=set(keys):raise ValueError
 return len(src)
def check_parts(a):
 if any(s>=e or prev>s for prev,(s,e) in zip([0]+[p[1] for p in a],a)):raise ValueError
 return sum(e-s for s,e in a)
class Test(unittest.TestCase):
 def test_lost(self):self.assertRaises(ValueError,identity,['ac','dc'],['ac'])
 def test_expansion(self):self.assertRaises(ValueError,identity,['a'],['a','a'])
 def test_port(self):self.assertEqual(identity([('1','ac'),('1','dc')],[('1','ac'),('1','dc')]),2)
 def test_reverse(self):self.assertRaises(ValueError,windows,[0,2,1],[1,2,3])
 def test_dup(self):self.assertRaises(ValueError,windows,[0,0],[1,3])
 def test_reset(self):self.assertEqual(windows([0,1,2],[9,1,4]),[(1,2,3)])
 def test_gap(self):self.assertEqual(windows([0,1,30],[9,10,50]),[(0,1,1)])
 def test_overlap(self):self.assertRaises(ValueError,check_parts,[(0,5),(4,8)])
 def test_adjacent(self):self.assertEqual(check_parts([(0,5),(5,8)]),8)
 def test_break(self):self.assertEqual(groups(np.array([1,1,-1,1]))[0].tolist(),[0,2,3])
 def test_missing(self):self.assertEqual(portion((0,0),(.1,20)),(0,0,20))
 def test_decomp(self):self.assertAlmostEqual(sum(portion((.4,12),(.3,11))),-1)
 def test_tail_single(self):
  x=defaultdict(list);t=np.arange(922);v=np.ones(921)*750
  curve(x,dict(run_id='synthetic',n=1),921,t,v,np.ones(921),v,{'whole':v},{'whole':1},v*0)
  r=next(a for a in x['retention'] if a['scale_s']==900 and a['origin_s']==0)
  self.assertEqual((r['eligible_n'],r['tail_s'],r['peak_ratio']),(1,21,None))
 def test_short(self):
  x=defaultdict(list);t=np.r_[np.arange(900),899.98];v=np.ones(900)*500
  curve(x,dict(run_id='synthetic',n=1),899.98,t,v,np.diff(t),v,{'whole':v},{'whole':1},v*0)
  self.assertFalse(any(a['scale_s']==900 for a in x['simplification']))
 def test_card(self):self.assertEqual(measured(600,400,100,True,8,7,True),(None,None))
 def test_misaligned(self):self.assertEqual(measured(600,400,100,False,8,8,True),(None,None))
 def test_negative(self):self.assertEqual(measured(600,650,100,True,8,8,True),(-50,-150))
 def test_proxy(self):self.assertEqual(measured(600,500,100,True,8,8,False),(100,None))
 def test_zero(self):self.assertTrue(np.isnan(mean(np.array([1.]),np.array([0.]))))
 def test_resume(self):self.assertEqual(count(200,120,3),77)
 def test_skips_unknown(self):self.assertIsNone(count(200,120,None))
 def test_counter_underflow(self):self.assertIsNone(count(30,50,0))
if __name__=='__main__':unittest.main(argv=[sys.argv[0]],verbosity=2)
