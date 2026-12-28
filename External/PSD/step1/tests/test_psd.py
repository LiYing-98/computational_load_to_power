"""PSD 黑盒回归。期望值来自手算，独立于研究入口和随包验收器。"""

import math
import unittest
from copy import deepcopy

import psd


LOADS = ("it_kW", "cooling_kW", "other_aux_kW")
LOSSES = ("it_supply_loss_kW", "cooling_supply_loss_kW", "aux_supply_loss_kW")
BAD_NUMBERS = (False, True, "", "0.9", -0.01, math.inf, -math.inf, math.nan)
INVALID = (ValueError, TypeError)


def row(start="2026-01-01T00:00:00+08:00", seconds=900, loads=(950, 180, 16)):
    return {"start": start, "duration_s": seconds, **dict(zip(LOADS, loads))}


class Contract(unittest.TestCase):
    def check(self, result, **expected):
        """空值、状态、缺项顺序精确匹配。数值不接受布尔值。"""
        self.assertIs(type(result), dict)
        for key, value in expected.items():
            actual = result[key]
            if type(value) in (float, int):
                self.assertIn(type(actual), (int, float), key)
                self.assertTrue(math.isclose(actual, value, abs_tol=1e-8, rel_tol=1e-10),
                                f"{key}: {actual!r} != {value!r}")
            else:
                self.assertEqual(actual, value, key)


class PointTests(Contract):
    def test_reference_includes_all_external_losses(self):
        self.check(psd.point(950, 180, 16), status="complete", missing_fields=[],
                   center_kW=1200, known_center_kW=1200, supply_efficiency=0.955,
                   supply_loss_kW=54, known_supply_loss_kW=54, it_supply_loss_kW=50,
                   cooling_supply_loss_kW=3.673469387755102, aux_supply_loss_kW=0.326530612244898)

    def test_each_end_use_alone(self):
        for loads, losses, total, loss, eta in [
            ((95, 0, 0), (5, 0, 0), 100, 5, 0.95),
            ((0, 98, 0), (0, 2, 0), 100, 2, 0.98),
            ((0, 0, 49), (0, 0, 1), 50, 1, 0.98),
        ]:
            with self.subTest(loads=loads):
                self.check(psd.point(*loads), center_kW=total, supply_loss_kW=loss,
                           supply_efficiency=eta, **dict(zip(LOSSES, losses)))

    def test_zero_input_has_undefined_efficiency(self):
        self.check(psd.point(0, 0.0, 0), status="complete", missing_fields=[],
                   center_kW=0, supply_loss_kW=0, supply_efficiency=None,
                   known_center_kW=0, known_supply_loss_kW=0,
                   it_supply_loss_kW=0, cooling_supply_loss_kW=0, aux_supply_loss_kW=0)

    def test_seven_missing_patterns_and_known_zero(self):
        # 三项已知时各自入口为 100、100、50 kW，损耗为 5、2、1 kW。
        for loads, missing, losses, known, cost in [
            ((None, 98, 49), [0], (None, 2, 1), 150, 3),
            ((95, None, 49), [1], (5, None, 1), 150, 6),
            ((95, 98, None), [2], (5, 2, None), 200, 7),
            ((None, None, 49), [0, 1], (None, None, 1), 50, 1),
            ((None, 98, None), [0, 2], (None, 2, None), 100, 2),
            ((95, None, None), [1, 2], (5, None, None), 100, 5),
            ((None, None, None), [0, 1, 2], (None, None, None), None, None),
            ((None, 0, None), [0, 2], (None, 0, None), 0, 0),
        ]:
            with self.subTest(loads=loads):
                self.check(psd.point(*loads), status="partial", missing_fields=[LOADS[i] for i in missing],
                           center_kW=None, supply_loss_kW=None, supply_efficiency=None,
                           known_center_kW=known, known_supply_loss_kW=cost, **dict(zip(LOSSES, losses)))

    def test_aux_zero_and_unknown_at_reference(self):
        self.check(psd.point(950, 180, None), status="partial", center_kW=None,
                   known_center_kW=1183.673469387755, known_supply_loss_kW=53.6734693877551)
        self.check(psd.point(950, 180, 0), status="complete", center_kW=1183.673469387755,
                   supply_loss_kW=53.6734693877551, aux_supply_loss_kW=0)

    def test_ten_kw_changes_including_transfer(self):
        for loads, delta in [
            ((940, 180, 16), -10.526315789473685),
            ((950, 170, 16), -10.204081632653061),
            ((950, 180, 6), -10.204081632653061),
            ((940, 190, 16), -0.322234156820623),
        ]:
            with self.subTest(loads=loads):
                self.check({"change": psd.point(*loads)["center_kW"] - 1200}, change=delta)

    def test_unit_efficiency(self):
        self.check(psd.point(1.25, 0.5, 2, eta_IT=1, eta_nonIT=1.0),
                   center_kW=3.75, supply_loss_kW=0, supply_efficiency=1,
                   it_supply_loss_kW=0, cooling_supply_loss_kW=0, aux_supply_loss_kW=0)

    def test_configuration_is_local(self):
        self.check(psd.point(80, 30, 15, eta_IT=0.8, eta_nonIT=0.9),
                   center_kW=150, supply_loss_kW=25, supply_efficiency=0.8333333333333334,
                   it_supply_loss_kW=20, cooling_supply_loss_kW=10/3, aux_supply_loss_kW=5/3)
        self.check(psd.point(95, 98, 49), center_kW=250, supply_loss_kW=8)

    def test_loads_required_and_efficiencies_keyword_only(self):
        with self.assertRaises(TypeError):
            psd.point(950, 180)
        with self.assertRaises(TypeError):
            psd.point(950, 180, 16, 0.8, 0.9)

    def test_bad_load_even_when_another_is_missing(self):
        for field in LOADS:
            for bad in BAD_NUMBERS:
                with self.subTest(field=field, bad=bad), self.assertRaises(INVALID):
                    psd.point(**{**dict.fromkeys(LOADS), field: bad})

    def test_efficiencies_checked_even_without_load(self):
        for field in ("eta_IT", "eta_nonIT"):
            for bad in BAD_NUMBERS + (0, None, 1.00001, 95):
                with self.subTest(field=field, bad=bad):
                    with self.assertRaises(INVALID):
                        psd.point(None, None, None, **{field: bad})
                    with self.assertRaises(INVALID):
                        psd.series([row(loads=(0, 0, 0))], **{field: bad})


