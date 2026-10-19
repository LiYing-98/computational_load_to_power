import importlib.util
import unittest
import pandas as pd
from pathlib import Path
import tempfile


class PaperSourceTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.paper_outputs'), 'paper lineage module missing')
        from step8.scripts import paper_outputs
        return paper_outputs

    def test_matched_table_uses_locked_algorithm_target_and_same_declared_support(self):
        api=self.api()
        lock=[dict(transition='L1_to_L2',algorithm='Ridge',target_strategy='T-total',development='Dsmall',confirmatory='Csmall')]
        dev=pd.DataFrame([dict(transition='L1_to_L2',algorithm='Ridge',target_strategy='T-total',development='Dsmall',confirmatory='Csmall',
                               n_rows=20,n_models=5,delta_mae_row_w=-2.,delta_mae_model_equal_w=-3.,row_ci_lower_w=-4.,row_ci_upper_w=1.,equal_ci_lower_w=-5.,equal_ci_upper_w=2.),
                              dict(transition='L1_to_L2',algorithm='ExtraTrees',target_strategy='G-perGPU',development='Dsmall',confirmatory='Csmall',
                               n_rows=20,n_models=5,delta_mae_row_w=-99.,delta_mae_model_equal_w=-90.,row_ci_lower_w=-100.,row_ci_upper_w=-80.,equal_ci_lower_w=-99.,equal_ci_upper_w=-70.)])
        conf=dev.iloc[:1].rename(columns={'development':'development_support','confirmatory':'confirmatory_support'}).copy()
        conf['delta_mae_row_w']=5.
        result=api.matched_table(dev,lock,conf)
        self.assertEqual(len(result),1)
        self.assertEqual(result.iloc[0].development_delta_mae_row_w,-2.)
        self.assertEqual(result.iloc[0].confirmatory_delta_mae_row_w,5.)
        conf['development_support']='Dwrong'
        with self.assertRaisesRegex(ValueError,'support'):
            api.matched_table(dev,lock,conf)

    def test_tradeoff_keeps_all_levels_and_never_selects_by_confirmatory_error(self):
        api=self.api()
        candidates=[dict(level='L0',algorithm='Ridge',target_strategy='T-total',mae_total_w=8.),
                    dict(level='L1',algorithm='ExtraTrees',target_strategy='G-perGPU',mae_total_w=7.)]
        conf=pd.DataFrame([dict(level='L0',n_rows=116,n_models=6,mae_total_w=100.,mae_model_equal_w=110.),
                           dict(level='L1',n_rows=34,n_models=2,mae_total_w=1.,mae_model_equal_w=2.)])
        contract=dict(levels={'L0':dict(columns=['a']), 'L1':dict(columns=['a','b'])})
        result=api.engineering_table(candidates,conf,contract)
        self.assertEqual(result.level.tolist(),['L0','L1'])
        self.assertEqual(result.feature_count.tolist(),[1,2])
        self.assertFalse(any('primary' in c.lower() or 'champion' in c.lower() for c in result.columns))
        self.assertIn('2',result.iloc[1].limitations)
        with self.assertRaisesRegex(ValueError,'coverage'):
            api.engineering_table(candidates,conf.iloc[:1],contract)

    def test_lineage_rejects_a_changed_figure_source_not_just_missing_figure(self):
        api=self.api()
        self.assertTrue(hasattr(api,'verify_lineage'),'paper source/hash gate missing')
        from step8.scripts.context import Context
        from step8.scripts.sources import sha256
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.runtime') as tmp:
            root=Path(tmp); (root/'step8').mkdir(); ctx=Context(root,root/'step8')
            source=ctx.output_path('figure_source.csv'); source.write_text('value\n1\n',encoding='utf-8')
            manifest=dict(inputs={'figure_source.csv':sha256(source)},outputs={})
            api.verify_lineage(ctx,manifest)
            source.write_text('value\n99\n',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'lineage'):
                api.verify_lineage(ctx,manifest)

    def test_paper_generation_refuses_before_fixed_evaluation_receipt(self):
        api=self.api()
        self.assertTrue(hasattr(api,'build_paper_data'),'paper data driver missing')
        from step8.scripts.context import Context
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.runtime') as tmp:
            root=Path(tmp); (root/'step8').mkdir(); ctx=Context(root,root/'step8')
            with self.assertRaisesRegex(ValueError,'evaluation'):
                api.build_paper_data(ctx)
            self.assertFalse(ctx.output_path('10_paper_outputs/paper_source_receipt.json').exists())

    def test_descriptive_lineage_uses_frozen_taxonomy_without_guess_or_predictor_mutation(self):
        api=self.api()
        self.assertTrue(hasattr(api,'add_descriptive_lineage'),'descriptive taxonomy join missing')
        frame=pd.DataFrame(dict(diag_model_family=['Qwen3','Llama-4']))
        taxonomy=dict(subfamily_to_parent_lineage={'Qwen3':'Qwen','Llama-4':'Llama'})
        result=api.add_descriptive_lineage(frame,taxonomy)
        self.assertEqual(result.diag_parent_lineage.tolist(),['Qwen','Llama'])
        self.assertEqual(frame.columns.tolist(),['diag_model_family'])
        with self.assertRaisesRegex(ValueError,'taxonomy'):
            api.add_descriptive_lineage(pd.DataFrame(dict(diag_model_family=['unknown'])),taxonomy)


if __name__=='__main__':
    unittest.main()
