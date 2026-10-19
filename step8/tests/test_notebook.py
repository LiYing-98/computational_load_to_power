import importlib.util
from pathlib import Path
import tempfile
import unittest


class NotebookTests(unittest.TestCase):
    def test_missing_paper_evidence_stops_execution_without_creating_notebook(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.notebook'),'read-only notebook builder missing')
        from step8.scripts.notebook import build_notebook
        from step8.scripts.context import Context
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.runtime') as tmp:
            root=Path(tmp); (root/'step8').mkdir();ctx=Context(root,root/'step8')
            with self.assertRaisesRegex(ValueError,'paper'):
                build_notebook(ctx)
            self.assertFalse(ctx.output_path('notebooks/paper_pipeline_walkthrough.ipynb').exists())


if __name__=='__main__':
    unittest.main()
