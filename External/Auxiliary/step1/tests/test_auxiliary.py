"""辅助末端功率黑盒回归。全部预期值来自手算，测试参数只用于验算。"""
from copy import deepcopy
from decimal import Decimal
import json
import math
import unittest

import auxiliary


INVALID = (TypeError, ValueError)
START = "2026-01-01T00:00:00Z"


def window(start=START, seconds=900):
    return {"start": start, "duration_s": seconds}


class Contract(unittest.TestCase):
    def check(self, result, **fields):
        self.assertIsInstance(result, dict)
        for key, expected in fields.items():
            self.assertIn(key, result)
            actual = result[key]
            if type(expected) in (int, float):
                self.assertIn(type(actual), (int, float), key)
                self.assertTrue(math.isfinite(actual), key)
                self.assertTrue(math.isclose(actual, expected, abs_tol=1e-8, rel_tol=1e-10),
                                f"{key}: {actual!r} != {expected!r}")
            else:
                self.assertEqual(actual, expected, key)


class PointTests(Contract):
    def test_fixed_in_terminal_kw_without_external_losses(self):
        self.check(auxiliary.point(fixed_kW=6.75),
                   mode="fixed", status="complete", other_aux_kW=6.75)

    def test_area_watts_to_kw(self):
        for area, density, kw in [(2000, 2.45, 4.9), (37.5, 12, 0.45), (1, 1, 0.001)]:
            with self.subTest(area=area):
                self.check(auxiliary.point(area_m2=area, q_W_m2=density),
                           mode="area", status="complete", other_aux_kW=kw)

    def test_fixed_overrides_including_confirmed_zero(self):
        for value in (0, 3.25):
            self.check(auxiliary.point(fixed_kW=value, area_m2=2000, q_W_m2=2.45),
                       mode="fixed", status="complete", other_aux_kW=value)
        self.check(auxiliary.point(fixed_kW=4, q_W_m2=1),
                   mode="fixed", status="complete", other_aux_kW=4)

    def test_no_assumed_site_or_coefficient(self):
        for params in ({}, {"fixed_kW": None}, {"area_m2": 2000}, {"q_W_m2": 2.45},
                       {"q_W_m2": 0}, {"area_m2": None, "q_W_m2": 0}):
            with self.subTest(params=params):
                self.check(auxiliary.point(**params),
                           mode="unknown", status="partial", other_aux_kW=None)

    def test_zero_density_with_area(self):
        self.check(auxiliary.point(area_m2=5, q_W_m2=0),
                   mode="area", status="complete", other_aux_kW=0)

    def test_bad_parameters_even_if_not_selected(self):
        for name in ("fixed_kW", "area_m2", "q_W_m2"):
            bad = (-0.001, False, True, "1.2", "", math.nan, math.inf, -math.inf, Decimal("1"))
            if name == "area_m2":
                bad += (0, -0.0)
            for value in bad:
                params = dict(fixed_kW=0, area_m2=50, q_W_m2=3)
                params[name] = value
                with self.subTest(name=name, value=value):
                    with self.assertRaises(INVALID):
                        auxiliary.point(**params)
                    with self.assertRaises(INVALID):
                        auxiliary.series([window()], **params)

    def test_partial_inputs_still_validated(self):
        for params in ({"area_m2": 0}, {"q_W_m2": -1}, {"q_W_m2": True}):
            with self.subTest(params=params), self.assertRaises(INVALID):
                auxiliary.point(**params)

    def test_keyword_only_and_no_operating_load_input(self):
        with self.assertRaises(TypeError):
            auxiliary.point(1.0)
        with self.assertRaises(TypeError):
            auxiliary.series([window()], 1.0)
        with self.assertRaises(TypeError):
            auxiliary.point(it_kW=100, fixed_kW=2)
        with self.assertRaises(TypeError):
            auxiliary.series([window()], it_kW=100)

    def test_area_product_overflow(self):
        with self.assertRaises(INVALID):
            auxiliary.point(area_m2=1e250, q_W_m2=1e200)


