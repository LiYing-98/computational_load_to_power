import importlib
import importlib.util
import unittest
from pathlib import Path
import tempfile
import hashlib


class CandidateBudgetTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.prepare_algorithms'), 'frozen algorithm preparation missing')
        return importlib.import_module('step8.scripts.prepare_algorithms')

    def test_all_engines_and_exact_nonbaseline_candidate_budget_required(self):
        module = self.api()
        pools = {name: ([{}] if name == 'DummyMean' else [{'x': i} for i in range(8)])
                 for name in ('DummyMean', 'Ridge', 'ElasticNet', 'RandomForest', 'ExtraTrees',
                              'HistGradientBoosting', 'XGBoost', 'CatBoost')}
        module.validate_candidate_pools(pools)
        for name in pools:
            bad = {key: list(value) for key, value in pools.items()}
            bad[name] = bad[name][:-1]
            with self.assertRaises(ValueError):
                module.validate_candidate_pools(bad)
        bad = dict(pools)
        bad.pop('CatBoost')
        with self.assertRaises(ValueError):
            module.validate_candidate_pools(bad)


class PrefitIntegrityTests(unittest.TestCase):
    def test_changed_contract_pool_or_code_is_refused(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.protocol'), 'prefit freeze verifier missing')
        module = importlib.import_module('step8.scripts.protocol')
        from step8.scripts.context import Context
        scratch = Path(__file__).resolve().parents[1] / '.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            repo = Path(temporary)
            work = repo / 'step8'
            work.mkdir()
            ctx = Context(repo, work)
            hashes = {}
            for name in ('contract.json', 'pool.json', 'code.py'):
                path = work / name
                path.write_bytes(b'alpha')
                hashes[name] = hashlib.sha256(b'alpha').hexdigest()
            module.verify_fingerprints(ctx, hashes)
            for name in hashes:
                (work / name).write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    module.verify_fingerprints(ctx, hashes)
                (work / name).write_bytes(b'alpha')
            with self.assertRaises(ValueError):
                module.verify_fingerprints(ctx, {'../step7/escape': hashes['code.py']})


if __name__ == '__main__':
    unittest.main()
