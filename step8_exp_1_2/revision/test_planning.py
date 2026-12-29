"""Planning-only acceptance tests. All injected faults target test-local copies."""
from contextlib import redirect_stdout
from copy import copy
from fractions import Fraction
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import planning as api

EXAMPLES = HERE / "examples"
FEATURES = json.loads((EXAMPLES / "predict.json").read_bytes())["reference_pre_features"]


def cli(name=None, data=None):
    """Invoke the real argparse, JSON decoding and JSON output in process."""
    out = io.StringIO()
    arg = str(EXAMPLES / name) if name else "-"
    with patch.object(sys, "argv", ["planning.py", arg]), redirect_stdout(out):
        if name:
            api.main()
        else:
            with patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(data.encode()))):
                api.main()
    return json.loads(out.getvalue())


def synthetic_ranges(points):
    """Replace one domain entry in an isolated shallow copy, never touch the cached model."""
    model = api.load_model().copy()
    domain = model["domain"] = copy(model["domain"])
    key = tuple(FEATURES[k] for k in domain.keys)
    domain.ranges = {**domain.ranges, key: np.asarray(points, dtype=float)}
    return patch.object(api, "load_model", return_value=model)


class PlanningTests(unittest.TestCase):
    def rejected(self, r, reason=None):
        self.assertFalse(r["prediction_available"])
        self.assertEqual(r["prediction_method"], "not_available")
        self.assertIsNone(r["predicted_power_ratio"])
        self.assertIsNone(r["predicted_power_W"])
        self.assertTrue(r["unavailable_reason"])
        if reason:
            self.assertIn(reason, r["unavailable_reason"])
        json.dumps(r, allow_nan=False)

    def test_cli_examples(self):
        bounds = cli("bounds.json")
        self.assertTrue(bounds["bounds_available"])
        self.assertAlmostEqual(bounds["rho_min"], .10074921084506863, places=14)
        self.assertAlmostEqual(bounds["rho_max"], .7637996358043964, places=14)
        r = cli("predict.json")
        self.assertTrue(r["prediction_available"])
        self.assertEqual(r["policy_version"], "planning_continuous_v1")
        self.assertEqual(r["transfer_validation_status"], "not_yet_validated")
        self.assertEqual(r["prediction_method"], "direct")
        self.assertEqual(r["original_support_status"], "sparse_rho_neighbourhood")
        self.assertGreater(r["nearest_training_distance"], .05)
        self.assertAlmostEqual(r["predicted_power_ratio"], .924635902237707, places=14)
        self.assertIsNone(r["predicted_power_W"])

    def test_cli_exact_load_and_boundary_guard(self):
        def request(x):
            return cli(data='{"relative_request_load":' + x +
                       ',"reference_pre_features":' + json.dumps(FEATURES) + '}')
        with patch.object(api, "_tree", wraps=api._tree) as spy:
            r = request("0.4730028119027347")
            self.assertTrue(r["prediction_available"])
            self.assertEqual(spy.call_args.args[2], [.4730028119027347])
        for x in ("0.9999", "0.9999999999999999"):
            self.assertEqual(request(x)["prediction_method"], "high_endpoint_interpolation")
        self.assertEqual(request("1.0000")["prediction_method"], "reference_anchor")
        for token in ("0.99999999999999999999", "1.00000000000000001", "1e-500",
                      "1e500", "NaN", "Infinity", "-Infinity", '"0.5"', "true", "null"):
            with self.subTest(token=token):
                self.rejected(request(token))
        for malformed in ('{"op":"bounds","op":"predict"}', '[]', '{"op":"unknown"}', '{',
                          '{"relative_request_load":1, "target_W":500}'):
            self.rejected(cli(data=malformed))

    def test_invalid_loads_and_regimes(self):
        for x in (-.1, 1.04, np.nan, np.inf, -np.inf, None, "0.5", [], {}, True, np.bool_(True),
                  complex(.5), 10**400, Fraction(2**60 - 1, 2**60), Fraction(1, 10**400)):
            with self.subTest(x=x):
                self.rejected(api.predict_power_ratio(x, FEATURES))
        self.rejected(api.predict_power_ratio(.99, FEATURES, regime="backlogged_reference"))
        self.rejected(api.predict_power_ratio(1., FEATURES, regime="other"))
        self.assertEqual(api.predict_power_ratio(regime="backlogged_reference")["predicted_power_ratio"], 1.)

    def test_no_zero_or_low_fill(self):
        lo = api.get_bounds(FEATURES)["rho_min"]
        with patch.object(api, "_tree") as spy:
            zero, low = api.predict_many([0., math.nextafter(lo, 0.)], FEATURES)
            spy.assert_not_called()
        self.rejected(zero, "zero_demand")
        self.rejected(low, "below_minimum_load")
        self.assertEqual(low["rho_min"], lo)

    def test_invalid_features(self):
        cases = [None, {}, [], {**FEATURES, "actual_W": 1}, {**FEATURES, "rho_request": .9}]
        for field, value in ((api.CAP, 128.5), (api.N, 0), (api.N, True), (api.TOTAL, np.nan),
                             (api.ACTIVE, 236), (api.ACTIVE, "22"), (api.PREC, None), (api.ARCH, " "),
                             (api.GPU, ["B200"]), (api.TOTAL, 10**7), (api.GPU, "Unknown"),
                             (api.ARCH, "Unknown"), (api.PREC, "Unknown")):
            cases.append({**FEATURES, field: value})
        for f in cases:
            with self.subTest(features=f):
                self.rejected(api.predict_power_ratio(.5, f))
                bounds = api.get_bounds(f)
                self.assertFalse(bounds["bounds_available"])
                self.assertIsNone(bounds["rho_min"])
                self.assertIsNone(bounds["rho_max"])

    def test_unseen_joint_key(self):
        f = {**FEATURES, api.CAP: 127}
        self.assertEqual(api.get_bounds(f)["unavailable_reason"], "unobserved_reference_configuration")
        low, high, reference = api.predict_many([.5, .9999, 1.], f)
        for r in (low, high):
            self.rejected(r, "unobserved_reference_configuration")
        # The dimensionless identity alone does not certify Step8 absolute power.
        self.assertEqual(reference["prediction_method"], "reference_anchor")
        self.assertEqual(reference["predicted_power_ratio"], 1.)
        self.assertIsNone(reference["predicted_power_W"])

    def test_singleton_training_ratio(self):
        x = .45
        with synthetic_ranges([x]):
            bounds = api.get_bounds(FEATURES)
            self.assertEqual((bounds["rho_min"], bounds["rho_max"]), (x, x))
            low, end, mid, full = api.predict_many([math.nextafter(x, 0.), x, .725, 1.], FEATURES)
            self.rejected(low, "below_minimum_load")
            self.assertEqual(end["prediction_method"], "direct")
            self.assertEqual(mid["prediction_method"], "high_endpoint_interpolation")
            self.assertEqual(mid["k_end"], end["predicted_power_ratio"])
            self.assertAlmostEqual(mid["predicted_power_ratio"], (mid["k_end"] + 1.) / 2)
            self.assertEqual(full["predicted_power_ratio"], 1.)

    def test_invalid_training_endpoints(self):
        for points in ([], [.4, 1.], [0., .5], [.5, .1], [.3, .6, .5, .7], [.2, np.nan],
                       [np.inf], [[.25, .7]]):
            with self.subTest(points=points), synthetic_ranges(points):
                bounds = api.get_bounds(FEATURES)
                self.assertFalse(bounds["bounds_available"])
                self.rejected(api.predict_power_ratio(.96, FEATURES), "invalid_training_range")

    def test_invalid_k(self):
        for k in (np.nan, np.inf, -np.inf, 0., -1., None):
            with self.subTest(k=k), patch.object(api, "_tree", return_value=[k, k]):
                direct, tail, anchor = api.predict_many([.473, .98, 1.], FEATURES)
                self.rejected(direct, "invalid_model_output")
                self.rejected(tail, "invalid_endpoint_prediction")
                self.assertEqual(anchor["predicted_power_ratio"], 1.)

        for output in ([], [.9], [.9, .9, .9], None):
            with self.subTest(output=output), patch.object(api, "_tree", return_value=output):
                direct, tail = api.predict_many([.473, .98], FEATURES)
                self.rejected(direct, "invalid_model_output")
                self.rejected(tail, "invalid_endpoint_prediction")

    def test_optional_reference_watts(self):
        loads = [.25, .473, .9, .9999, 1.]
        plain = api.predict_many(loads, FEATURES)
        for watts in (3069.47977720058, 779.0159052431786):
            scaled = api.predict_many(loads, FEATURES, watts)
            for a, b in zip(plain, scaled, strict=True):
                self.assertTrue(a["prediction_available"])
                self.assertIsNone(a["predicted_power_W"])
                self.assertEqual(a["predicted_power_ratio"], b["predicted_power_ratio"])
                self.assertEqual(b["predicted_power_W"], watts * a["predicted_power_ratio"])
        for bad in (np.nan, np.inf, 0., -2., "500", True):
            self.rejected(api.predict_power_ratio(.5, FEATURES, bad))

    def test_missing_and_untrusted_artifacts(self):
        runtime = HERE / ".runtime"
        runtime.mkdir(exist_ok=True)
        api.load_model()  # warm the cache before changing path / identity
        with tempfile.TemporaryDirectory(dir=runtime) as temp, patch.object(api.joblib, "load") as load:
            for key in ("WEIGHT", "LOCK", "METHODS"):
                fake = Path(temp) / getattr(api, key).name
                with self.subTest(key=key), patch.object(api, key, fake):
                    self.rejected(api.predict_power_ratio(.5, FEATURES), "file_unavailable")
                    fake.write_bytes(b"tampered")
                    self.rejected(api.predict_power_ratio(.98, FEATURES), "sha256_mismatch")
                    self.assertFalse(api.get_bounds(FEATURES)["bounds_available"])
            load.assert_not_called()
        self.assertTrue(api.predict_power_ratio(.5, FEATURES)["prediction_available"])


if __name__ == "__main__":
    unittest.main()
