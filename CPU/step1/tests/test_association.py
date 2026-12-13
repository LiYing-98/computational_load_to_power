"""Independent checks on synthetic data, plus data-backed checks when T2/T4 exist."""
import unittest
from pathlib import Path
import sys

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import association as bc


def sample():
    d = pd.DataFrame({
        "scan_group_id": ["A"]*4+["B"]*5,
        "model_id":["M"]*4+["N"]*5,
        "max_num_seqs":[1,2,3,4,1,2,2,3,4],
        "num_request_repeats":[1,1,1,1,1,1,2,1,1],
        "num_gpus":[1]*4+[2]*5,
        "P_GPU_W":[100,200,300,400,200,400,600,800,1000],
        "P_proxy_W":[140,130,120,110,230,210,190,170,150],
        "split":"development", "task":"t", "comparison_quality":"conditional",
        "is_stable":True, "eligible_proxy":True, "paper_row_id":range(9), "run_id":list("abcdefghi"),
        "run_key":list("ABCDEFGHI"), "Q":range(9), "Q_tok":range(9)})
    d["proxy_to_gpu"] = d.P_proxy_W/d.P_GPU_W
    d["proxy_share"] = d.P_proxy_W/(d.P_GPU_W+d.P_proxy_W)
    d["per_gpu_W"] = d.P_GPU_W/d.num_gpus
    return d


