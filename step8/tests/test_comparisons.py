import importlib
import importlib.util
import unittest
import numpy as np
import pandas as pd


class ComparisonTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.comparisons'), 'paired comparisons missing')
        return importlib.import_module('step8.scripts.comparisons')

    def fixture(self):
        a = pd.DataFrame(dict(run_key=['a1','a2','b','c'], paper_row_id=['a1','a2','b','c'],
                              model_id=['a','a','b','c'], outer_fold=[0,0,1,2],
                              level=['L0']*4, algorithm=['Ridge']*4, target_strategy=['T-total']*4,
                              y_true_total=[100.]*4, y_pred_total=[101.,103.,109.,112.], num_gpus=[1.,4.,1.,8.]))
        b = a.assign(level='L0A', y_pred_total=[100.,101.,108.,115.])
        return a, b

    def test_paired_cluster_repeats_and_high_minus_low_sign(self):
        api = self.api()
        a, b = self.fixture()
        draws = np.array([[0,0,1],[0,1,2],[2,2,0]])
        result, values = api.paired_delta(a, b, kind='feature', draws=draws)
        self.assertAlmostEqual(result['delta_mae_row_w'], -.25)  # (-1-2-1+3)/4
        self.assertAlmostEqual(result['delta_mae_model_equal_w'], 1/6)
        self.assertAlmostEqual(values.delta_row_w.iloc[0], -7/5)  # duplicated a retained
        self.assertAlmostEqual(values.delta_model_equal_w.iloc[0], -4/3)
        self.assertAlmostEqual(values.delta_row_w.iloc[2], 3/4)
        self.assertAlmostEqual(values.delta_model_equal_w.iloc[2], 1.5)
        np.testing.assert_allclose([result['row_ci_lower_w'], result['row_ci_upper_w']], np.percentile(values.delta_row_w,[2.5,97.5]))
        again, values2 = api.paired_delta(a.sample(frac=1, random_state=3), b, kind='feature', draws=draws)
        self.assertEqual(result, again)
        pd.testing.assert_frame_equal(values, values2)

    def test_scalar_percentile_independent_verifier_rejects_corrupt_interval(self):
        api=self.api()
        a,b=self.fixture()
        draws=np.array([[0,0,1],[0,1,2],[2,2,0]])
        result,values=api.paired_delta(a,b,'feature',draws)
        self.assertAlmostEqual(result['row_ci_lower_w'],-1.3425)
        self.assertAlmostEqual(result['row_ci_upper_w'],.7)
        with self.assertRaises(ValueError):
            api.verify_bootstrap_independently(a,b,draws,values,dict(result,row_ci_lower_w=0.))

    def test_wrong_support_groups_folds_algorithm_target_or_label_refused(self):
        api = self.api()
        a, b = self.fixture()
        variants = [b.iloc[:-1], b.assign(algorithm='ExtraTrees'), b.assign(target_strategy='G-perGPU'),
                    b.assign(outer_fold=[1,0,1,2]), b.assign(model_id=['z','a','b','c']),
                    b.assign(y_true_total=[99.,100.,100.,100.]), b.assign(num_gpus=[2.,4.,1.,8.])]
        for bad in variants:
            with self.subTest(columns=bad.columns.tolist()):
                with self.assertRaises(ValueError):
                    api.paired_delta(a, bad, kind='feature')
        total, per = a, a.assign(target_strategy='G-perGPU', y_pred_total=b.y_pred_total)
        result, draws = api.paired_delta(total, per, kind='target')
        self.assertEqual(len(draws), 2000)
        self.assertEqual(result['n_models'], 3)


if __name__ == '__main__':
    unittest.main()
