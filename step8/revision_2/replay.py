"""No labels or archived predictions. Predict, capture actual estimator inputs, then seal."""
import argparse
import io
import os
import sys
from unittest.mock import patch

import numpy as np
import pandas as pd

from .core import HERE,E,ROOT,LEVELS,FIT,N,read,save,check,sha,utc
from .input_tests import Trace
from step8.scripts.splits import IDENTITY

OUT=E/'replay'


def gate(event,args):
    if event!='open' or not isinstance(args[0],(str,bytes,os.PathLike)):
        return
    name=os.fsdecode(args[0]).replace('\\','/').lower()
    if any(t in name for t in ('/03_targets/','/08_confirmatory/','/09_final_evaluation/','oof_predictions',
                                '/02_master/', 'labels.parquet')):
        raise PermissionError('forbidden read in label-free process')


def check_freeze(level=None):
    # Only L3-G and the joint seal depend on the supplemental fit. Other
    # levels still authenticate their own bytes and the shared pins at load.
    if level is not None and level!='L3':
        from .predict import pins
        check(pins()[level]['target']=='G-perGPU','shared registration')
        return
    freeze=read(HERE/'model/freeze.json')
    check(freeze['audit']['status']=='PASS' and freeze['cv_fits']==24 and freeze['final_fits']==1,'fit incomplete')
    for name,h in freeze['hashes'].items():
        if name!='model/labels.parquet':
            check(sha(HERE/name)==h,'freeze '+name)


def persist(path,b):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        check(path.read_bytes()==b,'nonreproducible prediction or transform '+path.name)
    else:
        path.write_bytes(b)


def run(level):
    sys.addaudithook(gate)
    from . import predict as new
    from step8.revision import predict as old
    folder=ROOT/'01_data/04_model_inputs/confirmatory'/level
    meta=read(folder/'data_manifest.json')
    source=ROOT/meta['x_path']
    check(sha(source)==meta['x_sha256'],'source '+level)
    raw=pd.read_parquet(source)
    count=(116,116,116,107,107,34)[LEVELS.index(level)]
    check(raw.run_key.is_unique and len(raw)==count and list(raw.columns)==IDENTITY+meta['predictor_columns'],
          'input coverage')
    x=raw[meta['predictor_columns']].copy()
    for version, api in [('old',old),('new',new)]:
        if version=='new':
            check_freeze(level)
        trace=Trace()
        trace.case=version+'/'+level
        received=[]
        with trace.isolated():
            model=api.ReferencePower(level)
            estimator=model.pipeline.named_steps['regressor']
            regular=estimator.predict
            def record(matrix,*a,**kw):
                received.append(np.array(matrix,copy=True))
                return regular(matrix,*a,**kw)
            with patch.object(estimator,'predict',record), trace.observe(model):
                predictions=model.predict(x)
            check(model.model_path.relative_to(ROOT).as_posix() in trace.log['model_files'],'no actual read')
        check(len(received)==1 and received[0].shape[0]==count and trace.log['pipeline_predict_calls']==1
              and trace.log['regressor_predict_calls']==1 and not trace.log['fit_calls']
              and not trace.log['denied_reads'],'trace')
        check(predictions.index.equals(raw.index) and len(predictions)==count,'order')
        result=pd.concat([raw[IDENTITY+[N]],predictions],axis=1)
        result['sha256']=sha(model.model_path)
        check(result.sha256.eq(api.PINS[level]['sha256']).all(),'artifact')
        expected='T-total' if level=='L3' and version=='old' else 'G-perGPU'
        check(result.target.eq(expected).all() and np.array_equal(result.total_w,result.native*
            (1 if expected=='T-total' else result[N])),'target scale')
        check(np.isfinite(received[0]).all() and np.isfinite(result.total_w).all(),'nonfinite')
        folder=OUT/version
        persist(folder/(level+'.parquet'),result.to_parquet(index=False))
        buf=io.BytesIO()
        np.save(buf,received[0],allow_pickle=False)
        persist(folder/(level+'.npy'),buf.getvalue())
        save(folder/(level+'.json'),dict(version=version,level=level,rows=count,features=len(x.columns),
            target=expected,fit_id=model.fit_id,sha256=result.sha256[0],x_sha256=meta['x_sha256'],
            nonpositive=int((~result.physically_positive).sum()),trace=trace.log))
        print('label-free',version,level,len(result),model.fit_id,received[0].shape,flush=True)


def seal():
    check_freeze()
    files={}; total={'old':0,'new':0}
    for version in total:
        for level in LEVELS:
            folder=OUT/version
            r=read(folder/(level+'.json'))
            check(r['level']==level and r['version']==version and r['rows']==(116,116,116,107,107,34)[LEVELS.index(level)],'invalid trace')
            total[version]+=r['rows']
            for ext in ('parquet','npy','json'):
                k=f'{version}/{level}.{ext}'
                files[k]=sha(OUT/k)
    check(total=={'old':596,'new':596},'incomplete replay')
    p=OUT/'seal.json'
    meta=dict(files=files,rows=total,fit_freeze_sha256=sha(HERE/'model/freeze.json'),labels_read=False,
              code={f:sha(HERE/f) for f in ('predict.py','validation.py','replay.py')})
    if p.exists():
        existing=read(p)
        # Preserve the original pre-scoring seal. The only permitted migration
        # authenticates an orchestration-only revision with identical files.
        first='50331cb784f4d684e279558c2a9c8cdd54bcb15ac9b7a0099293a51c84fa9e29'
        if sha(p)==first and existing['code']!=meta['code']:
            archive=E/'issues/dependency'
            check(sha(archive/'seal.json')==first and sha(archive/'replay.py.txt')==existing['code']['replay.py'],
                  'original seal backup missing')
            check(all(existing[k]==v for k,v in meta.items() if k!='code') and
                  {k for k,v in meta['code'].items() if existing['code'][k]!=v}=={'replay.py'},
                  'prediction, trace or model changed in replay-only correction')
            save(p,dict(sealed_utc=existing['sealed_utc'],reverified_utc=utc(),original_seal_sha256=first,**meta))
            existing=read(p)
        check(all(existing[k]==v for k,v in meta.items()),'previous seal changed')
    else:
        save(p,dict(sealed_utc=utc(),**meta))
    print('SEALED',total,sha(p))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('level',choices=[*LEVELS,'seal'])
    level=cli.parse_args().level
    seal() if level=='seal' else run(level)
