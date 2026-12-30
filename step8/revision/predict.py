"""Reference power for one explicitly requested Step8 level. No identity or historical tables."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from step8.scripts.engine import _backend_packages
from step8.scripts.metrics import restore_total
from .validation import check, validate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PINS = json.loads((HERE / 'pins.json').read_bytes())
CONTRACT_SHA = 'a8dfe71a3990ff07744f13a43042224ee13b20ff1525a60f34c9ffadc14f6624'
REGISTRY_SHA = '08bef07832525fd28b072eaeeba16e547db1a757eed10659f428d7d47311c303'


def verified(path, expected):
    payload = path.read_bytes()
    actual = sha256(payload).hexdigest()
    check(expected == actual, f'SHA-256 mismatch: {path}, expected {expected}, got {actual}')
    return payload


class ReferencePower:
    def __init__(self, level):
        check(level in PINS, 'specify L0, L0A, L1, L2, L3 or L4')
        self.level = level
        self.role = 'Candidate_' + level
        self.fit_id = PINS[level]['fit_id']
        registry = json.loads(verified(ROOT/'07_final_fit/final_fit_registry.json', REGISTRY_SHA))
        binding, = [b for b in registry['bindings'] if b['role'] == self.role]
        fit, = [f for f in registry['fits'] if f['fit_id'] == binding['fit_id']]
        check(fit['fit_id'] == self.fit_id and fit['level'] == level, 'level/fit mismatch')
        self.target = fit['target_strategy']
        self.spec = registry['feature_specs'][level]
        contract = json.loads(verified(ROOT/'02_feature_engineering/feature_contract.json', CONTRACT_SHA))
        check(self.spec == contract['levels'][level], 'input contract mismatch')
        folder = ROOT / fit['relative_dir'] / 'full_fit'
        self.model_path = folder / 'model_pipeline.joblib'
        expected = PINS[level]['sha256']
        receipt = json.loads((folder/'completion_receipt.json').read_bytes())
        check(receipt['files'][self.model_path.name] == expected, 'wrong full-fit fingerprint')
        payload = verified(self.model_path, expected)
        _backend_packages()
        self.pipeline = joblib.load(io.BytesIO(payload))
        check(self.pipeline.named_steps['select'].columns == self.spec['columns'], 'model columns mismatch')

    def predict(self, frame):
        """One output row per input row, preserving order. No clipping or fallback."""
        validate(frame, self.spec)
        with threadpool_limits(limits=1):
            native = np.asarray(self.pipeline.predict(frame), dtype=float)
        counts = frame['x_hardware_num_gpus'].to_numpy(dtype=float)
        total = restore_total(native, counts, self.target)
        check(np.isfinite(native).all() and np.isfinite(total).all(), 'nonfinite model output')
        return pd.DataFrame(dict(level=self.level, fit_id=self.fit_id, target=self.target,
                                 native=native, total_w=total, physically_positive=total > 0),
                            index=frame.index)


def unique_fields(pairs):
    fields = dict(pairs)
    check(len(fields) == len(pairs), 'duplicate JSON field')
    return fields


def load_input(path):
    row = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique_fields,
                     parse_constant=reject_constant)
    check(isinstance(row, dict), 'expected one feature object')
    return pd.DataFrame([row])


def reject_constant(token):
    raise ValueError(f'invalid JSON number {token}, use null for permitted missing values')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--level', required=True, choices=PINS)
    parser.add_argument('--input', required=True, type=Path)
    args = parser.parse_args()
    result = ReferencePower(args.level).predict(load_input(args.input))
    print(json.dumps(result.to_dict('records')[0], allow_nan=False))


if __name__ == '__main__':
    main()
