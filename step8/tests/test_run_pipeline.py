import importlib
import importlib.util
import unittest
from pathlib import Path
import tempfile
import json


class DriverTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.run_pipeline'), 'main driver missing')
        return importlib.import_module('step8.scripts.run_pipeline')

    def test_stage_selection_and_worker_budget(self):
        module = self.api()
        parser = module.parser()
        args = parser.parse_args(['--stage', 'main', '--resume', '--verify-only'])
        self.assertTrue(args.verify_only)
        self.assertEqual(args.workers, 3)
        definitions = [dict(stage='main', algorithm='DummyMean', level='L0', target_strategy='T-total'),
                       dict(stage='matched', algorithm='Ridge', level='L1', target_strategy='G-perGPU')]
        self.assertEqual(len(module.select_definitions(definitions, 'main', False)), 1)
        self.assertEqual(len(module.select_definitions(definitions, 'main', True)), 1)
        with self.assertRaises(ValueError):
            module.validate_options(parser.parse_args(['--workers', '4']))
        with self.assertRaises(ValueError):
            module.validate_options(parser.parse_args(['--verify-only', '--baseline-smoke']))

    def test_progress_state_preserves_utf8_human_approval(self):
        module = self.api()
        from step8.scripts.context import Context
        scratch = Path(__file__).resolve().parents[1] / '.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            repo = Path(temporary)
            (repo / 'step8/reports').mkdir(parents=True)
            ctx = Context(repo, repo / 'step8')
            path = ctx.output_path('reports/pipeline_state.json')
            path.write_text(json.dumps({'approval_evidence': '人类已确认：按计划继续'}, ensure_ascii=False), encoding='utf-8')
            module._update_state(ctx, 'main', [], {'example'}, {}, 0)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['approval_evidence'], '人类已确认：按计划继续')


if __name__ == '__main__':
    unittest.main()
