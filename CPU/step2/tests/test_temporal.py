"""Synthetic boundary tests and independent checks against delivered profiles."""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import temporal as t


class IntegrationTests(unittest.TestCase):
    def test_irregular_overlap_and_tails(self):
        s=t.Signal([0,.2,1.2],[.2,1.2,2.4],[50,100,150])
        b=t.aggregate(s,2.4,1.)
        np.testing.assert_allclose(b.joules[:,0],[90,140,60])
        np.testing.assert_array_equal(b.valid(),[True,True,False])
        w,check=t.balance(s,b,["cpu"])
        np.testing.assert_allclose(w,[.2,1,.8])
        self.assertAlmostEqual(check[0]["raw_used_J"],230.)
        self.assertAlmostEqual(check[0]["raw_all_J"],290.)
        self.assertAlmostEqual(t.distribution(s.watts[:,0],w)["mean_W"],115.)
        clipped=s.clip(.5,1.7)
        np.testing.assert_allclose(clipped.dt,[.7,.5])
        self.assertAlmostEqual(clipped.energy[0],145.)

    def test_asynchronous_and_missing(self):
        c=t.Signal([0,.8,1.6],[.8,1.2,2.],[10,20,30])
        g=t.Signal([.1,1.5],[1.1,2.2],[100,200])
        both=c.intersect(g)
        np.testing.assert_allclose(both.dt,[.7,.3,.4])
        np.testing.assert_allclose(both.energy,[25,180])
        b=t.aggregate(both,2.,1.)
        np.testing.assert_allclose(b.covered,[.9,.5])
        np.testing.assert_allclose(b.watts,[[(.7*10+.2*20)/.9,100],[28,180]])
        self.assertFalse(b.valid().any())
        np.testing.assert_array_equal(b.valid(.90),[True,False])
        self.assertEqual(t.pair_stats(b,True)["reason"],"too_few_bins")
        with self.assertRaises(ValueError):
            t.aggregate(both,2.,.1,minimum_period=.2)

    def test_gaps_not_bridged_or_added(self):
        start=np.arange(9,dtype=float)
        end=start+1
        start[3]+=.04
        start[6]+=.12
        s=t.Signal(start,end,np.r_[np.repeat(20.,3),np.repeat(100.,3),np.repeat(400.,3)])
        b=t.aggregate(s,9.,1.)
        self.assertEqual((b.valid(.90).sum(),b.valid(.95).sum(),b.valid(1.).sum()),(8,8,7))
        self.assertTrue(b.profile(["cpu"]).loc[3,"coverage_conditional"])
        self.assertAlmostEqual(b.covered[3],.96)
        self.assertAlmostEqual(b.joules[3,0],96.)
        self.assertAlmostEqual(b.watts[3,0],100.)
        self.assertEqual(t.ramps(b)["abs_max_W"],0.)
        self.assertEqual(t.ramps(b)["n_adjacent"],4)
        self.assertEqual(t.ramps(b,boundaries=[1.])["n_adjacent"],3)
        raw=t.aggregate(s,9.)
        self.assertEqual(t.ramps(raw)["abs_max_W"],0.)

    def test_edge_support(self):
        x=t.Signal([0],[1],[0]).clip(1,3)
        y=t.Signal([0],[1],[42])
        empty=x.intersect(y)
        self.assertEqual(len(empty.left),0)
        b=t.aggregate(empty,2.,1.)
        self.assertFalse(np.any(b.valid()))
        self.assertTrue(np.isnan(b.watts).all())
        t.balance(empty,b,["cpu","gpu"])
        for s in [([1,0],[2,1],[4,5]),([0,.5],[1.,1.5],[4,5]),([0],[1],[-1]),([0],[1],[np.nan])]:
            with self.assertRaises(ValueError):
                t.Signal(*s)

    def test_180s_means_three_minute_bins(self):
        s=t.Signal(np.arange(180),np.arange(1,181),np.linspace(2,41,180))
        b=t.aggregate(s,180,60)
        self.assertEqual(b.valid().sum(),3)
        d=t.distribution(b.watts[:,0],b.covered)
        self.assertEqual(d["status"],"endpoints_only")
        self.assertNotIn("std_W",d)
        self.assertFalse(b.profile(["cpu"]).eligible_distribution.any())
        self.assertTrue(np.isnan(t.ramps(b)["abs_p95_W"]))
        self.assertEqual(t.distribution(np.array([7]),np.ones(1))["status"],"mean_only")

    def test_dense_vs_direct(self):
        rng=np.random.default_rng(17)
        cuts=np.cumsum(np.r_[0,rng.uniform(.03,.2,500)])
        y=rng.uniform(0,400,size=500)
        keep=rng.random(500)>.03
        s=t.Signal(cuts[:-1][keep],cuts[1:][keep],y[keep])
        for width in [1.,5.,10.,30.,60.]:
            b=t.aggregate(s,cuts[-1],width)
            for a,e,c,j in zip(b.left,b.right,b.covered,b.joules[:,0]):
                overlaps=np.maximum(0,np.minimum(e,s.right)-np.maximum(a,s.left))
                self.assertAlmostEqual(overlaps.sum(),c,places=8)
                self.assertAlmostEqual(overlaps@s.watts[:,0],j,places=7)
            t.balance(s,b,["cpu"])


