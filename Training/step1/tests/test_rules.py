import unittest,sys
sys.path.insert(0,'src')
from guard import *
from nlr import bins,wstat
import numpy as np
class Checks(unittest.TestCase):
 def setUp(self):self.n=(1,11,900,True,'a','N');self.g=(3,14,800,True,'a','G');self.c=(5,8,150,True,'a','C')
 def test_duplicate_and_real_repeat(self):
  a=dict(job=1,device='g',attempt=1,family='i',hash='x')
  self.assertEqual(len(unique_keys([a,a,{**a,'job':2}])),2)
 def test_restart(self):
  a=dict(job=1,device='g',attempt=1,family='i',hash='x')
  self.assertEqual(len(unique_keys([a,{**a,'attempt':2}])),2)
 def test_order(self):self.assertRaises(ValueError,window_energy,[0,3,2],[1,1],2)
 def test_wrap_verified(self):self.assertEqual(counter(98,2,100),4)
 def test_reset_unknown(self):self.assertIsNone(counter(98,2))
 def test_gap(self):self.assertEqual(window_energy([0,1,99,100],[3600,100,3600],2),(2,.002))
 def test_async(self):self.assertEqual(component(self.n,self.g),(8,100,None))
 def test_negative_preserved(self):self.assertEqual(component(self.n,self.g,self.c),(3,100,-50))
 def test_missing_card(self):self.assertIsNone(component(self.n,(0,10,300,False,'a','G')))
 def test_missing_cpu(self):self.assertIsNone(component(self.n,self.g,(4,8,100,False,'a','C')))
 def test_single_not_all(self):self.assertIsNone(component(self.n,(0,10,300,True,'a','GPU0')))
 def test_energy_units(self):self.assertEqual(window_energy([0,3600],[1000],3600),(3600,1))
 def test_counter_units(self):self.assertEqual(counter(2,250000002)/1e6/2,125)
 def test_variable_batch(self):self.assertEqual(work([[2,2],[1,1]],2,[2,4,2,3,5,1]),(6,17))
 def test_no_tokens(self):self.assertEqual(work([[1,2]],2),(3,None))
 def test_zero(self):self.assertIsNone(ratio(2,0))
 def test_shared_clock(self):self.assertEqual(union_seconds([(1,5),(2,8),(2,8)]),7)
 def test_wrong_job(self):self.assertIsNone(component(self.n,(3,15,100,True,'b','G')))
 def test_bin_tail(self):self.assertTrue(np.allclose(bins(np.array([5,15]),np.array([0,500000,1800000]),np.array([.5,1.3]),0,1800000,1)[0],[10]))
 def test_missing_bin(self):self.assertTrue(np.isnan(bins(np.array([30]),np.array([0,1000000]),np.array([.90]),0,1000000,1)[0][0]))
 def test_weight(self):self.assertEqual(wstat(np.array([5,9]),np.array([3.,1.]))['mean_W'],6)
 def test_zero_support(self):self.assertEqual(wstat(np.array([5,9]),np.zeros(2)),{})
if __name__=='__main__':unittest.main(verbosity=2)
