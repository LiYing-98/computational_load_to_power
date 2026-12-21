"""Real inference and process-local fault injection, without changing the artifacts.

Run from Node/step6 with python -B -X utf8 -m unittest discover
-s revision_6_1 -p test_dependencies61.py -v. stdout contains one JSON record
per solve(), distinguishing the real controls from the simulated failures.
"""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

R=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(R/'src'))
import anchor6 as a
from engine6 import solve
import joblib
import pandas as pd


REF='P0010'
RHO=.537
DESIGN=a.S/'01_data/04_model_inputs/confirmatory/L1'
B3=a.E/'03_modeling/artifacts/full__B3_extra_trees.joblib'


def reset_caches():
    # Do not let a prior positive control conceal a missing file, or a
    # simulated failure affect the next call. These are in-memory caches only.
    for func in (a.record,a.frozen,a.design,a.pipeline,a.ratio_api,a.ratios):
        func.cache_clear()
    api=sys.modules.get('predict_power_ratio')
    if api is not None:
        api._load.cache_clear()


def request(method='frozen',**overrides):
    anchor=dict(method=method,level='L1')
    if method=='replay':
        anchor['pair_id']='P0010_P0014'
    else:
        if 'features' not in overrides:
            anchor['ref_id']=REF
        anchor['rho']=RHO
    anchor.update(overrides)
    return dict(op='node',state='S2',host_id='demo',deployment_id='validation',
                boundary='AC_input',installed_ids=list('3210'),active_gpu_ids=list('0123'),
                scope='all',B_W=316,anchor=anchor,synthetic=True)


def full_input():
    data,cols,_,_=a.design('L1')
    return request('artifact',features=data.loc[REF,cols].to_dict())


@contextmanager
def weight_fault(path,kind):
    """Substitute only the presence/digest for one model. Never deserialize it."""
    if kind not in ('missing','bad_digest'):
        raise ValueError(kind)
    is_file,digest=Path.is_file,a.digest
    events=[]

    def exists(p):
        if p==path:
            events.append('exists')
            return kind!='missing'
        return is_file(p)

    def checksum(p):
        if p==path:
            events.append('digest')
            return '0'*64
        return digest(p)

    with patch.object(Path,'is_file',exists),patch.object(a,'digest',checksum):
        yield events


