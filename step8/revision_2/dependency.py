"""Prove that a missing supplemental artifact cannot block unrelated bindings."""
from pathlib import Path
from unittest.mock import patch

from .core import ROOT,E,FIT,LEVELS,read,save,check,sha
from .replay import check_freeze
from . import predict as new
from step8.revision import predict as old


def run():
    p=FIT/'full_fit/model_pipeline.joblib'
    issue=E/'issues/dependency'
    expected=read(E/'examples.json')
    before=sha(p)
    original=Path.open
    def redirected(path,*a,**kw):
        if path==p:
            raise FileNotFoundError("simulated absent L3-G weights")
        return original(path,*a,**kw)
    rows={}
    with patch.object(Path,'open',redirected):
        for level in LEVELS:
            frame=new.load_input(ROOT/'revision/examples'/(level+'.json'))
            legacy=old.ReferencePower(level).predict(frame).iloc[0].to_dict()
            try:
                check_freeze(level)
                output=new.ReferencePower(level).predict(frame).iloc[0].to_dict()
            except FileNotFoundError as exc:
                check(level=='L3' and 'simulated absent' in str(exc),'cross-level failure')
                rows[level]=dict(old=legacy,new='correctly rejected',reason=str(exc))
            else:
                check(level!='L3' and output==expected[level],'bad dependency isolation')
                rows[level]=dict(old=legacy,new=output)
        try:
            check_freeze()
        except FileNotFoundError as exc:
            check('simulated absent' in str(exc),'unexpected missing file')
        else:
            raise AssertionError('global seal cannot pass without L3-G')
    check(sha(p)==before==new.PINS['L3']['sha256'],'original weight changed')
    save(issue/'after.json',dict(status='PASS',isolated_missing='new L3-G only',unaffected_bindings=11,
                                  global_seal_blocked=True,results=rows))
    print('PASS: missing L3-G blocks only the affected binding and the global seal')


if __name__=='__main__':
    run()
