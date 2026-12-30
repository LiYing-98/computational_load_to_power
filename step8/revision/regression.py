"""Cross-level checks and original tests selected specifically to exclude training."""
import argparse
import io
from pathlib import Path
import unittest

import numpy as np
import pandas as pd

from .inventory import HERE, LEVELS, ROOT, read, save
from .predict import ReferencePower, load_input, unique_fields
from .validation import validate


def check(condition, reason):
    if not condition:
        raise AssertionError(reason)


def run(out):
    import json
    trace = []
    for pair in (('L0','L4'), ('L0A','L1'), ('L2','L3')):
        models = {level:ReferencePower(level) for level in pair}
        for level in pair * 2:
            model = models[level]
            frame = load_input(HERE/'examples'/f'{level}.json')
            actual = model.predict(frame).iloc[0].to_dict()
            expected = read(out/f'actual_{level}.json')
            check(actual['fit_id'] == expected['fit_id'] and actual['level'] == level, 'layer mismatch')
            for name in ('native','total_w'):
                np.testing.assert_allclose(actual[name], expected['cases']['new_combination'][name],
                                           rtol=1e-12,atol=1e-10)
            trace.append(actual)
    try:
        json.loads('{"x_hardware_num_gpus": 1, "x_hardware_num_gpus": 2}',object_pairs_hook=unique_fields)
    except ValueError as error:
        check('duplicate' in str(error),'wrong error')
    else:
        raise AssertionError('duplicate JSON field accepted')
    try:
        ReferencePower('auto')
    except ValueError:
        pass
    else:
        raise AssertionError('level must be explicit')
    coverage = {}
    specs = read(ROOT/'02_feature_engineering/feature_contract.json')['levels']
    for level in LEVELS:
        folder = ROOT/'01_data/04_model_inputs/development'/level
        dev = pd.read_parquet(folder/f'X_{level}.parquet', columns=specs[level]['columns'])
        validate(dev, specs[level])
        coverage[level] = len(dev)
    tests = [
        'step8.tests.test_metrics',
        'step8.tests.test_engine.EngineTests.test_metadata_cannot_be_a_predictor',
        'step8.tests.test_final_fit.FinalFitTests.test_final_registry_never_reuses_a_different_training_support',
        'step8.tests.test_confirmatory.ConfirmatoryTests.test_every_eligible_row_and_negative_prediction_retained',
        'step8.tests.test_inputs',
    ]
    suite = unittest.defaultTestLoader.loadTestsFromNames(tests)
    log = io.StringIO()
    result = unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
    (out/'original_tests.log').write_text(log.getvalue(),encoding='utf-8')
    check(result.wasSuccessful() and not result.skipped, log.getvalue())
    save(out/'regression.json',dict(status='PASS',alternating=trace,original_tests=result.testsRun,
                                   development_validation_only=coverage,duplicate_json_rejected=True,
                                   automatic_level_rejected=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    run(parser.parse_args().out)