class SeriesTests(Contract):
    def test_quarter_hour_hand_anchor(self):
        result = auxiliary.series([window()], area_m2=2000, q_W_m2=2.45)
        self.assertEqual(len(result["rows"]), 1)
        self.check(result["rows"][0], **window(), other_aux_kW=4.9, other_aux_kWh=1.225,
                   mode="area", status="complete")
        self.check(result["summary"], duration_s=900, status="complete", other_aux_kWh=1.225)

    def test_variable_duration_leap_day_and_mixed_offsets(self):
        # 首窗起于 UTC 15:55，末窗起于 UTC 16:15，三个窗口共 21 分钟。
        windows = [window("2024-02-29T23:55:00+08:00", 300),
                   window("2024-02-29T16:00:00Z", 900),
                   window("2024-03-01T00:15:00+08:00", 60)]
        result = auxiliary.series(windows, fixed_kW=6, area_m2=5, q_W_m2=3)
        self.assertEqual(len(result["rows"]), 3)
        for src, row, kwh in zip(windows, result["rows"], (0.5, 1.5, 0.1)):
            self.check(row, **src, mode="fixed", status="complete",
                       other_aux_kW=6, other_aux_kWh=kwh)
        self.check(result["summary"], duration_s=1260, status="complete", other_aux_kWh=2.1)

    def test_one_second_at_year_boundary(self):
        ws = [window("2026-12-31T23:59:59-03:00", 1),
              window("2027-01-01T03:00:00+00:00", 1)]
        result = auxiliary.series(ws, fixed_kW=3.6)
        self.check(result["summary"], duration_s=2, status="complete", other_aux_kWh=0.002)

    def test_zero_and_unknown_stay_distinct_in_json(self):
        ws = [window(), window("2026-01-01T00:15:00Z", 300)]
        for params, mode, value, state in [
            (dict(fixed_kW=0, area_m2=1000, q_W_m2=3), "fixed", 0, "complete"),
            (dict(area_m2=1000, q_W_m2=0), "area", 0, "complete"),
            (dict(area_m2=1000), "unknown", None, "partial"),
        ]:
            with self.subTest(params=params):
                result = auxiliary.series(ws, **params)
                restored = json.loads(json.dumps(result, allow_nan=False))
                self.assertEqual(len(restored["rows"]), 2)
                for row in restored["rows"]:
                    self.check(row, mode=mode, status=state, other_aux_kW=value, other_aux_kWh=value)
                self.check(restored["summary"], duration_s=1200, status=state, other_aux_kWh=value)

    def test_input_and_next_call_independent(self):
        ws = [window(), window("2026-01-01T00:15:00Z")]
        original = deepcopy(ws)
        result = auxiliary.series(ws, fixed_kW=7)
        self.assertEqual(ws, original)
        result["rows"][0]["duration_s"] = 1
        self.assertEqual(ws, original)
        self.check(auxiliary.series(ws)["summary"],
                   duration_s=1800, status="partial", other_aux_kWh=None)

    def test_strict_window_shape(self):
        for ws in (None, [], (), (window(),), [None], ["time"], [{}], [{"start": START}],
                   [{"duration_s": 900}], [dict(window(), it_kW=1)], [dict(window(), mode="fixed")]):
            with self.subTest(ws=ws), self.assertRaises(INVALID):
                auxiliary.series(ws, fixed_kW=0)

    def test_invalid_durations(self):
        for value in (None, True, False, -1, 0, 0.5, 900.0, "1", math.nan, math.inf):
            with self.subTest(value=value), self.assertRaises(INVALID):
                auxiliary.series([window(seconds=value)], fixed_kW=1)

    def test_strict_second_precision_offset_and_calendar(self):
        for text in (None, 0, "", "2026-01-01", "2026-01-01T00:00Z", "2026-01-01T00:00:00",
                     "2026-01-01T00:00:00.000Z", "2026-01-01T00:00:00+0800",
                     "2026-01-01T00:00:00+08:60", "2026-01-01T00:00:00-24:00",
                     "2026-02-29T00:00:00Z", "2026-01-01T24:00:00Z"):
            with self.subTest(text=text), self.assertRaises(INVALID):
                auxiliary.series([window(text)], fixed_kW=1)

    def test_bad_timeline_rejected_even_for_unknown_power(self):
        for start in (START, "2026-01-01T08:00:00+08:00", "2025-12-31T23:59:59Z",
                      "2026-01-01T00:14:59Z", "2026-01-01T00:15:01Z"):
            for params in ({}, {"fixed_kW": 0}, {"area_m2": 1, "q_W_m2": 1}):
                ws = [window(), window(start)]
                original = deepcopy(ws)
                with self.subTest(start=start, params=params):
                    with self.assertRaises(INVALID):
                        auxiliary.series(ws, **params)
                    self.assertEqual(ws, original)

    def test_energy_overflow_window_or_total(self):
        for ws in ([window(seconds=7200)],
                   [window(seconds=3600), window("2026-01-01T01:00:00Z", 3600)]):
            with self.subTest(ws=ws), self.assertRaises(INVALID):
                auxiliary.series(ws, fixed_kW=1e308)


if __name__ == "__main__":
    unittest.main()
