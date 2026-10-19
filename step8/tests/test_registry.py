import importlib
import importlib.util
import unittest
import pandas as pd


class RegistryTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.registry'), 'registry not implemented')
        return importlib.import_module('step8.scripts.registry')

    def frames(self):
        from step8.scripts.contract import LEVELS
        result = {}
        for split, prefix in [('development', 'dev'), ('confirmatory', 'conf')]:
            for level in LEVELS:
                n = 20 if level in ('L0', 'L0A', 'L1') else (16 if level in ('L2', 'L3') else 12)
                result[(split, level)] = pd.DataFrame({
                    'paper_row_id': [f'{prefix}-{i}' for i in range(n)],
                    'run_key': [f'{prefix}/{i:03}' for i in range(n)],
                    'diag_model_id': [f'{prefix}-model-{i//2}' for i in range(n)]})
        return result

    def test_registry_deduplicates_only_same_support_level_algorithm_target(self):
        api = self.api()
        registry = api.make_registry(self.frames())
        self.assertEqual(len(registry['experiments']), 128)
        self.assertEqual(sum(item['stage'] == 'main' for item in registry['experiments']), 96)
        self.assertEqual(len(registry['feature_pairs']), 80)
        self.assertEqual(len(registry['target_pairs']), 64)
        by_id = {item['experiment_id']: item for item in registry['experiments']}
        for pair in registry['feature_pairs']:
            a, b = (by_id[pair[side]] for side in ('experiment_a', 'experiment_b'))
            self.assertEqual(a['support_id'], b['support_id'])
            self.assertEqual(a['algorithm'], b['algorithm'])
            self.assertEqual(a['target_strategy'], b['target_strategy'])
        shuffled = {key: frame.sample(frac=1, random_state=3) for key, frame in self.frames().items()}
        self.assertEqual(registry, api.make_registry(shuffled))

    def test_labels_overlap_duplicates_and_identity_conflicts_refused(self):
        api = self.api()
        frames = self.frames()
        frames[('development', 'L0')]['P_total'] = 1.
        with self.assertRaisesRegex(ValueError, 'metadata'):
            api.make_registry(frames)
        frames = self.frames()
        frames[('confirmatory', 'L0')].loc[0, 'diag_model_id'] = 'dev-model-0'
        with self.assertRaisesRegex(ValueError, 'overlap'):
            api.make_registry(frames)
        frames = self.frames()
        frames[('development', 'L2')].loc[0, 'paper_row_id'] = 'different'
        with self.assertRaisesRegex(ValueError, 'identity'):
            api.make_registry(frames)


if __name__ == '__main__':
    unittest.main()
