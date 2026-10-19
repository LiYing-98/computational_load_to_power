import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from step8.scripts.context import Context
from step8.scripts.sources import sha256, write_json


class ViewingGateTests(unittest.TestCase):
    def test_manual_review_requires_every_source_bound_preview_and_unchanged_workbook(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.viewing_gate'), 'manual review gate missing')
        from step8.scripts.viewing_gate import record_review
        scratch = Path(__file__).resolve().parents[1] / '.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            root = Path(tmp); (root/'step8').mkdir()
            ctx = Context(root, root/'step8')
            book = ctx.output_path('views.xlsx'); book.write_bytes(b'synthetic workbook')
            png = ctx.output_path('preview.png'); png.write_bytes(b'synthetic preview')
            note = ctx.output_path('qa.md'); note.write_text('Actual manual review findings', encoding='utf-8')
            export = dict(status='ALL_CELLS_PASS_VISUAL_REVIEW_PENDING', all_cells_verified=True,
                          cells_compared=10, workbook_count=1,
                          workbooks=[dict(path='views.xlsx', sha256=sha256(book), cells_compared=10)],
                          previews=[dict(path='preview.png', sha256=sha256(png), source_workbook_sha256=sha256(book))])
            write_json(ctx.output_path('export.json'), export)
            with self.assertRaisesRegex(ValueError, 'coverage'):
                record_review(ctx, 'export.json', 'qa.md', [], 'review.json')
            result = record_review(ctx, 'export.json', 'qa.md', ['preview.png'], 'review.json')
            self.assertEqual(result['status'], 'PASS')
            self.assertTrue(result['visual_review_complete'])
            from step8.scripts import viewing_gate
            self.assertTrue(hasattr(viewing_gate,'verify_review'),'downstream visual hash revalidation missing')
            viewing_gate.verify_review(ctx,'review.json')
            book.write_bytes(b'corrupted workbook')
            with self.assertRaisesRegex(ValueError,'hash'):
                viewing_gate.verify_review(ctx,'review.json')
            with self.assertRaisesRegex(ValueError, 'hash'):
                record_review(ctx, 'export.json', 'qa.md', ['preview.png'], 'other.json')


if __name__ == '__main__':
    unittest.main()
