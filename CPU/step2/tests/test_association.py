"""Regression and independent arithmetic checks for the paired-window analysis."""
from pathlib import Path
import sys
import unittest
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import association as a


class AssociationMethods(unittest.TestCase):
    def test_empirical_span(self):
        np.testing.assert_array_equal(a.high_levels([1,4,7,9,10]),[4,7,9,10])
        np.testing.assert_array_equal(a.high_levels([1,3,5,7,9,10]),[5,7,9,10])
        np.testing.assert_array_equal(a.high_levels([7,9,10]),[7,9,10])
        g=pd.DataFrame(dict(family=['rate']*3,scan_group_id=['one']*3,session_id=['s']*3,demand=[7,9,10]))
        levels=g.copy()
        for key in ['cpu_W','gpu_W','cpu0_W','cpu1_W']:
            g[key]=[1,2,3]
            levels[key+'_median']=g[key]
        r=a.response(g,levels)
        self.assertTrue(r.cpu_within_5pct.isna().all())

    def test_effects_and_support(self):
        x=np.array([30.,50.,60.,65.])
        y=2*x+11
        z=a.association(x,y,4)
        for k,v in dict(pearson=1,spearman=1,intercept_W=11,slope_W_per_W=2,cpu_per_100W=200,cpu_per_1000W=2000).items():
            self.assertAlmostEqual(z[k],v)
        self.assertEqual(a.association(x,y,2)['status'],'only_endpoints_or_less')
        self.assertEqual(a.association(x,y,3)['status'],'exploratory')
        small=np.array([0.,.2,.7,1.3])
        self.assertEqual(a.association(x,small,4,reference=(x,small+200))['status'],'near_constant')
        self.assertTrue(np.isnan(a.association(x,np.ones(4),4)['pearson']))

    def test_ties_and_frequency_weights(self):
        x=np.array([1,1,3,4,5])
        y=np.array([1,5,4,4,3])
        w=np.array([3,1,2,2,4])
        f=a.association(x,y,4,w)
        xx=pd.Series(np.repeat(x,w))
        yy=pd.Series(np.repeat(y,w))
        self.assertAlmostEqual(f['pearson'],xx.corr(yy))
        self.assertAlmostEqual(f['spearman'],xx.rank().corr(yy.rank()))
        self.assertAlmostEqual(f['slope_W_per_W'],np.polyfit(xx,yy,1)[0])


class AssociationOutputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x=pd.read_parquet(a.C/'scan_points.parquet')
        cls.wb=pd.read_csv(a.C/'within_between_association.csv')

    def test_identity_and_windows(self):
        x=self.x
        self.assertTrue(x.run_id.is_unique)
        self.assertTrue(x.is_primary.all() and x.eligible_pair.all())
        m=pd.read_parquet(a.A/'run_master.parquet')
        self.assertEqual(set(x.run_id),set(m.loc[m.eligible_C,'run_id']))
        self.assertTrue(x.coverage.ge(.95-1e-8).all())
        np.testing.assert_allclose(x.cpu_W,x.cpu0_W+x.cpu1_W)
        np.testing.assert_allclose(x.loc[x.family=='rate','duration_s'],180)
        np.testing.assert_allclose(x.cpu_J,x.cpu_W*x.valid_s)
        np.testing.assert_allclose(x.gpu_J,x.gpu_W*x.valid_s)
        self.assertEqual(set(x.label_status),{'proxy_only'})

    def test_request_boundaries(self):
        b=pd.read_csv(a.C/'request_semantics_audit.csv')
        self.assertEqual(len(b),2426)
        self.assertEqual(b.client_status.eq('missing_result').sum(),2)
        self.assertTrue(b[b.family!='finite'].Q_completed.isna().all())
        self.assertTrue(b[['lambda_sent','lambda_admitted','dropped','timed_out']].isna().all().all())
        self.assertTrue(b[b.family=='offline'].lambda_config.isna().all())
        self.assertFalse(b.loc[b.client_status=='missing_result','eligible_C'].any())
        ok=b.Q_completed.notna()
        np.testing.assert_allclose(b.loc[ok,'Q_completed']*b.loc[ok,'duration_benchmark_s'],b.loc[ok,'completed'])

    def test_centering_and_slopes(self):
        for f,t in self.x.groupby('family'):
            for scope,cols in [('pooled',[]),('within',['scan_group_id']),('within_condition',a.CELL)]:
                if f=='rate' and scope=='within_condition':
                    self.assertTrue(t.cpu_W_condition.isna().all())
                    continue
                b=t[['cpu_W','gpu_W']]
                if cols:
                    b=b-t.groupby(cols)[list(b)].transform('mean')
                z=self.wb[(self.wb.family==f)&(self.wb.scope==scope)].iloc[0]
                self.assertEqual(z.n_runs,len(b))
                self.assertAlmostEqual(b.cpu_W.corr(b.gpu_W),z.pearson)
                self.assertAlmostEqual(b.cpu_W.rank().corr(b.gpu_W.rank()),z.spearman,places=5)
                self.assertAlmostEqual(np.polyfit(b.gpu_W,b.cpu_W,1)[0],z.slope_W_per_W)
            self.assertTrue(self.wb.loc[(self.wb.family==f)&(self.wb.scope=='between'),'pearson'].isna().all())

    def test_leave_cell_and_variance(self):
        v=pd.read_csv(a.C/'variance_decomposition.csv')
        for (f,k),z in v.groupby(['family','metric']):
            self.assertAlmostEqual(z.variance_W2.sum(),self.x.loc[self.x.family==f,k].var())
            self.assertAlmostEqual(z.share_pct.sum(),100.)
        q=pd.read_csv(a.C/'condition_influence.csv')
        for _,t in q.groupby('family'):
            z=t.iloc[0]
            x=self.x[(self.x.family==z.family)&~self.x.run_id.isin(z.omitted_runs.split(';'))]
            self.assertEqual(len(x),z.n_runs)
            self.assertAlmostEqual(x.cpu_W_condition.corr(x.gpu_W_condition),z.pearson)

    def test_repeats_and_high_segments(self):
        r=pd.read_csv(a.C/'demand_response_summary.csv')
        d=pd.read_csv(a.C/'repeat_differences.csv')
        self.assertEqual(d.n_runs.sum(),len(self.x))
        self.assertTrue(d[d.family=='rate'].cpu_W_range.isna().all())
        self.assertTrue(d[d.family=='offline'].n_runs.eq(3).all())
        high=r[r.segment=='high']
        self.assertEqual(len(high),self.x.scan_group_id.nunique())
        for z in high.itertuples():
            g=self.x[self.x.scan_group_id==z.scan_group_id]
            y=g.groupby('demand').cpu_W.median()
            y=y[y.index>=y.index.max()*.5]
            self.assertEqual(len(y),z.n_levels)
            self.assertTrue(len(y)>=3 and y.index.max()>=2*y.index.min())
            self.assertAlmostEqual(z.cpu_range_pct,100*(y.max()-y.min())/y.median())
            self.assertAlmostEqual(z.cpu_slope_W_per_unit,np.polyfit(y.index,y,1)[0])

    def test_figure_provenance(self):
        idx=pd.read_csv(a.FIG/'figure_index.csv')
        self.assertEqual(len(idx),25)
        self.assertTrue(idx.figure_id.is_unique)
        self.assertEqual(set(idx.script_sha256),{a.sha(a.__file__)})
        self.assertEqual(set(idx.source_sha256),{a.sha(a.C/'scan_points.parquet')})
        for row in idx.itertuples():
            self.assertEqual(row.n_runs,len(row.run_ids.split(';')))
            for path in [row.png,row.svg]:self.assertGreater((ROOT/path).stat().st_size,5000)
        for _,part in idx.groupby('case_type'):
            runs=[run for value in part.run_ids for run in value.split(';')]
            self.assertCountEqual(runs,self.x.run_id.to_list())


if __name__=='__main__':
    unittest.main()
