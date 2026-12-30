"""Pure inference regression, including before/after witnesses for S8R2."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import io
import json
import math
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from step8.revision import predict as old
from step8.revision.cases import cases
from step8.revision.exercise import Audit, exercise_negative, require
from step8.revision.inventory import LEVELS, ROOT, read, save
from step8.scripts.features import compact_physics, PHYSICS_COLUMNS

OUT = Path(__file__).resolve().parent/'evidence/input'
os.environ.setdefault('MPLCONFIGDIR', str(OUT/'mpl'))
TOK = 'x_workload_benchmark_input_tokens_'
N = 'x_hardware_num_gpus'


def lengths(base, seq):
    """Aggregate genuine discrete samples using the canonical population moments and linear quantiles."""
    row = dict(base)
    a = np.asarray(seq, dtype=float)
    q50, q90, q95 = np.quantile(a, [.5,.9,.95], method='linear')
    m2 = np.mean(a*a)
    stats = dict(min=a.min(), max=a.max(), mean=a.mean(), std=a.std(ddof=0), p50=q50, p90=q90, p95=q95,
                 second_moment=m2, rms=np.sqrt(m2), cv=a.std(ddof=0)/a.mean())
    row.update({TOK+k:float(v) for k,v in stats.items()})
    if PHYSICS_COLUMNS[0] in row:
        row.update(compact_physics(row, kv_bytes=2, shared_absence_proven=True))
    return row


def routed(base, dense=0, width=2048, active=2, gate='gated'):
    layers = base['x_model_num_layers']
    row = dict(base, diag_architecture_class='MoE', x_model_mlp_structure=gate,
               x_model_dense_layer_count=dense, x_model_moe_layer_count=layers-dense,
               x_p5_dense_layer_fraction=dense/layers, x_p5_moe_layer_fraction=(layers-dense)/layers)
    aux = dict(row, x_model_moe_intermediate_size=width, x_model_active_expert_count=active)
    row.update(compact_physics(aux, kv_bytes=2, shared_absence_proven=True))
    return row


def change_mlp(row, mlp_per_token):
    mean = row[TOK+'mean']
    new = dict(row)
    new[PHYSICS_COLUMNS[2]] = mlp_per_token * mean
    new[PHYSICS_COLUMNS[6]] += mlp_per_token - row[PHYSICS_COLUMNS[2]] / mean
    return new


def counterexamples():
    result = {}
    for level in ('L3','L4'):
        base = cases(level)['new_combination']
        bad = dict(base)
        for quantile in ('p50','p90','p95'):
            bad[TOK+quantile] = 128.
        if level == 'L4':
            bad.update(compact_physics(bad, kv_bytes=2, shared_absence_proven=True))
        result[level+'_impossible_quantiles'] = (level,base,bad)
    valid = routed(cases('L4')['new_combination'])
    result['L4_expert_one_flop'] = ('L4',valid,change_mlp(valid,1.))
    return result


def reproduce():
    witness = OUT/'before.json'
    records = {}
    for name,(level,control,bad) in counterexamples().items():
        model = old.ReferencePower(level)
        records[name] = dict(level=level, legal=control, counterexample=bad, old_accepts=True,
                             old_predictions=model.predict(pd.DataFrame([control,bad])).to_dict('records'))
        print(name, 'legacy accepted', records[name]['old_predictions'][1]['total_w'], flush=True)
    if not witness.exists():
        save(witness, records)
    else:
        require(read(witness)==records,'legacy counterexamples changed')


def near_saturation(base):
    # Exact empirical histogram: n-1 at 128, one at 130, two at 383, n-2 at 384.
    # Mean 256 and median 256.5. The variance gap is only 1018 / (2*n).
    n = 2_000_000_000
    variance = 128**2 - 1018/(2*n)
    row = dict(base)
    stats = dict(p50=256.5, std=math.sqrt(variance), second_moment=256**2+variance,
                 rms=math.sqrt(256**2+variance), cv=math.sqrt(variance)/256)
    row.update({TOK+k:v for k,v in stats.items()})
    if PHYSICS_COLUMNS[0] in row:
        row.update(compact_physics(row, kv_bytes=2, shared_absence_proven=True))
    return row


def controls(level):
    if level not in ('L3','L4'):
        return {}, {}
    base = cases(level)['new_combination']
    valid = dict(two_samples=lengths(base,[128,384]), four_samples=lengths(base,[128,128,384,384]),
                 unequal_endpoint_mass=lengths(base,[128]*4+[388]),
                 constant=lengths(base,[256]*4), fractional_quantiles=lengths(base,[128,175,304,313]),
                 near_saturation=near_saturation(base))
    bad = {name:row for name,(l,_,row) in counterexamples().items() if level==l}
    bad['wrong_median'] = dict(base,**{TOK+'p50':128})
    if level=='L4':
        valid.update(routed=routed(base), expert_minimum=routed(base,width=1,active=1),
                     mixed=routed(base,dense=3), mixed_non_gated=routed(base,dense=12,gate='non_gated'))
        for name in ('routed','mixed','mixed_non_gated'):
            r=valid[name]
            unit=(6 if r['x_model_mlp_structure']=='gated' else 4)*r['x_model_hidden_size']
            dense=unit*r['x_model_dense_layer_count']*r['x_model_intermediate_size']
            for product in (.5,1.5):
                bad[f'{name}_product_{product}']=change_mlp(r,dense+unit*r['x_model_moe_layer_count']*product)
    return valid,bad


class Trace(Audit):
    """Keep the frozen trace schema, admitting only the extra revision_2 runtime artifacts."""
    def record_open(self,event,args):
        if not self.active or event!='open' or not isinstance(args[0],(str,bytes)):
            return
        path=Path(os.path.abspath(os.fsdecode(args[0])))
        if not path.is_relative_to(ROOT) or path.suffix.lower() in ('.py','.pyc','.dll','.pyd'):
            return
        name=path.relative_to(ROOT).as_posix()
        if name.startswith(('01_data/','05_development/','08_confirmatory/','revision_2/evidence/')) or (
                path.suffix.lower() in ('.parquet','.csv','.xlsx')):
            self.deny(name)
        self.log['runtime_reads'].append(name)
        if path.name=='model_pipeline.joblib':
            self.log['model_files'].append(name)

    @contextmanager
    def isolated(self):
        profile=sys.getprofile()
        try:
            with super().isolated():
                yield
        finally:
            sys.setprofile(profile)


def good_cases(model,audit,valid):
    answers={}
    for name,features in valid.items():
        original=pd.DataFrame([features])
        x=original.copy(deep=True)
        audit.case=name
        previous=len(audit.log['invocations'])
        value=model.predict(x).iloc[0].to_dict()
        pd.testing.assert_frame_equal(x,original)
        require(len(audit.log['invocations'])==previous+1,'missing direct prediction')
        value['transformed_sha256']=audit.log['invocations'][-1]['vectors'][0]
        require(value['target']=='G-perGPU' and value['level']==model.level and value['fit_id']==model.fit_id,
                'wrong model identity')
        require(value['total_w']==value['native']*features[N],'wrong card conversion')
        require(value['physically_positive']==(value['total_w']>0),'wrong physical status')
        answers[name]=value
    audit.case='batch_and_repeat'
    names=list(valid)+['new_combination']
    batch=pd.DataFrame([valid[name] for name in names],index=list(range(len(names)))[::-1])
    result=model.predict(batch)
    require(result.index.equals(batch.index),'index/order changed')
    for field in ('native','total_w'):
        np.testing.assert_allclose(result[field],[answers[name][field] for name in names],rtol=1e-12,atol=1e-10)
    require(audit.log['invocations'][-1]['vectors']==[answers[name]['transformed_sha256'] for name in names],
            'different batch vectors')
    require(answers['new_combination']==answers['reversed_columns'],'feature alignment')
    return answers


def counterexample_tests(model,audit,valid,bad):
    out={}
    for name,row in valid.items():
        audit.case='control_'+name
        result=model.predict(pd.DataFrame([row])).iloc[0].to_dict()
        require(math.isfinite(result['total_w']) and model.target=='G-perGPU','invalid control prediction')
        out[name]=dict(input=row,result=result,expected='accept')
    before=audit.log['regressor_predict_calls']
    for name,row in bad.items():
        audit.case='contradiction_'+name
        try:
            model.predict(pd.DataFrame([row]))
        except ValueError as exc:
            reason=str(exc)
            require('linear quantiles' in reason or 'routed expert width' in reason,reason)
            out[name]=dict(input=row,reason=reason,expected='reject',rejected=True)
        else:
            raise AssertionError('accepted inconsistent input '+name)
    require(before==audit.log['regressor_predict_calls'],'invalid case reached regressor')
    return out


def nonpositive_test(model,base):
    records={}
    for native in (0.,-1.,math.inf,-math.inf,math.nan):
        frame=pd.DataFrame([base])
        with patch.object(model.pipeline,'predict',return_value=np.array([native])):
            try:
                actual=model.predict(frame).iloc[0].to_dict()
            except ValueError as exc:
                require(not math.isfinite(native), 'discarded finite output')
                records[repr(native)]=str(exc)
            else:
                require(math.isfinite(native) and actual['native']==native and actual['total_w']==native*base[N]
                        and not actual['physically_positive'],'invalid output policy')
                records[repr(native)]=actual
    return records


def artifact_tests(api,model):
    """Redirect only the requested local file, leaving the verified registry intact."""
    other={'L0':'L4','L0A':'L1','L1':'L0A','L2':'L3','L3':'L2','L4':'L0'}[model.level]
    alt=ROOT/api.PINS[other]['relative_dir']/'full_fit/model_pipeline.joblib'
    cases_to_test={'missing':None,'corrupted':b'corrupted-test-artifact','wrong_level':alt}
    if model.level=='L3':
        for label,fit_id in [('old_T','F_95000eccb96da47b4fe1d005'),('comparator','F_6da73f67022a8ad504633df3')]:
            cases_to_test[label]=ROOT/'07_final_fit/unique_fits'/fit_id/'full_fit/model_pipeline.joblib'
    results={}
    original_open=Path.open
    with TemporaryDirectory(dir=OUT) as temporary:
        for name,source in cases_to_test.items():
            fake=Path(temporary)/name/'model_pipeline.joblib'
            fake.parent.mkdir()
            if isinstance(source,bytes):
                fake.write_bytes(source)
            elif source is not None:
                shutil.copyfile(source,fake)
            opens=[]

            def redirect(path,*a,**kw):
                if path==model.model_path:
                    opens.append(name)
                    path=fake
                return original_open(path,*a,**kw)

            with patch.object(Path,'open',redirect), patch.object(api.joblib,'load',
                    side_effect=AssertionError('deserialization before integrity check')) as loader:
                try:
                    api.ReferencePower(model.level)
                except (ValueError,FileNotFoundError) as exc:
                    require(opens and not loader.called,'cache or unsafe loader')
                    require(isinstance(exc,FileNotFoundError) if name=='missing' else
                            'sha' in str(exc).lower() or 'digest' in str(exc).lower(),str(exc))
                    msg=str(exc)
                    for path,replacement in [(Path(temporary),'<isolated>'),(ROOT,'<step8>')]:
                        msg=msg.replace(str(path).replace('\\','\\\\'),replacement).replace(str(path),replacement)
                    results[name]=dict(rejected_before_load=True,reason=msg,load_calls=loader.call_count,
                        injected_sha256=sha256(fake.read_bytes()).hexdigest() if fake.exists() else None)
                else:
                    raise AssertionError(f'invalid artifact accepted despite warm cache {model.level} {name}')
    return results


def original_tests(api):
    # Exactly the non-fitting test selection of revision/regression.py.
    names=['step8.tests.test_metrics',
           'step8.tests.test_engine.EngineTests.test_metadata_cannot_be_a_predictor',
           'step8.tests.test_final_fit.FinalFitTests.test_final_registry_never_reuses_a_different_training_support',
           'step8.tests.test_confirmatory.ConfirmatoryTests.test_every_eligible_row_and_negative_prediction_retained',
           'step8.tests.test_inputs']
    stream=io.StringIO()
    suite=unittest.defaultTestLoader.loadTestsFromNames(names)
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    (OUT/'original_tests.log').write_text(stream.getvalue(),encoding='utf-8')
    require(result.wasSuccessful() and not result.skipped and result.testsRun==8,stream.getvalue())
    duplicate=OUT/'duplicate_key.invalid.json.txt'
    duplicate.write_text('{"x_hardware_num_gpus":1,"x_hardware_num_gpus":2}',encoding='utf8')
    for label,call in [('duplicate JSON',lambda:api.load_input(duplicate)),('implicit level',lambda:api.ReferencePower('auto'))]:
        try:
            call()
        except ValueError as exc:
            if label=='duplicate JSON':
                require('duplicate' in str(exc).lower(),'expected duplicate-key rejection')
        else:
            raise AssertionError(label+' accepted')
    return result.testsRun


def coverage(model,audit):
    result={}
    for split in ('development','confirmatory'):
        meta=read(ROOT/'01_data/04_model_inputs'/split/model.level/'data_manifest.json')
        data=(ROOT/meta['x_path']).read_bytes()
        require(sha256(data).hexdigest()==meta['x_sha256'],'changed input table')
        frame=pd.read_parquet(io.BytesIO(data),columns=model.spec['columns'])
        require(len(frame)==meta['n_rows'],'row count changed')
        audit.case=split+'_inputs_only'
        with audit.isolated(),audit.observe(model):
            out=model.predict(frame)
        require(len(out)==len(frame) and out.index.equals(frame.index),'coverage order')
        np.testing.assert_array_equal(out.native*frame[N],out.total_w)
        require(out.physically_positive.equals(out.total_w>0),'physical flags')
        result[split]=dict(rows=len(frame),x_sha256=meta['x_sha256'],nonpositive=int((out.total_w<=0).sum()))
    return result


def run_level(api,level):
    valid=cases(level)
    base=valid['new_combination']
    reproducers=read(ROOT/'revision/baseline/review_reproducers.json')
    positive,negative=controls(level)
    audit=Trace()
    with audit.isolated():
        model=api.ReferencePower(level)
        with audit.observe(model):
            answers=good_cases(model,audit,valid)
            rejects=exercise_negative(model,base,audit,reproducers)
            extra=counterexample_tests(model,audit,positive,negative)
    output_checks=nonpositive_test(model,base)
    artifacts=artifact_tests(api,model)
    splits=coverage(model,audit)
    require(not audit.log['fit_calls'] and not audit.log['denied_reads'],'forbidden operation')
    require(audit.log['model_files'] and set(audit.log['model_files'])=={model.model_path.relative_to(ROOT).as_posix()},
            'wrong or absent model read')
    save(OUT/f'{level}.json',dict(level=level,fit_id=model.fit_id,target=model.target,
        legal_inputs=valid,answers=answers,rejected=rejects,artifact_failures=artifacts,
        controls_and_counterexamples=extra,simulated_outputs=output_checks,coverage=splits,trace=audit.log))
    counts=dict(legal=len(answers),illegal=len(rejects),artifact_faults=len(artifacts.keys() & {'missing','corrupted','wrong_level'}),
        extra_artifact_faults=len(artifacts)-3,controls=len(positive),new_rejects=len(negative),
        development=splits['development']['rows'],confirmatory=splits['confirmatory']['rows'])
    print(level,counts,flush=True)
    return counts


def run():
    from . import predict as api
    report=OUT/'summary.json'
    save(report,dict(status='RUNNING'))
    reproduce()
    n=original_tests(api)
    results={}
    errors={}
    for level in LEVELS:
        try:
            results[level]=run_level(api,level)
        except Exception as exc:
            import traceback
            errors[level]=f'{type(exc).__name__}: {exc}'
            traceback.print_exc()
    if errors:
        save(report,dict(status='FAIL',errors=errors,levels=results))
        raise AssertionError(errors)
    totals={k:sum(r[k] for r in results.values()) for k in results['L0']}
    require(totals==dict(legal=42,illegal=181,artifact_faults=18,extra_artifact_faults=2,
                         controls=16,new_rejects=11,development=2300,confirmatory=596),totals)
    save(report,dict(status='PASS',levels=results,totals=totals,old_counterexamples=3,original_tests=n,
                     duplicate_json_rejected=True,automatic_level_rejected=True))
    print('PASS',totals,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-only',action='store_true')
    if parser.parse_args().baseline_only:
        reproduce()
    else:
        run()

