import importlib
import importlib.util
import unittest
import pandas as pd

CONF = [
    'deepseek-ai/DeepSeek-R1-0528', 'openai/gpt-oss-120b', 'google/gemma-3-27b-it',
    'meta-llama/Llama-4-Maverick-17B-128E-Instruct-FP8',
    'nvidia/NVIDIA-Nemotron-Nano-9B-v2', 'Qwen/Qwen3-235B-A22B-Thinking-2507',
]


def fixture():
    records = []
    for i, model in enumerate([f'dev/model{i}' for i in range(21)] + CONF):
        n = (21 if i < 20 else 29) if i < 21 else (19 if i < 26 else 21)
        for j in range(n):
            records.append(dict(run_key=f'{model}/{j:03}', diag_model_id=model,
                                diag_quality_is_stable=True, x_protocol_task='gpqa'))
    return pd.DataFrame(records)


class SplitTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.splits'),
                             'permanent split module missing')
        return importlib.import_module('step8.scripts.splits')

    def test_fixed_counts_and_model_disjointness(self):
        module = self.api()
        result = module.assign_split(fixture(), CONF)
        dev = result[result['split'].eq('development')]
        conf = result[result['split'].eq('confirmatory')]
        self.assertEqual((len(result), result.diag_model_id.nunique()), (565, 27))
        self.assertEqual((len(dev), dev.diag_model_id.nunique()), (449, 21))
        self.assertEqual((len(conf), conf.diag_model_id.nunique()), (116, 6))
        self.assertFalse(set(dev.diag_model_id) & set(conf.diag_model_id))
        self.assertEqual(set(conf.diag_model_id), set(CONF))
        shuffled = module.assign_split(fixture().sample(frac=1, random_state=13), CONF)
        pd.testing.assert_frame_equal(result, shuffled)
        self.assertEqual(result.paper_row_id.iloc[0], 'P0001')
        self.assertEqual(result.paper_row_id.iloc[-1], 'P0565')

    def test_wrong_heldout_duplicates_and_count_mismatch_refused(self):
        module = self.api()
        for heldout in (CONF[:-1], CONF[:-1] + [CONF[0]], CONF[:-1] + ['dev/model0']):
            with self.assertRaises(ValueError):
                module.assign_split(fixture(), heldout)
        data = fixture()
        with self.assertRaises(ValueError):
            module.assign_split(pd.concat([data, data.iloc[:1]], ignore_index=True), CONF)
        with self.assertRaises(ValueError):
            module.assign_split(data.iloc[1:], CONF)

    def test_only_stable_text_scope_and_no_target_based_selection(self):
        module = self.api()
        data = fixture()
        data['y_gpu_avg_power_watts'] = -999  # labels do not govern inclusion
        extra = data.iloc[:1].assign(run_key='unstable', diag_quality_is_stable=False)
        result = module.assign_split(pd.concat([data, extra], ignore_index=True), CONF)
        self.assertEqual(len(result), 565)
        with self.assertRaises(ValueError):
            module.assign_split(data.assign(x_protocol_task='diffusion'), CONF)

    def test_inner_and_outer_groups_never_cross(self):
        module = self.api()
        rows = module.assign_split(fixture(), CONF).query("split == 'development'")
        folds = module.group_folds(rows, 5)
        self.assertEqual(folds.groupby('diag_model_id').fold.nunique().max(), 1)
        self.assertEqual(sorted(folds.fold.unique()), [0, 1, 2, 3, 4])
        for fold in range(5):
            outer_train = rows.loc[~rows.run_key.isin(folds.loc[folds.fold.eq(fold), 'run_key'])]
            inner = module.group_folds(outer_train, 3)
            self.assertEqual(inner.groupby('diag_model_id').fold.nunique().max(), 1)
            self.assertFalse(set(inner.diag_model_id) & set(folds.loc[folds.fold.eq(fold), 'diag_model_id']))


if __name__ == '__main__':
    unittest.main()
