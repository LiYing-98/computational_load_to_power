import importlib
import importlib.util
import unittest
import pandas as pd


class InputTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.levels'), 'typed level input builder missing')
        return importlib.import_module('step8.scripts.levels')

    def fixture(self):
        contract = {'levels': {'L0': {'columns': ['x_size'], 'numeric': ['x_size'], 'categorical': []}},
                    'features': [{'feature_name': 'x_size', 'canonical_unit': 'billion parameters', 'dtype': 'float64'}]}
        identity = pd.DataFrame({'paper_row_id': ['P0001', 'P0002'], 'run_key': ['a'*200, 'b'],
                                 'diag_model_id': ['m', 'm']})
        frame = identity.assign(x_size=[float('nan'), 14.])
        return contract, identity, frame

    def test_input_forbids_target_metadata_predictors_wrong_order_and_dtypes(self):
        module = self.api()
        contract, identity, frame = self.fixture()
        module.validate_input_frame(frame, contract, 'L0', identity)
        for bad in (frame.assign(P_total=1), frame.assign(x_protocol_task='gpqa'),
                    frame.assign(diag_parent_lineage='family'), frame.assign(x_size=['unknown', '14']),
                    frame[['run_key', 'paper_row_id', 'diag_model_id', 'x_size']]):
            with self.assertRaises(ValueError):
                module.validate_input_frame(bad, contract, 'L0', identity)

    def test_identity_loss_duplicate_and_cross_model_rejected(self):
        module = self.api()
        contract, identity, frame = self.fixture()
        for bad in (frame.iloc[:1], pd.concat([frame, frame.iloc[:1]]),
                    frame.assign(diag_model_id='other')):
            with self.assertRaises(ValueError):
                module.validate_input_frame(bad, contract, 'L0', identity)

    def test_unit_mismatch_manifest_rejected(self):
        module = self.api()
        contract, identity, frame = self.fixture()
        valid = {'feature_schema': {'x_size': {'canonical_unit': 'billion parameters', 'dtype': 'float64'}}}
        module.validate_input_manifest(valid, contract, 'L0')
        with self.assertRaises(ValueError):
            module.validate_input_manifest({'feature_schema': {'x_size': {'canonical_unit': 'parameters', 'dtype': 'float64'}}}, contract, 'L0')


if __name__ == '__main__':
    unittest.main()
