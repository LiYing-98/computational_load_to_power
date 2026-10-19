import importlib
import importlib.util
import math
import unittest
import pandas as pd


class CanonicalFeatureTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.features'),
                             'canonical feature implementation missing')
        return importlib.import_module('step8.scripts.features')

    def test_billion_per_layer_14_over_40_is_point35(self):
        f = self.api()
        out = f.derive_static({'x_model_benchmark_total_params_billions': 14,
                               'x_model_benchmark_activated_params_billions': 7,
                               'x_model_num_layers': 40})
        self.assertAlmostEqual(out['x_p5_params_per_layer'], .35)
        self.assertAlmostEqual(out['x_p5_active_params_per_layer'], .175)

    def test_missing_config_is_unknown_not_absent(self):
        state = self.api().mechanism_state({}, 'sliding_window')
        self.assertEqual(state['state'], 'unknown')
        self.assertIsNone(state['value'])

    def test_explicit_disabled_window_is_na_with_evidence(self):
        state = self.api().mechanism_state({'use_sliding_window': False,
                                           'sliding_window': 32768}, 'sliding_window')
        self.assertEqual(state['state'], 'structural_na')
        self.assertEqual(state['value'], 0)
        self.assertIn('use_sliding_window', state['evidence'])

    def test_attention_variant_alone_cannot_set_shared_expert_absent(self):
        state = self.api().mechanism_state({'attention_variant': 'gqa'}, 'shared_expert')
        self.assertEqual(state['state'], 'unknown')
        explicit = self.api().mechanism_state({'n_shared_experts': 0}, 'shared_expert')
        self.assertEqual(explicit['value'], 0)
        self.assertEqual(explicit['state'], 'structural_na')

    def test_missing_llama_not_fabricated(self):
        out = self.api().derive_static({'diag_model_id': 'meta-llama/unknown',
                                       'prov_config_status': 'restricted'})
        for key in ['x_p5_params_per_layer', 'x_p5_gqa_ratio',
                    'x_p5_transformer_composition_applicable', 'x_p5_dense_layer_fraction']:
            self.assertTrue(math.isnan(out[key]), key)

    def test_mla_hybrid_no_gqa_proxy(self):
        f = self.api()
        for variant in ('mla', 'hybrid'):
            row = {'x_model_attention_variant': variant, 'x_model_num_attention_heads': 32,
                   'x_model_num_key_value_heads': 8, 'x_model_num_layers': 4,
                   'x_model_model_type': 'deepseek_v3' if variant == 'mla' else 'nemotron_h'}
            static = f.derive_static(row)
            self.assertEqual(static['x_p5_gqa_ratio_applicable'], 0)
            self.assertEqual(static['x_p5_gqa_ratio'], 0)
            out = f.compact_physics(row, kv_bytes=2, shared_absence_proven=True)
            self.assertTrue(all(math.isnan(v) for v in out.values()))

    def test_compact_physics_hand_computation_and_unknown_kv(self):
        f = self.api()
        row = dict(x_model_attention_variant='gqa', x_model_num_layers=2,
                   x_model_hidden_size=4, x_model_num_attention_heads=2,
                   x_model_num_key_value_heads=1, x_model_head_dim=2,
                   x_model_intermediate_size=8, x_model_dense_layer_count=2,
                   x_model_moe_layer_count=0, x_model_mlp_structure='gated',
                   x_workload_benchmark_input_tokens_mean=3,
                   x_workload_benchmark_input_tokens_second_moment=10,
                   x_workload_benchmark_input_tokens_p95=5,
                   x_workload_benchmark_input_tokens_max=6)
        out = f.compact_physics(row, kv_bytes=2, shared_absence_proven=True)
        self.assertEqual(out['x_p5_prefill_projection_flop_per_request'], 576)
        self.assertEqual(out['x_p5_prefill_attention_flop_per_request'], 320)
        self.assertEqual(out['x_p5_prefill_mlp_flop_per_request'], 1152)
        self.assertEqual(out['x_p5_kv_mean_request_bytes'], 48)
        self.assertEqual(out['x_p5_kv_p95_request_bytes'], 80)
        self.assertEqual(out['x_p5_decode_one_token_flop_mean_context'], 704)
        unknown = f.compact_physics(row, kv_bytes=None, shared_absence_proven=True)
        self.assertTrue(all(math.isnan(v) for v in unknown.values()))

    def test_unknown_shared_in_moe_cannot_get_complete_proxy(self):
        f = self.api()
        row = dict(x_model_attention_variant='gqa', x_model_num_layers=2,
                   x_model_hidden_size=4, x_model_num_attention_heads=2,
                   x_model_num_key_value_heads=1, x_model_head_dim=2,
                   x_model_intermediate_size=8, x_model_dense_layer_count=0,
                   x_model_moe_layer_count=2, x_model_moe_intermediate_size=4,
                   x_model_active_expert_count=2, x_model_mlp_structure='gated',
                   x_workload_benchmark_input_tokens_mean=3,
                   x_workload_benchmark_input_tokens_second_moment=10,
                   x_workload_benchmark_input_tokens_p95=5,
                   x_workload_benchmark_input_tokens_max=6)
        self.assertTrue(all(math.isnan(v) for v in f.compact_physics(
            row, kv_bytes=2, shared_absence_proven=False).values()))

    def test_many_to_one_join_cannot_duplicate_or_lose_runs(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.master'), 'master builder missing')
        master = importlib.import_module('step8.scripts.master')
        left = pd.DataFrame({'run_key': ['a', 'b'], 'diag_model_id': ['m', 'm']})
        right = pd.DataFrame({'diag_model_id': ['m'], 'layers': [40]})
        out = master.checked_join(left, right, 'diag_model_id')
        self.assertEqual(out.layers.tolist(), [40, 40])
        with self.assertRaises(ValueError):
            master.checked_join(left, pd.concat([right, right]), 'diag_model_id')
        with self.assertRaises(ValueError):
            master.checked_join(left, right.assign(diag_model_id='unknown'), 'diag_model_id')

    def test_kv_dtype_never_comes_from_weight_precision(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.master'), 'master builder missing')
        master = importlib.import_module('step8.scripts.master')
        self.assertIsNone(master.resolve_kv_bytes({'dtype': 'auto'}, {}))
        self.assertIsNone(master.resolve_kv_bytes({'dtype': 'auto'}, {'weight_precision': 'fp8'}))
        self.assertEqual(master.resolve_kv_bytes({'dtype': 'bfloat16'}, {}), 2)
        self.assertEqual(master.resolve_kv_bytes({'dtype': 'auto'}, {'torch_dtype': 'bfloat16'}), 2)
        self.assertEqual(master.resolve_kv_bytes({'dtype': 'bfloat16', 'kv-cache-dtype': 'fp8'}, {}), 1)

    def test_deployment_dtype_parser_is_narrow_and_rejects_ambiguity(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.master'))
        master = importlib.import_module('step8.scripts.master')
        self.assertEqual(master.parse_deployment_dtype(
            'dtype: "bfloat16" # comment\ncompilation-config: complex\nkv-cache-dtype: auto\n'),
            {'dtype': 'bfloat16', 'kv-cache-dtype': 'auto'})
        with self.assertRaises(ValueError):
            master.parse_deployment_dtype('dtype: auto\ndtype: bfloat16\n')
        with self.assertRaises(ValueError):
            master.parse_deployment_dtype('dtype: {dynamic: true}\n')

    def test_contract_and_exante_whitelist_reject_target_and_metadata(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.contract'), 'contract implementation missing')
        contract = importlib.import_module('step8.scripts.contract')
        specification = {'levels': {'L0': {'columns': ['x_size'], 'numeric': ['x_size'], 'categorical': []}},
                         'features': [{'feature_name': 'x_size', 'dtype': 'float64'}]}
        contract.validate_predictors(['x_size'], specification, 'L0')
        for key in ('P_total', 'y_gpu_avg_power_watts', 'diag_model_id', 'diag_parent_lineage',
                    'x_protocol_task', 'diag_result_avg_batch_size'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                contract.validate_predictors(['x_size', key], specification, 'L0')
        with self.assertRaises(ValueError):
            contract.validate_predictors(['x_size', 'x_size'], specification, 'L0')

    def test_supplementary_level_cannot_overwrite_core_same_prefix(self):
        contract = importlib.import_module('step8.scripts.contract')
        self.assertTrue(hasattr(contract, 'main_hierarchy'), 'explicit core selector missing')
        levels = {}
        for key in ('L0-Basic', 'L0A-ActiveAware', 'L1-Deployment', 'L2-StaticCore',
                    'L3-Workload', 'L4-CompactPhysics'):
            levels[key] = {'columns': ['x_size'], 'numeric': ['x_size'],
                           'categorical': [], 'sensitivity_only': False}
        levels['L1-TaskSensitivity'] = {'columns': ['x_protocol_task'], 'numeric': [],
                                       'categorical': ['x_protocol_task'], 'sensitivity_only': True}
        result = contract.main_hierarchy({'levels': levels})
        self.assertEqual(result['L1']['columns'], ['x_size'])
        self.assertEqual(set(result), {'L0', 'L0A', 'L1', 'L2', 'L3', 'L4'})


if __name__ == '__main__':
    unittest.main()
