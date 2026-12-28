"""Rebuild real inference from replaceable inputs, with no published output series."""
import csv
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

import inference


STEP = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("JOINTPOWER_ROOT", STEP.parents[1])).resolve()
DATA = Path(os.environ.get("JOINTPOWER_DATA", STEP / "sources/execution/JointPower_step1/data")).resolve()


def rows(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def first_response(out):
    with (out / "responses.jsonl").open(encoding="utf-8") as f:
        return json.loads(f.readline())


class InferenceTests(unittest.TestCase):
    def setUp(self):
        scratch = STEP / "audit/dev_infer"
        scratch.mkdir(parents=True, exist_ok=True)
        work = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(work.cleanup)
        self.temp = Path(work.name)
        self.data = self.temp / "inputs"
        self.data.mkdir()
        for key in ("layout.json", "demand.csv", "profile_grid.csv", "train_base.json"):
            shutil.copyfile(DATA / key, self.data / key)
        self.demand = rows(self.data / "demand.csv")
        self.layout = json.loads((self.data / "layout.json").read_text("utf-8-sig"))
        self.site = json.loads((DATA / "site.json").read_text("utf-8-sig"))
        self.cases = {r["case_id"]: r for r in rows(DATA / "cases.csv")}
        self.e1 = self.cases["E1"]

    def replace_demand(self, demand):
        with (self.data / "demand.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, list(demand[0]))
            w.writeheader()
            w.writerows(demand)

    def replace_layout(self, layout):
        (self.data / "layout.json").write_text(json.dumps(layout), encoding="utf-8")

    def calculate(self, name):
        return inference.predict(ROOT, self.data, self.e1, self.site, self.temp / name)

    def test_T01_instance_and_aggregation(self):
        base = self.calculate("base")
        self.demand[0]["A"] = "0.50"
        self.replace_demand(self.demand)
        new = self.calculate("new")
        watts = {float(r["rho"]): float(r["G_group_W"]) for r in rows(self.data / "profile_grid.csv")
                 if r["ref_id"] == "P0010" and r["G_group_W"]}
        expected = (watts[.50] - watts[.25]) * 80 / 1000
        actual = new[0]["infer_kW"] - base[0]["infer_kW"]
        self.assertAlmostEqual(actual, expected, delta=1e-9)
        self.assertEqual(base[1:], new[1:])
        old, updated = (first_response(self.temp / name)["calls"] for name in ("base", "new"))
        changed = [(b["service"], b["instances"]) for a, b in zip(old, updated, strict=True) if a != b]
        self.assertEqual(changed, [("A", 40), ("A", 40)])
        print(f"T01 仅 A 的 80 个实例首窗改变，预期 {expected:.12f} kW，实际 {actual:.12f} kW")

    def test_T02_unsupported_and_preserved(self):
        self.demand[0]["A"] = "0.10"
        self.replace_demand(self.demand)
        daily = self.calculate("unsupported")
        rec = daily[0]
        self.assertEqual(sum(900 for w in daily if w["infer_kW"] is None), 900)
        self.assertIn("outside_observed_rho_range", rec["infer_reason"])
        for field in ("infer_run_kW","infer_gpu_kW","infer_kW"):
            self.assertIsNone(rec[field])
        self.assertEqual([rec[f"infer_{k}_kW"] for k in ("nonrun", "cpu", "residual")], [28.,28.15,25.35])
        calls = first_response(self.temp / "unsupported")["calls"]
        self.assertEqual({c["service"] for c in calls if c["G_group_W"] is not None}, {"B", "C", "D"})
        print("T02 预期与实际均缺 900 s，保留 B/C/D、未运行卡 28.0 kW、CPU 28.15 kW 与 R 25.35 kW")

    def test_T02_duplicate_cross_site_or_series(self):
        for issue in ("duplicate", "site", "series", "case_id", "start", "slot", "duration_s", "naive", "nan", "negative"):
            with self.subTest(issue=issue):
                sample = deepcopy(self.demand)
                if issue == "duplicate":
                    sample[1] = sample[0]
                elif issue in ("site", "series", "case_id"):
                    for r in sample:
                        r[issue] = {"site": self.site["site"], "series": self.site["source_series"], "case_id":"E1"}[issue]
                    sample[-1][issue] = "another"
                elif issue == "naive":
                    sample[-1]["start"] = sample[-1]["start"].split("+")[0]
                elif issue in ("nan", "negative"):
                    sample[-1]["A"] = "NaN" if issue == "nan" else "-0.25"
                elif issue == "duration_s":
                    sample[-1][issue] = "300"
                else:
                    sample[-1][issue] = sample[0][issue]
                self.replace_demand(sample)
                with self.assertRaises(ValueError):
                    inference.preflight(ROOT, self.data, self.e1, self.site)

    def test_cross_pool_and_site_identity(self):
        layout = deepcopy(self.layout)
        for g in layout["groups"]:
            g["host_ids"] = [f'{g["id"]}_server{i:02}' for i in range(g.pop("n"))]
        self.replace_layout(layout)
        inference.preflight(ROOT, self.data, self.cases["E3"], self.site)
        layout["groups"][0]["host_ids"][0] = "T01"
        self.replace_layout(layout)
        with self.assertRaisesRegex(ValueError, "主机重叠"):
            inference.preflight(ROOT, self.data, self.cases["E3"], self.site)
        self.replace_layout(dict(self.layout,site="other_site"))
        with self.assertRaisesRegex(ValueError, "跨站"):
            inference.preflight(ROOT, self.data, self.e1, self.site)

    def test_unknown_deployment_and_missing_service(self):
        layout = deepcopy(self.layout)
        del layout["groups"][0]["gpu"][0]["ref_id"]
        self.replace_layout(layout)
        day = self.calculate("no_key")
        self.assertTrue(all(r["infer_kW"] is None and "missing_ref_id" in r["infer_reason"] for r in day))
        for r in self.demand:
            del r["A"]
        self.replace_demand(self.demand)
        with self.assertRaisesRegex(ValueError, "逐服务"):
            inference.preflight(ROOT, self.data, self.e1, self.site)

    def test_inventory_and_component_overlap(self):
        for issue in ("card", "whole", "shared", "wrong_B", "ng_pool", "unrequested_input",
                      "direct_B", "redundant_B", "missing_C", "missing_R"):
            with self.subTest(issue=issue):
                layout = deepcopy(self.layout)
                g = layout["groups"][0]
                if issue == "card":
                    g["gpu"][1]["ids"][0] = 0
                elif issue == "whole":
                    g["whole"] = dict(state="standby", W=750)
                elif issue == "shared":
                    layout["shared_W"] = 1000
                elif issue == "wrong_B":
                    g["ng"]["B_W"] = 700
                elif issue == "ng_pool":
                    layout["pool"] = {"unit": "host"}
                elif issue == "direct_B":
                    g["ng"] = dict(route="direct", B_W=600)
                elif issue == "redundant_B":
                    g["ng"]["B_W"] = 600
                elif issue in ("missing_C", "missing_R"):
                    g["ng"][issue[-1]+"_W"] = None
                else:
                    g["ng"]["C_kW"] = 0.32
                self.replace_layout(layout)
                with self.assertRaises(ValueError):
                    inference.preflight(ROOT, self.data, self.e1, self.site)

    def test_nonmonotone_response_above_reference(self):
        self.demand[0]["D"] = "0.90"
        self.demand[1]["D"] = "1.00"
        self.replace_demand(self.demand)
        day = self.calculate("response")
        self.assertGreater(day[0]["infer_run_kW"], day[1]["infer_run_kW"])
        d = [r for r in first_response(self.temp / "response")["calls"] if r["service"] == "D"]
        self.assertTrue(all(r["k"] > 1 for r in d))


if __name__ == "__main__":
    unittest.main()
