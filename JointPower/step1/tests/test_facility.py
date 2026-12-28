"""T05 / T07 / T08 / T10: run the same station adapter and the original point APIs."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import facility as f

ROOT = Path(os.environ.get("JOINTPOWER_ROOT", f.STEP.parents[1])).resolve()
DATA = Path(os.environ.get("JOINTPOWER_DATA", f.STEP / "sources/execution/JointPower_step1/data")).resolve()


def receipt(key, **values):
    print(json.dumps(dict(test=key, **values), ensure_ascii=False, allow_nan=False), flush=True)


class FacilityTests(unittest.TestCase):
    def setUp(self):
        temp = f.STEP / "audit/dev_fac"
        temp.mkdir(exist_ok=True, parents=True)
        td = tempfile.TemporaryDirectory(dir=temp)
        self.addCleanup(td.cleanup)
        self.work = Path(td.name)
        for name in ("site.json", "weather.csv", "cases.csv"):
            shutil.copyfile(DATA / name, self.work / name)
        self.site = f._load(self.work / "site.json")
        self.met = f._rows(self.work / "weather.csv")
        self.case = f._rows(self.work / "cases.csv")[0]

    def station(self, hosts):
        return [dict(slot=i, start=w["start"], duration_s=int(w["duration_s"]),
                     hosts=hosts, server_kW=200., spatial_level="site", boundary="AC_input",
                     scope_id=self.site["site"], series=self.case["case_id"]) for i, w in enumerate(self.met)]

    def upstream(self, module_root, script, request):
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c",
                               "import sys,json\nsys.path.insert(0,sys.argv[1])\n"
                               "req=json.load(sys.stdin)\n" + script, str(ROOT / module_root)],
                              input=json.dumps(request), capture_output=True,
                              cwd=self.work, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_T05_site_boundary(self):
        for count, blocks in [(32, 1), (33, 2)]:
            case = dict(self.case, infer_hosts=str(count), train_hosts="0")
            servers = self.station(count)
            racks = [dict(s, scope_id="rack1", spatial_level="rack_group", server_kW=100.) for s in servers]
            result = f.predict(ROOT, self.work, case, self.site, self.work / str(count), servers + racks)
            self.assertEqual(len(result), 96)
            for w in result:
                self.assertEqual(w["shared_blocks"], blocks)
                self.assertAlmostEqual(w["shared_kW"], 2.85866 * blocks, delta=1e-9)
                self.assertAlmostEqual(w["it_kW"], 200 + 2.85866 * blocks, delta=1e-9)
                self.assertAlmostEqual(sum(w[k] for k in ("network_kW", "storage_kW", "rack_it_kW")),
                                       w["shared_kW"], delta=1e-9)
            with self.assertRaisesRegex(ValueError, "站点窗口不足"):
                f.predict(ROOT, self.work, case, self.site, self.work / "rack_only", racks)
            receipt("T05", hosts=count, expected_blocks=blocks, actual_blocks=result[0]["shared_blocks"],
                    shared_kW=result[0]["shared_kW"], it_kW=result[0]["it_kW"],
                    mixed_source_site_windows=len(result), rack_only_rejected=True)

    def test_T05_duplicate_and_conflicting_sources(self):
        servers = self.station(int(self.case["infer_hosts"]))
        for change in (dict(server_W=200000.), dict(shared_kW=10), dict(it_kW=210),
                       dict(server_kW=-1), dict(server_kW=float("nan")), dict(scope_id="other"),
                       dict(boundary="DC"), dict(series="other"), dict(slot=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                f.predict(ROOT, self.work, self.case, self.site, self.work / "bad",
                          [dict(servers[0], **change), *servers[1:]])
        with self.assertRaises(ValueError):
            f.predict(ROOT, self.work, self.case, self.site, self.work / "bad", [servers[0], *servers])
        for change in (dict(site="other"), dict(series="other"), dict(T_out_C="NaN"),
                       dict(solar_W_m2="-1"), dict(start=self.met[1]["start"])):
            weather_file = self.work / "weather.csv"
            with weather_file.open("w", encoding="utf-8", newline="") as stream:
                import csv
                writer = csv.DictWriter(stream, fieldnames=list(self.met[0]))
                writer.writeheader()
                writer.writerows([dict(self.met[0], **change), *self.met[1:]])
            with self.subTest(change=change), self.assertRaises(ValueError):
                f.preflight(ROOT, self.work, self.case, self.site)

    def test_T07_auxiliary_known_unknown_and_outside(self):
        # Keep the thermal forcing fixed even when intentionally stripping electric metering.
        servers = self.station(int(self.case["infer_hosts"]))
        def demand(kw, detail, note):
            site = dict(self.site, fixed_kW=kw, aux_breakdown_kW=detail, aux_note=note)
            return f.predict(ROOT, self.work, self.case, site, self.work / str(kw), servers)
        missing = demand(None, None, "未知电负荷，保留既定热边界")
        zero = demand(0, {}, "显式零电负荷，仅测试接口，热边界不变")
        base = demand(4., self.site["aux_breakdown_kW"], self.site["aux_note"])
        extra = demand(5., dict(self.site["aux_breakdown_kW"], outside_kW=1.),
                       "在既定区外另加独立末端 1 kW，区内热源保持原值")
        diffs = []
        for u, z, b, e in zip(missing, zero, base, extra, strict=True):
            self.assertIsNone(u["center_kW"])
            self.assertIsNone(u["other_aux_kW"])
            self.assertIsNone(u["supply_loss_kW"])
            self.assertIsNotNone(u["known_center_kW"])
            self.assertEqual(z["other_aux_kW"], 0)
            self.assertIsNotNone(z["center_kW"])
            self.assertEqual(b["other_aux_kW"], 4.)
            self.assertEqual(e["other_aux_kW"], 5.)
            for w in (u, z, e):
                for k in ("Q_light_kWth", "Q_other_kWth", "Q_load_kWth", "it_kW", "cooling_kW"):
                    self.assertEqual(w[k], b[k])
            self.assertAlmostEqual(b["center_kW"] - z["center_kW"], 4 / .98, delta=1e-9)
            diffs.append(e["center_kW"] - b["center_kW"])
            self.assertAlmostEqual(diffs[-1], 1 / .98, delta=1e-9)
        receipt("T07", known_zero_fixed_outside_kW=[w[0]["center_kW"] for w in (missing, zero, base, extra)],
                expected_delta_kW=1/.98, min_delta_kW=min(diffs), max_delta_kW=max(diffs),
                unchanged_cooling_windows=len(diffs))

    def test_T08_supply_branch(self):
        request = dict(rows=[dict(start=self.site["start"], duration_s=900, it_kW=950,
                                  cooling_kW=180, other_aux_kW=16)],
                       eta_IT=self.site["eta_IT"], eta_nonIT=self.site["eta_nonIT"])
        p = self.upstream(f.PSD, "import psd\nprint(json.dumps(psd.series(**req)))", request)["rows"][0]
        for k, expected in dict(center_kW=1200., supply_loss_kW=54., center_kWh=300.).items():
            self.assertAlmostEqual(p[k], expected, delta=1e-9)
        receipt("T08", center_kW=p["center_kW"], supply_loss_kW=p["supply_loss_kW"],
                center_kWh=p["center_kWh"], expected=[1200,54,300])

    def test_T10_thermal_continuity(self):
        req = dict(initial_C=24.25, inputs=dict(it_kW=500, T_out_C=35, solar_W_m2=0))
        parts = self.upstream(f.DX, """
