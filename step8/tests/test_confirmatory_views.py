import importlib.util
from pathlib import Path
import tempfile
import unittest
import pandas as pd


class ConfirmatoryViewTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.confirmatory_views'),'Confirmatory viewing export missing')
        from step8.scripts import confirmatory_views
        return confirmatory_views

    def test_no_viewing_export_before_all_fixed_outcome_evaluation(self):
        api=self.api()
        from step8.scripts.context import Context
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.runtime') as tmp:
            root=Path(tmp); (root/'step8').mkdir();ctx=Context(root,root/'step8')
            with self.assertRaisesRegex(ValueError,'evaluation'):
                api.build_confirmatory_workbooks(ctx)

    def test_all_six_candidates_and_ten_comparators_preserve_prediction_identity(self):
        api=self.api()
        roles=['Candidate_'+l for l in ['L0','L0A','L1','L2','L3','L4']]
        roles += [str(i)+'/'+side for i in range(5) for side in ('A','B')]
        frames=[pd.DataFrame(dict(role=[role]*2,run_key=['a','b'],paper_row_id=['p1','p2'],model_id=['m1','m2'],y_pred_total=[-1.,2.])) for role in roles]
        result=api.concatenate_requests(frames,roles)
        self.assertEqual(len(result),32)
        self.assertEqual((result.y_pred_total<0).sum(),16)
        with self.assertRaisesRegex(ValueError,'coverage'):
            api.concatenate_requests(frames[:-1],roles)
        with self.assertRaisesRegex(ValueError,'duplicate'):
            api.concatenate_requests(frames+[frames[-1]],roles)


if __name__=='__main__':
    unittest.main()
