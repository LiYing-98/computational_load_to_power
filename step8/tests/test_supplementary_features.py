import unittest
import numpy as np
import pandas as pd


class SupplementaryFeatureTests(unittest.TestCase):
    def test_raw_text_proxy_excludes_completion_and_counts_utf8(self):
        from step8.scripts.supplementary_features import text_statistics
        rows=[dict(prompt=['a','中'],completion='SHOULD NOT COUNT'),dict(prompt=['abc'],completion='x')]
        stats=text_statistics('lm-arena-chat',rows)
        self.assertEqual(stats['x_supp_characters_mean'],2.5)
        self.assertEqual(stats['x_supp_utf8_bytes_mean'],3.5)
        self.assertEqual(text_statistics('sourcegraph-fim',[dict(prefix='ab',suffix='中',completion='z')])['x_supp_characters_mean'],3.)
        with self.assertRaises(ValueError):text_statistics('lm-arena-chat',[dict(prompt=[123])])

    def test_gpqa_text_lengths_are_choice_order_invariant_and_never_use_completion(self):
        from step8.scripts.supplementary_features import gpqa_prompt,text_statistics
        a=gpqa_prompt('Question',['a','bb','中','dddd'])
        b=gpqa_prompt('Question',['dddd','中','bb','a'])
        self.assertEqual(len(a),len(b));self.assertEqual(len(a.encode()),len(b.encode()))
        self.assertEqual(text_statistics('gpqa',[dict(prompt=a,completion='no')]),text_statistics('gpqa',[dict(prompt=b,completion='longignored')]))

    def test_effective_stats_are_per_request_not_extensive_repeats(self):
        from step8.scripts.supplementary_features import length_statistics
        values=length_statistics([2,4,6],'x_supp_effective_')
        self.assertEqual(values['x_supp_effective_mean'],4.)
        self.assertAlmostEqual(values['x_supp_effective_second_moment'],56/3)
        self.assertNotIn('request_count',values)
        with self.assertRaises(ValueError):length_statistics([2,-1],'x_supp_effective_')

    def test_extended_unknown_is_not_absence_and_explicit_disabled_window_is_structural_na(self):
        from step8.scripts.supplementary_features import extended_static
        unknown=extended_static({},{});self.assertTrue(np.isnan(unknown['x_supp_window_value']))
        disabled=extended_static({'use_sliding_window':False,'sliding_window':4096},{})
        self.assertEqual(disabled['x_supp_window_value'],0.)
        self.assertEqual(disabled['x_supp_window_state'],'structural_na')
        self.assertEqual(unknown['x_supp_shared_state'],'unknown')

    def test_old_b5_style_proxy_has_hand_calculated_units_and_no_measured_time(self):
        from step8.scripts.supplementary_features import old_physics
        row=dict(x_p5_prefill_projection_flop_per_request=1e12,x_p5_prefill_attention_flop_per_request=1e12,
                 x_p5_prefill_mlp_flop_per_request=2e12,x_hardware_precision_matched_peak_compute_tflops=2.,
                 x_p5_model_parallel_gpus_per_replica=2.,x_p5_weight_bytes_per_model_parallel_gpu=8e9,
                 x_p5_kv_mean_request_bytes=4e9,x_hardware_hbm_bandwidth_gbps=10.,x_hardware_hbm_capacity_gb=20.)
        result=old_physics(row)
        self.assertEqual(result['x_supp_old_compute_time_proxy_s'],1.)
        self.assertEqual(result['x_supp_old_memory_time_proxy_s'],1.)
        self.assertEqual(result['x_supp_old_weight_capacity_ratio'],.4)
        self.assertEqual(result['x_supp_old_kv_capacity_ratio_mean'],.1)
        self.assertEqual(result['x_supp_old_compute_to_memory_pressure_ratio'],1.)

    def test_stress_splits_are_development_only_group_disjoint_and_fixed_not_tuned(self):
        from step8.scripts.supplementary_features import stress_splits
        frame=pd.DataFrame(dict(diag_model_id=['a','a','b','c','d'],diag_parent_lineage=['p','p','p','q','r'],
                                diag_architecture_class=['Dense','Dense','Dense','MoE','MoE'],x_protocol_task=['chat']*5,
                                run_key=list('12345'),split=['development']*5))
        cases=stress_splits(frame)
        self.assertTrue(cases)
        for case in cases:
            train=frame.loc[frame.run_key.isin(case['train_keys'])];test=frame.loc[frame.run_key.isin(case['test_keys'])]
            self.assertFalse(set(train.diag_model_id)&set(test.diag_model_id))
            self.assertTrue(case['fixed_full_development_hyperparameters'])
        with self.assertRaises(ValueError):stress_splits(frame.assign(split='confirmatory'))


if __name__=='__main__':unittest.main()