from cooling import step
from cooling.batch import load_case
_, cfg, _, _ = load_case(template="demo")
cfg["control"]["initial_C"] = req["initial_C"]
def advance(state, seconds):
    return step(state, req["inputs"], {}, seconds, cfg)
first = advance(None, 900)
print(json.dumps([first, advance(first["next_state"], 900), advance(None, 1800), advance(None, 900)]))
""", req)
        self.assertTrue(all(row["complete"] for row in parts))
        a, b, whole, reset = parts
        self.assertAlmostEqual(a["T1_C"], 24.001569, delta=1e-5)
        self.assertAlmostEqual(b["T1_C"], 24.000010, delta=1e-5)
        self.assertEqual(a["T1_C"], b["T0_C"])
        for key in ("T_C", "Q_prev_kW"):
            self.assertAlmostEqual(b["next_state"][key], whole["next_state"][key], delta=1e-9)
        self.assertAlmostEqual(a["E_cool_kWh"] + b["E_cool_kWh"], whole["E_cool_kWh"], delta=1e-9)
        self.assertGreater(abs(reset["T1_C"]-b["T1_C"]), 1e-5)
        self.assertGreater(abs(reset["E_cool_kWh"]-b["E_cool_kWh"]), 1e-6)
        receipt("T10", expected_C=[24.001569,24.000010], actual_C=[a["T1_C"], b["T1_C"]],
                split_kWh=a["E_cool_kWh"] + b["E_cool_kWh"], continuous_kWh=whole["E_cool_kWh"],
                next_state=b["next_state"], false_restart_C=reset["T1_C"])


if __name__ == "__main__":
    unittest.main()
