import importlib.util
import unittest
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
module=importlib.util.spec_from_file_location("exp1_coverage",ROOT/"scripts/coverage.py")
coverage=importlib.util.module_from_spec(module)
module.loader.exec_module(coverage)
PRIMARY,classify=coverage.PRIMARY,coverage.classify


class CoverageRulesTest(unittest.TestCase):
    def scan(self,p,c=None):
        c=c if c is not None else 2**np.arange(len(p))
        frame=pd.DataFrame({"C":c,"P":p,"paper_row_id":[f"r{i}" for i in range(len(p))]})
        return classify(frame,**PRIMARY)

    def test_plateau_without_decline(self):
        row,points=self.scan([30,50,80,98,100,99])
        self.assertEqual(row["primary_class"], "plateau")
        self.assertEqual(points.plateau_point.tolist(),[False,False,False,True,True,True])
        self.assertFalse(row["strong_decline"])

    def test_peak_ties_and_repeated_lower_after_peak(self):
        row,points=self.scan([10,80,100,100,90,93])
        self.assertEqual(row["primary_class"],"post_peak_decline")
        self.assertEqual(row["peak_row_ids"],'["r2","r3"]')
        self.assertTrue(np.isclose(row["tail_drop"],.07))
        self.assertEqual(points.direct_evidence.sum(),4)
        self.assertEqual(points.strong_decline_point.sum(),2)

    def test_preliminary_and_growth(self):
        row,points=self.scan([5,50,100,80])
        self.assertEqual(row["primary_class"],"preliminary_decline")
        self.assertFalse(points.direct_evidence.any())
        self.assertEqual(self.scan([1,2,4,8])[0]["primary_class"],"continued_growth")

    def test_unresolved_invalid_and_small(self):
        self.assertEqual(self.scan([99,80,98,94])[0]["primary_class"],"complex_or_unresolved")
        self.assertEqual(self.scan([80,90,95])[0]["primary_class"],"insufficient_distinct_C")
        self.assertTrue(self.scan([80,0,90,95])[0]["invalid_reason"])
        self.assertTrue(self.scan([1,2,3,4],c=[1,2,2,3])[0]["invalid_reason"])

    def test_equal_or_near_C_does_not_create_plateau(self):
        row,_=self.scan([4,8,90,100,99,100],c=[1,2,3,4,5,6])
        self.assertFalse(row["plateau"])

    def test_repeated_interior_C_preserves_raw_peak(self):
        row,points=self.scan([60,80,81,92,100],c=[8,16,16,32,64])
        self.assertTrue(row["endpoint_is_peak"])
        self.assertEqual(row["tail_drop"],0)
        self.assertEqual(row["primary_class"],"complex_or_unresolved")
        self.assertTrue(points.observed_peak.iloc[-1])

    def test_distinct_cap_pairs_and_elasticity(self):
        rows=pd.read_csv(ROOT/"02_task_A_coverage/adjacent_C_metrics.csv")
        self.assertTrue((rows.C_to>rows.C_from).all())
        np.testing.assert_allclose(rows.s_B,(rows.B_to-rows.B_from)/(rows.C_to-rows.C_from))
        np.testing.assert_allclose(rows.e_P,np.log(rows.P_to/rows.P_from)/np.log(rows.C_to/rows.C_from))
        np.testing.assert_allclose(rows.delta_P,rows.P_to/rows.P_from-1,atol=1e-14)

    def test_observed_power_and_membership(self):
        stable=pd.read_parquet(ROOT/"01_data/stable_run_master.parquet").set_index("paper_row_id")
        points=pd.read_csv(ROOT/"02_task_A_coverage/saturation_point_membership.csv").set_index("paper_row_id")
        self.assertEqual(set(stable.index),set(points.index))
        np.testing.assert_allclose(stable.loc[points.index,"P"],points.P)
        self.assertTrue((points.direct_evidence==(points.strong_near_peak|points.strong_decline_point)).all())
        self.assertFalse((points.strong_decline_point&~points.after_internal_peak).any())
        counts=pd.read_csv(ROOT/"02_task_A_coverage/basic_scan_summary.csv").iloc[0]
        gt=stable.groupby("scan_group_id")
        eligible=[g for _,g in gt if g.C.nunique()>=4]
        self.assertEqual(sum((g.loc[g.C==g.C.max(),"P"]==g.P.max()).any() for g in eligible),
                         counts.endpoint_contains_observed_peak)


if __name__=="__main__":
    unittest.main()
