"""T03/T04. Exercise the real Step7 process from disposable input copies."""
import csv
import json
import math
import os
from pathlib import Path
import tempfile
import unittest

import training


STEP = Path(__file__).resolve().parents[1]
ROOT = Path(os.getenv("JOINTPOWER_ROOT", STEP.parents[1])).resolve()
DATA = Path(os.getenv("JOINTPOWER_DATA", STEP / "sources/execution/JointPower_step1/data")).resolve()


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class TrainingTest(unittest.TestCase):
    def setUp(self):
        folder = STEP / "audit/dev_train"
        folder.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=folder)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.case = next(row for row in records(DATA / "cases.csv") if row["case_id"] == "E3")
        self.site = json.loads((DATA / "site.json").read_bytes())
        self.req = json.loads((DATA / self.case["train_json"]).read_bytes())
        self.states = records(DATA / "train_states.csv")
        self.out = self.path / "result"
        self.out.mkdir()

    def evaluate(self):
        (self.path / self.case["train_json"]).write_text(
            json.dumps(self.req, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        with (self.path / "train_states.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(self.states[0]))
            w.writeheader()
            w.writerows(self.states)
        return training.predict(ROOT, self.path, self.case, self.site, self.out)

    def status(self, file="coverage.json"):
        return json.loads((self.out / file).read_bytes())

    def idle(self, power, source):
        for state in self.states:
            state.update(idle_kW="", source="")
        self.states[0].update(state="idle", idle_kW=power, source=source)

    def test_T03_missing_off(self):
        first = self.states.pop(0)
        self.assertEqual((first["host"], first["state"]), ("T01", "off"))
        result = self.evaluate()
        self.assertTrue(all(r["train_kW"] is None and "MISSING_INVENTORY_STATE" in
                            r["train_reason"] for r in result[:32]))
        self.assertTrue(all(r["train_kW"] is not None for r in result[32:]))
        c = self.status()
        self.assertIsNone(c["joint_inventory_kWh"])
        self.assertEqual(c["joint_host_hours"]["unknown"], 8)
        self.assertEqual(c["valid_s"], 16 * 3600)
        self.assertAlmostEqual(c["inventory_coverage"], 184/192)
        print("T03.a", c["joint_host_hours"], c["valid_s"], result[0]["train_reason"])

    def test_T03_idle_with_source(self):
        self.idle("0.30", "synthetic idle AC at T01")
        p = self.evaluate()
        self.assertTrue(all(r["idle_kW"] == r["train_kW"] == .3 and r["train_rp_kW"] == 0
                            for r in p[:32]))
        self.assertTrue(all(r["idle_kW"] == 0 for r in p[32:]))
        c = self.status()
        self.assertIn("UNASSIGNED_INVENTORY", c["warning_codes"])
        self.assertIsNone(c["raw_scenario_inventory_kWh"])
        self.assertEqual(c["joint_host_hours"], dict(active=32, off=152, idle=8, unknown=0))
        delta = c["joint_inventory_kWh"] - c["raw_scenario_plan_kWh"]
        self.assertAlmostEqual(delta, 2.4, places=10)
        print("T03.b", c["joint_host_hours"], "idle_kWh", delta)

    def test_T03_idle_missing_source(self):
        self.idle("0.30", "")
        p = self.evaluate()
        self.assertTrue(all(r["idle_kW"] is None and r["train_kW"] is None
                            and "IDLE_POWER_OR_SOURCE_MISSING" in r["train_reason"] for r in p[:32]))
        self.assertEqual(self.status()["joint_host_hours"]["unknown"], 8)
        print("T03.c", p[0]["train_reason"], "idle_kW", p[0]["idle_kW"])

    def test_T03_idle_not_off(self):
        self.idle("0.00", "synthetic")
        with self.assertRaisesRegex(ValueError, "明确断电") as exc:
            self.evaluate()
        self.assertFalse((self.out / "request.json").exists())
        print("T03.d", str(exc.exception))

    def check_partial(self, code):
        p = self.evaluate()
        c = self.status()
        self.assertEqual(c["status"], "partial")
        self.assertIn(code, c["warning_codes"])
        self.assertIn("UNASSIGNED_INVENTORY", c["warning_codes"])
        self.assertTrue(all(r["train_kW"] is None and r["train_reason"] for r in p[32:40]))
        self.assertTrue(all(r["train_kW"] is not None for r in p[:32] + p[40:]))
        self.assertIsNone(c["joint_inventory_kWh"])
        self.assertIsNone(c["raw_scenario_plan_kWh"])
        self.assertEqual(c["valid_s"], DAY_SECONDS - 7200)
        # L1 is still known while S1 is unsupported. Its total is visible after S1 ends.
        self.assertAlmostEqual(p[36]["known_train_kW"], p[40]["train_kW"], places=10)
        self.assertEqual(c["joint_host_hours"]["unknown"], 8)
        print("T04", code, c["status"], c["valid_s"], p[36]["known_train_kW"], p[36]["train_reason"])

    def test_T04_missing_host(self):
        self.req["deployments"].pop(0)
        self.check_partial("MISSING_HOST")

    def test_T04_missing_slot(self):
        self.req["deployments"][0]["active"].pop()
        self.check_partial("UNSUPPORTED_STATE")

    def test_T04_overlap(self):
        row = next(d for d in self.req["deployments"] if d["job"] == "L1")
        row["host"] = "T01"
        with self.assertRaisesRegex(ValueError, "部署同机时间重叠") as exc:
            self.evaluate()
        self.assertFalse((self.out / "request.json").exists())
        print("T04 overlap", str(exc.exception))

    def test_T04_adjacent_jobs(self):
        # Shift S2 against the right edge of S1, changing all three inputs together.
        for row in self.req["jobs"] + self.req["deployments"]:
            if row["job"] == "S2":
                row.update(start_s=36000, end_s=43200)
        changed = []
        for row in self.states:
            if row["schedule"] == "base" and row["host"] in {"T01", "T02", "T03", "T04"}:
                if row["start_s"] == "36000":
                    continue
                if row["job"] == "S2":
                    row.update(start_s="36000", end_s="43200")
                if row["start_s"] == "50400":
                    row.update(start_s="43200")
            changed.append(row)
        self.states = changed
        p = self.evaluate()
        c = self.status()
        self.assertEqual(c["joint_host_hours"], dict(active=32, off=160, idle=0, unknown=0))
        self.assertEqual([p[s]["active_train_hosts"] for s in (39, 40, 47, 48)], [8, 8, 4, 0])
        self.assertEqual(p[39]["train_kW"], p[40]["train_kW"])
        self.assertAlmostEqual(math.fsum(r["train_kW"] / 4 for r in p), 79.49153170477693, places=9)
        print("T04 adjacent", c["joint_host_hours"], p[39]["train_kW"], p[40]["train_kW"])

    def test_T04_upstream_reject(self):
        # Assign mutually incompatible physical memory to the same four machines.
        for j in self.req["jobs"]:
            if j["job"] in ("S1", "S2"):
                j["hardware"] = "K384" if j["job"] == "S1" else "K768"
        p = self.evaluate()
        call = self.status("call.json")
        self.assertEqual(call["exit_code"], 0)
        self.assertEqual(call["status"], "reject")
        self.assertIn("HARDWARE_CONFLICT", call["reason"])
        self.assertTrue(all(r["train_kW"] is None and "TRAIN_REJECT" in r["train_reason"] for r in p))
        self.assertEqual(self.status()["valid_s"], 0)
        self.assertIsNone(self.status()["joint_inventory_kWh"])
        print("T04 reject", call["exit_code"], call["reason"], self.status()["valid_s"])

    def test_T04_non_grid(self):
        self.req["jobs"][0]["start_s"] += 300
        with self.assertRaisesRegex(ValueError, "刻钟边界") as exc:
            self.evaluate()
        self.assertFalse((self.out / "request.json").exists())
        print("T04 non-grid", str(exc.exception))


DAY_SECONDS = 86400

