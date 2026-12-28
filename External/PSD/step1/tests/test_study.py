"""Input adapter and scenario alignment regression tests."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import study


class StudyTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "data.csv"
        self.header = ",".join(study.COLUMNS) + "\n"
        self.row = "2026-01-01T00:00:00Z,1,2,3,"

    def test_only_empty_load_is_unknown(self):
        self.file.write_text(self.header + self.row, encoding="utf-8")
        row, = study.read_windows(self.file)
        self.assertIsNone(row["other_aux_kW"])
        self.assertEqual(row["it_kW"], 2)
        self.assertIs(type(row["duration_s"]), int)

    def test_reject_shape_missing_time_and_bad_values(self):
        for row in (self.row + ",4", self.row[:-1], self.row + " ", self.row + "1e999",
                    self.row + "NaN", self.row.replace(",1,", ",1.0,"), self.row + "1_0",
                    self.row.replace(",1,", ",,"), self.row + "True"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.file.write_text(self.header + row, encoding="utf-8")
                study.read_windows(self.file)

    def test_unique_base(self):
        for lines in ("test,0.9,0.8", "base,1,1\nbase,1,1", "base,,1"):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                self.file.write_text(",".join(study.PARAMS) + "\n" + lines, encoding="utf-8")
                study.read_configs(self.file)

    def test_aligned_difference_and_first_tie(self):
        def pack(values):
            return {"rows": [dict(start=i, center_kW=p) for i, p in enumerate(values)],
                    "summary": dict(center_kWh=sum(values))}
        out = study.compare("test", {}, pack([1, 10, 10]), pack([10, 9, 9]))
        self.assertEqual((out["peak_start"], out["max_abs_delta_kW"]), (1, 9))
        self.assertEqual((out["delta_kWh"], out["relative_delta"]), (-7, -0.25))

    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError):
            study.study(Path(__file__).resolve().parents[1] / "inputs", self.file.parent)
