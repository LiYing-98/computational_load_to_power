"""专项回归。采用自造站点、五分钟窗口与清单，不读取验收包。"""
import csv
import json
import tempfile
import unittest
from pathlib import Path

import batch
from external import estimate


BASE = dict(site="South", series="trial", slot=0, start="2026-04-03T00:00:00+08:00",
            spatial_level="site", boundary="AC_input", duration_s=300, server_kW=48)
TOTAL = {"total_kW": 12}
FIELDS = ("network_kW", "storage_kW", "rack_it_kW", "known_shared_kW",
          "shared_kW", "it_kW", "shared_kWh", "it_kWh")
BODY = dict(id="A", count=2, unit_W=385, optics_excluded=True)


def export(patches, plan):
    """在独立临时目录运行正式批量入口并回读两份输出。"""
    rows = [dict(BASE, slot=i, start=f"2026-04-03T00:{5*i:02d}:00+08:00",
                 status=" uPStReAm ", server_status=" sCENArio\t", it_status="missing_shared",
                 server_kWh="4.000001", note="现场, 原文") for i in range(len(patches))]
    with tempfile.TemporaryDirectory() as folder:
        source, output = Path(folder) / "src.csv", Path(folder) / "dst.csv"
        with source.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            for row, edits in zip(rows, patches):
                row.update(edits)
                writer.writerow(row)
        batch.run(source, output, plan, seconds=300 * len(rows))
        with output.open(encoding="utf-8-sig", newline="") as f:
            actual = list(csv.DictReader(f))
        return rows, actual, json.loads(output.with_suffix(".summary.json").read_text(encoding="utf-8"))


