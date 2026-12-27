"""单窗独立回归。仅依赖公开接口，不读取验收答案。"""
import json
import random
import unittest
from copy import deepcopy

from external import estimate


GROUPS = ("network", "storage", "rack_it")
POWER = tuple(g + "_kW" for g in GROUPS) + ("known_shared_kW", "shared_kW", "it_kW")
QUANTITIES = POWER + ("shared_kWh", "it_kWh")


class ExternalTests(unittest.TestCase):
    def setUp(self):
        self.window = dict(site="east", series="plan", slot=8, spatial_level="site",
                           boundary="AC_input", start="2026-11-02T02:00:00+08:00",
                           duration_s=720, hosts=45, server_kW=82.125, ref_kW=99)

    def call(self, plan, status="scenario", **changes):
        result = estimate(dict(self.window, **changes), plan)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["status"], status, result)
        self.assertIs(result["formal"], False)
        if status != "scenario":
            self.assertTrue(result["reason"].strip())
        if status == "rejected":
            for field in QUANTITIES:
                self.assertIsNone(result[field], field)
        if result["known_shared_kW"] is not None:
            trace = result["trace"]
            self.assertTrue(trace["method"].strip())
            self.assertIsInstance(trace["sources"], list)
            self.assertTrue(trace["sources"])
            self.assertTrue(all(isinstance(x, str) and x.strip() for x in trace["sources"]))
        return result

    def test_inventory_integer_milliwatts(self):
        # 在整数毫瓦下逐项累加，独立核算浮点接口和变时长积分。
        rng = random.Random(41227)
        for i in range(80):
            groups, totals = {}, {}
            for group in GROUPS:
                groups[group], totals[group] = [], 0
                for j in range(rng.randint(1, 5)):
                    count, mw = rng.randrange(20), rng.randrange(2_000_000)
                    groups[group].append(dict(id=f"{group}-{j}", count=count, unit_W=mw / 1000))
                    totals[group] += count * mw
            seconds = rng.randint(1, 5400)
            with self.subTest(i=i):
                r = self.call({"groups": groups}, duration_s=seconds)
                for group, mw in totals.items():
                    self.assertAlmostEqual(r[group + "_kW"], mw / 1_000_000)
                shared = sum(totals.values()) / 1_000_000
                self.assertAlmostEqual(r["known_shared_kW"], shared)
                self.assertAlmostEqual(r["shared_kW"], shared)
                self.assertAlmostEqual(r["shared_kWh"], shared * seconds / 3600)
                self.assertAlmostEqual(r["it_kWh"], (82.125 + shared) * seconds / 3600)

    def test_zero_missing_and_no_plan(self):
        self.assertIsNone(self.call({}, "not_connected")["known_shared_kW"])
        part = self.call({"groups": {"storage": 0}}, "partial")
        self.assertEqual(part["known_shared_kW"], 0)
        self.assertIsNone(part["it_kW"])
        total = self.call({"total_kW": 0})
        self.assertEqual(total["it_kW"], self.window["server_kW"])
        for g in GROUPS:
            self.assertIsNone(total[g + "_kW"])
        gap = self.call({"total_kW": 5}, "partial", server_kW=None)
        self.assertEqual(gap["shared_kWh"], 1)
        self.assertIsNone(gap["it_kW"])
        self.assertIsNone(gap["it_kWh"])

    def test_missing_inside_inventory(self):
        for row in (dict(count=None, unit_W=200), dict(count=2, unit_W=None),
                    dict(count=1, device="unregistered")):
            with self.subTest(row=row):
                rows = [dict(id="A", count=7, unit_W=125), dict(id="B", **row)]
                r = self.call({"groups": {"network": rows, "storage": 1, "rack_it": 0}}, "partial")
                self.assertEqual(r["known_shared_kW"], 1.875)
                for key in ("network_kW", "shared_kW", "it_kWh"):
                    self.assertIsNone(r[key])

    def test_conflict_before_missing(self):
        a = dict(id="A", count=2, unit_W=650)
        b = dict(id="A", count=3, device="unregistered")
        for groups in ({"network": [a, b]}, {"network": [b], "storage": [a]},
                       {"storage": [dict(a, device="ibm_fs5300_12")]},
                       {"rack_it": [dict(a, id="  ")]}):
            with self.subTest(groups=groups):
                self.call({"groups": groups}, "rejected", server_kW=None)

    def test_nonfinite_and_boolean(self):
        for bad in (float("inf"), float("-inf"), float("nan"), True, False):
            with self.subTest(value=bad):
                self.call({"total_kW": bad}, "rejected")
                self.call({"total_kW": 1}, "rejected", duration_s=bad)
                self.call({"groups": {"rack_it": bad}}, "rejected", server_kW=None)

    def test_time_and_preexisting_readings(self):
        for patch in (dict(start="2026-11-02T05:12:30"), dict(shared_kW=0), dict(it_kW=0),
                      dict(scope_id="west"), dict(timezone="+00:00"), dict(time_coverage=0.99)):
            with self.subTest(patch=patch):
                self.call({"total_kW": 0}, "rejected", **patch)

    def test_unknown_profile_and_unsupported_unit(self):
        for plan in ({"profile":"does-not-exist"}, {"groups":{"storage":[]}},
                     {"groups":{"network":[{"id":"n","count":2,"unit_kW":1.4}]}},
                     {"groups":{"cooling":2}}, {"groups":{"storage":False}}):
            self.call(plan, "rejected")

    def test_template_cannot_infer_power_from_zero_installed_servers(self):
        for hosts in (0, None):
            r = self.call({"profile":"demo32", "groups":{"network":0}}, "partial", hosts=hosts)
            self.assertEqual(r["known_shared_kW"], 0)
            self.assertIsNone(r["shared_kW"])
            self.assertIsNone(r["it_kW"])

    def test_optics_only_when_explicitly_excluded(self):
        row = dict(id="S", count=3, unit_W=625, extra_optics_W=75, optics_excluded=True)
        plan = {"groups": {"network": [row], "storage": 0, "rack_it": 0}}
        self.assertAlmostEqual(self.call(plan)["network_kW"], 2.1)
        for flag in (False, 1, "true"):
            self.call({"groups": {"network": [dict(row, optics_excluded=flag)]}}, "rejected")
        self.call({"groups": {"storage": [row]}}, "rejected")

    def test_profile_override_and_call_isolation(self):
        plan = {"profile": "demo32", "groups": {"network": 0, "rack_it": None}}
        original = deepcopy((self.window, plan))
        baseline = self.call({"profile": "demo32"})
        result = self.call(plan, "partial")
        self.assertEqual(result["network_kW"], 0)
        self.assertIsNone(result["rack_it_kW"])
        self.assertEqual(result["known_shared_kW"], baseline["storage_kW"])
        result["trace"]["sources"].clear()
        self.call({"total_kW": 20})
        self.call(plan, "partial")
        self.assertEqual(estimate(self.window, plan)["known_shared_kW"], baseline["storage_kW"])
        self.assertEqual((self.window, plan), original)
        changed = self.call({"profile": "demo32"}, server_kW=0, duration_s=180)
        self.assertEqual(changed["shared_kW"], baseline["shared_kW"])
        self.assertAlmostEqual(changed["it_kWh"], baseline["shared_kWh"] / 4)