class SeriesTests(Contract):
    def test_reference_window(self):
        result = psd.series([row()])
        self.check(result["rows"][0], **row(), center_kW=1200, supply_loss_kW=54,
                   center_kWh=300, supply_loss_kWh=13.5, supply_efficiency=0.955)
        self.check(result["summary"], status="complete", row_count=1, complete_windows=1,
                   duration_s=900, covered_duration_s=900, center_kWh=300, supply_loss_kWh=13.5,
                   complete_center_kWh=300, complete_supply_loss_kWh=13.5, supply_efficiency=0.955)

    def test_energy_ratio_across_year_and_unequal_windows(self):
        # 入口 25 + 100 kWh，末端 23.75 + 98 kWh，效率为 97.4%。
        rows = [row("2026-12-31T23:45:00+08:00", 900, (95, 0, 0)),
                row("2027-01-01T00:00:00+08:00", 1800, (0, 196, 0))]
        result = psd.series(rows)
        self.check(result["rows"][0], **rows[0], center_kWh=25, supply_loss_kWh=1.25)
        self.check(result["rows"][1], **rows[1], center_kWh=100, supply_loss_kWh=2)
        self.check(result["summary"], duration_s=2700, covered_duration_s=2700,
                   center_kWh=125, supply_loss_kWh=3.25, supply_efficiency=0.974)

    def test_continuity_by_instant_preserves_original_offset(self):
        rows = [row("2026-01-01T23:59:59+05:30", 1, (0, 0, 0)),
                row("2026-01-01T18:30:00+00:00", 1, (1800, 0, 0))]
        result = psd.series(rows, eta_IT=0.5)
        self.check(result["rows"][1], **rows[1], center_kWh=1, supply_loss_kWh=0.5)
        self.check(result["summary"], duration_s=2, supply_efficiency=0.5)

    def test_missing_middle_preserves_later_valid_energy(self):
        rows = [row(seconds=90, loads=(95, 0, 0)),
                row("2026-01-01T00:01:30+08:00", 180, (95, None, 49)),
                row("2026-01-01T00:04:30+08:00", 360, (0, 98, 0))]
        result = psd.series(rows)
        self.check(result["rows"][1], **rows[1], status="partial", missing_fields=["cooling_kW"],
                   center_kWh=None, supply_loss_kWh=None, known_center_kW=150, known_supply_loss_kW=6)
        self.check(result["rows"][2], **rows[2], status="complete", center_kWh=10, supply_loss_kWh=0.2)
        self.check(result["summary"], status="partial", row_count=3, complete_windows=2,
                   duration_s=630, covered_duration_s=450, center_kWh=None, supply_loss_kWh=None,
                   supply_efficiency=None, complete_center_kWh=12.5, complete_supply_loss_kWh=0.325)

    def test_no_complete_window_and_zero_complete_window(self):
        unknown = row(loads=(None, None, None))
        zero = row("2026-01-01T00:15:00+08:00", loads=(0, 0, 0))
        self.check(psd.series([unknown])["summary"], status="partial", complete_windows=0,
                   covered_duration_s=0, complete_center_kWh=None, complete_supply_loss_kWh=None)
        self.check(psd.series([unknown, zero])["summary"], status="partial", complete_windows=1,
                   covered_duration_s=900, center_kWh=None, supply_loss_kWh=None,
                   complete_center_kWh=0, complete_supply_loss_kWh=0, supply_efficiency=None)
        self.check(psd.series([zero])["summary"], status="complete", center_kWh=0,
                   supply_loss_kWh=0, supply_efficiency=None)

    def test_caller_retains_ownership(self):
        rows = [row(loads=(0, None, 0)), row("2026-01-01T00:15:00+08:00")]
        original = deepcopy(rows)
        output = psd.series(rows)
        self.assertEqual(original, rows)
        output["rows"][0]["it_kW"] = 17
        self.assertEqual(original, rows)

    def test_reject_bad_shapes_and_duplicate_accounting(self):
        for rows in (None, [], {}, (row(),), [None], [row() | {"subtotal_kW": 1130}]):
            with self.subTest(rows=rows), self.assertRaises(INVALID):
                psd.series(rows)
        for key in row():
            bad = row()
            del bad[key]
            with self.subTest(key=key), self.assertRaises(INVALID):
                psd.series([bad])

    def test_bad_timestamp_or_duration(self):
        for bad in (None, 0, "", "2026-01-01", "2026-01-01T00:00:00",
                    "2026-02-29T00:00:00+08:00", "2026-01-01T00:00:00+25:00",
                    "2026-01-01T00:00+08:00", "2026-01-01T00:00:00.1+08:00"):
            with self.subTest(start=bad), self.assertRaises(INVALID):
                psd.series([row(start=bad)])
        for bad in (0, -1, 1.0, False, True, None, "900"):
            with self.subTest(seconds=bad), self.assertRaises(INVALID):
                psd.series([row(seconds=bad)])

    def test_repeat_reversal_overlap_gap_and_disguised_duplicate(self):
        for start in ("2026-01-01T00:00:00+08:00", "2025-12-31T23:45:00+08:00",
                      "2026-01-01T00:14:59+08:00", "2026-01-01T00:15:01+08:00",
                      "2025-12-31T16:00:00+00:00"):
            with self.subTest(start=start), self.assertRaises(INVALID):
                psd.series([row(), row(start)])

    def test_bad_second_window_rejects_batch_without_edit(self):
        for field in LOADS:
            for bad in BAD_NUMBERS:
                rows = [row(), row("2026-01-01T00:15:00+08:00") | {field: bad}]
                original = deepcopy(rows)
                with self.subTest(field=field, bad=bad):
                    with self.assertRaises(INVALID):
                        psd.series(rows)
                    self.assertEqual(original, rows)


if __name__ == "__main__":
    unittest.main()
