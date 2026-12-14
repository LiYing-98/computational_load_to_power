"""CPU_step2 E tests. Synthetic design checks and independent real-data calculations."""
import hashlib
import json
import sys
import unittest
from pathlib import Path
from statistics import median_low

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import simplify as e


def fixture():
    x=np.arange(1.,21.)
    g=x[::1]*0+np.array([30,31,39,32,38]*4)
    return pd.DataFrame(dict(family='rate',state='steady_candidate',label_status='proxy_only',
                  hardware_key='K',session_id='s',host_id='h',lambda_config=x,gpu_W=g,
                  cpu_W=50+3*x-.2*g,run_id=[f'run{i}' for i in x],window_id=[f'w{i}' for i in x],
                  start_s=x*15,end_s=x*15+10,scan_group_id=np.where(x<=10,'a','b'),
                  config_id=x.astype(str),context_key=np.where(x<=10,'a','b'),
                  batch_size=np.nan,max_output_tokens=np.nan,dataset=np.where(x<=10,'x','y'),
                  eligible_cpu=True,eligible_pair=True,paired=True,admitted=True,delta_allowed=True))


class TestSimplify(unittest.TestCase):
    def test_alpha_beta(self):
        p=e.normalization
        status=dict(label='proxy_only',sockets_confirmed=True,compatible=True)
        self.assertTrue(np.isnan(p(300,'alpha_TDP',reference=700,**status)[0]))
        status['label']='verified_full_cpu'
        self.assertTrue(np.isnan(p(300,'alpha_TDP',reference=None,**status)[0]))
        self.assertAlmostEqual(p(800,'alpha_TDP',reference=700,**status)[0],8/7)
        self.assertAlmostEqual(p(50,'beta_system',reference=700,idle=100,**status)[0],-1/12)
        self.assertTrue(np.isnan(p(300,'beta_loaded',reference=100.5,idle=100,**status)[0]))
        status['compatible']=False
        self.assertTrue(np.isnan(p(300,'alpha_stress',reference=700,**status)[0]))

    def test_group_and_order_isolation(self):
        d=fixture()
        with self.assertRaises(ValueError):e.validate_split(d,d,'run_id')
        with self.assertRaises(ValueError):e.validate_split(d.iloc[:15],d.iloc[15:],'session_id')
        with self.assertRaises(ValueError):e.plan_roles(d)
        roles=e.plan_roles(d.drop(columns=['gpu_W','cpu_W']))
        a=roles.query("evaluation=='condition' and role=='holdout'")
        self.assertEqual(set(a.level),{3,8,13,18})
        b=roles[roles.evaluation!='condition']
        self.assertFalse(set(a.run_id)&set(b.run_id))
        self.assertLess(b.query("evaluation=='forward' and role=='development'").end_s.max(),
                        b.query("evaluation=='forward' and role=='holdout'").start_s.min())

    def test_weighted_location_and_slopes(self):
        d=fixture().iloc[:6].copy()
        d['session_id']=['a','a','a','a','a','b']
        d['cpu_W']=[1,2,3,4,5,99]
        self.assertEqual(e.train_model(d,'M0')['intercept_W'],5)
        self.assertAlmostEqual(e.clustered_weight(d.session_id)[-1],.5)
        d=fixture()
        p=e.train_model(d,'M3_adjusted')
        self.assertAlmostEqual(p['intercept_W'],50)
        self.assertAlmostEqual(p['slopes']['lambda_config'],3)
        self.assertAlmostEqual(p['slopes']['gpu_W'],-.2)
        d['cpu_W']=40.
        self.assertEqual(e.train_model(d,'M2')['fit_status'],'unsupported_small_training_response')
        d['gpu_W']=20.
        self.assertEqual(e.train_model(d,'M3')['fit_status'],'unsupported_training_span')

    def test_prediction_domain(self):
        d=fixture()
        p=e.train_model(d,'M2')
        row=d.iloc[0].to_dict()
        with self.assertRaises(ValueError): e.predict(p,row)
        row.pop('cpu_W')
        self.assertEqual(e.predict(p,dict(row,hardware_key='unexpected'))['support_status'],'unsupported_hardware_key')
        self.assertEqual(e.predict(p,dict(row,label_status='verified_full_cpu'))['support_status'],'unsupported_label_status')
        self.assertEqual(e.predict(p,dict(row,lambda_config=np.inf))['support_status'],'unsupported_lambda_config')
        z=e.predict(p,dict(row,lambda_config=23))
        self.assertEqual(z['nearest_lambda_req_s'],3.)
        self.assertEqual(z['support_status'],'extrapolation')
        self.assertEqual(e.predict(p,dict(row,lambda_config=3.5))['lambda_status'],'interpolation')

    def test_freeze_then_join(self):
        d=fixture()
        d['evaluation']='condition'
        d['level']=d.lambda_config
        train=d.iloc[:16]
        test=d.iloc[16:].drop(columns='cpu_W')
        out,params,members=e.estimate_fold(train,test)
        pred=pd.concat(out,ignore_index=True)
        self.assertEqual(len(pred),len(test)*6)
        self.assertFalse(e.NO_LABEL.intersection(pred))
        self.assertTrue(set(r['run_id'] for r in members).isdisjoint(test.run_id))
        y=d.set_index('window_id').cpu_W.to_dict()
        z=e.score_rows(pred,y)
        self.assertAlmostEqual(z.query("candidate=='M3_adjusted'").abs_error_W.max(),0.)
        t=z.query("candidate=='M0'")
        self.assertAlmostEqual(e.metrics(t,'run')['mae_W'],np.mean(np.abs(t.cpu_W-median_low(train.cpu_W))))
        with self.assertRaises(ValueError):e.estimate_fold(train,d.iloc[16:])

    def test_invalid_denominators(self):
        d=pd.DataFrame(dict(window_id=['a','b','c'],gpu_W=[1.,0.,3.],prediction_W=[1.,1.,1.],
                            delta_allowed=[False,True,True]))
        y=e.score_rows(d,{'a':1.,'b':0.,'c':2.})
        self.assertTrue(np.isnan(y.delta.iloc[0]))
        self.assertTrue(np.isnan(y.delta.iloc[1]))
        self.assertTrue(np.isnan(y.ape.iloc[1]))
        self.assertEqual(y.delta.iloc[2],.2)


