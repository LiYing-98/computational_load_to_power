import importlib
import importlib.util
import math
import unittest
import numpy as np
import pandas as pd


class MetricTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.metrics'), 'canonical metrics missing')
        return importlib.import_module('step8.scripts.metrics')

    def test_hand_calculated_total_pergpu_equal_model_and_calibration(self):
        metrics = self.api()
        frame = pd.DataFrame({'model_id': ['a', 'a', 'b'], 'num_gpus': [1, 2, 4],
                              'y_true_total': [100., 200., 400.], 'y_pred_total': [110., 180., 440.]})
        result = metrics.metrics_from_predictions(frame)
        self.assertAlmostEqual(result['mae_total_w'], 70 / 3)
        self.assertAlmostEqual(result['rmse_total_w'], math.sqrt(700))
        self.assertAlmostEqual(result['r2_total'], .955)
        self.assertAlmostEqual(result['bias_total_w'], 10)
        self.assertAlmostEqual(result['mae_model_equal_w'], 27.5)
        self.assertAlmostEqual(result['mdape_pct'], 10)
        self.assertAlmostEqual(result['smape_pct'], (2000 / 210 + 4000 / 380 + 8000 / 840) / 3)
        self.assertAlmostEqual(result['mae_per_gpu_w'], 10)
        self.assertAlmostEqual(result['rmse_per_gpu_w'], 10)
        self.assertAlmostEqual(result['bias_per_gpu_w'], 10 / 3)
        self.assertAlmostEqual(result['calibration_slope'], 79 / 70)
        self.assertAlmostEqual(result['calibration_intercept'], -20)
        np.testing.assert_allclose(metrics.restore_total([110., 90., 110.], [1, 2, 4], 'G-perGPU'), [110, 180, 440])
        np.testing.assert_allclose(metrics.restore_total([1, 2], [2, 4], 'T-total'), [1, 2])

    def test_undefined_metrics_are_null_with_reason_and_negative_not_clipped(self):
        frame = pd.DataFrame({'model_id': ['a', 'b'], 'num_gpus': [1, 1],
                              'y_true_total': [0., 0.], 'y_pred_total': [-1., 2.]})
        result = self.api().metrics_from_predictions(frame)
        self.assertEqual(result['mae_total_w'], 1.5)
        self.assertEqual(result['negative_prediction_count'], 1)
        for name in ('r2_total', 'mdape_pct', 'calibration_slope', 'calibration_intercept'):
            self.assertIsNone(result[name])
            self.assertIn(name, result['undefined_reasons'])
        self.assertEqual(frame.y_pred_total.tolist(), [-1., 2.])


if __name__ == '__main__':
    unittest.main()
