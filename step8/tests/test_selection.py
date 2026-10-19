import importlib
import importlib.util
import unittest
import json
from pathlib import Path
import tempfile


class SelectionTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.selection'), 'per-level selection missing')
        return importlib.import_module('step8.scripts.selection')

    def fixture(self):
        from step8.scripts.engine import ALGORITHMS
        rows = []
        for algorithm in ALGORITHMS:
            for target in ('T-total','G-perGPU'):
                rows.append(dict(level='L0', support_id='D_fixed', algorithm=algorithm, target_strategy=target,
                                 experiment_id=f'{algorithm}/{target}', mae_total_w=10., rmse_total_w=12.,
                                 mae_model_equal_w=11., bias_total_w=-2., mdape_pct=5.))
        return rows

    def test_complete_independent_pool_tie_order_no_dummy_or_global_primary(self):
        api = self.api()
        rows = self.fixture()
        rows[0]['mae_total_w'] = 0.  # Dummy must not win
        best = api.select_winner(rows, 'L0', 'D_fixed')
        self.assertEqual(best['algorithm'], 'CatBoost')
        self.assertEqual(best['target_strategy'], 'G-perGPU')
        self.assertNotIn('primary', best)
        self.assertEqual(best, api.select_winner(list(reversed(rows)), 'L0', 'D_fixed'))
        for field, value in [('mae_total_w',9.), ('rmse_total_w',11.), ('mae_model_equal_w',10.), ('bias_total_w',1.)]:
            rows = self.fixture()
            winner = next(row for row in rows if row['algorithm']=='Ridge' and row['target_strategy']=='T-total')
            winner[field] = value
            chosen = api.select_winner(rows, 'L0','D_fixed')
            self.assertEqual(chosen['algorithm'],'Ridge')
            self.assertEqual(chosen['target_strategy'],'T-total')

    def test_incomplete_budget_wrong_support_level_nan_or_duplicates_stop_lock(self):
        api = self.api()
        for rows in [self.fixture()[:-1], self.fixture()+[self.fixture()[-1]],
                     [dict(row, support_id='D_other') for row in self.fixture()],
                     [dict(row, level='L1') for row in self.fixture()],
                     [dict(row, mae_total_w=float('nan')) for row in self.fixture()]]:
            with self.assertRaises(ValueError):
                api.select_winner(rows, 'L0', 'D_fixed')

    def test_lock_cannot_ignore_changed_selection_code(self):
        api=self.api()
        from step8.scripts.context import Context
        scratch=Path(__file__).resolve().parents[1]/'.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            repo=Path(temporary)
            (repo/'step8/06_candidate_lock').mkdir(parents=True)
            ctx=Context(repo,repo/'step8')
            ctx.output_path('06_candidate_lock/candidate_lock_receipt.json').write_text(json.dumps(
                dict(status='PASS',global_primary_level=None,files={},base={'selection_code_sha256':'changed'})),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'code'):
                api.verify_lock(ctx)


if __name__ == '__main__':
    unittest.main()
