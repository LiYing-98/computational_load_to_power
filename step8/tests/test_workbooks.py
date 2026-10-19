import importlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
import pandas as pd

WORK = Path(__file__).resolve().parents[1]


class WorkbookTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.workbooks'), 'viewing workbook writer missing')
        return importlib.import_module('step8.scripts.workbooks')

    def test_workbook_roundtrip_typed_missing_zero_long_keys_and_literal_formula(self):
        writer = self.api()
        from step8.scripts.context import Context
        with tempfile.TemporaryDirectory(dir=WORK / '.runtime') as temporary:
            repo = Path(temporary)
            work = repo / 'step8'
            work.mkdir()
            frame = pd.DataFrame({'run_key': ['a' * 220, 'b'], 'numeric': [0., float('nan')],
                                  'boolean': [True, False], 'text': ['=literal', '中文']})
            ctx = Context(repo, work)
            result = writer.write_view_workbook(ctx, 'fixture.xlsx', {'data': frame}, render=False)
            self.assertEqual(result['cells_compared'], 12)  # 3rows including header *4columns
            writer.verify_workbook(ctx.output_path('fixture.xlsx'), {'data': frame})
            with self.assertRaises(ValueError):
                writer.verify_workbook(ctx.output_path('fixture.xlsx'), {'data': frame.assign(numeric=1.)})

    def test_rendered_export_artifacts_are_independently_verified(self):
        writer = self.api()
        from step8.scripts.context import Context
        with tempfile.TemporaryDirectory(dir=WORK / '.runtime') as temporary:
            repo = Path(temporary)
            work = repo / 'step8'
            work.mkdir()
            result = writer.write_view_workbook(Context(repo, work), 'rendered.xlsx',
                                                {'data': pd.DataFrame({'label': ['a'], 'value': [14.]})}, render=True)
            self.assertEqual(result['cells_compared'], 4)
            self.assertTrue(list((work / 'reports/workbook_previews').glob('*.png')))

    def test_failed_export_without_exact_receipt_cannot_be_accepted(self):
        writer = self.api()
        self.assertTrue(hasattr(writer, 'verify_export_completion'), 'verified native-fault boundary missing')
        import subprocess
        with tempfile.TemporaryDirectory(dir=WORK / '.runtime') as temporary:
            missing = Path(temporary) / 'missing.xlsx'
            frames = {'data': pd.DataFrame({'value': [1.]})}
            for code, stdout in [(3221226505, ''), (3221226505, '{"output":"wrong"}'), (1, '')]:
                result = subprocess.CompletedProcess([], code, stdout=stdout, stderr='')
                with self.assertRaises(RuntimeError):
                    writer.verify_export_completion(result, missing, frames)

    def test_preview_names_separate_dev_and_conf_and_do_not_mutate_workbook(self):
        writer = self.api()
        self.assertTrue(hasattr(writer, 'preview_existing'), 'scoped read-only preview missing')
        from step8.scripts.context import Context
        from step8.scripts.sources import sha256
        with tempfile.TemporaryDirectory(dir=WORK / '.runtime') as temporary:
            repo = Path(temporary)
            work = repo / 'step8'
            work.mkdir()
            ctx = Context(repo, work)
            paths = []
            for split in ('development', 'confirmatory'):
                relative = f'{split}/L0/X_L0.xlsx'
                writer.write_view_workbook(ctx, relative, {'X': pd.DataFrame({'value': [14.]})}, render=False)
                before = sha256(ctx.output_path(relative))
                previews = writer.preview_existing(ctx, relative, [{'sheet': 'X', 'range': 'A1:A2', 'tag': 'entry'}])
                self.assertEqual(sha256(ctx.output_path(relative)), before)
                paths.append(previews[0]['path'])
            self.assertNotEqual(paths[0], paths[1])


if __name__ == '__main__':
    unittest.main()
