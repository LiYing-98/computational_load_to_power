"""Task D. Synthetic isolation checks and independent calculations from frozen predictions."""
import hashlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mapping as m


def fixture(n_models=10, split=m.DEV):
    rows = []
    for i in range(n_models):
        model = f"{split}-{i}"
        for j in range(3 + i % 4):
            run = f"{model}-{j}"
            g = 120 + 150 * (i % 2) + j * 22 + i
            rows.append(dict(run_key=run, run_id=run, paper_row_id=run, model_id=model,
                             scan_group_id=model + "-scan", gpu_model="H100", num_gpus=1 + i % 2,
                             max_num_seqs=2 ** j, task="t", architecture="a", split=split,
                             fold=i % 5 if split == m.DEV else None, num_request_repeats=1,
                             P_GPU_W=g, P_proxy_W=140 + 16 * (i % 2) - g * 0.1))
    d = pd.DataFrame(rows)
    d["fold"] = d.fold.astype("Int64")
    return d


def project(train, test):
    params = {c: m.fit_proxy(train, c) for c in m.CANDIDATES}
    return m.predict_table(test[m.IDS + [m.GPU]], json.loads(json.dumps(params)))


class TestProxyMapping(unittest.TestCase):
    def test_gate_and_hidden_labels(self):
        with patch.object(m, "read_json", return_value={"proxy_status": "unresolved"}):
            with self.assertRaisesRegex(ValueError, "proxy analysis"):
                m.frame()
        with patch.object(m, "check_gate", return_value=[]), patch.object(m.pd, "read_parquet") as read:
            with self.assertRaisesRegex(ValueError, "explicit split"):
                m.frame(target=True)
            with patch.object(m, "read_json", return_value={"sha256": "unexpected"}), patch.object(m, "sha", return_value="x"):
                with self.assertRaisesRegex(ValueError, "frozen"):
                    m.frame(m.HOLD, target=True)
            read.assert_not_called()

    def test_weighted_objectives(self):
        d = fixture()
        np.testing.assert_allclose(pd.Series(m.weights(d)).groupby(d.model_id).sum(), 0.1)
        x, y = d.P_GPU_W.to_numpy(), d.P_proxy_W.to_numpy()
        np.testing.assert_allclose(m.median(np.array([34., 55.]), np.array([1., 1.])), 34.)
        m0, m1 = m.fit_proxy(d, "M0"), m.fit_proxy(d, "M1")
        w = np.array([1 / (d.model_id == value).sum() for value in d.model_id])
        self.assertAlmostEqual(w @ abs(y - m0["b"]), min(w @ abs(y - b) for b in y))
        self.assertGreaterEqual(m1["a"], 0)
        self.assertAlmostEqual(w @ abs(y - x * m1["a"]), min(w @ abs(y - x * a) for a in y / x))
        m4b = m.fit_proxy(d, "M4b")
        self.assertAlmostEqual(m4b["a"], -0.1)
        self.assertAlmostEqual(m4b["b_by_N"]["2"], 156.)
        d[m.Y] = 40 + 0.2 * x - 0.25 * np.maximum(x - m.median(x, m.weights(d)), 0.)
        m3 = m.fit_proxy(d, "M3")
        self.assertAlmostEqual(m3["a"], 0.2)
        self.assertAlmostEqual(m3["d"], -0.25)

    def test_replay_safeguards_no_clipping(self):
        params = m.fit_proxy(fixture(), "M4b")
        base = dict(P_GPU_W=150., num_gpus=1, gpu_model="H100", platform=m.PLATFORM, steady=True)
        def predict(**kw):
            return m.predict_proxy(params, **{**base, **kw})
        self.assertAlmostEqual(predict()["prediction_W"], 125.)
        self.assertEqual(predict()["label_status"], "proxy_only")
        self.assertEqual(predict()["support_status"], "in_range")
        for changes in [dict(P_GPU_W=0), dict(P_GPU_W=np.nan), dict(num_gpus=0.9),
                        dict(gpu_model="B200"), dict(platform="unseen"), dict(num_gpus=4), dict(steady=False)]:
            self.assertIsNone(predict(**changes)["prediction_W"])
            self.assertTrue(predict(**changes)["support_status"].startswith("unsupported"))
        result = predict(P_GPU_W=5000.)
        self.assertEqual(result["support_status"], "extrapolation")
        self.assertLess(result["prediction_W"], 0)
        self.assertTrue(result["outside_training_target_range"])
        params["label_status"] = "verified"
        with self.assertRaises(ValueError):
            predict()

    def test_folds_scoring_and_bootstrap(self):
        dev, hold = fixture(), fixture(3, m.HOLD)
        tables = []
        for _, train, test in m.trials(dev):
            self.assertTrue(set(train.model_id).isdisjoint(test.model_id))
            self.assertTrue(set(train.scan_group_id).isdisjoint(test.scan_group_id))
            tables.append(project(train, test))
        oof = m.score(pd.concat(tables, ignore_index=True), dev)
        frozen = project(dev, hold)
        self.assertNotIn(m.Y, frozen)
        stream = io.BytesIO()
        frozen.to_parquet(stream, index=False)
        scored = m.score(pd.read_parquet(stream), hold)
        with self.assertRaises(ValueError):
            m.score(pd.concat([frozen, frozen.iloc[:1]]), hold)
        full = pd.concat([oof, scored], ignore_index=True)
        self.assertTrue(full.groupby("run_id").size().eq(6).all())
        self.assertTrue(full.common_scored.all())
        pairs, by_model = m.contrasts(full)
        self.assertEqual(len(pairs), 30)
        self.assertEqual(len(by_model), 15 * 13)
        self.assertTrue(pairs[pairs.split == m.HOLD].ci_low_model_W.isna().all())
        devpair = pairs[pairs.split == m.DEV].iloc[0]
        actual = oof.pivot(index=["model_id", "run_id"], columns="candidate", values="abs_error_W")
        diff = actual.M1 - actual.M0
        self.assertAlmostEqual(devpair.delta_mae_run_W, diff.mean())
        self.assertAlmostEqual(devpair.delta_mae_model_W, diff.groupby(level=0).mean().mean())
        self.assertTrue(np.isfinite(devpair.ci_low_model_W))
        self.assertEqual(len(m.thresholds(full)), 6 * 2 * 3 * 4)
        self.assertEqual(len(m.grouped_metrics(full)), 6 * 2 * 3)
        self.assertEqual(len(m.diagnostic_bins(oof)), 4)
        with self.assertRaises(ValueError):
            m.predict_table(hold, {})

    def test_quantiles_scales_and_denominators(self):
        q = m.quantiles(np.array([4., 9., 1.]), np.array([.25, .25, .5]), [.5, .75, .9])
        np.testing.assert_allclose(q, [1., 4., 9.])
        d = pd.DataFrame(dict(model_id=["a", "a", "b"], scan_group_id=["A", "B", "C"],
                              prediction_W=[12., 14., 4.], P_proxy_W=[10., 10., 10.], P_GPU_W=90.,
                              common_in_range=True, negative_prediction=False, outside_training_target_range=False,
                              error_W=[2., 4., -6.], abs_error_W=[2., 4., 6.],
                              ape=[.2, .4, .6], delta=[.02, .04, .06]))
        s = m.metrics(d, "model")
        self.assertAlmostEqual(s["mae_W"], 4.5)
        self.assertAlmostEqual(s["rmse_W"], np.sqrt(23))
        self.assertAlmostEqual(s["bias_W"], -1.5)
        self.assertAlmostEqual(s["mape"], .45)
        self.assertAlmostEqual(s["delta_mean"], .045)
        self.assertIsNone(s["r2"])
        self.assertAlmostEqual(m.metrics(d, "scan")["mae_W"], 4.)


