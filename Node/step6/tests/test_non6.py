"""Independent numerical and identity tests for the retrospective X-only tables."""
from copy import deepcopy
from pathlib import Path
import csv
import itertools
import math
import random
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import non6 as n


class TestNonGPU(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d,_=n.inputs()
        cls.w,cls.p,_=n.endpoint_data(cls.d)
        cls.results=n.results(cls.d)

    def test_budget(self):
        u=n.by(self.results["fixed_B"],"group","alpha","tau")
        for group,alpha,l,h in [("BWQ",.03,573.19,633),("BWG",.03,551.24,560.85),("pooled",0,550.9,572.1)]:
            r=u[group,alpha,.05]
            self.assertEqual((r["L_W"],r["U_W"]),(l,h))
        self.assertAlmostEqual(u["pooled",.03,.05]["gap_W"],12.34)
        for row in u.values():
            points=[w for w in self.w.values() if row["group"] in ("pooled",w["deployment_id"])]
            for prefix in ("","robust_"):
                vals=[(float(w["N"+s+"_W"]),float(w["G"+t+"_W"])) for w in points for s,t in
                      (itertools.product(("_lo","_hi"),repeat=2) if prefix else [("","")])]
                b=row[prefix+"minimax_B_W"]
                losses=[max(abs(g*(1+j*row["alpha"])+b-n0)/n0 for j in (-1,1)) for n0,g in vals]
                self.assertAlmostEqual(max(losses),row[prefix+"min_tau"])
                self.assertEqual(max(losses)<=row["tau"]+1e-10,row[prefix+"feasible"])
                mid=(row[prefix+"L_W"]+row[prefix+"U_W"])/2
                self.assertEqual(max((abs(mid-(n0-g))+row["alpha"]*g)/n0 for n0,g in vals)<=row["tau"]+1e-10,
                                 row[prefix+"feasible"])

    def test_analytic_threshold(self):
        rng=random.Random(62026)
        for _ in range(24):
            pts=[dict(N=g+rng.randint(10,900),G=g,window_id=str(g)) for g in rng.sample(range(10,2500),5)]
            a=rng.random()*.1
            ans=n.budget(pts,a,.05)
            def loss(b):
                return max((abs(w['N']-w['G']-b)+a*w['G'])/w['N'] for w in pts)
            left,right=0,1000
            for i in range(100):
                m=left+(right-left)/3
                h=right-(right-left)/3
                if loss(m)<loss(h):right=h
                else:left=m
            self.assertAlmostEqual(loss((left+right)/2),ans['min_tau'],places=10)

    def test_sign_and_stress(self):
        r=n.by(self.results["bw_summary"],"model","group","region","alpha")["B_mean","pooled","all",.03]
        self.assertEqual((r["run_pass_count"],r["free_sign_hits"],r["common_sign_hits"]),(9,4,8))
        for lo,hi,y,expected in [(0,1,1,"uncertain"),(-3,0,-2,"uncertain"),(-1,2,3,"uncertain"),
                                  (-7,-2,3,"opposite"),(1,3,5,"hit"),(1,3,0,"zero_truth")]:
            self.assertEqual(n.sign_class(lo,hi,y),expected)
        for r in self.results["bw_stress"]:
            a=r["alpha"]
            if r["holdout"]=="level":
                self.assertAlmostEqual(max(abs(r["eB_W"]+k*a*r["g_given_W"]) for k in (-1,1)),r["worst_abs_W"])
            else:
                u,v=[self.w[self.p[r["test"]][t+"_window"]]["G"] for t in ("from","to")]
                for prefix in ("free","common"):
                    cases=[r["center_W"]+a*(v*j-u*i) for i,j in itertools.product((-1,1),repeat=2)
                           if prefix=="free" or i==j]
                    self.assertAlmostEqual(min(cases),r[prefix+"_lo_W"])
                    self.assertAlmostEqual(max(cases),r[prefix+"_hi_W"])
                    self.assertEqual(all(x*r["observed_N_W"]>0 for x in cases),r[prefix+"_sign_ok"])

    def test_reject_corruption(self):
        for field in ("train","test","error_W"):
            f=deepcopy(self.d["revision/blackwell/folds.csv"])
            f[0][field]=f[0]["test"] if field=="train" else "100"
            with self.assertRaises(ValueError):n.holdouts({"revision/blackwell/folds.csv":f},self.w,self.p)
        d=dict(self.d)
        d["orfeo/windows.csv"]=[dict(x,source_id="O5N") if x["window_id"]=="O5OR01" else x for x in d["orfeo/windows.csv"]]
        with self.assertRaises(ValueError):n.orfeo(d)

    def test_orfeo(self):
        r=n.by(self.results["orfeo_cost"],"pair_id")["O5OR01-O5OR02"]
        self.assertAlmostEqual(r["active_only_error_W"],128.502)
        self.assertAlmostEqual(r["dIdle_W"],-155.44728)
        for u in self.results["orfeo_points"]:
            self.assertEqual(u["inactive"]==0,u["Ginact_hi_W"]==0)
            self.assertTrue(u["omission_share_lo"]<=u["omission_share"]<=u["omission_share_hi"])
        self.assertEqual(sum(x["active_only_error_lo_W"]>0 for x in self.results["orfeo_cost"]),4)

    def test_reverse(self):
        rows=n.by(self.results["endpoints"],"pair_id","direction")
        for p in self.p:
            a,b=rows[p,"forward"],rows[p,"reverse"]
            self.assertEqual(a["delta_W"],b["cut_W"])
            self.assertEqual(b["cut_W"],b["cutG_W"]+b["cutB_W"])
            self.assertFalse(b["observed_event"])
            self.assertIsNone(b["guaranteed_cut_W"])

if __name__=="__main__":
    unittest.main()
