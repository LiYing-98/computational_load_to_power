import importlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
import pandas as pd


def prediction(errors, counts, keys):
    return pd.DataFrame({'paper_row_id': keys, 'run_key': keys, 'model_id': keys,
                         'y_true_total': [100.] * len(keys),
                         'y_pred_total': [100. + e for e in errors], 'num_gpus': counts})


class DevelopmentTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.development'), 'nested development runner missing')
        return importlib.import_module('step8.scripts.development')

    def test_selection_uses_restored_total_not_pergpu_or_fold_mean(self):
        module = self.api()
        pool = [{'alpha': .1}, {'alpha': 1.}]
        candidates = {'c00': prediction([0, 8], [1, 8], ['a', 'b']),
                      'c01': prediction([3, 3], [1, 8], ['a', 'b'])}
        best, summary = module.select_candidate(candidates, pool, ['a', 'b'])
        self.assertEqual(best, 'c01')
        candidates = {'c00': prediction([0, 0, 0, 8], [1]*4, ['a','b','c','d']),
                      'c01': prediction([3, 3, 3, 0], [1]*4, ['a','b','c','d'])}
        best, summary = module.select_candidate(candidates, pool, ['a','b','c','d'])
        self.assertEqual(best, 'c00')  # pooled2 <2.25; averaging 3row/1row fold MAEs would reverse it
        with self.assertRaises(ValueError):
            module.select_candidate({'c00': candidates['c00']}, pool, ['a','b','c','d'])

    def fixture(self):
        frame = pd.DataFrame({'paper_row_id': [f'S{i:03}' for i in range(20)],
                              'run_key': [f'synthetic/{i:03}' for i in range(20)],
                              'diag_model_id': [f'synthetic-model-{i//2}' for i in range(20)],
                              'x_num': [float(i) for i in range(20)],
                              'x_category': ['a', 'b'] * 10,
                              'x_hardware_num_gpus': [1., 4.] * 10,
                              'P_total': [100. + 3*i for i in range(20)]})
        spec = dict(columns=['x_num', 'x_hardware_num_gpus', 'x_category'],
                    numeric=['x_num', 'x_hardware_num_gpus'], categorical=['x_category'])
        definition = dict(experiment_id='synthetic_ridge', relative_dir='05_development/synthetic_ridge',
                          algorithm='Ridge', target_strategy='G-perGPU', level='L0',
                          synthetic=True, support_id='synthetic20')
        return frame, spec, definition

    def test_nested_oof_once_group_disjoint_and_resume_has_zero_fits(self):
        module = self.api()
        from step8.scripts.context import Context
        from step8.scripts.sources import sha256
        scratch = Path(__file__).resolve().parents[1] / '.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            repo = Path(temporary)
            (repo / 'step8').mkdir()
            ctx = Context(repo, repo / 'step8')
            frame, spec, definition = self.fixture()
            pool = [{'alpha': .1}, {'alpha': 1.}]
            first = module.run_cell(ctx, definition, frame, spec, pool, {'code': 'synthetic-v1'})
            self.assertEqual(first['new_fit_count'], 35)  #5outer*(2candidate*3inner+1refit)
            path = ctx.output_path(definition['relative_dir'] + '/oof_predictions.parquet')
            predictions = pd.read_parquet(path)
            self.assertEqual(len(predictions), 20)
            self.assertEqual(predictions.run_key.nunique(), 20)
            self.assertEqual(predictions.groupby('model_id').outer_fold.nunique().max(), 1)
            before = sha256(path)
            second = module.run_cell(ctx, definition, frame, spec, pool, {'code': 'synthetic-v1'})
            self.assertEqual(second['new_fit_count'], 0)
            self.assertEqual(sha256(path), before)
            with self.assertRaises(ValueError):
                module.run_cell(ctx, definition, frame, spec, pool, {'code': 'changed'})

    def test_interruption_reuses_completed_inner_fit_receipts(self):
        module = self.api()
        from step8.scripts.context import Context
        scratch = Path(__file__).resolve().parents[1] / '.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            repo = Path(temporary)
            (repo / 'step8').mkdir()
            ctx = Context(repo, repo / 'step8')
            frame, spec, definition = self.fixture()
            events = []
            def observer(event):
                events.append(event)
                if len(events) == 2:
                    raise RuntimeError('synthetic interruption after saved fit receipt')
            with self.assertRaisesRegex(RuntimeError, 'synthetic interruption'):
                module.run_cell(ctx, definition, frame, spec, [{'alpha': .1}, {'alpha': 1.}],
                                {'code': 'synthetic-v1'}, on_fit_complete=observer)
            resumed = module.run_cell(ctx, definition, frame, spec, [{'alpha': .1}, {'alpha': 1.}], {'code': 'synthetic-v1'})
            self.assertEqual(resumed['new_fit_count'], 33)

    def test_completed_cell_checks_inner_artifact_hashes_too(self):
        module = self.api()
        from step8.scripts.context import Context
        scratch = Path(__file__).resolve().parents[1] / '.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            repo = Path(temporary)
            (repo / 'step8').mkdir()
            ctx = Context(repo, repo / 'step8')
            frame, spec, definition = self.fixture()
            pool = [{'alpha': .1}, {'alpha': 1.}]
            module.run_cell(ctx, definition, frame, spec, pool, {'code': 'synthetic-v1'})
            damaged = ctx.output_path(definition['relative_dir'] + '/outer_fold_0/inner/c00/fold_0/prediction.parquet')
            damaged.write_bytes(b'corrupt fixture only')
            with self.assertRaisesRegex(ValueError, 'hash'):
                module.run_cell(ctx, definition, frame, spec, pool, {'code': 'synthetic-v1'})

    def test_verify_only_missing_cell_never_fits_or_creates_outputs(self):
        module = self.api()
        from step8.scripts.context import Context
        scratch = Path(__file__).resolve().parents[1] / '.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            repo = Path(temporary)
            (repo / 'step8').mkdir()
            ctx = Context(repo, repo / 'step8')
            frame, spec, definition = self.fixture()
            with self.assertRaises(ValueError):
                module.run_cell(ctx, definition, frame, spec, [{'alpha': .1}],
                                {'code': 'synthetic-v1'}, verify_only=True)
            self.assertFalse(ctx.output_path(definition['relative_dir']).exists())


if __name__ == '__main__':
    unittest.main()