@unittest.skipUnless((m.EVAL / "scoring_receipt.json").is_file(), "No frozen Task D scores")
class TestFrozenEvidence(unittest.TestCase):
    def test_freeze_split_and_identity(self):
        lock = m.verify_lock()
        receipt = m.read_json(m.RECEIPT)
        self.assertEqual(receipt["sha256"], m.sha(m.FROZEN))
        self.assertEqual(receipt["lock_sha256"], m.sha(m.LOCK))
        self.assertLessEqual(lock["frozen_utc"], receipt["frozen_utc"])
        held = pd.read_parquet(m.FROZEN)
        self.assertFalse({m.Y, "error_W", "ape", "delta", "proxy_share", "proxy_to_gpu"} & set(held))
        d = pd.read_parquet(m.EVAL / "scored_predictions.parquet")
        raw = pd.read_parquet(m.SOURCE, columns=["run_id", "eligible_proxy", "split", m.GPU, m.Y])
        raw = raw[raw.eligible_proxy].set_index("run_id")
        self.assertTrue(raw.index.is_unique)
        self.assertEqual(set(d.run_id), set(raw.index))
        np.testing.assert_allclose(d[m.GPU], raw.loc[d.run_id, m.GPU])
        np.testing.assert_allclose(d[m.Y], raw.loc[d.run_id, m.Y])
        self.assertTrue(d.groupby(["run_id", "candidate"]).size().eq(1).all())
        self.assertTrue(d.groupby("run_id").size().eq(6).all())
        self.assertTrue(d.groupby("model_id").split.nunique().eq(1).all())
        self.assertTrue(d[d.split == m.DEV].groupby("model_id").fold.nunique().eq(1).all())
        self.assertTrue(d[d.split == m.DEV].groupby("scan_group_id").fold.nunique().eq(1).all())
        self.assertTrue(d.label_status.eq("proxy_only").all())
        scored = m.read_json(m.EVAL / "scoring_receipt.json")
        self.assertEqual(scored["scored_sha256"], m.sha(m.EVAL / "scored_predictions.parquet"))
        self.assertEqual(scored["prediction_receipt_sha256"], m.sha(m.RECEIPT))
        self.assertLessEqual(receipt["frozen_utc"], scored["frozen_utc"])
        for c in m.CANDIDATES:
            path = m.MODELS / "final_fit" / f"{c}_proxy_only.json"
            self.assertEqual(receipt["parameter_files"][path.name], m.sha(path))
            params = m.read_json(path)
            self.assertEqual(params["lock_sha256"], m.sha(m.LOCK))
            for row in held[held.candidate == c].itertuples():
                out = m.predict_proxy(params, P_GPU_W=row.P_GPU_W, num_gpus=row.num_gpus, gpu_model=row.gpu_model,
                                      platform=m.PLATFORM, steady=True)
                self.assertAlmostEqual(out["prediction_W"], row.prediction_W)
                self.assertEqual(out["support_status"], row.support_status)

    def test_training_membership_and_fold_formulas(self):
        fits = m.read_json(m.MODELS / "fold_parameters.json")
        d = pd.read_parquet(m.MODELS / "development_predictions.parquet")
        base = d[d.candidate == "M0"]
        self.assertEqual(set(fits), {str(i) for i in range(5)})
        for key, models in fits.items():
            train = base[base.fold != int(key)]
            expected = hashlib.sha256("\n".join(sorted(train.run_id)).encode()).hexdigest()
            x, y = train.P_GPU_W.to_numpy(), train.P_proxy_W.to_numpy()
            w = 1.0 / train.groupby("model_id").run_id.transform("size").to_numpy()
            for c, params in models.items():
                self.assertEqual(params["training_run_ids_sha256"], expected)
                self.assertEqual(params["n_models"], train.model_id.nunique())
                self.assertEqual(params["n_runs"], len(train))
                part = d[(d.fold == int(key)) & (d.candidate == c)]
                z = part.P_GPU_W.to_numpy()
                pred = params.get("b", 0.) + params.get("a", 0.) * z
                if c == "M3":
                    # The training median minimizes weighted absolute displacement.
                    self.assertAlmostEqual(w @ abs(x - params["k"]), min(w @ abs(x - k) for k in x))
                    pred += params["d"] * np.maximum(0, z - params["k"])
                if c in ["M4a", "M4b"]:
                    pred += part.num_gpus.astype(str).map(params["b_by_N"]).to_numpy()
                if c == "M1":
                    # Convex through-origin L1 optimum lies at an observed ratio.
                    self.assertAlmostEqual(w @ abs(y - x * params["a"]), min(w @ abs(y - x * a) for a in y/x))
                if c == "M4a":
                    for count, level in params["b_by_N"].items():
                        idx = train.num_gpus.to_numpy() == int(count)
                        self.assertAlmostEqual(w[idx] @ abs(y[idx] - level),
                                               min(w[idx] @ abs(y[idx] - b) for b in y[idx]))
                np.testing.assert_allclose(pred, part.prediction_W, rtol=1e-12)
                bounds = train.groupby("num_gpus").P_GPU_W.agg(["min", "max"])
                inside = part.P_GPU_W.between(part.num_gpus.map(bounds["min"]), part.num_gpus.map(bounds["max"]))
                np.testing.assert_array_equal(inside, part.common_in_range)

    def test_all_matched_comparisons(self):
        d = pd.read_parquet(m.EVAL / "scored_predictions.parquet")
        for prefix, domain in [("", d), ("strict_", d[d.common_in_range])]:
            table = pd.read_csv(m.EVAL / f"{prefix}paired_contrasts.csv")
            self.assertEqual(len(table), 30)
            for split, data in domain.groupby("split"):
                errors = data.pivot(index=["model_id", "run_id"], columns="candidate", values="abs_error_W")
                self.assertFalse(errors.isna().any().any())
                for item in table[table.split == split].itertuples():
                    gap = errors[item.candidate] - errors[item.reference]
                    means = gap.groupby(level=0).mean()
                    self.assertAlmostEqual(gap.mean(), item.delta_mae_run_W)
                    self.assertAlmostEqual(means.mean(), item.delta_mae_model_W)
                    self.assertEqual(len(means), item.n_models)
                    self.assertEqual(len(gap), item.n_runs)
                    self.assertEqual(np.isfinite(item.ci_low_model_W), len(means) >= 8)

    def test_independent_scores(self):
        predictions = pd.read_parquet(m.EVAL / "scored_predictions.parquet")
        summary = pd.read_csv(m.EVAL / "metrics.csv")
        rates = pd.read_csv(m.EVAL / "error_contribution_thresholds.csv")
        for (split, c), d in predictions.groupby(["split", "candidate"]):
            e = d.prediction_W - d.P_proxy_W
            delta = abs(e) / (d.P_GPU_W + d.P_proxy_W)
            np.testing.assert_allclose(d.error_W, e)
            np.testing.assert_allclose(d.delta, delta)
            for kind, unit in (("model", d.model_id), ("run", d.run_id), ("scan", d.scan_group_id)):
                def mean(values):
                    return values.groupby(unit).mean().mean()
                row = summary[(summary.split == split) & (summary.candidate == c) & (summary.weighting == kind)].iloc[0]
                self.assertAlmostEqual(row.mae_W, mean(abs(e)))
                self.assertAlmostEqual(row.rmse_W, np.sqrt(mean(e**2)))
                self.assertAlmostEqual(row.bias_W, mean(e))
                self.assertAlmostEqual(row.delta_mean, mean(delta))
                subset = rates[(rates.split == split) & (rates.candidate == c) & (rates.weighting == kind)]
                self.assertEqual(len(subset), 4)
                for r in subset.itertuples():
                    self.assertAlmostEqual(r.fraction, mean(delta <= r.threshold))


if __name__ == "__main__":
    unittest.main()