class DiagnosticTests(unittest.TestCase):
    def test_distribution(self):
        d=t.distribution(np.array([1.,2.,3.,4.,5.]),np.array([1.,1.,2.,3.,3.]))
        self.assertAlmostEqual(d["mean_W"],3.6)
        self.assertEqual(d["median_W"],4.)
        self.assertAlmostEqual(d["std_W"]**2,1.64)
        self.assertAlmostEqual(d["std_W"],d["oracle_mean_rmse_W"])
        self.assertLessEqual(d["oracle_median_mae_W"],d["oracle_mean_mae_W"])
        d=t.distribution(np.zeros(6),np.ones(6))
        self.assertTrue(np.isnan(d["cv"]))
        self.assertEqual(d["range_W"],0.)

    def test_dynamics_and_low_span(self):
        c=np.array([20,40,40,10,60,70.])
        g=2*c+30
        w=np.array([1.,2.,3.,1.,.1,.1])
        r=t.coeff(c,g,w)
        self.assertAlmostEqual(r["spearman"],1.)
        self.assertAlmostEqual(r["per100_W"],50.)
        self.assertTrue(np.isnan(t.coeff(np.ones(6),g,w)["pearson"]))
        self.assertIn("near_constant",t.coeff(c,np.linspace(1000,1001,6),w)["reason"])
        b=t.aggregate(t.Signal(np.arange(6),np.arange(1,7),np.column_stack((c,g))),6,1)
        self.assertTrue(np.isnan(t.pair_stats(b,False)["delta_mean"]))
        self.assertAlmostEqual(t.pair_stats(b,True)["delta_mean"],np.mean(np.abs(c-c.mean())/(c+g)))

    def test_lag_sign_guards(self):
        c=np.random.default_rng(4).uniform(10,40,90)
        g=3*np.roll(c,2)+22
        s=t.Signal(np.arange(90),np.arange(1,91),np.c_[c,g])
        b=t.aggregate(s,90,1)
        self.assertEqual(t.lag_curve(b,False,True)[0]["reason"],"sync_not_verified")
        self.assertEqual(t.lag_curve(b,True,False)[0]["reason"],"outside_active")
        curve=t.lag_curve(b,True,True)
        self.assertEqual([r["lag_s"] for r in curve if r["peak"]],[2.])
        d=t.lag_curve(b,True,True,[30,60])
        self.assertEqual(next(r for r in d if r["lag_s"]==2)["n_pairs"],84)
        self.assertFalse(any(r["peak"] for r in t.lag_curve(t.aggregate(s,90,5),True,True)))



class InMemoryProtocol(unittest.TestCase):
    def test_synthetic_complete_chain(self):
        """All windows from the same session clock; outputs isolated under a temporary test directory."""
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import StringIO
        # Off-grid starts test event anchoring. Half-second readings, three runs, different scales.
        sec=np.arange(0,1400,.5)
        raw=dict(cpu=t.Signal(sec,sec+.5,200+np.cos(sec)),
                 gpu=t.Signal(sec,sec+.5,1600+70*np.sin(sec)))
        rows=[]
        for i,duration in enumerate([15.,180.,360.]):
            a=.2+i*400
            y,g=[s.clip(a,a+duration).energy[0]/duration for s in raw.values()]
            rows.append(dict(run_id=f"X{i}",window_id=f"W{i}",session_id="S",host_id="H",
                             family="rate",start_s=a,end_s=a+duration,eligible_cpu=True,eligible_pair=True,
                             is_primary=True,window_type="steady_candidate",demand=i+1,label_status="proxy_only",
                             cpu_W=y,gpu_W=g,scan_group_id="G"))
        w=pd.DataFrame(rows)
        with TemporaryDirectory(dir=t.OUT) as tmp:
            p=Path(tmp)
            with patch.object(t,"OUT",p),patch.object(t,"PROFILES",p/"multiscale_profiles"), \
                 patch.object(t,"signals",return_value=raw),redirect_stdout(StringIO()):
                t.numeric(w)
                t.summary_tables()
                registered=t.representative_cases(w)
            self.assertEqual(registered.query("case_type=='planned'").run_id.tolist(),["X0","X1","X2"])
            view=pd.read_parquet(p/"multiscale_profiles/paired.parquet")
            self.assertFalse(view.duplicated(["window_id","scale","bin_id"]).any())
            minute=view.query("scale=='60s' and eligible_distribution")
            self.assertEqual(set(minute.window_id),{"W2"})
            quality=pd.read_csv(p/"scale_summary_all.csv")
            primary=quality.query("weighting=='run' and stream=='cpu' and scale=='60s'").iloc[0]
            self.assertEqual((primary.n_runs,primary.n_bins),(1,6))
            np.testing.assert_allclose(pd.read_parquet(p/"matched_windows.parquet").change_mean_W,
                                       0,atol=1e-8)