class Dependencies(unittest.TestCase):
    def setUp(self):
        self.addCleanup(reset_caches)
        self.enterContext(patch.dict(a.inputs,clear=True))

    def check(self,q,wanted,fault=None,forbid=()):
        reset_caches()
        loads=[]
        original=joblib.load

        def record_load(p,*args,**kw):
            path=Path(p)
            loads.append(a.rel(path))
            self.assertNotIn(path,forbid,'attempt to load a disabled model')
            return original(p,*args,**kw)

        with patch.object(joblib,'load',record_load):
            got=solve(q)
        print(json.dumps(dict(test=self._testMethodName,mode='simulation' if fault else 'real',
                              fault=fault,input=q,loads=loads,result=got),
                         allow_nan=False,ensure_ascii=False))
        self.assertEqual(got['status'],wanted,got)
        for k in ('formal','independently_validated','observed_event'):
            self.assertIs(got[k],False)
        for k in ('guaranteed_cut_W','delay_s','recovery_s','transition_Wh'):
            self.assertIsNone(got[k])
        if wanted=='scenario':
            self.assertEqual(got['method'],q['anchor']['method'])
            self.assertEqual(got['info_mode'],'X' if got['method']=='replay' else 'P')
            self.assertFalse(got['uses_measured_reference'])
            self.assertAlmostEqual(got['G_W'],got['reference_W']*got['k'],places=8)
            self.assertAlmostEqual(got['N_W'],got['G_W']+q['B_W'],places=8)
        else:
            self.assertTrue(got['reason'])
            self.assertIsNone(got.get('method'))
            self.assertIsNone(got.get('k'))
            self.assertIsNone(got.get('N_W'))
            self.assertIsNone(got.get('G_W'))
            self.assertIsNone(got.get('reference_W'))
            self.assertEqual(loads,[])
        return got,loads

    def test_absolute_weight_faults(self):
        absolute=a.design('L1')[2]
        for q in (request('artifact'),full_input()):
            for kind,wanted in (('missing','partial'),('bad_digest','rejected')):
                with self.subTest(kind=kind,features='features' in q['anchor']):
                    with weight_fault(absolute,kind) as events:
                        result,_=self.check(q,wanted,kind+' '+a.rel(absolute),[absolute])
                    self.assertIn(a.rel(absolute),result['reason'])
                    self.assertIn('exists',events)
                    self.assertEqual('digest' in events,kind=='bad_digest')

    def test_b3_weight_faults(self):
        for kind,wanted in (('missing','partial'),('bad_digest','rejected')):
            with self.subTest(kind=kind),weight_fault(B3,kind) as events:
                result,_=self.check(request(),wanted,kind+' '+a.rel(B3),[B3])
                self.assertIn(a.rel(B3),result['reason'])
                self.assertIn('exists',events)
                self.assertEqual('digest' in events,kind=='bad_digest')

    def test_frozen_with_absolute_disabled(self):
        if not B3.is_file():
            self.skipTest('Missing '+a.rel(B3))
        absolute=a.design('L1')[2]
        with weight_fault(absolute,'missing') as events, \
             patch.object(a,'infer',side_effect=AssertionError('unexpected absolute prediction')), \
             patch.object(a,'ratios',side_effect=AssertionError('unexpected pair replay')):
            # reset_caches expects lru_cache methods, so keep ratios as a mock
            # whose cache_clear call is harmless. Only the real B3 may be loaded.
            result,loads=self.check(request(),'scenario','missing '+a.rel(absolute),[absolute])
            self.assertEqual(events,[])
            self.assertEqual(loads,[a.rel(B3)])
            self.assertAlmostEqual(result['reference_W'],float(a.frozen('L1').at[REF,'y_pred_total']))
            self.assertEqual(result['rho'],RHO)

    def test_replay_neither_weight(self):
        absolute=a.design('L1')[2]
        with weight_fault(absolute,'missing') as ae,weight_fault(B3,'missing') as be:
            _,loads=self.check(request('replay'),'scenario','missing both weights',[absolute,B3])
            self.assertEqual((ae,be,loads),([],[],[]))

    def test_design_identity_after_decode(self):
        # Modify a deep copy *after* verification, independently of a checksum
        # failure, to check the semantic join with frozen prediction keys.
        original=pd.read_parquet
        for key in ('run_key','diag_model_id','paper_row_id'):
            def decode(path,*args,**kw):
                frame=original(path,*args,**kw)
                if path==DESIGN/'X_L1.parquet':
                    frame=frame.copy(deep=True)
                    mask=frame.paper_row_id==REF
                    replacement=frame.loc[~mask,'paper_row_id'].iloc[0] if key=='paper_row_id' else 'wrong'
                    frame.loc[mask,key]=replacement
                return frame
            with self.subTest(key=key),patch.object(pd,'read_parquet',decode):
                z,_=self.check(request(),'rejected','decoded L1 '+key)
                self.assertIn('特征契约' if key=='paper_row_id' else '身份不符',z['reason'])

    def test_metadata(self):
        original=a.js
        registry=a.S/'07_final_fit/final_fit_registry.json'
        for file,key,why in [(DESIGN/'data_manifest.json','x_sha256','未匹配历史检查点'),
                             (registry,'content_sha256','规范化内容摘要')]:
            def decode(p):
                value=original(p)
                if p==file:
                    return dict(value,**{key:'0'*64})
                return value
            with self.subTest(key=key),patch.object(a,'js',decode):
                z,_=self.check(request(),'rejected','decoded '+a.rel(file)+' '+key)
                self.assertIn(why,z['reason'])

    def test_invalid_real_requests(self):
        self.check(request(ref_id='unknown-deployment'),'rejected')
        self.check(request('replay',rho=RHO),'rejected')
        self.check(request(measured_reference_power_W=1234),'rejected')
        features=full_input()['anchor']['features']
        self.assertEqual(len(features),26)
        self.check(request(features=features),'rejected')
        self.check(request('artifact',features=features,ref_id=REF),'rejected')

    def test_actual_routes(self):
        if not B3.is_file():
            self.skipTest('Missing '+a.rel(B3))
        absolute=a.design('L1')[2]
        if not absolute.is_file():
            self.skipTest('Missing '+a.rel(absolute))
        baseline,loaded=self.check(request(),'scenario',forbid=[absolute])
        self.assertEqual(loaded,[a.rel(B3)])
        for q in (request('artifact'),full_input()):
            with self.subTest(features='features' in q['anchor']):
                out,loads=self.check(q,'scenario')
                self.assertEqual(loads,[a.rel(absolute),a.rel(B3)])
                for field in ('reference_W','k','G_W','N_W'):
                    self.assertAlmostEqual(out[field],baseline[field],places=7)


if __name__=='__main__':
    unittest.main()