class TestBC(unittest.TestCase):
    def test_generation_and_selection(self):
        d = sample()
        bc.validate_stable(d)
        self.assertGreater(d.proxy_to_gpu.iat[0],1)
        self.assertAlmostEqual(d.proxy_share.iat[0],140/240)
        for k,value in [("proxy_share",1),("run_id","b"),("P_GPU_W",0),("split","confirmatory"),("P_proxy_W",-1)]:
            z = d.copy()
            z.loc[0,k]=value
            with self.assertRaises((ValueError,AssertionError),msg=k):
                bc.validate_stable(z)

    def test_distribution(self):
        x = [1,2,10,np.nan]
        a = bc.distribution(x,["m","m","n","o"],"run_equal")
        self.assertAlmostEqual(a["median"],2)
        self.assertAlmostEqual(a["sd"],np.sqrt(73/3))
        self.assertEqual(a["iqr"],4.5)
        b = bc.distribution(x,["m","m","n","o"],"model_equal")
        self.assertEqual(b["coverage"],.75)
        self.assertEqual(b["n_valid"],3)
        self.assertEqual(b["mean"],5.75)
        self.assertAlmostEqual(b["sd"],np.sqrt((4.75**2+3.75**2+2*4.25**2)/2.5))
        self.assertEqual(b["median"],2)
        self.assertEqual(b["p75"],10)
        self.assertAlmostEqual(b["cv"],b["sd"]/5.75)

    def test_ranges_and_ties(self):
        self.assertEqual(bc.scan_tier(2,[100,110,120]),"two_points")
        self.assertEqual(bc.scan_tier(3,[100,110,120]),"exploratory")
        self.assertEqual(bc.scan_tier(4,[100,100.1,100.2,100.3]),"insufficient_gpu_range")
        self.assertEqual(bc.scan_tier(4,[100,110,120,130]),"primary")
        self.assertEqual(bc.fit_pair([10,20,30],[500,500,502])["reason"],"insufficient_proxy_range")
        self.assertEqual(bc.fit_pair([10,20,np.nan],[5,10,15])["reason"],"fewer_than_three_complete_points")
        z = bc.fit_pair([2,4,4,8],[5,9,13,17],origin=True)
        self.assertAlmostEqual(z["spearman"],np.sqrt(.9))
        self.assertAlmostEqual(z["slope"],36/19)
        self.assertAlmostEqual(z["pearson"],36/np.sqrt(19*80))
        self.assertAlmostEqual(z["origin_slope"],234/100)
        e = np.array([5,9,13,17])-11-(36/19)*(np.array([2,4,4,8])-4.5)
        self.assertAlmostEqual(z["ols_mae_W"],np.mean(abs(e)))
        self.assertAlmostEqual(z["ols_rmse_W"],np.sqrt(np.mean(e*e)))

    def test_centering_and_repeats(self):
        d = sample()
        per,v,p = bc.scan_outputs(d)
        self.assertTrue((per.tier=="primary").all())
        self.assertEqual(v.proxy_range_W.tolist(),[30,80])
        self.assertEqual(v.proxy_endpoint_delta_W.tolist(),[-30,-80])
        self.assertEqual(v.direction.tolist(),["opposite","opposite"])
        self.assertAlmostEqual(v.proxy_relative_range.iat[0],30/125)
        self.assertAlmostEqual(v.proxy_iqr_W.iat[0],15)
        np.testing.assert_allclose(p.proxy_delta_W,[15,5,-5,-15,40,20,0,-20,-40])
        np.testing.assert_allclose(p.gpu_delta_W,[-150,-50,50,150,-400,-200,0,200,400])
        self.assertAlmostEqual(bc.relation(d,bc.G,"within")["slope"],-.1)
        self.assertTrue(np.isnan(bc.relation(d,bc.G,"between")["pearson"]))
        rows,s = bc.repeat_sensitivity(d,"development")
        r = s[s.level=="within"].set_index("scenario")
        self.assertEqual(r.loc["C_medians","n_points"],8)
        self.assertEqual(r.loc["C_medians","n_source_runs"],9)
        self.assertEqual(r.loc["fixed_repeats","n_source_runs"],8)
        self.assertEqual(rows.shape[0],9)
        self.assertAlmostEqual(r.loc["fixed_repeats","pearson"],-1)
        v = next(bc.variance_partition(d))
        self.assertAlmostEqual(v["within_ss"],4500)
        self.assertAlmostEqual(v["between_ss"],4*5/9*65**2)

    def test_protocol_and_bootstrap(self):
        d = sample()
        self.assertEqual(bc.bin_edges(d)["Q"],[2,4,6])
        self.assertEqual(bc.group_values(d,"Q",{"Q":[2,4,6]}).iat[2],"(-∞, 2]")
        self.assertTrue((bc.bootstrap_dataset(d,True,"development").status=="insufficient_models").all())
        d.loc[0,"split"]="confirmatory"
        with self.assertRaises(ValueError):
            bc.bin_edges(d)

    def test_real_centers_when_available(self):
        src = bc.C/"development/scan_points.csv"
        if not src.is_file():
            self.skipTest("Run T2 first for the data-backed check.")
        t = pd.read_csv(src)
        self.assertTrue(t.split.eq("development").all())
        self.assertTrue(t.run_id.is_unique)
        q = t[t.tier=="primary"]
        for _,z in q.groupby("scan_group_id"):
            self.assertGreaterEqual(z.max_num_seqs.nunique(),4)
            self.assertAlmostEqual(z.gpu_delta_W.sum(),0,places=7)
            self.assertAlmostEqual(z.proxy_delta_W.sum(),0,places=7)
        w = pd.read_csv(src.with_name("within_between_association.csv"))
        row = w[(w.dimension=="overall") & (w.level=="within") & (w.predictor=="P_GPU_W")].iloc[0]
        self.assertAlmostEqual(row.slope,(q.gpu_delta_W*q.proxy_delta_W).sum()/(q.gpu_delta_W**2).sum())
        self.assertAlmostEqual(row.pearson,q.gpu_delta_W.corr(q.proxy_delta_W))

    def test_real_distributions_and_associations(self):
        if not (bc.C/"scan_points.csv").exists() or not bc.SCORED.with_name("scoring_receipt.json").exists():
            self.skipTest("Full study check requires completed T4.")
        d = bc.read_eligible("full")
        p = pd.read_csv(bc.C/"scan_points.csv")
        self.assertEqual(set(p.run_id),set(d.run_id))
        self.assertEqual(set(p[p.split=="development"].run_id),set(bc.read_eligible("development").run_id))
        dist = pd.read_csv(bc.B/"distribution_summary.csv")
        for key,part in [("all",d),*d.groupby("split")]:
            t = dist[dist.split==key].set_index(["metric","weighting"])
            for metric in bc.METRICS:
                r = t.loc[(metric,"run_equal")]
                self.assertEqual(r.n_valid,len(part))
                self.assertAlmostEqual(r["median"],part[metric].median())
                self.assertAlmostEqual(r.sd,part[metric].std())
                self.assertAlmostEqual(r["mean"],part[metric].mean())
                self.assertAlmostEqual(t.loc[(metric,"model_equal"),"mean"],part.groupby("model_id")[metric].mean().mean())
        primary=[]
        for gid,z in d.groupby("scan_group_id"):
            if z.max_num_seqs.nunique()>=4 and z.P_GPU_W.max()-z.P_GPU_W.min()>=max(1,.01*z.P_GPU_W.median()):
                primary.append(gid)
        self.assertEqual(set(primary),set(p.loc[p.tier=="primary","scan_group_id"]))
        z = d[d.scan_group_id.isin(primary)]
        means = z.groupby("scan_group_id")[[bc.G,bc.Y]].mean()
        centered = z[[bc.G,bc.Y]] - means.loc[z.scan_group_id].to_numpy()
        wb = pd.read_csv(bc.C/"within_between_association.csv")
        a = wb[(wb.predictor==bc.G)&(wb.split=="all")&(wb.dimension=="overall")].set_index("level")
        for level,q in [("between",means),("within",centered),("matched_pooled",z)]:
            self.assertAlmostEqual(a.at[level,"pearson"],q.P_GPU_W.corr(q.P_proxy_W))
            self.assertAlmostEqual(a.at[level,"spearman"],q.P_GPU_W.corr(q.P_proxy_W,method="spearman"))
            self.assertAlmostEqual(a.at[level,"slope"],np.polyfit(q.P_GPU_W,q.P_proxy_W,1)[0])

    def test_real_supplementary_partition(self):
        src = bc.B/"supplemental_summary.csv"
        if not src.exists() or not bc.SCORED.with_name("scoring_receipt.json").exists():
            self.skipTest("Full study check requires completed T4.")
        sup = pd.read_csv(src)
        d = pd.read_parquet(bc.DATA/"paired_run_master.parquet",filters=[("supplemental_proxy","==",True)])
        self.assertFalse(d.is_stable.any())
        for window,col in [("steady",bc.Y),("entire","entire_P_proxy_W")]:
            x = sup[(sup.cohort=="nonstable")&(sup.window==window)&(sup.metric==bc.Y)&(sup.weighting=="run_equal")]
            self.assertEqual(x.loc[x.unstable_reason!="all","n_runs"].sum(),len(d))
            self.assertAlmostEqual(x.loc[x.unstable_reason=="all","median"].iat[0],d[col].median())
            self.assertTrue(all(":" not in r for r in x.unstable_reason))

    def test_real_cluster_percentiles_by_multiplicity(self):
        if not (bc.C/"model_cluster_bootstrap.csv").exists() or not bc.SCORED.with_name("scoring_receipt.json").exists():
            self.skipTest("Full study check requires completed T4.")
        x = pd.read_csv(bc.C/"scan_points.csv")
        x = x[x.tier=="primary"]
        z = pd.read_csv(bc.C/"model_cluster_bootstrap.csv")
        z = z[(z.split=="all")&(z.metric=="pearson")].set_index("level")
        models = sorted(x.model_id.unique())
        n = len(models)
        draws = np.random.default_rng(20261213).choice(n,(2000,n))
        multiplicity = np.array([np.bincount(a,minlength=n) for a in draws])
        def r(df,k,j):
            u,v = df[k],df[j]
            moments = pd.DataFrame(dict(n=1.,x=u,y=v,xx=u*u,yy=v*v,xy=u*v))
            by_model = moments.groupby(df.model_id).sum().loc[models]
            count,sx,sy,sxx,syy,sxy = (multiplicity @ by_model.to_numpy()).T
            return (count*sxy-sx*sy)/np.sqrt((count*sxx-sx*sx)*(count*syy-sy*sy))
        within = r(x,"gpu_delta_W","proxy_delta_W")
        between = r(x.drop_duplicates("scan_group_id"),"gpu_mean_W","proxy_mean_W")
        for level,arr in [("within",within),("between",between),("within_minus_between",within-between)]:
            np.testing.assert_allclose(np.quantile(arr,[.025,.975]),z.loc[level,["p025","p975"]].to_numpy(float),atol=1e-9)


if __name__=="__main__":
    unittest.main()

