import importlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from step8.tests import test_development


class AuditTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.audit_development'), 'independent audit missing')
        return importlib.import_module('step8.scripts.audit_development')

    def test_independent_metrics_hand_values_and_degenerate_targets(self):
        import pandas as pd
        api = self.api()
        data = pd.DataFrame(dict(model_id=['a','a','b'], y_true_total=[100.,200.,400.],
                                 y_pred_total=[110.,180.,440.], num_gpus=[1.,2.,4.]))
        metric = api.independent_metrics(data)
        self.assertAlmostEqual(metric['mae_total_w'], 70/3)
        self.assertAlmostEqual(metric['mae_model_equal_w'], 27.5)
        self.assertAlmostEqual(metric['r2_total'], .955)
        self.assertAlmostEqual(metric['calibration_slope'], 79/70)
        self.assertAlmostEqual(metric['calibration_intercept'], -20.)
        self.assertAlmostEqual(metric['bias_per_gpu_w'], 10/3)
        data['y_true_total'] = 0.
        metric = api.independent_metrics(data)
        self.assertIsNone(metric['mdape_pct'])
        self.assertIsNone(metric['r2_total'])

    def test_independent_audit_checks_all_inner_selection_and_preprocessing(self):
        api = self.api()
        from step8.scripts.context import Context
        from step8.scripts.development import run_cell
        scratch = Path(__file__).resolve().parents[1] / '.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            repo = Path(temporary)
            (repo / 'step8').mkdir()
            ctx = Context(repo, repo / 'step8')
            data, spec, definition = test_development.DevelopmentTests().fixture()
            pool = [{'alpha': .1}, {'alpha': 1.}]
            run_cell(ctx, definition, data, spec, pool, {'code': 'synthetic-v1'})
            result = api.audit_cell(ctx, definition, data, spec, pool)
            self.assertEqual(result['fits_checked'], 35)
            self.assertEqual(result['oof_rows'], 20)
            path = ctx.output_path(definition['relative_dir'] + '/outer_fold_0/inner/c00/fold_0/preprocessing_fit.json')
            value = json.loads(path.read_text())
            value['numeric_statistics'][0] += 1.
            path.write_text(json.dumps(value))
            with self.assertRaises(ValueError):
                api.audit_cell(ctx, definition, data, spec, pool)


if __name__ == '__main__':
    unittest.main()
