"""Check fail-closed behavior without editing any registered source or model."""
import math
import unittest
from unittest.mock import patch

import joint_planning as joint
import bridge
from metrics_v1 import coverage


class Integration(unittest.TestCase):
    def test_pinned_overlays(self):
        for name, binding in bridge.PINS["bindings"].items():
            for field in ("original", "patch", "result"):
                with self.subTest(name=name, field=field), self.assertRaisesRegex(ValueError, "unverified"):
                    joint._assemble(name, {**binding, field: "0"*64})

    def test_bad_status_or_identity(self):
        x, k = .473, .925
        r = dict(prediction_available=True, prediction_method="direct", rho_min=.11, rho_max=.9,
                 support_status=bridge.gpu.SPARSE, original_support_status=bridge.gpu.SPARSE,
                 policy_version=bridge.POLICY, candidate_id=bridge.gpu.CANDIDATE, model_sha256=bridge.gpu.B3_SHA)
        self.assertTrue(bridge.valid(r, x, k))
        for field, bad in (("policy_version", "strict"), ("model_sha256", "x"), ("candidate_id", "B0"),
                           ("prediction_method", "high_endpoint_interpolation"), ("prediction_available", False),
                           ("rho_min", .5), ("rho_max", 1), ("original_support_status", bridge.gpu.SEEN)):
            self.assertFalse(bridge.valid({**r, field:bad}, x, k), field)
        for bad in (True, None, -1, 0, math.nan, math.inf):
            self.assertFalse(bridge.valid(r, x, bad))
        high = dict(r, prediction_method="high_endpoint_interpolation", k_end=1.1,
                    original_support_status=bridge.gpu.OUTSIDE, support_status=bridge.gpu.OUTSIDE)
        self.assertTrue(bridge.valid(high, .95, 1.05))
        self.assertFalse(bridge.valid(dict(high, k_end=None), .95, 1.05))

    def test_low_missing_not_imputed_and_cache(self):
        group = dict(group_id="g", service_id="s", deployment_id="d", model_path="frozen",
                     instances=3, cards_per_instance=4, ref_id="P0010", pool_mode="shared", features_key="")
        pred = joint.Predictor()
        self.assertFalse(pred.error, pred.error)
        good = pred.predict(group, {}, "0.473")
        self.assertEqual(good["planning_method"], "direct")
        self.assertEqual(pred.predict(group, {}, "0.473"), good)
        self.assertTrue(pred.requests[-1]["cached"])
        self.assertNotEqual(pred.predict(group, {}, "0.4730")["cache_key"], good["cache_key"])
        self.assertNotEqual(pred.predict(group, {}, math.nextafter(.473, 1))["cache_key"], good["cache_key"])
        actual = pred._raw

        def without_minimum(pr, x):
            if x == pr["rho_min"]:
                return {"prediction_available":False, "prediction_method":"not_available"}
            return actual(pr, x)

        with patch.object(pred, "_raw", side_effect=without_minimum):
            for x in (0, .01):
                row = pred.predict(group, {}, x)
                self.assertEqual(row["status"], "missing")
                self.assertIn("missing_minimum_prediction", row["reason"])
                self.assertIsNone(row["group_gpu_kW"])

    def test_mixed_methods(self):
        methods = ["direct", "reference_anchor", "zero_proxy", "low_proxy", "high_endpoint_interpolation", "missing"]
        rows = [dict(group_id="group", planning_method=m, instances=3, duration_s=900,
                     group_gpu_kWh=None if m=="missing" else 1.) for m in methods]
        ledger = {r["planning_method"]:r for r in coverage(rows) if r["group_id"]=="__all__"}
        self.assertEqual(set(ledger), set(methods))
        self.assertIsNone(ledger["missing"]["gpu_kWh"])
        self.assertEqual(ledger["direct"]["known_gpu_kWh_denominator"], 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
