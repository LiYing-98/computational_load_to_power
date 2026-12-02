"""Cross-check T4 weights, information boundaries, API abstention and actual frozen references."""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from load_model import CAP, MODEL_DIR, RHO, json_read, level, step8_paths, weights
from predict_power import predict_variable_power


class CorrectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs=pd.read_parquet(ROOT/"03_task_B_curves/normalized_pair_master.parquet").set_index("pair_id")
        cls.runs=pd.read_parquet(ROOT/"01_data/stable_run_master.parquet").set_index("paper_row_id")
        cls.pred=pd.read_parquet(MODEL_DIR/"predictions.parquet")
        cls.winner=json_read(MODEL_DIR/"candidate_lock.json")["selected"]

    def test_pure_inputs_and_dual_parent_isolation(self):
        for split in ("development","confirmatory"):
            X=pd.read_parquet(MODEL_DIR/f"X_pre_{split}.parquet")
            self.assertEqual(list(X.columns),level()["columns"]+[RHO])
            rows=self.pairs.loc[X.index]
            self.assertFalse(rows.is_reference_anchor.any())
            for key in ["ref_paper_row_id","point_paper_row_id"]:
                parents=self.runs.loc[rows[key]]
                np.testing.assert_array_equal(parents.model_id,rows.model_id)
                self.assertTrue(parents.split.eq(split).all())
            np.testing.assert_allclose(X[CAP],rows.C_ref)
            np.testing.assert_allclose(X[RHO],rows.Q_point/rows.Q_ref)
            np.testing.assert_allclose(pd.read_parquet(MODEL_DIR/f"y_{split}.parquet").k_power,
                                       rows.P_point_total_W/rows.P_ref_total_W)
        dev=pd.read_parquet(MODEL_DIR/"metadata_development.parquet")
        conf=pd.read_parquet(MODEL_DIR/"metadata_confirmatory.parquet")
        self.assertTrue(set(dev.model_id).isdisjoint(conf.model_id))
        self.assertEqual(dev.groupby("model_id").outer_fold.nunique().max(),1)
        self.assertEqual(dev.outer_fold.nunique(),5)

    def test_weighted_contributions(self):
        w=pd.read_csv(MODEL_DIR/"sample_weights.csv")
        counts=[]
        for (role,fold),g in w.groupby(["role","fold"]):
            rows=self.pairs.loc[g.pair_id].reset_index()
            exact=weights(rows)
            np.testing.assert_allclose(g.weight,exact,rtol=1e-10)
            totals=rows.assign(weight=g.weight.to_numpy()).groupby("model_id").weight.sum()
            np.testing.assert_allclose(totals,1/len(totals))
            self.assertFalse(rows.is_reference_anchor.any())
            counts.append((role,fold))
        self.assertEqual(len(counts),12)

    def test_scores_restored_w_and_anchor(self):
        for (s,m),g in self.pred.groupby(["split","method"]):
            self.assertTrue(g.pair_id.is_unique)
            np.testing.assert_allclose(g.predicted_power_W,g.step8_reference_W*g.k_pred)
            np.testing.assert_allclose(g.oracle_W,g.P_ref_total_W*g.k_pred)
            np.testing.assert_allclose(g.predicted_mean_gpu_W,g.predicted_power_W/g.gpu_count)
            anchors=g[g.is_reference_anchor]
            np.testing.assert_allclose(anchors.k_power,1)
            np.testing.assert_allclose(anchors[RHO],1)
        counts=self.pred[~self.pred.is_reference_anchor].groupby(["split","method"]).size()
        published=pd.read_csv(MODEL_DIR/"model_results.csv").query("weighting=='hierarchical'")
        for r in published.itertuples():
            self.assertEqual(counts[(r.split,r.method)],r.n_pairs)

    def test_actual_historical_interface_matches_eligibility_and_reference(self):
        audit=pd.read_parquet(MODEL_DIR/"api_support_by_pair.parquet")
        audit=audit[audit.split.eq("confirmatory") & audit.method.eq(self.winner)]
        history=pd.read_parquet(step8_paths()[2]).set_index("paper_row_id")
        selected=self.pred[self.pred.split.eq("confirmatory") & self.pred.method.eq(self.winner)].set_index("pair_id")
        for status,g in audit.groupby("api_support_status"):
            r=self.pairs.loc[g.iloc[0].pair_id]
            x=self.runs.loc[r.ref_paper_row_id,level()["columns"]].to_dict()
            result=predict_variable_power(x,int(r.C_ref),float(r[RHO]))
            self.assertEqual(result["support_status"],status)
            if result["reference_power_W"] is not None:
                self.assertAlmostEqual(result["reference_power_W"],history.loc[r.ref_paper_row_id,"y_pred_total"],places=7)
            if status=="observed_neighbourhood":
                self.assertAlmostEqual(result["predicted_power_W"],selected.loc[g.iloc[0].pair_id,"predicted_power_W"],places=7)
            else:
                self.assertIsNone(result["predicted_power_W"])

    def test_reference_regime_unseen_load_and_leakage_rejection(self):
        request=json_read(MODEL_DIR/"examples/monotone.json")
        request.pop("relative_request_load")
        request["regime"]="backlogged_reference"
        answer=predict_variable_power(**request)
        self.assertEqual(answer["predicted_power_W"],answer["reference_power_W"])
        self.assertEqual(answer["power_multiplier"],1)
        self.assertGreater(answer["predicted_power_W"],0)
        request.update(regime="variable_load",relative_request_load=0.0)
        self.assertIsNone(predict_variable_power(**request)["predicted_power_W"])
        request.update(relative_request_load=999.)
        self.assertIsNone(predict_variable_power(**request)["predicted_power_W"])
        request["deployment_pre_features"]["Q_point"]=99
        with self.assertRaises(ValueError):
            predict_variable_power(**request)


if __name__=="__main__":
    unittest.main()

