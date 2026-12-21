import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import anchor6 as a
from plan6 import caprow
class Planner(unittest.TestCase):
    @property
    def profile(self):
        frame,cols,*_=a.design('L1')
        return frame.loc['P0010',cols].to_dict()
    def require_pipeline(self):
        path=a.design('L1')[2]
        if not path.is_file():self.skipTest('缺实际 L1 工件 '+a.rel(path))
    def test_labels_cannot_enter(self):
        for k in ['P_ref_total_W','P_point_total_W','measured_reference_power_W','reference_W','N_W','paper_row_id','y_pred_total']:
            with self.assertRaises(ValueError):a.predict(dict(features=dict(self.profile,**{k:0}),rho=.5))
            with self.assertRaises(ValueError):a.predict(dict(features=self.profile,rho=.5,**{k:100}))
    def test_new_profile_no_identifier(self):
        self.require_pipeline()
        d=a.predict(dict(features=dict(reversed(list(self.profile.items()))),rho=.5))
        frozen=a.predict(dict(ref_id='P0010',rho=.5,method='frozen'))
        rate=a.predict(dict(features=self.profile,plan_req_s=7,capacity_req_s=14,capacity_source='scenario'))
        for p in (rate,d):
            self.assertAlmostEqual(frozen['G_group_W'],p['G_group_W'])
            self.assertEqual(p['info_mode'],'P')
        # Change concurrent capacity without changing either label or identity.
        z=dict(self.profile,x_deployment_max_num_seqs=64,x_p5_max_num_seqs_per_gpu=16)
        alt=a.predict(dict(features=z,rho=1))
        self.assertEqual(alt['k'],1)
        self.assertNotEqual(d['prediction_key'],alt['prediction_key'])
        self.assertGreater(alt['reference_W'],0)
    def test_conflicting_declarations(self):
        for k,v in [('x_hardware_hbm_bandwidth_gbps',123.0),('x_deployment_max_num_seqs',20.2),
                    ('x_p5_weight_hbm_ratio',2.0),('x_p5_precision_bits',32),('x_hardware_gpu_model','unknown')]:
            with self.assertRaises(ValueError):a.predict(dict(features=dict(self.profile,**{k:v}),rho=.5))
        with self.assertRaises(ValueError):a.predict(dict(features=self.profile,plan_req_s=7,capacity_req_s=10,capacity_source='scenario',rho=.5))
    def test_support_is_not_clipped(self):
        self.require_pipeline()
        for rho in [0,.1,.9,1.2]:
            q=a.predict(dict(features=self.profile,rho=rho))
            self.assertIsNone(q['k']);self.assertIsNone(q['G_group_W'])
        rise=a.predict(dict(ref_id='P0123',rho=.9))
        self.assertGreater(rise['G_group_W'],rise['reference_W'])
    def test_frozen_response_without_absolute(self):
        for rho in [0,.1,.9,1.2]:
            d=a.predict(dict(method='frozen',ref_id='P0010',rho=rho))
            self.assertIsNone(d['k']);self.assertIsNone(d['G_group_W'])
        q=a.predict(dict(method='frozen',ref_id='P0123',rho=.9))
        self.assertGreater(q['G_group_W'],q['reference_W'])
    def test_budget_floor(self):
        for w,v in [(2499.99999,4),(2500,4),(2500.00001,3),(10001,0)]:
            self.assertEqual(caprow(dict(N_W=w),10)['slots'],v)
