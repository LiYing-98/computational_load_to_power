import json
from pathlib import Path
import tempfile
import unittest
import pandas as pd
from step8.scripts.context import Context


WORK=Path(__file__).resolve().parents[1]


def fixture():
    return pd.DataFrame(dict(paper_row_id=[f'S{i}' for i in range(20)],run_key=[f'synthetic/{i}' for i in range(20)],
        diag_model_id=[f'synthetic-model-{i//2}' for i in range(20)],x_num=[float(i) for i in range(20)],
        x_hardware_num_gpus=[1.,2.]*10,x_category=['a','b']*10,P_total=[100.+i for i in range(20)]))


class SupplementaryRunnerTests(unittest.TestCase):
    def test_object_identity_is_explicit_string_before_parquet_and_repeated_prepare(self):
        from step8.scripts.run_supplementary import canonical_training_frame,_save_frame
        spec=dict(columns=['x_num','x_hardware_num_gpus','x_category'],numeric=['x_num','x_hardware_num_gpus'],categorical=['x_category'])
        original=fixture()
        original[['paper_row_id','run_key','diag_model_id']]=original[['paper_row_id','run_key','diag_model_id']].astype(object)
        frame=canonical_training_frame(original,spec)
        with tempfile.TemporaryDirectory(dir=WORK/'.runtime') as tmp:
            path=Path(tmp)/'rows.parquet';_save_frame(path,frame);_save_frame(path,canonical_training_frame(original,spec))
            saved=pd.read_parquet(path)
            self.assertTrue(all(str(saved[n].dtype)=='string' for n in ('paper_row_id','run_key','diag_model_id','x_category')))
            pd.testing.assert_series_equal(saved.P_total,original.P_total)

    def test_runner_refuses_before_core_pass_without_any_case_output(self):
        from step8.scripts.run_supplementary import run
        with tempfile.TemporaryDirectory(dir=WORK/'.runtime') as tmp:
            root=Path(tmp);ctx=Context(root,root/'step8')
            with self.assertRaises(ValueError):run(ctx)
            self.assertFalse(ctx.output_path('11_supplementary').exists())

    def test_nested_supplementary_uses_real_engine_and_exact_zero_fit_resume(self):
        from step8.scripts.run_supplementary import nested_fit
        with tempfile.TemporaryDirectory(dir=WORK/'.runtime') as tmp:
            root=Path(tmp);ctx=Context(root,root/'step8')
            definition=dict(experiment_id='synthetic_supp',relative_dir='11_supplementary/synthetic/A',level='SUPP_A',
                            algorithm='Ridge',target_strategy='G-perGPU',support_id='synthetic20',synthetic=True)
            spec=dict(columns=['x_num','x_hardware_num_gpus','x_category'],numeric=['x_num','x_hardware_num_gpus'],categorical=['x_category'])
            first=nested_fit(ctx,definition,fixture(),spec,[dict(alpha=.1),dict(alpha=1.)],dict(synthetic='test'))
            second=nested_fit(ctx,definition,fixture(),spec,[dict(alpha=.1),dict(alpha=1.)],dict(synthetic='test'))
            self.assertEqual(first['new_fit_count'],35);self.assertEqual(second['new_fit_count'],0)
            with self.assertRaises(ValueError):
                nested_fit(ctx,dict(definition,relative_dir='05_development/evil'),fixture(),spec,[dict(alpha=1.)],{})

    def test_stress_is_one_fixed_fit_then_cached_and_rejects_model_overlap(self):
        from step8.scripts.run_supplementary import stress_fit
        with tempfile.TemporaryDirectory(dir=WORK/'.runtime') as tmp:
            root=Path(tmp);ctx=Context(root,root/'step8');data=fixture()
            definition=dict(experiment_id='synthetic_stress',relative_dir='11_supplementary/stress/synthetic',level='L1',
                            algorithm='Ridge',target_strategy='G-perGPU')
            spec=dict(columns=['x_num','x_hardware_num_gpus','x_category'],numeric=['x_num','x_hardware_num_gpus'],categorical=['x_category'])
            first=stress_fit(ctx,definition,data.iloc[4:],data.iloc[:4],spec,dict(alpha=1.),dict(synthetic='test'))
            second=stress_fit(ctx,definition,data.iloc[4:],data.iloc[:4],spec,dict(alpha=1.),dict(synthetic='test'))
            self.assertEqual(first['new_fit_count'],1);self.assertEqual(second['new_fit_count'],0)
            with self.assertRaisesRegex(ValueError,'overlap'):
                stress_fit(ctx,definition,data.iloc[3:],data.iloc[:4],spec,dict(alpha=1.),{})


if __name__=='__main__':unittest.main()
