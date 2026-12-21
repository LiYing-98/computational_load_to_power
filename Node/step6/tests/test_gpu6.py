"""Independent assertions and metamorphic tests for the historical GPU branch.
Requires frozen research inputs and pandas / pyarrow but never uses a generated table.
"""
import math
from pathlib import Path
from statistics import fmean
import sys
import unittest
import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import gpu6 as g


def hierarchical_mae(z,field):
    # Explicit nested means to check the inverse-count weight implementation.
    by_model={}
    for row in z.to_dict('records'):
        by_model.setdefault(row['model_id'],{}).setdefault(row['scan_group_id'],{}).setdefault(
            row['reference_curve_id'],[]).append(abs(row[field]-row['P_point_total_W']))
    return fmean(fmean(fmean(fmean(a) for a in groups.values()) for groups in m.values()) for m in by_model.values())


class GPUReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d,cls.more,cls.sources=g.prepare()
        cls.ref=cls.d[cls.d.level=='L1']
        cls.in_scope=cls.ref[cls.ref.api_returnable]
        cls.raw=pd.read_parquet(g.REPO/g.E/'04_evaluation/predictions.parquet')
        cls.b3=g.index(cls.raw[(cls.raw.split=='confirmatory') & (cls.raw.support=='full')
                              & (cls.raw.candidate_id=='B3_extra_trees')],'pair_id')
        cls.ab=g.index(pd.read_parquet(g.REPO/g.S/'08_confirmatory/predictions/Candidate_L1.parquet'),'paper_row_id')

    def test_coverage(self):
        self.assertEqual(len(self.d),6*415)
        self.assertEqual(len(self.more['gpu_excluded']),13)
        self.assertEqual(len(self.more['gpu_runs']),116)
        self.assertEqual(len(self.more['gpu_parents']),696)
        self.assertEqual((self.ref.reference_curve_id.nunique(),self.ref.scan_group_id.nunique(),self.ref.model_id.nunique()),(100,16,6))
        self.assertEqual(self.ref.repeat_count_changed.sum(),203)
        for level,a,b in zip(g.LEVELS,[415,415,415,379,379,90],[330,330,330,296,296,78],strict=True):
            rows=self.d[self.d.level==level]
            self.assertEqual((rows.matched_both.sum(),rows.api_returnable.sum()),(a,b))
            self.assertEqual((rows.common_matched_both.sum(),rows.common_api_returnable.sum()),(90,78))
            self.assertTrue(rows.loc[~rows.matched_both,['g_ref_hat_W','g_point_hat_W','g_comb_offline_W','e_ref_W','e_ratio_W']].isna().all().all())
            self.assertTrue(rows.loc[~rows.api_returnable,'g_comb_supported_W'].isna().all())
            self.assertTrue(rows.g_cond_W.notna().all())
            self.assertFalse(rows.formal.any())
        self.assertTrue((self.ref.C_point<self.ref.C_ref).all() and (self.ref.Q_point<self.ref.Q_ref).all())

    def test_weighted_and_pair_mae(self):
        for rows,expected in [(self.ref,185.48336400974424),(self.in_scope,187.2322956005938)]:
            for mode in ('pair','hierarchy'):
                w=g.weight(rows,mode)
                self.assertAlmostEqual(math.fsum(w),1.,places=12)
                score,parts=g.summarize(rows,w)
                self.assertAlmostEqual(parts['mse_A2_W2'],score['A2']['rmse_W']**2,places=7)
                for route,col in g.ROUTES.items():
                    independent=hierarchical_mae(rows,col) if mode=='hierarchy' else fmean(abs(rows[col]-rows.P_point_total_W))
                    self.assertAlmostEqual(score[route]['mae_W'],independent,places=9)
            self.assertAlmostEqual(expected,hierarchical_mae(rows,'g_cond_W'),places=8)
        self.assertEqual(g.q90(np.array([3.,2.,1.]),np.array([.1,.2,.7])),2.)

    def test_no_watt_labels_in_A2(self):
        for missing in [['P_ref_total_W'],['P_point_total_W'],['P_ref_total_W','P_point_total_W']]:
            rows=self.ref.drop(columns=missing).sample(frac=1,random_state=62026)
            # Only frozen predictor columns enter inference. Strip the A4 target forecast as well.
            out=g.model_only(rows.g_ref_hat_W,None,rows.rho_request,rows.k_hat,rows.k_B1,rows.api_returnable)
            np.testing.assert_array_equal(out['g_comb_offline_W'],rows.g_comb_offline_W)
            np.testing.assert_array_equal(out['g_comb_supported_W'],rows.g_comb_supported_W)
        self.assertTrue((self.ref.k_hat>1).any())
        for key,a,c in [('P0010_P0014',3058.6201,2867.4530),('P0123_P0130',706.6211,866.6271)]:
            r=self.ref[self.ref.pair_id==key].iloc[0]
            self.assertAlmostEqual(r.g_comb_supported_W,a,delta=.0001)
            self.assertAlmostEqual(r.g_cond_W,c,delta=.0001)

    def test_parent_identity(self):
        z=self.b3.copy()
        z['k_B1']=1.;z['rho_bin']='test'
        result=g.match(z.sample(frac=1,random_state=62026),self.ab.sample(frac=1,random_state=24),'L1')
        pd.testing.assert_series_equal(result.g_comb_offline_W.sort_index(),
                                       g.index(self.ref,'pair_id').g_comb_offline_W,check_names=False)
        for col,val in [('ref_run_key','other'),('point_run_key','other'),('diag_model_id','other'),
                        ('model_id','other'),('gpu_count',0)]:
            amended=z.copy()
            amended.loc[z.index[0],col]=val
            with self.assertRaisesRegex(ValueError,'L1'):
                g.match(amended,self.ab,'L1')
        with self.assertRaises(ValueError):
            g.index(pd.concat([self.ab,self.ab.iloc[[0]]]),'paper_row_id')

    def test_error_terms_and_direction(self):
        for h in g.LEVELS:
            z=self.d[(self.d.level==h)&self.d.matched_both]
            a=z.k_hat*(z.g_ref_hat_W-z.P_ref_total_W)
            b=z.P_ref_total_W*(z.k_hat-z.k_power)
            np.testing.assert_allclose(a+b,z.e_comb_W,rtol=1e-10,atol=1e-7)
            np.testing.assert_allclose((a+b)**2,z.sq_ref_W2+z.sq_ratio_W2+z.cross_W2,rtol=1e-10,atol=1e-6)
        r=g.sign_rates(np.ones(4)/4,np.array([-1.,-1.,1.,1.]),np.array([1.,-1.,1.,0.]))
        self.assertEqual((r['true_rise_n'],r['false_rise_n'],r['missed_rise_n'],r['uncertain_n']),(1,1,1,1))
        self.assertEqual((r['direction_hit_rate'],r['rise_recall']),(.5,.5))


if __name__=='__main__':
    unittest.main()
