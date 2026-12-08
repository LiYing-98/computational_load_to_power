"""Check immutable parent linkage, strict thresholds and reference-only eligibility."""
import sys
from pathlib import Path
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from prepare_pairs import OUT, REPO, SOURCES, counts, record_sources


class PreparationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs=pd.read_parquet(OUT/"pair_master.parquet")
        cls.anchors=pd.read_parquet(OUT/"reference_anchors.parquet")
        cls.features=pd.read_parquet(OUT/"reference_features.parquet").set_index("paper_row_id")
        cls.parents=pd.read_parquet(REPO/SOURCES["stable"]).set_index("paper_row_id")

    def test_history_fingerprints_and_anchor_identity(self):
        record_sources()
        self.assertEqual(len(self.anchors),565)
        self.assertTrue(self.anchors.ref_paper_row_id.is_unique)
        self.assertEqual(set(self.anchors.ref_paper_row_id),set(self.parents.index))
        self.assertTrue(self.anchors.ref_paper_row_id.eq(self.anchors.point_paper_row_id).all())
        self.assertTrue(self.anchors[["rho_request","k_power"]].eq(1).all().all())

    def test_strict_filter_and_parent_ratios(self):
        p=self.pairs
        ref=self.parents.loc[p.ref_paper_row_id].reset_index()
        point=self.parents.loc[p.point_paper_row_id].reset_index()
        self.assertTrue(ref.C.gt(point.C).all() and ref.Q.gt(point.Q).all())
        self.assertTrue(p.rho_request.between(0,1,inclusive="neither").all())
        np.testing.assert_array_equal(point.Q/ref.Q,p.rho_request)
        np.testing.assert_array_equal(point.P/ref.P,p.k_power)
        for col in ("model_id","scan_group_id","split","gpu_model","num_gpus"):
            np.testing.assert_array_equal(ref[col],point[col])
        origin=pd.read_parquet(REPO/SOURCES["pairs"])
        lost=pd.read_csv(OUT/"excluded_pairs.csv")
        np.testing.assert_array_equal(lost.exclusion_reason,["Q_point_above_Q_ref"]*36)
        self.assertEqual(set(p.pair_id)|set(lost.pair_id)|set(self.anchors.pair_id),set(origin.pair_id))
        self.assertEqual(len(p)+len(lost)+len(self.anchors),len(origin))
        self.assertEqual(counts(p),dict(pairs=2127,references=487,groups=72,models=27,original_runs=559,k_above_1=336))

    def test_fold_and_reference_eligibility(self):
        p=self.pairs
        np.testing.assert_array_equal(p.eligible_B5,p.ref_paper_row_id.map(self.features.eligible_B5))
        np.testing.assert_array_equal(p.outer_fold,p.ref_paper_row_id.map(self.features.outer_fold))
        np.testing.assert_array_equal(p.outer_fold,p.point_paper_row_id.map(self.features.outer_fold))
        for population in (p,p[p.eligible_B5]):
            dev=population[population.split=="development"]
            conf=population[population.split=="confirmatory"]
            self.assertTrue(set(dev.model_id).isdisjoint(conf.model_id))
            self.assertEqual(set(dev.outer_fold),set(range(5)))
            self.assertTrue(dev.groupby("model_id").outer_fold.nunique().eq(1).all())


if __name__=="__main__":
    unittest.main()
