"""Regression cases independent of the acceptance fixtures."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import auxiliary
import study

DATA = Path(__file__).resolve().parents[1] / "inputs"


class StudyTests(unittest.TestCase):
    def test_exact_tie_despite_different_float_tails(self):
        self.assertLess(4.75 / 0.95, 4.9 / 0.98)
        rows = [dict(start="first", it_kW=4.75, cooling_kW=0, other_aux_kW=0),
                dict(start="second", it_kW=0, cooling_kW=4.9, other_aux_kW=0)]
        self.assertEqual(study.earliest_peak(rows)["start"], "first")
        rows[1]["cooling_kW"] = 4.900000000001
        self.assertEqual(study.earliest_peak(rows)["start"], "second")

    def test_zero_denominator(self):
        self.assertIsNone(study.ratio(1, 0))
        self.assertIsNone(study.ratio(0, 0))

    def test_call_paths_and_no_old_value_added(self):
        with patch.object(auxiliary, "series", wraps=auxiliary.series) as series:
            rows, _ = study.daily(DATA)
            self.assertEqual(series.call_count, 5)
            self.assertEqual({w["other_aux_kW"] for w in rows if w["scenario"] == "omit"}, {0})
            self.assertEqual({w["other_aux_kW"] for w in rows if w["scenario"] == "profile"}, {8, 16})
            self.assertEqual({w["other_aux_kW"] for w in rows if w["scenario"] == "base"}, {37/3})
        with patch.object(auxiliary, "point", wraps=auxiliary.point) as point:
            loads = study.loading(DATA)
            self.assertEqual(point.call_count, 5)
            self.assertEqual({w["aux_inlet_kW"] for w in loads}, {5})

    def test_aligned_peak_and_different_durations(self):
        def chart(powers):
            return [dict(start=j, duration_s=t, it_kW=0, cooling_kW=p*.98, other_aux_kW=0,
                         other_aux_kWh=0, center_kW=p, center_kWh=p*t/3600, supply_loss_kW=p*.02)
                    for j, (p, t) in enumerate(zip(powers, (3600, 1800)))]
        result = study.summarize("contrast", chart((5, 10)), chart((10, 9)))
        self.assertEqual(result["peak_start"], 1)
        self.assertEqual(result["max_abs_delta_kW"], 5)
        self.assertAlmostEqual(result["delta_kWh"], -4.5)
        self.assertAlmostEqual(result["supply_loss_kWh"], .2)

    def test_new_batch_only(self):
        with TemporaryDirectory() as d, self.assertRaises(FileExistsError):
            study.study(DATA, Path(d))
