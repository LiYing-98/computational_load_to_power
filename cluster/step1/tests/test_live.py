"""Standard-library live-adapter failure paths, runnable even without weights or pandas."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from src import live
from src.engine import solve


def example(name):
    return json.loads((HERE/f"examples/live_{name}.json").read_bytes())


class AdapterGuards(unittest.TestCase):
    def setUp(self):
        (HERE/".runtime").mkdir(exist_ok=True)
        self.stage = tempfile.TemporaryDirectory(dir=HERE/".runtime")
        self.addCleanup(self.stage.cleanup)

    def missing(self):
        # Simulate a clean tree with genuine local declarations but absent upstream files.
        with patch.object(live, "ROOT", Path(self.stage.name)), patch.object(live, "_session", live._Session):
            return live.Live()

    def test_missing_dependencies_preserve_known_components(self):
        for name in ("frozen", "new"):
            with self.subTest(name=name):
                p = self.missing()
                d = solve(example(name), p)
                self.assertEqual(d["status"], "partial")
                self.assertIsNone(d["server_kW"])
                self.assertIsNone(d["G_W"])
                self.assertGreater(d["B_W"], 0)
                self.assertIn("缺件", d["reason"])
                self.assertFalse(p.trace)

    def test_file_digest_gate(self):
        root = Path(self.stage.name)
        p = root/"test.model"
        p.write_bytes(b"original")
        digest = live.digest(p)
        with patch.object(live, "ROOT", root):
            self.assertEqual(live.require_file(p.name, digest), p)
            p.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "摘要不符"):
                live.require_file(p.name, digest)

    def test_hardware_conflict_wins_even_when_dependency_is_missing(self):
        q = example("frozen")
        q["groups"][0]["gpu_model"] = "other"
        d = solve(q, self.missing())
        self.assertEqual(d["status"], "rejected")
        self.assertIsNone(d["B_W"])

    def test_label_leakage_never_reaches_model(self):
        for field in ("target_measured_W", "reference_W", "formal", "run_key"):
            q = example("new")
            q["groups"][0]["gpu"][0]["features"][field] = 99
            z = solve(q, self.missing())
            self.assertEqual(z["status"], "rejected")
            self.assertIsNone(z["run_W"])

    def test_profile_identity_is_order_independent_and_value_sensitive(self):
        x = example("new")["groups"][0]["gpu"][0]["features"]
        y = dict(reversed(list(x.items())))
        self.assertEqual(live.artifact_key(x), live.artifact_key(y))
        y["x_deployment_max_num_seqs"] += 1
        self.assertNotEqual(live.artifact_key(x), live.artifact_key(y))

    def test_unambiguous_binding_identifier(self):
        a = live._deployment_id("x-y", "z", [0, 1])
        b = live._deployment_id("x", "y-z", [0, 1])
        self.assertNotEqual(a, b)
        self.assertEqual(json.loads(a[4:]), ["x-y", "z", [0, 1]])

    def test_preset_integer_uses_canonical_authority(self):
        source = json.loads((HERE/"examples/upstream/profile_P0010.json").read_bytes())["anchor"]["features"]
        numeric_variant = dict(source, x_hardware_num_gpus=4)
        self.assertNotEqual(live.artifact_key(numeric_variant), live.artifact_key(source))
        kept = live._canonical_features("P0010", numeric_variant, source)
        self.assertEqual(live.artifact_key(kept), live.artifact_key(source))
        self.assertIsNone(live._canonical_features("P0010", dict(source, x_hardware_num_gpus=3), source))
        self.assertIs(live._canonical_features("user", numeric_variant, None), numeric_variant)

    def test_no_implicit_method_change(self):
        p = self.missing()
        for mode in ("replay", "grid_snapshot", "frozen"):
            z = p(mode, "P0010", 0.5, {})
            self.assertTrue(z["invalid_input"])
            self.assertIsNone(z["G_group_W"])
        self.assertFalse(p.trace)


if __name__ == "__main__":
    unittest.main()
