"""Power-accounting regression checks. 01–10 numbers identify examples only."""
import sys, unittest
from pathlib import Path
from dataclasses import replace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import accounting as a
class ScenarioChecks(unittest.TestCase):
    def setUp(self):
        self.mix=dict(nodes=100,cards_per_node=8,N0=1000,bare=100,ready=200,active=500,S0=72,S1=126,work=500,dc=15000,dr=10000)
        self.base=a.Reference('A','MA',{'card0':('S0',300)},1000,True,True)
        self.work=a.Assignment('A',('card0',),'S2',2400,'S2',True)
        self.wait=a.Assignment('A',('card0',),'S1',500,'S1')
    def test_01_baseline_only(self):
        ledger=a.homogeneous(nodes=100,cards_per_node=8,N0=1000,bare=800,ready=0,active=0,dng=0)
        self.assertEqual(ledger['server_W'],100000)
        self.assertEqual(ledger['ready_increment_W']+ledger['work_increment_W'],0)
    def test_02_mixed_totals(self):
        ledger=a.homogeneous(**self.mix)
        self.assertEqual(ledger['work_increment_W'],214000)
        self.assertEqual(ledger['ready_increment_W'],10800)
        self.assertEqual(ledger['server_W'],349800)
        self.assertEqual(ledger['server_W'],282400+42400+25000)
    def test_03_pair_path(self):
        raw=[a.absolute_delta(y,x)for x,y in [(286.8265,2400),(286.8265,502.34025),(502.34025,2400)]]
        for v,w in zip(raw,[2113.1735,215.51375,1897.65975]):self.assertAlmostEqual(v,w)
        self.assertAlmostEqual(raw[0],sum(raw[1:]))
    def test_04_change_reference(self):
        s1=a.node(self.base,[self.wait],dc=30,dr=20)
        s2=a.node(self.base,[self.work],dc=150,dr=80)
        self.assertEqual((s1,s2,s2-s1),(1250,3330,2080))
        new=replace(self.base,N_W=s1,board_marks={'card0':('S1',500)})
        self.assertEqual(a.node(new,[self.work],dc=120,dr=60),s2)
        self.assertEqual(s1-a.node(self.base,[self.wait],dng=0),50)
    def test_05_one_non_gpu_path_only(self):
        self.assertEqual(a.node(self.base,[self.work],dng=230),3330)
        self.assertEqual(a.absolute_delta(230,80),150)
        for z in [dict(dc=150),dict(dr=80),dict(dc=0,dr=0)]:
            with self.assertRaises(a.Conflict):a.node(self.base,[self.work],dng=230,**z)
        with self.assertRaises(a.Unknown):a.node(self.base,[self.work],dc=150)
    def test_06_exclusive_and_shared(self):
        with self.assertRaises(a.Conflict):a.node(self.base,[self.work,self.wait],dng=0)
        self.assertEqual(a.node(self.base,[self.work],dng=0),3100)
        two=replace(self.base,board_marks={'card0':('S0',300),'card1':('S0',200)})
        with self.assertRaises(a.Unknown):a.node(two,[self.wait],dng=0)
        with self.assertRaises(a.Conflict):a.node(two,[replace(self.wait,cards=('card0','card1'))],dng=0)
        self.assertEqual(a.node(two,[replace(self.work,cards=('card0','card1'))],dng=100),3000)
    def test_06_baseline_and_card_mismatches(self):
        for z in [dict(installed=False),dict(compatible=False)]:
            with self.assertRaises(a.Conflict):a.node(replace(self.base,**z),[self.work],dng=0)
        for kw in [dict(bare=99),dict(installed=False),dict(ready=201),dict(active=-1),dict(N0=500)]:
            with self.assertRaises(a.Conflict):a.homogeneous(**(self.mix|kw))
        for s,v in [('C-ctx',234),('M-post',246)]:
            with self.assertRaises(a.Conflict):a.node(self.base,[replace(self.wait,total_W=v,source_state=s)],dng=0)
        with self.assertRaises(a.Conflict):a.node(self.base,[replace(self.wait,node='B')],dng=0)
        for f in ['S1','S0','dc','work','dr','N0']:
            with self.assertRaises(a.Unknown):a.homogeneous(**(self.mix|{f:None}))
    def test_06_duplicate_meter(self):
        row=(self.base,dict(groups=[self.wait],dng=0))
        other=(replace(self.base,node='B'),dict(groups=[replace(self.wait,node='B')],dng=0))
        for entry in [row,other]:
            with self.assertRaises(a.Conflict):a.inventory([row,entry])
    def test_07_time(self):
        values=[(500,300),(126,600)]
        p=a.time_average(values,72)
        for k,v in {'avg_W':250.666666667,'kWh':.06266666667,'increment_kWh':.04466666667}.items():
            self.assertAlmostEqual(p[k],v)
        with self.assertRaises(a.Conflict):a.time_average(values,72,True)
    def test_08_dispatch(self):
        p,q=a.scaled(500-126,1000,1);u,v=a.scaled(500-72,1000,1)
        self.assertEqual((p,u,u-p,v-q),(374,428,54,54))
        self.assertEqual(a.scaled(126-500,1000,1)[0]+p,0)
        self.assertEqual(a.scaled(20,2000,8760),(40,350400))
        self.assertIsNone(a.break_even(10,0));self.assertEqual(a.break_even(10,500),20)
        self.assertEqual(a.break_even(10,-1000),10)
    def test_08_conditional_error(self):
        c=a.coefficients(800,100,200,500);d=a.coefficients(800,100,200,500,True)
        self.assertEqual(a.error_kW(c,S0=20),-14)
        self.assertEqual(a.error_kW(d,S0=20),2)
        self.assertEqual(a.error_kW(c,S0=20,S1=-20),-18)
        self.assertEqual(a.error_kW(d,S0=20,S1=-20),-2)
    def test_09_external_meter(self):
        self.assertEqual(a.independent_external(349800,[('net',12000)]),361800)
        self.assertIsNone(a.independent_external(349800,None))
        self.assertEqual(a.independent_external(349800,[]),349800)
        with self.assertRaises(a.Conflict):a.independent_external(349800,[('net',12000)],['net'])
    def test_10_energy_boundary(self):
        self.assertEqual(a.event_power(0,300000,3,6),100)
        for k in ['same_session','same_state']:
            with self.assertRaises(a.Conflict):a.event_power(0,300000,0,3,**{k:False})
        for v in [(1,0,0,1),(1,1,0,1),(1,3,1,1),(1,2,2,1),(None,3,1,2),(1,float('nan'),1,2)]:
            with self.assertRaises(a.Unknown):a.event_power(*v)
        with self.assertRaises(a.Unknown):a.absolute_delta(0,72)
        with self.assertRaises(a.Unknown):a.time_average([(0,50)])
if __name__=='__main__':unittest.main()
