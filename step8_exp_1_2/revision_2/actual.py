"""A-F actual side. Each level runs in a fresh interpreter, without archived answers."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge

from baseline import E, dump
from checks import BASE, EXPECT, HERE, negatives, require
import probes
import raw_ratio_v2 as api

RHO = "rho_request"


def isolate(event, args):
    if event != 'open' or not isinstance(args[0], (str, bytes, os.PathLike)):
        return
    p = os.fsdecode(args[0]).replace("\\", "/").lower()
    if (p.endswith((".parquet", ".csv", ".xlsx", "planning.py", "predict_power_ratio.py"))
            or "/01_data/" in p or "/04_evaluation/" in p or "/revision/" in p):
        raise AssertionError("data/legacy access during inference "+p)


def load(level, cols):
    refs = pd.read_parquet(BASE/'01_data/reference_features.parquet',
                           columns=['paper_row_id','eligible_B5',*cols]).set_index('paper_row_id')
    require(refs.index.is_unique, 'duplicate reference id')
    pairs = pd.read_parquet(BASE/'01_data/pair_master.parquet',
        columns=['pair_id','ref_paper_row_id','point_paper_row_id','split','is_reference_anchor',RHO])
    pairs = pairs.loc[pairs.split.eq("confirmatory") & ~pairs.is_reference_anchor].copy()
    require(pairs.pair_id.is_unique and len(pairs)==415 and
            pairs.ref_paper_row_id.ne(pairs.point_paper_row_id).all(), "non-self")
    h = pairs.join(refs, on="ref_paper_row_id", validate="m:1")
    require(h.eligible_B5.notna().all(), 'reference join')
    if level == "B5":
        h, refs = h[h.eligible_B5], refs[refs.eligible_B5]
    if not cols:
        refs = pd.DataFrame(index=pd.Index(["global"], name="paper_row_id"))
    axis = pd.DataFrame({"grid_index":range(101), RHO:[i/100 for i in range(101)]})
    return h.reset_index(drop=True), refs.reset_index().merge(axis, how="cross"), refs


def check_frame(frame, expected, columns):
    require(list(frame.columns)==columns and len(frame)==len(expected), 'frame dimensions')
    if columns:
        pd.testing.assert_frame_equal(frame.reset_index(drop=True), expected[columns].reset_index(drop=True),
                                      check_exact=True, check_dtype=False, check_index_type=False)
        require(frame[RHO].dtype==np.float64, 'double rho')


def inputs(frame, cols):
    return frame[cols].to_dict('records') if cols else [{} for _ in range(len(frame))]


def run(level):
    i = int(level[1])
    where = E/level
    protocol = json.loads((BASE/'00_protocol/model_protocol.json').read_bytes())
    spec = protocol['levels'][level]
    columns, cols = spec['columns'], spec['columns'][1:]
    hist, grid, refs = load(level, cols)
    cases, proof = probes.build(level, cols)
    # Test nullable category separately from an unknown but nonempty new category.
    if 'x_hardware_gpu_model' in cols:
        row = cases['example_473']['reference_pre_features']
        cases['null_category'] = dict(rho_request=.473, reference_pre_features={**row,'x_hardware_gpu_model':None})
        proof['origins']['null_category'] = dict(reference='P0010',changed_fields=['x_hardware_gpu_model'])
    dump(where/'cases.json',cases)
    dump(where/'boundary_proof.json',proof)
    dump(HERE/'examples'/(level+'.json'),dict(level=level,**cases['example_473']))
    refs[cols].reset_index().to_parquet(where/'reference_inputs.parquet',index=False)
    hist[['pair_id','ref_paper_row_id',RHO,*cols]].to_parquet(where/'history_inputs.parquet',index=False)
    require(len(hist)==EXPECT['B']['non_self_confirmatory'][i] and
            len(grid)==101*EXPECT['C']['references'][i], 'coverage')
    # Prebuild anonymized arguments before any inference.
    hist_args = [([x],f) for x,f in zip(hist[RHO],inputs(hist,cols),strict=True)]
    grid_args = [([j/100 for j in range(101)],f) for f in inputs(refs,cols)]
    req = [([v[RHO]],v['reference_pre_features']) for v in cases.values()]
    expected = pd.DataFrame([{RHO:v[RHO], **v['reference_pre_features']} for v in cases.values()])
    switches = [True]
    sys.addaudithook(lambda event, args: isolate(event,args) if switches[0] else None)
    require('predict_power_ratio' not in sys.modules and 'planning' not in sys.modules,'old policy imported')
    model, identity = api._binding(level)
    require(identity['candidate_id']==EXPECT['A']['candidates'][i] and identity['support']==EXPECT['A']['support'][i]
            and identity['spec']==spec and len(columns)==EXPECT['A']['model_columns'][i], 'binding')
    ctx, reg = model['context'], model['regressor']
    trees = len(getattr(reg,'estimators_',[]))
    require(trees==EXPECT['A']['trees'][i], 'tree count')
    methods = api._methods()
    require(methods.KNOTS==EXPECT['A']['knots'],'knots')
    actual_predict = methods.predict
    trace = []
    target = [None]
    def observe(fitted, X):
        require(fitted is model and fitted['candidate']==identity['candidate_id'], 'cross-level model')
        name, frame = target[0]
        check_frame(X,frame,columns)
        trace.append({'call':name,'rows':len(X),'columns':X.shape[1],'exact':True})
        return actual_predict(fitted,X)
    def fail(*a,**kw):
        raise AssertionError("unexpected diagnostic or fit")
    with ExitStack() as stack:
        stack.enter_context(patch.object(methods,'predict',observe))
        for cls in (ExtraTreesRegressor,Ridge,ColumnTransformer):
            stack.enter_context(patch.object(cls,'fit',fail))
        stack.enter_context(patch.object(ColumnTransformer,'fit_transform',fail))
        stack.enter_context(patch.object(methods,'fit',fail))
        target[0] = ('cases_normal',expected)
        first = api._execute(level,req)[2]
        stack.enter_context(patch.object(type(model['domain']),'assess',fail))
        target[0] = ('cases_blocked',expected)
        second = api._execute(level,req)[2]
        require(np.array_equal(first,second), 'diagnostic dependence')
        target[0] = ('history',hist)
        h_output = api._execute(level,hist_args)[2]
        target[0] = ('grid',grid)
        g_output = api._execute(level,grid_args)[2]
        observed = {}
        for j,(name,v) in enumerate(cases.items()):
            target[0] = (name,expected.iloc[[j]])
            a = api.predict(level,**v)
            require(a['prediction_available'] and a['transfer_validation_status']=='not_yet_validated'
                    and a['rho_request']==v[RHO] and a['sha256']==identity['sha256'], 'availability')
            b = api.request(json.dumps(dict(level=level,**v),allow_nan=False))
            require(a==b, 'JSON vs single '+name)
            observed[name]=a
        single = np.array([r['k'] for r in observed.values()])
        np.testing.assert_allclose(single,first,rtol=1e-12,atol=1e-12)
        names = ['example_1','example_0','example_473','example_99','example_1']
        target[0] = ('single_reference_batch',expected.iloc[[list(cases).index(k) for k in names]])
        batch = api.predict_many(level,[cases[n][RHO] for n in names],cases['example_0']['reference_pre_features'])
        np.testing.assert_allclose([r['k'] for r in batch],[observed[k]['k'] for k in names],rtol=1e-12,atol=1e-12)
        require(batch[0]==batch[-1],'repeat')
    require(len(trace)==5+len(cases)*2, 'missing direct call')
    require('predict_power_ratio' not in sys.modules and 'planning' not in sys.modules, 'legacy policy loaded')
    switches[0]=False
    out = hist[['pair_id','split',RHO]].copy()
    out['k'] = h_output
    out['support'], out['candidate_id'] = identity['support'],identity['candidate_id']
    out.to_parquet(where/'history.parquet',index=False)
    grid[['paper_row_id','grid_index',RHO]].assign(k=g_output).to_parquet(where/'grid.parquet',index=False)
    dump(where/'actual.json',dict(identity=identity,cases=observed,trees=trees,
        regressor=type(reg).__name__,context=type(ctx).__name__,
        design_width=int(getattr(reg,'n_features_in_',0)),knots=methods.KNOTS if level=='B1' else [],
        exact_calls=trace, single_batch_max_abs_diff=float(abs(first-single).max()),
        no_history_or_legacy=True,diagnosis_disabled_same=True))
    log = negatives(level,cases['example_473']['reference_pre_features'])
    dump(where/'negative.json',log)
    print(level,'actual',len(hist),len(grid),len(cases),'fault and negative tests',len(log),flush=True)


def alternating():
    # Warm legacy caches first. Neither legacy module may be called by the new API.
    sys.path[:0]=[str(BASE/'scripts'), str(BASE/'revision')]
    import predict_power_ratio as strict
    import planning
    requests = {l:json.loads((HERE/'examples'/(l+'.json')).read_bytes()) for l in api.LEVELS}
    legacy = requests['B3']['reference_pre_features']
    strict.predict_power_ratio(.3,legacy)
    old = planning.load_model()
    new = api._binding('B3')[0]
    require(old is not new and old is not strict._load('full__B3_extra_trees.joblib',api._binding('B3')[1]['sha256'])
            and new is not strict._load('full__B3_extra_trees.joblib',api._binding('B3')[1]['sha256']), 'cache sharing')
    order=['B4','B2','B5','B0','B1','B3','B5','B3','B1','B2','B0','B4']
    results=[]
    with ExitStack() as stack:
        for module,func in [(strict,'predict_power_ratio'),(strict,'predict'),(planning,'predict_power_ratio'),
                            (planning,'_tree'),(planning,'predict_many'),(planning,'load_model')]:
            stack.enter_context(patch.object(module,func,side_effect=AssertionError("legacy call")))
        for level in order:
            a=api.predict(**requests[level])
            expected=json.loads((E/level/'actual.json').read_bytes())['cases']['example_473']
            require(a==expected,'interleaving '+level)
            results.append(a)
    dump(E/'alternating.json',dict(cache_isolation=True, legacy_blocked=True, calls=results))


if __name__ == '__main__':
    alternating() if sys.argv[1]=='alternate' else run(sys.argv[1])
