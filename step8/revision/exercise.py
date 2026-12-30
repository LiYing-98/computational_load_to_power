"""Exercise a single level in a fresh process; isolate new calls before reading any historical X."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from .cases import cases, faults
from .inventory import HERE, ROOT, LEVELS, read, save


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def vector_hash(vector):
    return sha256(np.asarray(vector, dtype='<f8').tobytes(order='C')).hexdigest()


class Audit:
    """Allow only frozen runtime metadata and weights inside Step8 during inference."""
    def __init__(self):
        self.active = False
        self.log = dict(model_files=[],pipeline_predict_calls=0,regressor_predict_calls=0,
                        denied_reads=[],runtime_reads=[],fit_calls=[],invocations=[])
        sys.addaudithook(self.record_open)

    def record_open(self, event, args):
        if not self.active or event != 'open' or not isinstance(args[0], (str,bytes)):
            return
        path = Path(os.path.abspath(os.fsdecode(args[0])))
        if path.suffix.lower() in ('.py', '.pyc', '.pyd', '.dll'):
            return
        if not path.is_relative_to(ROOT):
            return
        name = path.relative_to(ROOT).as_posix()
        if name in ('revision/pins.json','02_feature_engineering/feature_contract.json',
                    '07_final_fit/final_fit_registry.json') or (
                name.startswith('07_final_fit/unique_fits/') and path.parent.name == 'full_fit'
                and path.name in ('completion_receipt.json','model_pipeline.joblib')):
            self.log['runtime_reads'].append(name)
            if path.name == 'model_pipeline.joblib':
                self.log['model_files'].append(str(path))
            return
        self.deny(name)

    def deny(self, *args, **kwargs):
        self.log['denied_reads'].append(str(args[0])[:200] if args else 'data reader')
        raise PermissionError('isolated prediction tried to read historical data')

    def profile(self, frame, event, arg):
        if event == 'call' and frame.f_code.co_name in ('fit','fit_transform','partial_fit','fit_predict'):
            self.log['fit_calls'].append(frame.f_code.co_filename)
            raise AssertionError('fit during inference')

    @contextmanager
    def isolated(self):
        self.active = True
        sys.setprofile(self.profile)
        try:
            with patch.object(pd, 'read_parquet', self.deny), patch.object(pq, 'read_table', self.deny):
                yield
        finally:
            sys.setprofile(None)
            self.active = False

    @contextmanager
    def observe(self, model):
        pipeline = model.pipeline
        backend = pipeline.named_steps['regressor']
        direct = pipeline.predict
        regress = backend.predict

        def traced_predict(frame, *args, **kwargs):
            self.log['pipeline_predict_calls'] += 1
            return direct(frame, *args, **kwargs)

        def traced_backend(matrix, *args, **kwargs):
            self.log['regressor_predict_calls'] += 1
            self.log['invocations'].append(dict(name=self.case, rows=len(matrix), width=matrix.shape[1],
                                                 vectors=[vector_hash(x) for x in matrix]))
            return regress(matrix, *args, **kwargs)

        with patch.object(pipeline,'predict',traced_predict), patch.object(backend,'predict',traced_backend):
            yield


def exercise_positive(model, audit, valid):
    answers = {}
    for name, features in valid.items():
        frame = pd.DataFrame([features])
        original = frame.copy(deep=True)
        audit.case = name
        previous = len(audit.log['invocations'])
        item = model.predict(frame).iloc[0].to_dict()
        pd.testing.assert_frame_equal(frame, original)
        require(len(audit.log['invocations']) == previous + 1, 'missing regressor call')
        item['transformed_sha256'] = audit.log['invocations'][-1]['vectors'][0]
        expected = item['native'] * (1 if model.level == 'L3' else features['x_hardware_num_gpus'])
        require(expected == item['total_w'], 'wrong GPU multiplier')
        require(item['physically_positive'] == (expected > 0), 'physical status')
        answers[name] = item
    audit.case = 'batch_and_repeat'
    names = list(valid) + ['new_combination']
    mixed = pd.DataFrame([valid[name] for name in names])
    result = model.predict(mixed)
    for key in ('native','total_w'):
        np.testing.assert_allclose(result[key], [answers[name][key] for name in names], rtol=1e-12, atol=1e-10)
    require(audit.log['invocations'][-1]['vectors'] == [answers[n]['transformed_sha256'] for n in names],
            'batch transformation mismatch')
    require(answers['new_combination'] == answers['reversed_columns'], 'column order changed output')
    return answers


def exercise_negative(model, base, audit, reproducers):
    failures = {}
    original = pd.DataFrame([base])
    before = audit.log['regressor_predict_calls']

    def reject(name, frame, mutation):
        audit.case = name
        try:
            model.predict(frame)
        except ValueError as ex:
            failures[name] = dict(mutation=mutation,rejected=True,reason=str(ex))
        else:
            raise AssertionError(f'invalid input accepted: {name}')

    reject('missing_column',original.drop(columns='diag_architecture_class'),'drop diag_architecture_class')
    reject('duplicate_column',pd.concat([original, original.iloc[:,[0]]],axis=1),'duplicate first column')
    for name,(key,value) in faults(model.level).items():
        reject(name,pd.DataFrame([{**base,key:value}]),f'{key}={value!r}')
    for name, reproducer in reproducers.items():
        if name.startswith(model.level+'_'):
            reject(name, pd.DataFrame([reproducer['features']]), 'see baseline/review_reproducers.json')
    if model.level == 'L4':
        reject('ineligible_mla',original.assign(x_model_attention_variant='mla',x_p5_gqa_ratio=0.,
                                             x_p5_gqa_ratio_applicable=0.),'MLA with structural GQA zeros')
    require(audit.log['regressor_predict_calls'] == before, 'invalid case reached the regressor')
    return failures


def check_broken_artifacts(predict, model, out):
    results = {}
    with TemporaryDirectory(dir=out) as temporary:
        shadow = Path(temporary)
        fake = shadow / model.model_path.relative_to(ROOT)
        for source in (ROOT/'07_final_fit/final_fit_registry.json',
                       ROOT/'02_feature_engineering/feature_contract.json',
                       model.model_path.with_name('completion_receipt.json')):
            dest = shadow / source.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        wrong_level = {'L0':'L4','L4':'L0','L0A':'L1','L1':'L0A','L2':'L3','L3':'L2'}[model.level]
        other = ROOT/'07_final_fit/unique_fits'/predict.PINS[wrong_level]['fit_id']/'full_fit/model_pipeline.joblib'
        with patch.object(predict, 'ROOT', shadow), patch.object(predict.joblib,'load',
                side_effect=AssertionError('unsafe deserialization attempted')):
            for name in ('missing','corrupted','wrong_level'):
                if name == 'corrupted':
                    fake.write_bytes(b'corrupted-test-artifact')
                if name == 'wrong_level':
                    shutil.copyfile(other, fake)
                try:
                    predict.ReferencePower(model.level)
                except (ValueError, FileNotFoundError) as exc:
                    require(isinstance(exc, FileNotFoundError) if name == 'missing'
                            else 'SHA-256 mismatch' in str(exc), 'unexpected failure')
                    results[name] = dict(rejected_before_load=True,reason=str(exc).replace(str(shadow),'<sandbox>'))
                else:
                    raise AssertionError(f'unsafe fallback: {name}')
    return results


def run(level, out):
    valid = cases(level)
    reproducers = read(HERE/'baseline/review_reproducers.json')
    save(out/f'cases_{level}.json',valid)
    audit = Audit()
    with audit.isolated():
        from . import predict
        model = predict.ReferencePower(level)
        with audit.observe(model):
            answers = exercise_positive(model, audit, valid)
            negatives = exercise_negative(model, valid['new_combination'], audit, reproducers)
    require(not audit.log['denied_reads'] and not audit.log['fit_calls'], 'forbidden access')
    require(audit.log['model_files'] == [str(model.model_path)], 'wrong model open')
    artifacts = check_broken_artifacts(predict, model, out)
    manifest = read(ROOT/f'01_data/04_model_inputs/confirmatory/{level}/data_manifest.json')
    data = (ROOT/manifest['x_path']).read_bytes()
    require(sha256(data).hexdigest() == manifest['x_sha256'], 'X digest')
    table = pd.read_parquet(io.BytesIO(data))
    keys = table['run_key'].tolist()
    require(len(keys) == len(set(keys)) == manifest['n_rows'], 'history identity')
    frame = table.drop(columns=['run_key','paper_row_id','diag_model_id'])
    with audit.isolated(), audit.observe(model):
        audit.case = 'history_no_ids'
        result = model.predict(frame)
    history = [dict(run_key=key,native=row.native,total_w=row.total_w,physically_positive=row.physically_positive)
               for key,row in zip(keys, result.itertuples(),strict=True)]
    real = dict(level=level,fit_id=model.fit_id,pid=os.getpid(),history=history,cases=answers,trace=audit.log,
                invalid_inputs=negatives,artifact_failures=artifacts,repeat_and_batch='PASS',
                real_nonpositive=[k for k,v in answers.items() if not v['physically_positive']])
    save(out/f'actual_{level}.json',real)
    print(level, 'real',len(history),'synthetic',len(answers),'rejected',len(negatives),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--level', choices=LEVELS,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    run(args.level,args.out)
