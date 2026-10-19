import unittest
import pandas as pd
from step8.scripts.metrics import metrics_from_predictions


class SupplementaryValidationTests(unittest.TestCase):
    def test_missing_or_failed_cases_are_not_silently_zero_filled(self):
        from step8.scripts.supplementary_report import sensitivity_table
        item=dict(case='task_label',status='READY',contract_data=dict(n_rows=2,n_models=1),
                  definition_B=dict(algorithm='Ridge',target_strategy='T-total'))
        with self.assertRaises(ValueError):sensitivity_table([item],[])
        failed=sensitivity_table([item],[dict(case='task_label',status='FAIL',error='bounded failure')])
        self.assertTrue(pd.isna(failed.iloc[0].delta_mae_w));self.assertEqual(failed.iloc[0].status,'FAIL')
        with self.assertRaises(ValueError):sensitivity_table([item],[dict(case='task_label',status='PASS')])

    def test_independent_pair_verification_rejects_changed_point_or_ci(self):
        from step8.scripts.supplementary_report import verify_pair
        common=dict(run_key=['a','b'],paper_row_id=['p1','p2'],model_id=['m','m'],algorithm=['Ridge']*2,
                    target_strategy=['T-total']*2,outer_fold=[0,0],num_gpus=[1.,1.],y_true_total=[100.,200.])
        a=pd.DataFrame(dict(common,level=['A']*2,y_pred_total=[110.,210.]))
        b=pd.DataFrame(dict(common,level=['B']*2,y_pred_total=[100.,200.]))
        summary=dict(n_rows=2,n_models=1,delta_mae_row_w=-10.,delta_mae_model_equal_w=-10.,row_ci_lower_w=-10.,
                     row_ci_upper_w=-10.,equal_ci_lower_w=-10.,equal_ci_upper_w=-10.)
        reps=pd.DataFrame(dict(delta_row_w=[-10.]*2000,delta_model_equal_w=[-10.]*2000))
        verify_pair(a,b,metrics_from_predictions(a),metrics_from_predictions(b),summary,reps)
        for bad in (dict(summary,delta_mae_row_w=0.),dict(summary,row_ci_upper_w=99.)):
            with self.assertRaises(ValueError):verify_pair(a,b,metrics_from_predictions(a),metrics_from_predictions(b),bad,reps)


if __name__=='__main__':unittest.main()