@unittest.skipUnless((e.SPL/'assignment.parquet').exists(),'no observed metadata')
class TestRealDesign(unittest.TestCase):
    def test_primary_holdout(self):
        roles=e.assignments()
        j=roles[roles.evaluation=='condition']
        self.assertEqual(j.run_id.nunique(),2426)
        self.assertEqual(len(j[j.role=='missing_event_window']),2)
        t=j[j.role=='holdout']
        self.assertEqual(t.groupby('family').size().to_dict(),dict(rate=40,finite=215,offline=240))
        self.assertFalse(set(t.run_id)&set(roles.loc[roles.evaluation!='condition','run_id']))
        for _,g in j.groupby('family'):
            self.assertFalse(set(g[g.role=='development'].config_id)&set(g[g.role=='holdout'].config_id))
            self.assertFalse(set(g[g.role=='development'].level)&set(g[g.role=='holdout'].level))
            self.assertEqual(g.session_id.nunique(),1)


@unittest.skipUnless((e.E/'scoring_receipt.json').is_file(),'no authorized scoring')
class TestRealSimplification(unittest.TestCase):
    def test_frozen_chain_and_scores(self):
        read=lambda name:json.loads((e.E/name).read_bytes())
        pre=read('prediction_receipt.json')
        score=read('scoring_receipt.json')
        self.assertLessEqual(read('candidate_lock.json')['frozen_utc'],pre['frozen_utc'])
        self.assertLessEqual(pre['frozen_utc'],score['frozen_utc'])
        for record in [pre,score]:
            for name,digest in record['sha256'].items():
                self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),digest)
        z=pd.read_parquet(e.E/'holdout_predictions_frozen.parquet')
        self.assertFalse(set(['cpu_W','ape','delta','error_W'])&set(z))
        p=pd.read_parquet(e.E/'predictions.parquet')
        self.assertEqual(len(z),len(p))
        np.testing.assert_allclose(p.prediction_W,z.prediction_W,equal_nan=True)
        obs=pd.read_parquet(e.A/'window_power.parquet')
        raw=obs[obs.is_primary&obs.family.isin(['rate','finite','offline'])].set_index('run_id')
        np.testing.assert_allclose(raw.loc[p.run_id].cpu_W,p.cpu_W)
        self.assertTrue(p.label_status.eq('proxy_only').all())
        np.testing.assert_allclose(p.error_W,p.prediction_W-p.cpu_W,equal_nan=True)
        norms=pd.read_parquet(e.E/'normalized_power.parquet')
        self.assertTrue(norms.ratio.isna().all())
        self.assertEqual(len(norms),4*raw.eligible_pair.sum())

    def test_independent_parameters(self):
        raw=pd.read_parquet(e.A/'window_power.parquet')
        raw=raw[raw.is_primary&raw.family.isin(['rate','finite','offline'])].set_index('run_id')
        z=pd.read_parquet(e.E/'holdout_predictions_frozen.parquet')
        train=pd.read_csv(e.SPL/'training_membership.csv')
        tests=set(z[z.evaluation=='condition'].run_id)
        self.assertFalse(set(train.run_id)&tests)
        models=json.loads((e.PAR/'training_parameters.json').read_bytes())['models']
        for m in models:
            ids=train[train.fit_id==m['fit_id']].run_id
            rows=z[z.fit_id==m['fit_id']]
            self.assertFalse(set(rows.run_id)&set(ids))
            self.assertEqual(m['n_train'],len(ids))
            self.assertEqual(hashlib.sha256('\n'.join(sorted(ids)).encode()).hexdigest(),m['train_runs_sha256'])
            if m['fit_status']!='fit':
                self.assertTrue(rows.prediction_W.isna().all())
                continue
            target=raw.loc[ids].cpu_W.to_list()
            if not m['terms']:
                self.assertAlmostEqual(median_low(target),m['intercept_W'])
            pred=np.full(len(rows),m['intercept_W'],dtype=float)
            for k,v in m['slopes'].items():
                pred+=rows[k].to_numpy(float)*v
            np.testing.assert_allclose(rows.prediction_W,pred,atol=1e-8)
            if m['terms']:
                xy=raw.loc[ids].copy()
                if 'lambda_config' not in xy:
                    xy['lambda_config']=pd.read_csv(e.A/'design.csv').set_index('run_id').loc[ids].lambda_config
                trainpred=np.full(len(ids),m['intercept_W'],dtype=float)
                for k,v in m['slopes'].items():
                    trainpred+=xy[k].to_numpy(float)*v
                self.assertLessEqual(np.mean(abs(trainpred-target)),np.mean(abs(median_low(target)-np.array(target)))+1e-7)

    def test_recompute_metrics(self):
        p=pd.read_parquet(e.E/'predictions.parquet')
        for row in pd.read_csv(e.E/'evaluation_metrics.csv').itertuples():
            q=p[(p.evaluation==row.evaluation)&(p.family==row.family)&(p.candidate==row.candidate)]
            if row.support!='full':
                q=q[q.support_status==row.support]
            self.assertEqual(row.n_eval,len(q))
            d=q.dropna(subset=['prediction_W'])
            self.assertEqual(row.n_scored,len(d))
            if not len(d):
                continue
            self.assertEqual(d.session_id.nunique(),1)
            errors=(d.prediction_W-d.cpu_W).to_numpy()
            self.assertAlmostEqual(abs(errors).mean(),row.mae_W)
            self.assertAlmostEqual(errors.mean(),row.bias_W)
            self.assertAlmostEqual(np.sqrt(np.mean(errors**2)),row.rmse_W)
            self.assertAlmostEqual(np.sort(abs(errors))[int(np.ceil(.95*len(errors)))-1],row.abs_p95_W)
            self.assertAlmostEqual(np.max(abs(errors)),row.max_abs_W)
            if row.n_delta:
                self.assertAlmostEqual(np.mean(abs(errors)/(d.cpu_W+d.gpu_W)),row.delta_mean)
        cuts=pd.read_csv(e.E/'support_and_thresholds.csv')
        for row in cuts[cuts.scale=='window'].itertuples():
            q=p[(p.evaluation==row.evaluation)&(p.family==row.family)&(p.candidate==row.candidate)]
            field={'absolute_W':'abs_error_W','relative':'ape','delta':'delta'}[row.metric]
            self.assertEqual(int(q[field].le(row.threshold).sum()),row.n_pass)
            if row.n_valid:
                self.assertAlmostEqual(row.n_pass/row.n_valid,row.run_fraction)
                self.assertAlmostEqual(row.n_pass/row.n_valid,row.session_fraction)


if __name__=='__main__':
    unittest.main()
