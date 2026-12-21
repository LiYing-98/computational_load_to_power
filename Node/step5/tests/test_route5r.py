"""Independent checks of ORFEO route results. No imports from fitting code."""
from collections import defaultdict
from pathlib import Path
from statistics import fmean, median, quantiles
import csv
import hashlib
import unittest

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "revision/orfeo/routes"
FILES = {"legacy": FOLDER/"legacy_windows.csv", "revised": ROOT/"orfeo/windows.csv",
         "split": FOLDER.parent/"mask/noon_split.csv"}


def load(path):
    with (FOLDER/path).open(encoding="utf-8-sig",newline="") as stream:
        yield from csv.DictReader(stream)


def signature(keys):
    return hashlib.sha256(("\n".join(sorted(keys))+"\n").encode()).hexdigest()


def fold(row):
    return tuple(row[k] for k in ("case","width_s","route","method","train_version",
                                  "test_version","train_pct","test_pct","budget"))


class RouteChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.window = {v:{x["window_id"]:x for x in load(f)
                         if (x["source_id"],x["session_id"])==("O5N","UTC0302")}
                      for v,f in FILES.items()}
        cls.support, cls.points = defaultdict(list), defaultdict(list)
        for r in load("support.csv"):
            cls.support[r["set_id"]].append(r["window_id"])
        for r in load("points.csv"):
            cls.points[r["points_id"]].append(r)
        cls.hosts=defaultdict(dict)
        for r in load("hosts.csv"):
            assert r["host_id"] not in cls.hosts[fold(r)]
            cls.hosts[fold(r)][r["host_id"]]=r
        cls.total=list(load("summary.csv"))

    def test_anchor_and_all_test_keys(self):
        frozen=hashlib.sha256(FILES["legacy"].read_bytes()).hexdigest()
        self.assertEqual(frozen,"2e0a17e7bed198c0e5b4d20d99bf290e5723a36908db81ba6977a142aee4df46")
        seen={}
        for version,rows in self.window.items():
            for width in (60,900):
                for gate in (90,95,99):
                    seen[version,width,gate]={k for k,x in rows.items() if int(x["duration_s"])==width
                        and x["start_utc"][11:19]>="12:00:00"
                        and float(x["valid_NGC_s"])+1e-12*width >= width*gate/100}
        old=seen["legacy",60,95]
        self.assertEqual(len(old),416)
        self.assertEqual(signature(old),"4fdd4663144295464f4afe931064c7dbb1e710297fa61dd2cd8b1edcec274f91")
        for x in self.total:
            w,g=int(x["width_s"]),int(x["test_pct"])
            keys=seen[x["test_version"],w,g]
            if x["test_also_pass"]:
                keys=keys & seen[x["test_also_pass"],w,g]
            self.assertEqual(signature(keys),x["test_sha256"])
            self.assertEqual(len(keys),int(x["test_n"]))
            self.assertEqual(len(self.hosts[fold(x)]),7)
        self.assertEqual(len(self.total),len(self.hosts))
        self.assertEqual(len({fold(x) for x in self.total}),len(self.total))
        for r in load("effects.csv"):
            before,after,w=r["from_version"],r["to_version"],int(r["width_s"])
            common=seen[before,w,95] & seen[after,w,95]
            self.assertEqual(signature(common),r["test_sha256"])
            if r["total_delta_W"]:
                diff=sum(float(r[k]) for k in ("test_value_effect_W","drop_train_effect_W",
                                               "train_value_effect_W","add_train_effect_W"))
                self.assertAlmostEqual(diff,float(r["new_host_MAE_W"])-float(r["old_host_MAE_W"]),delta=1e-6)

    def test_refit_and_score(self):
        matched={}
        observed=set()
        for total in self.total:
            hmae=[]
            all_points=[]
            for h,x in self.hosts[fold(total)].items():
                tr,te=self.support[x["train_set"]],self.support[x["test_set"]]
                self.assertEqual((len(tr),len(te)),(int(x["train_n"]),int(x["test_n"])))
                self.assertFalse(set(tr)&set(te))
                if x["refusal"]:
                    self.assertFalse(tr and te)
                    self.assertFalse(x["points_id"] or x["B_hat_W"])
                    continue
                train=[self.window[x["train_version"]][k] for k in tr]
                test=[self.window[x["test_version"]][k] for k in te]
                self.assertEqual({v["host_id"] for v in train+test},{h})
                self.assertEqual({int(v["duration_s"]) for v in train+test},{int(x["width_s"])})
                self.assertLessEqual(max(v["end_utc"][11:19] for v in train),"12:00:00")
                self.assertGreaterEqual(min(v["start_utc"][11:19] for v in test),"12:00:00")
                mask=x["train_mask"]
                self.assertTrue(all(float(v["coverage_"+mask])+1e-12>=int(x["train_pct"])/100 for v in train))
                self.assertAlmostEqual(sum(float(v["valid_"+mask+"_s"]) for v in train),float(x["train_s"]),delta=1e-6)
                if x["route"] in ("direct_NGC","split_NGC","direct_NG_matched"):
                    key=(h,*fold(x)[:2],*fold(x)[3:])
                    self.assertEqual(matched.setdefault(key,tr),tr)
                fn=fmean if x["method"]=="mean" else median
                # Derive both components from N,G,C only, without consulting the B/R result columns.
                B=[float(v["N_"+mask+"_W"])-float(v["G_"+mask+"_W"]) for v in train]
                hat=fn(B)
                if x["route"]=="split_NGC":
                    C=[float(v["C_NGC_W"]) for v in train]
                    hat=fn(C)+fn([b-c for b,c in zip(B,C)])
                self.assertAlmostEqual(hat,float(x["B_hat_W"]),delta=1e-6)
                batch=self.points[x["points_id"]]
                self.assertEqual([v["window_id"] for v in batch],te)
                self.assertTrue(all(v["test_version"]==x["test_version"] for v in batch))
                observed.add(x["points_id"])
                all_points.extend(batch)
                err=[hat-(float(v["N_NGC_W"])-float(v["G_NGC_W"])) for v in test]
                self.assertLessEqual(max(abs(e-float(p["signed_W"])) for e,p in zip(err,batch)),1e-6)
                self.assertLessEqual(max(abs(abs(e)-float(p["AE_W"])) for e,p in zip(err,batch)),1e-6)
                self.assertLessEqual(max(abs(float(q["valid_NGC_s"])-float(p["valid_s"])) for q,p in zip(test,batch)),1e-7)
                hmae.append(fmean(map(abs,err)))
                self.assertAlmostEqual(hmae[-1],float(x["MAE_W"]),delta=1e-6)
            if total["refused_hosts"]:
                self.assertFalse(total["host_MAE_W"])
                self.assertLess(len(hmae),7)
                continue
            self.assertEqual(len(hmae),7)
            self.assertAlmostEqual(fmean(hmae),float(total["host_MAE_W"]),delta=1e-6)
            vec=[float(r["AE_W"]) for r in all_points]
            self.assertAlmostEqual(fmean(vec),float(total["MAE_W"]),delta=1e-6)
            self.assertAlmostEqual(fmean(vec,weights=[float(r["valid_s"]) for r in all_points]),
                                   float(total["time_MAE_W"]),delta=1e-6)
            self.assertAlmostEqual(quantiles(vec,n=10,method="inclusive")[-1],float(total["P90_W"]),delta=1e-6)
            self.assertAlmostEqual(max(vec),float(total["max_AE_W"]),delta=1e-6)
            self.assertAlmostEqual(fmean(float(r["signed_W"]) for r in all_points),float(total["bias_W"]),delta=1e-6)
        self.assertEqual(observed,set(self.points))
        # Cross-check the revised 95% scenarios against the original study's separate drift pipeline.
        matched={(x["width_s"],x["route"],x["method"]):x for x in self.total
                 if x["case"]=="fixed95" and x["train_pct"]=="95" and x["train_version"]=="revised"
                 and x["route"]!="direct_NG_matched"}
        seen=set()
        for r in load(ROOT/"orfeo/drift_metrics.csv"):
            if (r["regime"] not in ("half","own_NG") or r["mask"]!="NGC" or r["target"]!="B" or
                any(r[k]!="all" for k in ("aggregation","test_group","budget"))):
                continue
            key=r["width_s"], r["route"]+"_"+r["training_mask"], r["model_id"].split("_")[0]
            self.assertNotIn(key, seen)
            seen.add(key)
            score=matched[key]
            self.assertEqual(score["test_n"],r["n"])
            for field,prior in (("host_MAE_W","host_equal_MAE_W"),("MAE_W","MAE_W"),
                                ("time_MAE_W","valid_time_MAE_W"),("P90_W","P90_W"),
                                ("max_AE_W","max_W"),("bias_W","bias_W")):
                self.assertAlmostEqual(float(score[field]),float(r[prior]),delta=1e-6)
        self.assertEqual(seen,set(matched))

    def test_omissions_and_budgets(self):
        seen=defaultdict(set)
        for r in load("leave_host.csv"):
            z=self.hosts[fold(r)]
            h=r["omitted"]
            self.assertIn(h,z)
            seen[fold(r)].add(h)
            other=[x for k,x in z.items() if k!=h]
            self.assertEqual(len(other),6)
            if not r["refused_hosts"]:
                self.assertAlmostEqual(fmean(float(x["MAE_W"]) for x in other),float(r["host_MAE_W"]),delta=1e-6)
        self.assertTrue(seen)
        for t in self.total:
            if t["case"]=="fixed95" and t["train_pct"]=="95":
                self.assertEqual(len(seen[fold(t)]),7)
            if t["case"]!="history":
                continue
            for h,x in self.hosts[fold(t)].items():
                version,budget=x["train_version"],x["budget"]
                m="NG" if x["route"]=="direct_NG" else "NGC"
                early=self.hosts[("fixed95",x["width_s"],"direct_"+m,x["method"],
                                  version,version,"95","95","all")][h]
                pool=self.support[early["train_set"]]
                tr=self.support[x["train_set"]]
                if budget.startswith("first_"):
                    n=int(budget[-1])
                    self.assertEqual(tr,pool[:n] if len(pool)>=n else [])
                elif budget=="to0915":
                    self.assertEqual(tr,[k for k in pool if self.window[version][k]["end_utc"][11:19]<="09:15:00"])
                elif budget=="drop_last":
                    self.assertEqual(tr,pool[:-1] if m=="NG" else pool)
                elif budget.startswith("count_"):
                    match=self.hosts[("fixed95",x["width_s"],"direct_NGC",x["method"],
                                      version,version,"95","95","all")][h]
                    self.assertEqual(len(set(tr)),int(match["train_n"]))
                else:
                    self.fail(budget)


if __name__=="__main__":
    unittest.main()
