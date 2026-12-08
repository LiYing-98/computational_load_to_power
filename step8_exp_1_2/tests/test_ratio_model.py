"""Independent acceptance checks against frozen model inputs, predictions, weights and API."""
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from ratio_methods import DATA, EVAL, LOCK, MODELS, PROTOCOL, RHO, digest, read_json
from predict_power_ratio import predict_power_ratio


class TestRelativePower(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pop=pd.read_parquet(DATA/"pair_master.parquet").set_index("pair_id")
        cls.refs=pd.read_parquet(DATA/"reference_features.parquet").set_index("paper_row_id")
        cls.pred=pd.read_parquet(EVAL/"predictions.parquet")
        cls.lock=read_json(LOCK)
        cls.protocol=read_json(PROTOCOL)

    def test_reference_features_only_and_equations(self):
        expected_cols=self.protocol["levels"]
        for name,spec in expected_cols.items():
            X=pd.read_parquet(MODELS/f"X_pre_{name}.parquet")
            parent=self.pop.loc[X.index]
            self.assertTrue(X.index.is_unique)
            self.assertEqual(list(X.columns),spec["columns"])
            self.assertEqual(set(X.index),set(self.pop[self.pop.eligible_B5].index if name=="B5" else self.pop.index))
            self.assertTrue(all((c.startswith("x_") or c=="diag_architecture_class" or c==RHO) for c in X.columns))
            fixed=[c for c in X if c!=RHO]
            pd.testing.assert_frame_equal(X[fixed],self.refs.loc[parent.ref_paper_row_id,fixed].set_axis(X.index))
            if RHO in X:
                np.testing.assert_array_equal(X[RHO],parent.Q_point/parent.Q_ref)
            if "x_deployment_max_num_seqs" in X:
                np.testing.assert_array_equal(X["x_deployment_max_num_seqs"],parent.C_ref)
        y=pd.read_parquet(MODELS/"y.parquet")
        expected=self.pop.loc[y.index]
        np.testing.assert_array_equal(y.k_power,expected.P_point_total_W/expected.P_ref_total_W)
        self.assertFalse(self.pop.is_reference_anchor.any())
        self.assertTrue(((self.pop.C_point<self.pop.C_ref)&(self.pop.Q_point<self.pop.Q_ref)).all())
        self.assertTrue((y.k_power>1).any())

    def test_hierarchical_weights_and_fold_parent_scope(self):
        weights=pd.read_parquet(MODELS/"sample_weights.parquet")
        ref_rows=self.refs
        for (s,split,role,fold),g in weights.groupby(["support","split","role","fold"]):
            parent=self.pop.loc[g.pair_id].reset_index()
            self.assertTrue(parent.split.eq(split).all())
            if s=="L3_reference":
                self.assertTrue(parent.eligible_B5.all())
            if role=="fold_train":
                self.assertTrue(parent.outer_fold.ne(fold).all())
            if role=="fold_score":
                self.assertTrue(parent.outer_fold.eq(fold).all())
            for side in ("ref","point"):
                src=ref_rows.loc[parent[side+"_paper_row_id"]]
                np.testing.assert_array_equal(src.outer_fold,parent.outer_fold)
                np.testing.assert_array_equal(src.split,parent.split)
            self.assertAlmostEqual(g.weight.sum(),1.0,places=12)
            w=parent[["model_id","scan_group_id","reference_curve_id"]].assign(w=g.weight.to_numpy())
            contrib=w.groupby("model_id").w.sum()
            np.testing.assert_allclose(contrib,1/len(contrib))
            self.assertLess(w.groupby(["model_id","scan_group_id"]).w.sum().groupby("model_id").std().fillna(0).abs().max(),1e-10)
            self.assertLess(w.groupby(["model_id","scan_group_id","reference_curve_id"]).w.sum()
                            .groupby(["model_id","scan_group_id"]).std().fillna(0).abs().max(),1e-10)
            self.assertLess(w.groupby(["model_id","scan_group_id","reference_curve_id"]).w.std().fillna(0).abs().max(),1e-10)

    def test_locked_oof_selection_and_holdout_scores(self):
        self.assertEqual(self.lock["protocol_sha256"],digest(PROTOCOL))
        self.assertEqual(self.lock["oof_sha256"],digest(EVAL/"development_predictions.parquet"))
        receipt=read_json(EVAL/"evaluation_receipt.json")
        self.assertEqual(receipt["lock_sha256"],digest(LOCK))
        for n,h in self.lock["artifact_hashes"].items():
            self.assertEqual(h,digest(MODELS/"artifacts"/n))
        metrics=pd.read_csv(EVAL/"metrics.csv").query("weighting=='hierarchical'")
        score=metrics.query("support=='full' and split=='development'").set_index("candidate_id").k_MAE_pp
        self.assertAlmostEqual(score[self.lock["primary"]],score.min())
        expected=self.pred.P_ref_total_W*self.pred.k_hat
        np.testing.assert_allclose(self.pred.P_hat_independent_W,expected)
        np.testing.assert_allclose(self.pred.error_W,self.pred.P_ref_total_W*(self.pred.k_hat-self.pred.k_power),atol=1e-9)
        self.assertFalse(self.pred.duplicated(["support","split","candidate_id","pair_id"]).any())
        for row in metrics.itertuples():
            g=self.pred.query("support==@row.support and split==@row.split and candidate_id==@row.candidate_id").copy()
            self.assertEqual(row.n_pairs,len(g))
            g["K"]=abs(g.k_hat-g.k_power)*100
            g["W"]=abs(g.error_W)
            grouped=(g.groupby(["model_id","scan_group_id","reference_curve_id"])[["K","W"]].mean()
                     .groupby(["model_id","scan_group_id"]).mean().groupby("model_id").mean().mean())
            np.testing.assert_allclose([row.k_MAE_pp,row.W_MAE],grouped)

    def test_api_examples_reference_and_refusals(self):
        for name in ("mid_load","above_reference_power"):
            req=read_json(MODELS/"examples"/(name+".json"))
            full=predict_power_ratio(**req)
            p=req.pop("measured_reference_power_W")
            ratio=predict_power_ratio(**req)
            self.assertEqual(ratio["transfer_validation_status"],"not_yet_validated")
            self.assertEqual(full["predicted_power_ratio"],ratio["predicted_power_ratio"])
            self.assertAlmostEqual(full["predicted_power_W"],p*ratio["predicted_power_ratio"])
            self.assertIsNone(ratio["predicted_power_W"])
            req["reference_pre_features"]["Q_point"]=2.0
            with self.assertRaises(ValueError):
                predict_power_ratio(**req)
        for rho in (0,1,1.01,-.1):
            self.assertIsNone(predict_power_ratio(rho)["predicted_power_ratio"])
        self.assertEqual(predict_power_ratio(regime="backlogged_reference")["predicted_power_ratio"],1)
        self.assertEqual(predict_power_ratio(regime="backlogged_reference",measured_reference_power_W=475)["predicted_power_W"],475)
        self.assertIsNone(predict_power_ratio(regime="backlogged_reference")["predicted_power_W"])

    def test_actual_api_support_and_holdout_predictions(self):
        w=self.lock["primary"]
        spec=self.protocol["levels"][w.split("_")[0]]
        cols=[c for c in spec["columns"] if c!=RHO]
        held=self.pred.query("split=='confirmatory' and support=='full' and candidate_id==@w")
        self.assertEqual(len(held),self.pop.split.eq("confirmatory").sum())
        score=pd.read_csv(EVAL/"api_supported_metrics.csv").query("split=='confirmatory' and candidate_id==@w").iloc[0]
        self.assertEqual(held.api_support_status.eq("observed_neighbourhood").sum(),score.n_returned)
        for status,g in held.groupby("api_support_status"):
            for r in g.iloc[[0,-1]].itertuples():
                ref=self.refs.loc[r.ref_paper_row_id,cols].to_dict()
                result=predict_power_ratio(r.rho_request,ref,r.P_ref_total_W)
                self.assertEqual(result["support_status"],status)
                if status=="observed_neighbourhood":
                    self.assertAlmostEqual(result["predicted_power_ratio"],r.k_hat)
                    self.assertAlmostEqual(result["predicted_power_W"],r.P_hat_independent_W)
                else:
                    self.assertIsNone(result["predicted_power_ratio"])


if __name__=="__main__":
    unittest.main()

