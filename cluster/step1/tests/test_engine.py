"""Boundary and metamorphic tests. Uses inputs and predictions, no grading files."""
import json
import math
import sys
import unittest
from copy import deepcopy
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from src.engine import Grid, METRICS, solve

EX = HERE / "examples"


def example(stem):
    return json.loads((EX / (stem + ".json")).read_bytes())


def first(q):
    return q["groups"][0]


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grid = Grid(EX / "upstream/profile_grid.csv")

    def evaluate(self, q, status="scenario"):
        before = deepcopy(q)
        out = solve(q, self.grid)
        self.assertEqual(out["status"], status, out["reason"])
        self.assertIs(out["formal"], False)
        self.assertEqual(q, before)
        json.dumps(out, allow_nan=False)
        if status != "scenario":
            self.assertTrue(out["reason"])
        if status == "rejected":
            self.assertEqual((out["details"], out["calls"]), ([], []))
            for key in METRICS:
                self.assertIsNone(out[key], key)
        return out

    def test_group_power_not_per_card(self):
        q = example("V01")
        first(q).update(n=17, sockets=7)
        q.update(duration_s=19.25, shared_W=0)
        out = self.evaluate(q)
        self.assertEqual(out["packages"], 119)
        self.assertEqual(out["instances"], 17)
        self.assertAlmostEqual(out["G_W"], 17 * out["calls"][0]["G_group_W"])
        self.assertEqual(out["server_kWh"], out["it_kWh"])
        self.assertAlmostEqual(out["server_kWh"], (out["G_W"] + out["B_W"]) * 19.25 / 3600000)

    def test_opaque_B_and_known_host_counts(self):
        q = example("day_first")
        original = self.evaluate(q)
        g = first(q)
        n = g["n"]
        c, r = g["ng"]["C_W"], g["ng"]["R_W"]
        g["ng"] = {"route": "direct", "B_W": c + r}
        opaque = self.evaluate(q)
        self.assertEqual(original["server_kW"], opaque["server_kW"])
        self.assertIsNone(opaque["C_W"])
        self.assertIsNone(opaque["R_W"])
        self.assertAlmostEqual(opaque["known_C_W"], original["C_W"] - c*n)
        self.assertAlmostEqual(opaque["known_R_W"], original["R_W"] - r*n)
        self.assertEqual(opaque["C_covered_hosts"], original["hosts"] - n)
        g["ng"].update(C_W=c, R_W=r)
        redundant = self.evaluate(q)
        self.assertEqual(redundant["server_kW"], original["server_kW"])
        g["ng"]["B_W"] = None
        self.assertIsNone(self.evaluate(q, "partial")["B_W"])
        g["ng"].update(route="split", B_W=c+r, C_W=None)
        self.assertIsNone(self.evaluate(q, "partial")["B_W"])

    def test_pool_coverage_and_direct_equivalence(self):
        a, b = example("V12"), example("V13")
        z = self.evaluate(a)
        self.assertAlmostEqual(z["server_kW"], self.evaluate(b)["server_kW"])
        self.assertEqual(z["C_covered_packages"], z["packages"])
        self.assertTrue(all(d["server_kW"] is None for d in z["details"]))
        a["pool"]["cpu"][0]["W"] = None
        part = self.evaluate(a, "partial")
        self.assertEqual(part["C_covered_packages"], 1)
        self.assertIsNone(part["C_covered_hosts"])
        self.assertIsNone(part["known_B_W"])
        self.assertEqual(part["R_W"], z["R_W"])
        b["pool"]["direct"] = [{"label": "all", "n": z["hosts"], "W": z["B_W"]/z["hosts"]}]
        self.evaluate(b, "rejected")
        del b["pool"]["cpu"], b["pool"]["residual"]
        direct = self.evaluate(b)
        self.assertAlmostEqual(direct["server_kW"], z["server_kW"])
        self.assertIsNone(direct["C_W"])
        b["pool"]["unit"] = "package"
        self.evaluate(b, "rejected")

    def test_partial_pool_and_disjoint_counts(self):
        q = example("V13")
        original = self.evaluate(q)
        del q["pool"]["cpu"]
        out = self.evaluate(q, "partial")
        self.assertEqual(out["R_W"], original["R_W"])
        self.assertIsNone(out["C_W"])
        row = q["pool"]["residual"][0]
        row["n"] = 1
        q["pool"]["residual"].append(row.copy())
        self.evaluate(q, "rejected")
        q["pool"]["residual"][1]["label"] = "disjoint"
        self.assertEqual(self.evaluate(q, "partial")["R_W"], original["R_W"])

    def test_opaque_whole_no_duplicate(self):
        q = example("V01")
        base = self.evaluate(q)
        ext = deepcopy(first(q))
        ext.update(id="extra", n=12, whole={"state": "off", "W": 22.8})
        q["groups"].append(ext)
        self.evaluate(q, "rejected")
        del ext["gpu"]
        self.evaluate(q, "rejected")
        del ext["ng"]
        out = self.evaluate(q)
        self.assertAlmostEqual(out["server_kW"], base["server_kW"] + 12*22.8/1000)
        self.assertEqual(out["whole_cards"], ext["slots"] * 12)
        self.assertEqual(out["known_G_W"], base["G_W"])
        self.assertIsNone(out["G_W"])
        self.assertIsNone(out["B_W"])
        ext["whole"]["state"] = "unknown"
        self.evaluate(q, "rejected")
        ext["whole"]["W"] = None
        part = self.evaluate(q, "partial")
        self.assertEqual(part["known_server_kW"], base["server_kW"])
        self.assertEqual(part["server_covered_hosts"], base["hosts"])
        self.assertIsNone(part["server_kWh"])

    def test_intervals_are_not_point_estimates(self):
        q = example("V01")
        base = self.evaluate(q)
        g = first(q)
        g.update(id="A", n=4)
        g["ng"].update(B_W=None, C_W=190, B_lo_W=140, B_hi_W=470)
        h = deepcopy(g)
        h.update(id="B", n=2, ng={"route": "split", "C_W": 40, "R_W": 160})
        q["groups"].append(h)
        out = self.evaluate(q, "partial")
        self.assertAlmostEqual(out["server_lo_kW"], (base["G_W"]*6 + 190*4 + 200*2)/1000)
        self.assertAlmostEqual(out["server_hi_kW"], (base["G_W"]*6 + 470*4 + 200*2)/1000)
        self.assertIsNone(out["server_kW"])
        h["gpu"][0]["rho"] = 0
        self.assertIsNone(self.evaluate(q, "partial")["server_hi_kW"])
        g["ng"]["R_W"] = 310
        self.evaluate(q, "rejected")

    def test_explicit_unknown_card(self):
        q = example("V05")
        base = self.evaluate(q)
        g = first(q)
        g["gpu"][-1] = {"kind": "unknown", "ids": [7]}
        out = self.evaluate(q, "partial")
        self.assertEqual(out["unknown_cards"], g["n"])
        self.assertAlmostEqual(out["known_G_W"], base["G_W"] - base["inactive_W"])
        self.assertIsNone(out["G_W"])
        self.assertIsNone(out["it_kW"])
        g["gpu"][-1].update(per_card_W=0)
        self.evaluate(q, "rejected")

    def test_missing_and_overload_with_identity_conflict(self):
        q = example("V01")
        for rho in (None, 0, 1.01, .500000000001):
            g = first(q)
            g["gpu"][0]["rho"] = rho
            self.assertIsNone(self.evaluate(q, "partial")["server_kW"])
            g["gpu_model"] = "other"
            self.evaluate(q, "rejected")
            g["gpu_model"] = "B200"

    def test_precise_card_order_and_replication(self):
        q = example("V05")
        g = first(q)
        base = self.evaluate(q)
        n = g.pop("n")
        g.update(host_ids=[f"host_{i}" for i in range(n)])
        g["gpu"].reverse()
        for block in g["gpu"]:
            block["ids"].reverse()
        q["case_id"] += "_other"
        q["groups"].reverse()
        self.assertEqual(self.evaluate(q)["server_kW"], base["server_kW"])
        other = deepcopy(g)
        other.update(id="copy", host_ids=["new"])
        q["groups"].append(other)
        self.assertAlmostEqual(self.evaluate(q)["server_kW"], base["server_kW"]*(n+1)/n)
        other["host_ids"] = [g["host_ids"][0]]
        self.evaluate(q, "rejected")
        del other["host_ids"]
        other.update(n=1)
        self.evaluate(q, "rejected")

    def test_upstream_contract_and_absence(self):
        q = example("V01")
        def missing(*args):
            raise FileNotFoundError()
        def unmapped(*args):
            return {**self.grid(*args), "unmapped_group_W": 10}
        def measured(*args):
            return {**self.grid(*args), "measured_W_input": True}
        def mismatched(*args):
            return {**self.grid(*args), "rho": .11111}
        def invalid_result(*args):
            return {**self.grid(*args), "k": 27.0}
        for provider in (None, missing, unmapped):
            out = solve(q, provider)
            self.assertEqual(out["status"], "partial")
            self.assertIsNone(out["G_W"])
            self.assertIsNotNone(out["B_W"])
        for provider in (measured, mismatched, invalid_result):
            self.assertEqual(solve(q, provider)["status"], "rejected")

    def test_no_target_leakage_at_any_depth(self):
        for path in ("request", "group", "ng", "run", "feature"):
            q = example("V01")
            g = first(q)
            run = g["gpu"][0]
            if path == "feature":
                q["mode"] = "artifact"
                run.update(rho=0, features={})
            obj = {"request": q, "group": g, "ng": g["ng"], "run": run,
                   "feature": run.get("features")}[path]
            obj["target_measured_W"] = 123
            self.evaluate(q, "rejected")

    def test_nonfinite_bad_types_and_state_conflicts(self):
        for bad in (True, "0.5", math.inf, math.nan, -0.001):
            q = example("V01")
            first(q)["gpu"][0].update(rho=bad)
            self.evaluate(q, "rejected")
        for bad in (True, -1.5, 0, 1.0):
            q = example("V01")
            first(q).update(sockets=bad)
            self.evaluate(q, "rejected")
        q = example("V05")
        first(q)["gpu"][-1]["rho"] = .5
        self.evaluate(q, "rejected")
        q = example("V05")
        first(q)["gpu"][-1].update(kind="bare")
        self.evaluate(q, "rejected")
        q = example("V05")
        first(q)["gpu"][0]["ids"][0] = False
        self.evaluate(q, "rejected")


if __name__ == "__main__":
    unittest.main(verbosity=2)