class RevisionTests(unittest.TestCase):
    def rejected(self, w, plan=TOTAL):
        result = estimate(w, plan)
        self.assertEqual(result["status"], "rejected")
        self.assertTrue(result["reason"].strip())
        for key in FIELDS:
            self.assertIsNone(result[key], key)

    def test_energy_at_both_limits_and_beyond(self):
        # 80 kW × 1125 s / 3600 = 25 kWh，联合电量必须仍按功率积分。
        w = dict(BASE, duration_s=1125, server_kW=80)
        for energy in (24.999999, 25.000001):
            r = estimate(dict(w, server_kWh=energy), TOTAL)
            self.assertEqual(r["status"], "scenario")
            self.assertAlmostEqual(r["it_kWh"], 28.75, places=12)
        for energy in (24.999998999, 25.000001001):
            self.rejected(dict(w, server_kWh=energy))

    def test_absolute_tolerance_at_large_scale(self):
        # 默认相对容差会误放行这里的 0.00002 kWh 差值。
        self.rejected(dict(BASE, server_kW=1_200_000, server_kWh=100_000.00002))

    def test_energy_without_power(self):
        w = dict(BASE, server_kW=None, ref_kW=40, status=" partial ")
        r = estimate(dict(w, server_kWh=5), TOTAL)
        self.assertEqual(r["status"], "partial")
        self.assertIsNone(r["it_kWh"])
        self.assertEqual(r["shared_kWh"], 1)
        for bad in (float("nan"), float("inf"), float("-inf"), False, -0.01, "bad"):
            with self.subTest(energy=bad):
                self.rejected(dict(w, server_kWh=bad), {})

    def test_each_status_must_allow_the_reading(self):
        w = dict(BASE, server_kW=0, status=" UPSTREAM ", server_status=" Scenario ",
                 it_status="missing_shared")
        self.assertEqual(estimate(w, TOTAL)["it_kW"], 12)
        for column in ("status", "server_status"):
            for value in ("", " \t", "other", " PARTIAL ", "mIsSiNg", "Rejected", "NOT_CONNECTED"):
                with self.subTest(column=column, value=value):
                    self.rejected(dict(w, **{column: value}), {})
        self.rejected(dict(w, server_status=" upstream "))

    def test_mixed_network_known_body_once(self):
        network = [BODY, dict(BODY, id="B", count=3, unit_W=125, extra_optics_W=None),
                   dict(BODY, id="C", count=1, unit_W=245, extra_optics_W=10),
                   dict(id="D", count=2, unit_W=320, optics_excluded=False)]
        for ordering in (network, network[::-1]):
            plan = {"groups": dict(network=ordering, storage=1.125, rack_it=0.035)}
            r = estimate(BASE, plan)
            self.assertEqual(r["status"], "partial")
            self.assertAlmostEqual(r["known_shared_kW"], 3.2)
            for key in ("network_kW", "shared_kW", "it_kW", "shared_kWh", "it_kWh"):
                self.assertIsNone(r[key])
            by_id = {item["id"]: item for item in r["trace"]["items"]}
            for tag in ("A", "B"):
                self.assertIs(by_id[tag]["optics_excluded"], True)
                self.assertIsNone(by_id[tag]["extra_optics_W"])
            self.assertEqual(by_id["C"]["extra_optics_W"], 10)
            self.assertIs(by_id["D"]["optics_excluded"], False)

    def test_incomplete_inventory_and_explicit_zero(self):
        for row in (dict(BODY, count=None), dict(BODY, unit_W=None)):
            groups = {"network": [row]}
            self.assertIsNone(estimate(BASE, {"groups": groups})["known_shared_kW"])
            groups["rack_it"] = 0
            self.assertEqual(estimate(BASE, {"groups": groups})["known_shared_kW"], 0)
        for row, kw in ((dict(BODY, count=0, extra_optics_W=None), 0),
                        (dict(BODY, extra_optics_W=0), 0.77)):
            plan = {"groups": dict(network=[row], storage=0, rack_it=0)}
            self.assertEqual(estimate(BASE, plan)["shared_kW"], kw)

    def test_invalid_rows_take_priority_over_missing_optics(self):
        for row in (dict(BODY), dict(BODY, id="B", extra_optics_W=float("inf")),
                    dict(BODY, id="C", extra_optics_W=False)):
            self.rejected(BASE, {"groups": {"network": [BODY, row]}})

    def test_csv_text_and_independent_valid_windows(self):
        edits = [{}, dict(status="Partial ", server_kW=0, server_kWh="0"),
                 dict(server_status=" REJECTED\t"), dict(server_kWh="NaN"),
                 dict(status=" PARTIAL ", server_kW="", server_kWh=""),
                 dict(server_kW=0, server_kWh="0.00000"), dict(server_kWh="")]
        original, rows, s = export(edits, TOTAL)
        self.assertEqual(len(rows), len(original))
        for before, after in zip(original, rows):
            self.assertEqual({k: after[k] for k in before}, {k: str(v) for k, v in before.items()})
            self.assertEqual(after["external_formal"], "false")
        self.assertEqual([r["combined_it_status"] for r in rows],
                         ["scenario"] + ["rejected"] * 3 + ["partial", "scenario", "scenario"])
        self.assertEqual(rows[4]["shared_status"], "scenario")
        for r in rows[1:4]:
            self.assertTrue(all(r[k] == "" for k in FIELDS))
        for key, seconds, energy in (("server", 900, 8), ("shared", 1200, 4), ("it", 900, 11)):
            self.assertEqual(s[key]["valid_s"], seconds)
            self.assertAlmostEqual(s[key]["known_kWh"], energy, places=12)
            for field in ("period_kWh", "mean_kW", "peak_window_kW", "peak_starts"):
                self.assertIsNone(s[key][field])

    def test_csv_decimal_boundary_before_float_rounding(self):
        edits = [dict(server_kWh="4.0000010000000001"),
                 dict(server_kWh="4.000001", server_kW="47.9999999999999999"),
                 dict(server_kWh="-1e-400", server_kW=0),
                 dict(server_kWh="4.0000010000000000")]
        _, rows, s = export(edits, TOTAL)
        self.assertEqual([r["combined_it_status"] for r in rows],
                         ["rejected", "rejected", "rejected", "scenario"])
        self.assertEqual(s["server"]["valid_s"], 300)
        self.assertEqual(s["it"]["period_kWh"], None)

    def test_csv_unknown_optics_keep_server_only(self):
        plan = {"groups": dict(network=[BODY], storage=0.23, rack_it=0)}
        _, rows, s = export([{}, {}], plan)
        self.assertEqual(s["server"]["period_kWh"], 8)
        for row in rows:
            item = json.loads(row["external_trace"])["items"][0]
            self.assertIs(item["optics_excluded"], True)
            self.assertIsNone(item["extra_optics_W"])
            self.assertEqual(float(row["known_shared_kW"]), 1)
            self.assertEqual(row["shared_status"], "partial")
        for key in ("shared", "it"):
            self.assertEqual(s[key]["valid_s"], 0)
            self.assertIsNone(s[key]["known_kWh"])
