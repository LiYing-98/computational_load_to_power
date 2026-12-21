"""Cross-check conditional diagnostics with independent arithmetic. No upstream import."""
import csv
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("historical_cross_checks", ROOT / "src/history.py")
h = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(h)


def read(key):
    with (ROOT / key).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


class HistoricalTests(unittest.TestCase):
    def setUp(self):
        self.data = read("examples/upstream/bw_windows.csv")

    def test_leave_one_out_subtraction(self):
        raw = {r["window_id"]: r for r in self.data}
        report = read("results/non_gpu_loo.csv")
        self.assertEqual(len(report), len(self.data) * 3)
        self.assertEqual(len({(r["method"], r["holdout"]) for r in report}), len(report))
        for r in report:
            k = r["holdout"]
            dep = raw[k]["deployment_id"]
            members = [j for j in raw if r["method"] == "all_B" or raw[j]["deployment_id"] == dep]
            self.assertEqual(sorted(r["train_keys"].split()), sorted(j for j in members if j != k))
            b = {j: float(raw[j]["N_W"]) - float(raw[j]["G_W"]) for j in members}
            pred = (sum(b.values()) - b[k]) / (len(members) - 1)
            self.assertAlmostEqual(pred, float(r["pred_B_W"]), places=9)
            self.assertAlmostEqual(100 * abs(pred-b[k]) / float(raw[k]["N_W"]),
                                   float(r["abs_eB_over_N_pct"]), places=9)
            if r["method"] == "deployment_CR":
                e = float(r["eC_W"]) + float(r["eR_W"])
                self.assertAlmostEqual(e, pred-b[k], places=9)
            else:
                self.assertEqual((r["pred_C_W"], r["pred_R_W"]), ("", ""))

    def test_held_out_label_isolation(self):
        cases = h.s02(self.data)
        before = h.diagnose(cases)
        test = next(iter(cases))
        for name in ("N", "B", "C"):
            cases[test][name] += 15
        after = h.diagnose(cases)
        for a, b in zip(before, after, strict=True):
            amount = 15/len(a["train_keys"].split()) if test in a["train_keys"].split() else 0
            self.assertAlmostEqual(b["pred_B_W"] - a["pred_B_W"], amount)
            if b["holdout"] == test:
                self.assertEqual(b["eB_W"] - a["eB_W"], -15)

    def test_ignore_load_label(self):
        original = h.diagnose(h.s02(self.data))
        for i, x in enumerate(self.data):
            x["plan_req_s"] = str(1000 + i * i)
        shuffled = h.diagnose(h.s02(reversed(self.data)))
        for a, b in zip(original, shuffled, strict=True):
            self.assertNotEqual(a.pop("plan_req_s_label"), b.pop("plan_req_s_label"))
            self.assertEqual(a, b)

    def test_invalid_history_detected(self):
        for key, value in [("G_scope", "active only"), ("host_id", "other"), ("eligible_B", "True"),
                           ("C_W", "398.4"), ("R_W", "2"), ("closure_W", "0.01")]:
            with self.subTest(key=key):
                trial = [r.copy() for r in self.data]
                trial[0][key] = value
                with self.assertRaises(ValueError):
                    h.s02(trial)
        with self.assertRaises(ValueError):
            h.s02(self.data + [self.data[0]])

    def test_time_subset_not_just_seconds(self):
        ng = [(0, 27), (29, 60)]
        h.validate_masks(ng, [(12, 20), (29, 59)])
        self.assertEqual(h.support(ng, 27, 2), 0)
        self.assertEqual(h.support(ng, 25, 30), 28)
        for invalid in [[(25, 35)], [(1, 5), (4, 9)], [(59, 61)]]:
            with self.assertRaises(ValueError):
                h.validate_masks(ng, invalid)

    def test_different_host_holes(self):
        # Both hosts reach 95%; their joint support does not.
        a = [(0, 855)]
        b = [(45, 900)]
        self.assertEqual(h.support(list(h.overlap(a, b)), 0, 900), 810)
        g = read("audit/history_masks.csv")
        for width in [60, 900]:
            rows = [r for r in g if int(r["duration_s"]) == width]
            joint, = [r for r in rows if r["scope"] == "joint_time_only"]
            self.assertTrue(all(float(joint["NG_valid_s"]) <= float(r["NG_valid_s"]) for r in rows))
            self.assertTrue(all(float(r["NGC_valid_s"]) <= float(r["NG_valid_s"]) for r in rows))
            self.assertTrue(all(int(r["verified_cluster_windows"]) == 0 for r in rows))

    def test_replay_without_upstream(self):
        for name, data in h.build(snapshot_only=True).items():
            self.assertEqual(data, (ROOT / name).read_bytes())


if __name__ == "__main__":
    unittest.main()
