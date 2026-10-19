from pathlib import Path
import tempfile
import unittest
from step8.scripts.context import Context


class SupplementaryNotebookTests(unittest.TestCase):
    def test_notebook_requires_real_verified_supplementary_outputs(self):
        from step8.scripts.supplementary_notebook import build
        work=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=work/'.runtime') as tmp:
            root=Path(tmp);ctx=Context(root,root/'step8')
            with self.assertRaises(ValueError):build(ctx)
            self.assertFalse(ctx.output_path('11_supplementary/notebooks').exists())


if __name__=='__main__':unittest.main()
