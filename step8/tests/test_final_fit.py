import importlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from step8.tests import test_development


class FinalFitTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.final_fit'), 'final fit missing')
        return importlib.import_module('step8.scripts.final_fit')

    def test_original_pool_three_group_folds_fit_and_exact_zero_fit_resume(self):
        api = self.api()
        from step8.scripts.context import Context
        scratch = Path(__file__).resolve().parents[1]/'.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            repo = Path(temporary)
            (repo/'step8').mkdir()
            ctx = Context(repo,repo/'step8')
            data,spec,definition = test_development.DevelopmentTests().fixture()
            definition = dict(definition,relative_dir='07_final_fit/synthetic_ridge')
            result = api.run_final_cell(ctx,definition,data,spec,[{'alpha':.1},{'alpha':1.}],{'code':'synthetic-final-v1'})
            self.assertEqual(result['new_fit_count'],7)
            self.assertTrue(ctx.output_path(definition['relative_dir']+'/full_fit/model_pipeline.joblib').exists())
            audited = api.audit_final_cell(ctx,definition,data,spec,[{'alpha':.1},{'alpha':1.}])
            self.assertEqual(audited['cv_fits'],6)
            self.assertEqual(audited['full_fits'],1)
            second = api.run_final_cell(ctx,definition,data,spec,[{'alpha':.1},{'alpha':1.}],{'code':'synthetic-final-v1'},verify_only=True)
            self.assertEqual(second['new_fit_count'],0)
            with self.assertRaises(ValueError):
                api.run_final_cell(ctx,definition,data,spec,[{'alpha':.1},{'alpha':1.}],{'code':'changed'})

    def test_final_registry_never_reuses_a_different_training_support(self):
        api = self.api()
        definitions = [dict(experiment_id='e1',level='L1',algorithm='Ridge',target_strategy='T-total',support_id='D_large'),
                       dict(experiment_id='e2',level='L1',algorithm='Ridge',target_strategy='T-total',support_id='D_small'),
                       dict(experiment_id='e3',level='L2',algorithm='Ridge',target_strategy='T-total',support_id='D_small')]
        registry = dict(experiments=definitions)
        candidates = [dict(level='L1',experiment_id='e1'),dict(level='L2',experiment_id='e3')]
        comparators = [dict(transition='L1_to_L2',experiment_a='e2',experiment_b='e3',development='D_small')]
        fits,bindings = api.make_final_definitions(registry,candidates,comparators)
        self.assertEqual(len(fits),3)
        mapping = {item['role']:item['fit_id'] for item in bindings}
        self.assertNotEqual(mapping['Candidate_L1'],mapping['L1_to_L2/A'])
        self.assertEqual(mapping['Candidate_L2'],mapping['L1_to_L2/B'])

    def test_native_final_serialization_for_xgboost_and_catboost(self):
        api=self.api()
        from step8.scripts.context import Context
        scratch=Path(__file__).resolve().parents[1]/'.runtime'
        for algorithm,parameters,suffix in [('XGBoost',dict(n_estimators=4,max_depth=2,learning_rate=.1),'json'),
                                            ('CatBoost',dict(iterations=4,depth=2,learning_rate=.1),'cbm')]:
            with self.subTest(algorithm=algorithm),tempfile.TemporaryDirectory(dir=scratch) as temporary:
                repo=Path(temporary)
                (repo/'step8').mkdir()
                ctx=Context(repo,repo/'step8')
                data,spec,definition=test_development.DevelopmentTests().fixture()
                definition=dict(definition,algorithm=algorithm,relative_dir='07_final_fit/synthetic_native')
                result=api.run_final_cell(ctx,definition,data,spec,[parameters],{'code':'synthetic-native-v1'})
                self.assertEqual(result['new_fit_count'],4)
                self.assertTrue(ctx.output_path(definition['relative_dir']+'/full_fit/model_native.'+suffix).exists())
                check=api.audit_final_cell(ctx,definition,data,spec,[parameters])
                self.assertEqual(check['status'],'PASS')


if __name__=='__main__':
    unittest.main()
