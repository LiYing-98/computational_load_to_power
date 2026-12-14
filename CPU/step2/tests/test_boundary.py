from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from common import *
import sensors as s,windows as w,gate
class Boundary(unittest.TestCase):
    def test_irregular_and_missing(self):
        t=np.array([0,.1,.23,.5,.7,.8]);e=np.array([0,1e6,1e6,0,np.nan,2e6])[:,None]
        p,dt=s.differences(e,t)
        np.testing.assert_allclose(p[:2,0],[10.,0])
        self.assertLess(p[2,0],0);self.assertTrue(np.isnan(p[3:]).all())
        self.assertFalse(s.mask(np.array([.1,.1,.1,.4,-1.,0]))[0][3:].any())
    def test_boundary(self):
        x=np.array([[100,2,101,3]])
        self.assertEqual(s.top_only(x)[0],201)
        self.assertEqual(gate.branch(False,True,True),'P')
        self.assertEqual(gate.branch(True,False,True),'B')
        self.assertEqual(gate.branch(False,True,False),'B')
        self.assertFalse(read(P/'measurement_contract.json')['verified_full_cpu'])
        self.assertFalse(read(A/'measurement_gate.json')['V'])
    def test_clock_units(self):
        self.assertEqual(pd.Timedelta(1_000_000_000,unit='ns').total_seconds(),1)
        self.assertAlmostEqual(clock('2026-01-01_00:00:00.100000','2026-01-01'),.1)
        x=pd.read_parquet(A/'timeseries/S_rate_gpu.parquet',columns=['gpu0_mW','gpu0_W'])
        np.testing.assert_allclose(x.gpu0_mW*.001,x.gpu0_W)
    def test_two_runs_same_log(self):
        a=np.arange(5.);v=np.array([True,True,False,True,True])
        sample=lambda x,y:w.pieces(a,a+1,a*10,v,x,y)
        p,t=sample(.5,2);self.assertAlmostEqual(t@p,10)
        p,t=sample(2,3.25);self.assertAlmostEqual(t@p,7.5)
        with self.assertRaises(ValueError):sample(2,1)
    def test_asynchronous(self):
        frame=lambda t,v:pd.DataFrame({'t0_s':t,'valid':v})
        a=frame([0,.2,.4,.6],[True,False,True,False])
        b=frame([.1,.35,.5,.8],[True,True,True,False])
        t,u,i,j,k=w.common_segments(a,b)
        self.assertAlmostEqual((u-t)[k].sum(),.3)
        self.assertAlmostEqual((u-t)[k]@np.array([20,40,60,0])[i[k]],14)
        with self.assertRaises(ValueError):w.common_segments(a.iloc[::-1],b)
    def test_cross_pair(self):
        class Fake:
            def namelist(self):return [raw('rate')+'rapl_wattameter_h.log',raw('rate')+'nvml_wattameter_other.log']
            def read(self,n):return b'{"SLURM_NODELIST":"h","SLURM_GPUS_ON_NODE":"4","model":"llm","SLURM_CPUS_ON_NODE":"128"}'
            def open(self,n):
                import io
                return io.BytesIO(b'# 2026-01-01_00:00:00 Job 1\n# Tracking started at '+n.encode()+b'\n# header\n')
        with self.assertRaises(AssertionError):identity(Fake(),'rate')
    def test_real_primary(self):
        d=pd.read_parquet(A/'run_master.parquet')
        for _,g in d.groupby('session_id'):
            x=g.sort_values('outer_start_s')
            self.assertTrue((x.outer_start_s.values[1:]>=x.outer_end_s.values[:-1]).all())
            self.assertEqual(g.host_id.nunique(),1)
            self.assertTrue(g.lambda_sent.isna().all())
        self.assertTrue(d.run_id.is_unique)
        self.assertEqual(d.eligible_pair.sum(),2424)
        self.assertEqual(d.official_vllm_overflows.eq(True).sum(),1024)
        self.assertEqual(len(set(d.loc[~d.eligible_pair,'run_id'])),2)
    def test_upstream(self):
        d=pd.read_csv(A/'upstream_reproduction.csv')
        self.assertEqual(len(d),2426)
        self.assertTrue(d.equal_length.all() and d.max_abs_W.max()<1e-7)
        np.testing.assert_allclose(d.official_mean_W,d.rebuilt_gpu_W+d.rebuilt_top_logged_W+d.rebuilt_core_W)
if __name__=='__main__':unittest.main()
