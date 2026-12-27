"""Small, independently constructed fixtures, no dependency on upstream models or the kit."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

import batch


class BatchTests(unittest.TestCase):
    def setUp(self):
        base = dict(site="A", series="run", spatial_level="site", boundary="AC_input",
                    hosts=32, status="upstream", note="保留,原始")
        self.a = dict(base, slot=0, duration_s=600, server_kW=80, start="2026-01-01T00:00:00+08:00")
        self.b = dict(base, slot=1, duration_s=3000, server_kW=20, start="2025-12-31T16:10:00Z")
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name)/"in.csv"
        self.out = Path(temp.name)/"out.csv"

    def feed(self, *rows):
        with self.source.open("w", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)

    def export(self, plan=None, **kw):
        return batch.run(self.source, self.out, {"total_kW":4} if plan is None else plan,
                         seconds=3600, **kw)

    def result(self):
        with self.out.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def test_independent_clock_and_weighted_average(self):
        self.feed(self.b, self.a)
        s = self.export()
        self.assertEqual(s["it"]["mean_kW"], 34)
        self.assertEqual(s["it"]["period_kWh"], 34)
        self.assertEqual(s["it"]["peak_window_kW"], 84)
        self.assertEqual(s["it"]["valid_s"], 3600)
        self.assertEqual(self.result()[0]["status"], "upstream")
        self.assertEqual(self.result()[0]["note"], self.a["note"])
        self.assertEqual(json.loads(self.result()[0]["external_trace"])["method"], "total")

    def test_gap_at_either_end(self):
        for row in (self.a, self.b):
            self.feed(row)
            results, s = batch.calculate(batch.read_site(self.source), {"total_kW":0},
                                         start=self.a["start"], seconds=3600)
            self.assertEqual(s["missing_s"], 3600-row["duration_s"])
            self.assertAlmostEqual(s["it"]["known_kWh"], row["server_kW"]*row["duration_s"]/3600)
            for k in ("mean_kW", "peak_window_kW", "period_kWh"):
                self.assertIsNone(s["it"][k])

    def test_separate_valid_time(self):
        self.feed(self.a, dict(self.b, server_kW="", status="partial"))
        s = self.export()
        self.assertEqual(s["it"]["valid_s"], 600)
        self.assertEqual(s["shared"]["period_kWh"], 4)
        self.assertIsNone(s["it"]["period_kWh"])
        self.assertEqual(self.result()[1]["it_kW"], "")
        self.assertEqual(self.result()[1]["shared_status"], "scenario")

    def test_identifiers_and_double_counting(self):
        for w in [dict(self.b, site="B"), dict(self.b, series="ref"), dict(self.b, slot=0),
                  dict(self.b, start="2026-01-01T00:09:59+08:00"),
                  dict(self.b, start="2026-01-01T00:10:00"), dict(self.b, boundary="DC_input"),
                  dict(self.b, spatial_level="rack")]:
            self.feed(self.a, w)
            with self.assertRaises(ValueError):
                self.export()
        self.feed(dict(self.a, shared_kW=0))
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse(self.out.exists())

    def test_explicit_selection_and_skip_racks(self):
        self.feed(self.a, self.b, dict(self.a, site="B"), dict(self.a, series="ref"),
                  dict(self.a, spatial_level="rack_group"))
        self.assertEqual(self.export(site="A", series="run")["windows"], 2)

    def test_whole_plan_switch_and_invalid_row(self):
        self.feed(self.a, self.b)
        switch = {"start":"2026-01-01T00:10:00+08:00", "plan":{"total_kW":10}}
        for bad in ([switch, switch], [dict(switch, start="2026-01-01T00:12:00+08:00")]):
            with self.assertRaises(ValueError):
                self.export(changes=bad)
        s = self.export(plan={"total_kW":-2}, changes=[switch])
        self.assertEqual(s["counts"], {"rejected":1,"scenario":1})
        self.assertEqual(s["it"]["valid_s"], 3000)
        self.assertTrue(s["server"]["complete"])
        self.assertIsNone(s["it"]["period_kWh"])
        self.assertEqual(float(self.result()[1]["it_kW"]), 30)

    def test_output_may_not_replace_input_or_previous_result(self):
        self.feed(self.a, self.b)
        raw = self.source.read_bytes()
        with self.assertRaises(ValueError):
            batch.run(self.source, self.source, {})
        self.export()
        with self.assertRaises(ValueError):
            self.export()
        self.assertEqual(self.source.read_bytes(), raw)
        self.assertTrue(self.out.exists())

    def test_v02_requires_metadata_and_preserves_facility_gaps(self):
        rows = [{k:v for k,v in r.items() if k not in ("site", "series", "spatial_level")}
                for r in (self.a, self.b)]
        self.feed(*(dict(r, scope="服务器集群功率", it_kW="", cooling_kW="") for r in rows))
        with self.assertRaises(ValueError):
            self.export()
        self.export(site="A", series="run")
        self.assertTrue(all(r["site"] == "A" and r["cooling_kW"] == "" for r in self.result()))

    def test_broken_numeric_in_a_single_window(self):
        self.feed(dict(self.a, server_kW="NaN"), self.b)
        s = self.export()
        self.assertEqual(s["counts"], {"rejected":1, "scenario":1})
        self.assertEqual(s["server"]["valid_s"], 3000)
        self.assertIsNone(s["it"]["mean_kW"])

    def test_conflicting_coverage_never_scored(self):
        for key, invalid, valid in [("time_coverage", 0.5, 1), ("scope_coverage","partial","complete"),
                                    ("timezone","+01:00", "Z"), ("server_status","partial","scenario")]:
            self.feed({**self.a, key:invalid}, {**self.b, key:valid})
            rows, s = batch.calculate(batch.read_site(self.source), {"total_kW":1}, seconds=3600)
            self.assertEqual(rows[0]["external_status"], "rejected")
            self.assertEqual(s["it"]["valid_s"], 3000)
            self.assertIsNone(s["it"]["period_kWh"])
