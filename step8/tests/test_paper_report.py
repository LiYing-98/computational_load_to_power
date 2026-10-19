import importlib.util
from pathlib import Path
import tempfile
import unittest


class PaperReportTests(unittest.TestCase):
    def test_no_report_or_pass_claim_without_canonical_paper_evidence(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.paper_report'),'paper narrative generator missing')
        from step8.scripts.paper_report import build_report
        from step8.scripts.context import Context
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.runtime') as tmp:
            root=Path(tmp);(root/'step8').mkdir();ctx=Context(root,root/'step8')
            with self.assertRaisesRegex(ValueError,'paper'):
                build_report(ctx)
            self.assertFalse(ctx.output_path('09_final_evaluation/final_research_report.md').exists())


if __name__=='__main__':
    unittest.main()
