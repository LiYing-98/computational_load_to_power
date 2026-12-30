"""Predeclared failure cases. All assertions are mandatory, including in subprocesses."""
import json
import math
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
import shutil

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
EXPECT = json.loads((HERE/'expectations.json').read_bytes())
C = 'x_deployment_max_num_seqs'
N = 'x_hardware_num_gpus'


def require(ok, reason):
    if not ok:
        raise AssertionError(reason)


def negatives(level, x):
    import raw_ratio_v2 as api
    log = {}

    def reject(name, fn, part=None):
        try:
            fn()
        except (ValueError, OSError, RuntimeError) as e:
            require(str(e) and (part is None or part in str(e)), (name, str(e)))
            log[name] = str(e)
            return
        raise AssertionError('silently accepted '+name)

    for i, v in enumerate([-1e-20, math.nextafter(1, 2), True, np.bool_(False), None,
                           '0.4', float('inf'), float('nan'), [], 1+0j, -math.inf]):
        reject('invalid rho '+repr(v), lambda: api.predict(level, v, x))
    for v in (Decimal('1e-700'), Decimal('0.99999999999999999999'), Fraction(1, 10**400)):
        reject('precision '+str(v), lambda: api.predict(level, v, x), 'precision')
    for v in ('0.999999999999999999999', '1e-999', '1.0000000000000000000001', '-1e-999'):
        reject('json '+v, lambda: api.request('{"level":"B0","rho_request":'+v+'}'))
    reject('duplicate key', lambda: api.request('{"level":"B0","rho_request":0,"rho_request":1}'), 'duplicate')
    for v in ('B6', 'b1', 2, True, None, ['B3']):
        reject('level '+repr(v), lambda: api.predict(v, 0, x))
    for col in ['k_power', 'P_ref_total_W', 'Q_ref', 'eligible_B5', 'paper_row_id', 'rho_request', 'gpu_utilization']:
        reject('leak '+col, lambda: api.predict(level, .1, {**x, col: 1}))
    reject('empty batch', lambda: api.predict_many(level, [], x))
    reject('duplicate', lambda: api.predict(level, 0, pd.Series([1, 2], index=[C, C])), 'duplicate')
    for col in x:
        reject('omitted '+col, lambda: api.predict(level, .2, {c:v for c,v in x.items() if c != col}))
    for col in (C, N):
        if col in x:
            for v in (-1, 0, .5, False, '8', np.nan, np.inf, None, Decimal('2.000000000000000000001')):
                reject(col+'='+repr(v), lambda: api.predict(level, .1, {**x,col:v}))
    for col, v in {'x_hardware_gpu_model': 1, 'diag_architecture_class': ' ',
                   'x_model_benchmark_activated_params_billions': 1e7,
                   'x_hardware_precision_matched_peak_compute_tflops': True,
                   'x_p5_weight_bytes_total': 7, 'x_hardware_aggregate_rated_power_w': 3,
                   'x_p5_max_num_seqs_per_gpu': .12345, 'x_p5_active_param_ratio': .12345,
                   'x_deployment_data_parallel': 99, 'x_model_dense_layer_count': -1,
                   'x_p5_dense_layer_fraction': .12345, 'x_p5_gqa_ratio_applicable': 3,
                   'x_p5_ffn_expansion_ratio': .12345, 'x_workload_benchmark_input_tokens_cv': .12345,
                   'x_workload_benchmark_input_tokens_p90': 1e7}.items():
        if col in x:
            reject('inconsistent '+col, lambda: api.predict(level, .1, {**x,col:v}))

    if level == 'B5':
        for path in sorted((HERE/'evidence/issues').glob('*_before.json')):
            for item in json.loads(path.read_bytes())['cases']:
                reject('regression '+item['case']+' '+item['changed'],
                       lambda: api.predict(level, **item['input']), item['changed'])
    # Verified, previously warmed cache must never hide a missing, replaced or corrupt file.
    ident = api.predict(level, .4, x)
    file = ident['support']+'__'+ident['candidate_id']+'.joblib'
    art = BASE/'03_modeling/artifacts'
    with TemporaryDirectory(dir=HERE) as temp, patch.object(api, 'ARTIFACTS', Path(temp)):
        p = Path(temp)/file
        reject('missing', lambda: api.predict(level, .4, x), file)
        raw = (art/file).read_bytes()
        p.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        reject('bit flip', lambda: api.predict(level, .4, x), 'sha256')
        other = {'B0':'L3_reference__B0_constant', 'B1':'L3_reference__B1_extra_trees',
                 'B4':'L3_reference__B4_extra_trees'}.get(level, 'full__B1_ridge')
        shutil.copyfile(art/(other+'.joblib'), p)
        reject('wrong artifact '+other, lambda: api.predict(level, .4, x), 'sha256')
        p.write_bytes(raw)
        require(api.predict(level, .4, x) == ident, 'restore exact bytes')
    # Structural validation also detects a mismatch after deserialization.
    model, identity = api._binding(level)
    reject('wrong internal candidate', lambda: api._structure(dict(model, candidate='bad'), identity))
    reject('wrong internal spec', lambda: api._structure(dict(model, spec={}), identity))
    reject('invalid estimator', lambda: api._structure(dict(model, regressor=object()), identity))
    for v in (np.inf, np.nan, -np.inf, -0.2, 0.0):
        with patch.object(api._methods(), 'predict', return_value=np.array([v])):
            if not math.isfinite(v):
                reject('nonfinite output '+str(v), lambda: api.predict(level,.1,x), 'nonfinite')
            else:
                out = api.predict(level, .1, x)
                require(out['prediction_available'] and out['k']==v and out['physical_warning'], out)
                log['injected alert '+str(v)] = out
    return log