@unittest.skipUnless((t.OUT/"energy_consistency.csv").exists(),"Measured outputs required")
class CheckPublishedProfiles(unittest.TestCase):
    """Recalculate from the released interval tables without calling production math."""
    def test_raw_direct_integrals(self):
        w=pd.read_parquet(t.DATA/"window_power.parquet")
        metrics=pd.read_parquet(t.OUT/"temporal_metrics.parquet")
        metrics=metrics[metrics.stream.eq("cpu")]
        for rid in ("rate_000012","finite_000059","offline_000739"):
            r=w[w.run_id.eq(rid)&w.is_primary].iloc[0]
            raw=pd.read_parquet(t.DATA/"timeseries"/(r.session_id+"_cpu.parquet"))
            x=raw[raw.valid&(raw.t1_s>r.start_s)&(raw.t0_s<r.end_s)]
            watts=(x.cpu0_W+x.cpu1_W).to_numpy()
            profile=pd.read_parquet(t.PROFILES/"cpu.parquet",filters=[("window_id","=",r.window_id)])
            for k in [1,5,10,30,60]:
                block=profile[profile.scale.eq(str(k)+"s")]
                used=[]
                for b in block.itertuples():
                    l=np.maximum(x.t0_s.to_numpy(),r.start_s+b.t0_s)
                    u=np.minimum(x.t1_s.to_numpy(),r.start_s+b.t1_s)
                    dt=np.maximum(0.,u-l)
                    self.assertAlmostEqual(dt.sum(),b.covered_s,places=7)
                    self.assertAlmostEqual(dt@watts,b.cpu_J,places=6)
                    if b.valid:used.append((dt.sum(),dt@watts/dt.sum()))
                m=metrics[metrics.window_id.eq(r.window_id)&metrics.scale.eq(str(k)+"s")].iloc[0]
                self.assertEqual(len(used),m.n_bins)
                if len(used)>=5:
                    dt,y=np.array(used).T
                    mu=np.average(y,weights=dt)
                    self.assertAlmostEqual(np.average(abs(y-mu),weights=dt),m.oracle_mean_mae_W,places=7)
                    self.assertAlmostEqual(np.sqrt(np.average((y-mu)**2,weights=dt))/mu,m.cv,places=7)
                else:
                    self.assertTrue(np.isnan(m.std_W))

    def test_association_and_failure(self):
        refs=pd.read_csv(t.OUT/"temporal_cpu_gpu_association.csv")
        v=refs[refs.is_primary&refs.scale.eq("1s")&refs.pearson.notna()]
        self.assertEqual(v.groupby("family").size().to_dict(),{"rate":162,"finite":927,"offline":597})
        for a in v.groupby("family").head(2).itertuples():
            df=pd.read_parquet(t.PROFILES/"paired.parquet",filters=[
                    ("window_id","=",a.window_id),("scale","=","1s"),("eligible_distribution","=",True)])
            x,y,dt=df.gpu_W.to_numpy(),df.cpu_W.to_numpy(),df.covered_s.to_numpy()
            cm=np.cov(x,y,aweights=dt,ddof=0)
            self.assertAlmostEqual(cm[0,1]/np.sqrt(cm[0,0]*cm[1,1]),a.pearson)
            self.assertAlmostEqual(cm[0,1]/cm[0,0],a.slope_W_per_W)
            d=np.average(abs(y-np.average(y,weights=dt))/(x+y),weights=dt)
            self.assertAlmostEqual(a.delta_mean,d)
        ex=pd.read_parquet(t.PROFILES/"cpu.parquet",filters=[("window_id","=","offline_000739__inference_active"),
                                                              ("scale","=","native")])
        center=(ex.t0_s+ex.t1_s)/2
        rate=ex.cpu_W.diff()/center.diff()
        idx=rate.abs().idxmax()
        self.assertAlmostEqual(rate[idx],2698.54219787,places=5)
        self.assertTrue(ex.t1_s[idx-1]-ex.t0_s[idx-1]<.03 and ex.t1_s[idx-2]-ex.t0_s[idx-2]>.26)

    def test_global_support(self):
        e=pd.read_csv(t.OUT/"energy_consistency.csv")
        for k in ["all","used"]:
            np.testing.assert_allclose(e["raw_"+k+"_J"],e["binned_"+k+"_J"],atol=1e-6,rtol=1e-8)
        s=pd.read_csv(t.OUT/"scale_summary_all.csv").query("is_primary & stream=='cpu' & weighting=='run'")
        for scale,n in [("native",2424),("1s",2424),("10s",664),("30s",200),("60s",0)]:
            self.assertEqual(s[s.scale.eq(scale)].n_runs.sum(),n)
        paired=pd.read_parquet(t.OUT/"matched_windows.parquet")
        np.testing.assert_allclose(paired.native_mean_W,paired.target_mean_W,rtol=1e-8,atol=1e-6)
        self.assertTrue((paired.change_cv<1e-7).all())
