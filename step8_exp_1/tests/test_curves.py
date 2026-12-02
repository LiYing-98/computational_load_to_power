import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from curves import DATA, OUT, TRANSFER, curve_diagnostics, make_pairs, symdiff


class TestObservedCurves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stable=pd.read_parquet(DATA/"stable_run_master.parquet").set_index("paper_row_id")
        cls.pairs=pd.read_parquet(OUT/"normalized_pair_master.parquet")

    def test_parent_identity_and_ratios(self):
        pairs=self.pairs
        self.assertTrue(pairs.pair_id.is_unique)
        a=self.stable.loc[pairs.point_paper_row_id]
        b=self.stable.loc[pairs.ref_paper_row_id]
        for field in ("model_id","split","scan_group_id"):
            self.assertListEqual(a[field].tolist(),b[field].tolist())
            self.assertListEqual(a[field].tolist(),pairs[field].tolist())
        np.testing.assert_array_equal(a.run_key,pairs.point_run_key)
        np.testing.assert_array_equal(b.run_key,pairs.ref_run_key)
        np.testing.assert_allclose(a.Q.to_numpy()/b.Q.to_numpy(),pairs.rho_request)
        np.testing.assert_allclose(a.P.to_numpy()/b.P.to_numpy(),pairs.k_power)
        anchors=pairs[pairs.is_reference_anchor]
        self.assertEqual(set(anchors.ref_paper_row_id),set(self.stable.index))
        self.assertEqual(len(anchors),len(self.stable))
        self.assertTrue((anchors.k_power.eq(1)&anchors.rho_request.eq(1)).all())
        nonself=pairs[~pairs.is_reference_anchor]
        self.assertTrue(nonself.C_point.lt(nonself.C_ref).all())
        self.assertTrue(nonself.rho_request.gt(1).any() and nonself.k_power.gt(1).any())

    def test_duplicate_C_rule_and_enum(self):
        d=self.stable.reset_index()
        dup=d.duplicated(["scan_group_id","C"],keep=False)
        ignored=set(d[dup].paper_row_id)
        nonself=self.pairs[~self.pairs.is_reference_anchor]
        self.assertFalse(nonself.duplicate_C_endpoint.any())
        self.assertTrue(ignored.isdisjoint(set(nonself.point_paper_row_id)|set(nonself.ref_paper_row_id)))
        n=d[~dup].groupby("scan_group_id").size()
        self.assertEqual(len(nonself),(n*(n-1)//2).sum())
        s=pd.read_csv(OUT/"duplicate_C_pair_sensitivity.csv")
        self.assertTrue((s.point_paper_row_id.isin(ignored)|s.ref_paper_row_id.isin(ignored)).all())
        self.assertTrue(set(s.pair_id).isdisjoint(nonself.pair_id))

    def test_ambiguity_flag(self):
        near=pd.read_csv(OUT/"ambiguity_cases.csv")
        sub=near[(near.delta_rho_abs<=.02)&(near.delta_k_abs>=.05)]
        actual=self.pairs.loc[self.pairs.ref_curve_has_ambiguity,"reference_curve_id"]
        self.assertEqual(set(sub.reference_curve_id),set(actual))
        np.testing.assert_allclose(abs(near.rho_a-near.rho_b),near.delta_rho_abs,atol=1e-14)
        np.testing.assert_allclose(abs(near.k_a-near.k_b),near.delta_k_abs,atol=1e-14)

    def test_natural_matches(self):
        e=pd.read_csv(TRANSFER/"equivalence_evidence.csv")
        np.testing.assert_allclose(2*abs(e.B_low-e.B_high)/(e.B_low+e.B_high),e.delta_B_symmetric)
        np.testing.assert_allclose(2*abs(e.Q_low-e.Q_high)/(e.Q_low+e.Q_high),e.delta_Q_symmetric)
        self.assertTrue(e.C_low.lt(e.C_high).all())
        self.assertTrue((e.delta_B_symmetric.le(.10)&e.delta_Q_symmetric.le(.10)).all())
        self.assertTrue(e.meets_5pct.eq(e.delta_B_symmetric.le(.05)&e.delta_Q_symmetric.le(.05)).all())
        self.assertTrue(np.isnan(symdiff(0,0)))


if __name__=="__main__":
    unittest.main()
