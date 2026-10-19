import importlib.util
import unittest
from pathlib import Path
import tempfile


class ValidationTests(unittest.TestCase):
    def test_fourteen_real_gates_tests_and_resolved_independent_review_all_required(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.validate'),'independent core gates missing')
        from step8.scripts.validate import core_status
        gates=[dict(gate=i,status='PASS') for i in range(1,15)]
        review=dict(status='PASS',independent_review_completed=True,unresolved_important=0,unresolved_critical=0)
        tests=dict(status='PASS',required_categories_covered=20)
        self.assertEqual(core_status(gates,review,tests),'PASS')
        self.assertNotEqual(core_status(gates[:-1],review,tests),'PASS')
        self.assertNotEqual(core_status(gates+[gates[-1]],review,tests),'PASS')
        self.assertNotEqual(core_status(gates,dict(review,unresolved_important=1),tests),'PASS')
        self.assertNotEqual(core_status(gates,{},tests),'PASS')
        self.assertNotEqual(core_status(gates,review,dict(tests,status='FAIL')),'PASS')
        self.assertNotEqual(core_status([dict(row,status='FAIL') if row['gate']==8 else row for row in gates],review,tests),'PASS')

    def test_independent_selection_reconstruction_checks_budget_ties_and_support(self):
        from step8.scripts import validate
        self.assertTrue(hasattr(validate,'independent_choice'),'independent lock reconstruction missing')
        from step8.tests import test_selection
        rows=test_selection.SelectionTests().fixture()
        self.assertEqual(validate.independent_choice(rows,'L0','D_fixed')['algorithm'],'CatBoost')
        winner=next(r for r in rows if r['algorithm']=='Ridge' and r['target_strategy']=='T-total')
        winner['mae_model_equal_w']=9.
        self.assertEqual(validate.independent_choice(rows,'L0','D_fixed')['algorithm'],'Ridge')
        for invalid in [rows[:-1],rows+[rows[-1]],[dict(r,support_id='other') for r in rows]]:
            with self.assertRaises(ValueError):
                validate.independent_choice(invalid,'L0','D_fixed')

    def test_missing_real_artifacts_cannot_be_promoted_to_core_pass(self):
        from step8.scripts import validate
        self.assertTrue(hasattr(validate,'validate_core'),'real gate driver missing')
        from step8.scripts.context import Context
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.runtime') as tmp:
            root=Path(tmp);(root/'step8').mkdir();ctx=Context(root,root/'step8')
            result=validate.validate_core(ctx)
            self.assertEqual(result['core_status'],'PENDING')
            self.assertEqual(len(result['gates']),14)
            self.assertTrue(any(g['status']=='FAIL' for g in result['gates']))


if __name__=='__main__':
    unittest.main()
