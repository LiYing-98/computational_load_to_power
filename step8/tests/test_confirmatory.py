import importlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import pandas as pd


class ConfirmatoryTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.confirmatory'),'Confirmatory gate missing')
        return importlib.import_module('step8.scripts.confirmatory')

    def fixture(self):
        identity=dict(paper_row_id=['s1','s2'],run_key=['synthetic/conf1','synthetic/conf2'],diag_model_id=['heldout-a','heldout-b'])
        labels=pd.DataFrame(dict(identity,P_total=[100.,200.],x_hardware_num_gpus=[1.,4.]))
        prediction=pd.DataFrame(dict(identity,model_id=identity['diag_model_id'],level=['L0']*2,
                                     algorithm=['Ridge']*2,target_strategy=['T-total']*2,
                                     num_gpus=[1.,4.],y_pred_total=[-10.,220.]))
        return prediction,labels

    def test_every_eligible_row_and_negative_prediction_retained(self):
        api=self.api()
        from step8.scripts.audit_development import independent_metrics
        predictions,labels=self.fixture()
        frame=api.evaluation_frame(predictions,labels,predictions[['paper_row_id','run_key','diag_model_id']])
        self.assertEqual(len(frame),2)
        self.assertEqual(frame.y_pred_total.tolist(),[-10.,220.])
        self.assertEqual(independent_metrics(frame)['mae_total_w'],65.)
        for bad in [predictions.iloc[:1],pd.concat([predictions,predictions.iloc[:1]]),
                    predictions.assign(run_key=['extra','synthetic/conf2']),predictions.assign(num_gpus=[2.,4.])]:
            with self.assertRaises(ValueError):
                api.evaluation_frame(bad,labels,predictions[['paper_row_id','run_key','diag_model_id']])

    def test_missing_prediction_freeze_stops_before_any_target_read_or_fit(self):
        api=self.api()
        from step8.scripts.context import Context
        scratch=Path(__file__).resolve().parents[1]/'.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            repo=Path(temporary)
            (repo/'step8').mkdir()
            ctx=Context(repo,repo/'step8')
            with patch.object(api.pd,'read_parquet',side_effect=AssertionError('target read before gate')) as reader:
                with self.assertRaisesRegex(ValueError,'prediction freeze'):
                    api.evaluate_confirmatory(ctx)
                reader.assert_not_called()

    def test_model_cluster_uncertainty_degenerate_constant_and_two_model_support(self):
        api=self.api()
        predictions,labels=self.fixture()
        frame=api.evaluation_frame(predictions,labels,predictions[['paper_row_id','run_key','diag_model_id']])
        result,draws=api.metric_uncertainty(frame)
        self.assertEqual(len(draws),2000)
        self.assertEqual(result['n_models'],2)
        self.assertTrue(result['small_model_support_warning'])
        self.assertEqual(result['mae_total_w_lower'],20.)
        self.assertEqual(result['mae_total_w_upper'],110.)

    def test_summary_reconciles_shared_model_count_without_duplicate_keywords(self):
        api=self.api()
        self.assertTrue(hasattr(api,'evaluation_summary'),'numerical summary assembly missing')
        predictions,labels=self.fixture()
        frame=api.evaluation_frame(predictions,labels,predictions[['paper_row_id','run_key','diag_model_id']])
        from step8.scripts.metrics import metrics_from_predictions
        metric=metrics_from_predictions(frame)
        uncertainty,_=api.metric_uncertainty(frame)
        record=dict(role='Candidate_L0',level='L0',algorithm='Ridge',target_strategy='T-total',fit_id='f',development='D',confirmatory='C')
        result=api.evaluation_summary(record,metric,uncertainty,sorted(frame.model_id.unique()))
        self.assertEqual(result['n_models'],2)
        self.assertEqual(result['mae_total_w'],65.)
        with self.assertRaises(ValueError):
            api.evaluation_summary(record,metric,dict(uncertainty,n_models=3),sorted(frame.model_id.unique()))

    def test_uncertainty_draws_have_independent_scalar_verification(self):
        api=self.api()
        self.assertTrue(hasattr(api,'verify_metric_uncertainty'),'independent cluster-metric verifier missing')
        predictions,labels=self.fixture()
        frame=api.evaluation_frame(predictions,labels,predictions[['paper_row_id','run_key','diag_model_id']])
        summary,values=api.metric_uncertainty(frame)
        api.verify_metric_uncertainty(frame,values,summary)
        values.loc[0,'mae_total_w']+=1.
        with self.assertRaises(ValueError):
            api.verify_metric_uncertainty(frame,values,summary)


if __name__=='__main__':
    unittest.main()
