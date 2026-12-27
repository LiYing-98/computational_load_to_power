import csv
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy

from cooling import (Policy, Model, align, prepare, simulate, paired, integrate, summarize, windows,
                     load_csv, load_json, step, candidate, evaluate_flex, envelope, replay)
from cooling.batch import ROOT, load_case
from cooling.flex import recovery
from cooling.inputs import micro, SECOND
from failures import total, cases
from connect import attach
from experiments import vary


def synthetic(duration=1200):
    return total([dict(start_s=0,duration_s=duration,it_kW=460,T_out_C=34,solar_W_m2=0,
                       evidence="synthetic_scenario")],duration)


class TimeAxis(unittest.TestCase):
    def setUp(self):
        self.cfg=load_json(ROOT/"examples/day.json")
        self.it=load_csv(ROOT/"data/it_day.csv")[:4]
        self.weather=load_csv(ROOT/"data/weather.csv")[:4]
        self.clock=dict(site="planning_site",series="day",start=self.it[0]["start"],
                        duration_s=3600,evidence="synthetic_scenario")

    def join(self):
        return align(self.it,self.weather,**self.clock)

    def test_hourly_weather_and_utc(self):
        self.weather=[dict(self.weather[0],duration_s=3600,start="2025-12-31T16:00:00Z")]
        s=self.join()
        self.assertEqual(len(s.spans),4)
        self.assertTrue(all(t.outdoor==s.spans[0].outdoor for t in s.spans))
        self.assertTrue(simulate(s,self.cfg).complete)

    def test_unsorted_alignment_preserves_slot(self):
        self.it.reverse()
        self.weather.reverse()
        r=simulate(self.join(),self.cfg)
        self.assertEqual([x["slot"] for x in windows(r)],[0,1,2,3])

    def test_short_windows_60p3_and_non_integer_event(self):
        x=[dict(start_s=a,duration_s=h,it_kW=p,T_out_C=34,solar_W_m2=0,evidence="synthetic_scenario")
           for a,h,p in [(0,60.3,460),(60.3,.25,530),(60.55,59.45,410)]]
        s=total(x,120)
        control=Policy("cut",0,59.19,63.245,cap_kW=60)
        pair=paired(s,self.cfg,[control])
        r=pair["cut"]
        self.assertTrue(r.complete)
        self.assertIn(60_300_000,r.grid.edges)
        self.assertIn(60_550_000,r.grid.edges)
        self.assertAlmostEqual(math.fsum(t.sec for t,p in r.pairs() if p.cap_kW is not None),4.055)
        self.assertEqual([p["duration_s"] for p in windows(r)],[60.3,.25,59.45])
        self.assertAlmostEqual(sum(w["it_kWh"] for w in windows(r)),(60.3*460+.25*530+59.45*410)/3600)
        self.assertAlmostEqual(sum(w["E_pair_kWh"] for w in windows(r)),summarize(r)["E_pair_kWh"])

    def test_cross_hour_and_end_remainder(self):
        r=simulate(synthetic(3670.3),vary(self.cfg,control=dict(dt_s=7)))
        parts=list(windows(r,3600))
        self.assertEqual([w["duration_s"] for w in parts],[3600,70.3])
        self.assertAlmostEqual(sum(x["E_cool_kWh"] for x in parts),summarize(r)["E_cool_kWh"])
        self.assertEqual(r.end_us,3670300000)

    def test_temperature_extreme_inside_window(self):
        self.weather[0]["available_kW"]=0
        for x in self.weather[1:]:
            x["available_kW"]=800
        self.weather[0]["duration_s"]=30
        self.weather.insert(1,dict(self.weather[0],available_kW=800,
                                  start="2026-01-01T00:00:30+08:00",duration_s=870))
        r=simulate(self.join(),self.cfg)
        w=next(windows(r))
        self.assertGreater(w["T_max_C"],w["T_end_C"])
        self.assertEqual(w["T_max_C"],max(p.T1_C for t,p in r.pairs() if t.span.slot==0))

    def test_no_cross_gap_or_incomplete_summary(self):
        del self.weather[2]
        r=simulate(self.join(),self.cfg)
        z=summarize(r)
        self.assertEqual(z["valid_s"],1800)
        self.assertGreater(z["known_cool_kWh"],0)
        for k in ("mean_cool_kW","E_cool_kWh","E_pair_kWh","peak_step_cool_kW","peak_step_s"):
            self.assertIsNone(z[k])
        self.assertEqual(len(list(windows(r))),2)

    def test_empty_and_terminal_gaps(self):
        self.it.pop()
        self.assertEqual(self.join().end_us,2700*SECOND)
        self.it=[]
        z=summarize(simulate(self.join(),self.cfg))
        self.assertEqual(z["status"],"incomplete")
        self.assertEqual(z["valid_s"],0)
        self.assertIsNone(z["known_pair_kWh"])

    def test_boundary_sentinel(self):
        for delta,expected in [("25.000001","ok"),("24.999999","ok"),
                               ("25.000001000000000001","invalid"),("24.99999899","invalid")]:
            self.it[0].update(server_kW="90",shared_kW="10",it_kW="100",it_kWh=delta)
            self.assertEqual(self.join().status,expected)
        for value in [True,False,"NaN","inf","-1e-400","1_00",None]:
            self.it[0].update(server_kW=value,it_kWh=25)
            self.assertNotEqual(self.join().status,"ok")

    def test_explicit_status_and_coverage(self):
        for bad in [dict(external_formal="true"),dict(external_status="unknown"),
                    dict(shared_status=""),dict(server_status="partial "),dict(time_coverage=.99),
                    dict(scope_coverage="partial"),dict(known_shared_kW="99",shared_kW="")]:
            original=self.it[2]
            self.it[2]=dict(original,**bad)
            self.assertNotEqual(self.join().status,"ok")
            self.assertEqual(self.join().end_us,1800*SECOND)
            self.it[2]=original

    def test_bad_csv_and_duplicate_json_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"bad"
            for content in ["a,a\n1,2\n","a,b\n1,2,3\n","a,b\n1\n"]:
                p.write_text(content,encoding="utf8")
                with self.assertRaises(ValueError):
                    load_csv(p)
            p.write_text('{"mass":1,"mass":2}',encoding="utf8")
            with self.assertRaises(ValueError):
                load_json(p)

    def test_pause_and_resume_uses_actual_state(self):
        s=self.join()
        r=simulate(s,self.cfg,Policy("limit",5,205,262.5,cap_kW=40))
        model=Model(self.cfg)
        state=None
        for t,p in r.pairs():
            action=dict(set_C=p.set_C,cap_kW=p.cap_kW)
            value=step(state,t.forcing._asdict(),action,t.sec,model)
            self.assertEqual((value["T1_C"],value["P_cool_kW"]),(p.T1_C,p.P_cool_kW))
            state=json.loads(json.dumps(value["next_state"]))

    def test_gap_port_retains_rows_without_restart(self):
        self.it[1].update(server_kW="",it_kW="",it_kWh="",combined_it_status="partial")
        old=deepcopy(self.it)
        out,summary=attach(self.it,self.weather,self.clock,self.cfg)
        self.assertEqual(self.it,old)
        self.assertEqual([x["cooling_status"] for x in out],["scenario","incomplete","stopped","stopped"])
        self.assertTrue(all(z["cooling_kW"] is None for z in out[1:]))
        self.assertIsNone(summary["E_cool_kWh"])

    def test_all_failure_records(self):
        outcomes=list(cases())
        self.assertEqual(len({q[0] for q in outcomes}),29)

    def test_no_guessing_source_or_temperature(self):
        with self.assertRaises(ValueError):
            load_case()
        with self.assertRaises(ValueError):
            align(self.it,self.weather,**dict(self.clock,start="2026-01-01T00:00:00"))
        with self.assertRaises(ValueError):
            total(self.it,3600)
        with self.assertRaises(ValueError):
            micro(2.2000001)


class FlexTests(unittest.TestCase):
    def setUp(self):
        self.cfg=load_json(ROOT/"examples/day.json")
        self.series=synthetic()
        self.baseline=simulate(self.series,self.cfg)

    def test_no_waiting_at_start(self):
        p=Policy("B",100,100,400,reduce_fraction=.6,direction="down")
        r,z=replay(self.baseline,p)
        self.assertEqual(z["first_limit"],"ramp_cap_conflict")
        self.assertEqual(z["duration_bound_s"],0)
        self.assertEqual(z["release_s"],105)
        self.assertIsNone(z["delivered_min_kW"])
        self.assertIsNotNone(r.points[20].cap_kW)
        self.assertIsNone(r.points[21].cap_kW)

    def test_recovery_contiguity(self):
        command=Policy("D",0,100,200,event_target_C=25)
        r=integrate(self.baseline.grid,command,self.baseline)
        for i in range(40,len(r.points)):
            r.points[i]=self.baseline.points[i]
        self.assertEqual(recovery(self.baseline,r,200*SECOND)["recovery_s"],0)
        p=r.points[98]
        r.points[98]=p._replace(P_cool_kW=p.P_cool_kW+1.01)
        self.assertEqual(recovery(self.baseline,r,200*SECOND)["recovery_s"],295)
        r.points[98]=p._replace(T1_C=p.T1_C-.11)
        self.assertEqual(recovery(self.baseline,r,200*SECOND)["recovery_s"],295)

    def test_success_without_recovery(self):
        z=evaluate_flex(self.baseline,[Policy("B",1080,1080,1140,reduce_fraction=.05,direction="down")])[0]
        self.assertEqual(z["bound_type"],"right_censored")
        self.assertGreater(z["delivered_min_kW"],0)
        self.assertFalse(z["feasible"] or z["recovered"])
        self.assertIsNone(z["cycle_delta_kWh"])
        self.assertEqual(z["reason"],"unrecovered")
        self.assertIsNone(envelope([z])[0][0]["max_sustained_kW"])

    def test_feasible_minimum_and_duration(self):
        tests=[Policy("B",100,100,end,reduce_fraction=v,direction="down")
               for end in [160,220] for v in [.05,.5]]
        data=evaluate_flex(self.baseline,tests)
        power,duration,absolute=envelope(data,[.5,1e4])
        self.assertEqual([x["feasible_count"] for x in power],[1,1])
        self.assertEqual(duration[0]["max_feasible_duration_min"],2)
        self.assertIsNone(duration[1]["max_feasible_duration_min"])
        self.assertEqual(absolute[0]["max_feasible_duration_min"],2)
        self.assertIsNone(absolute[1]["max_feasible_duration_min"])

    def test_different_grids_not_substitutable(self):
        p=Policy("B",100,100,200,reduce_fraction=.1,direction="down")
        with self.assertRaises(ValueError):
            integrate(prepare(self.series,self.cfg),p,self.baseline)
        # A valid fractional command now gets its own split. Separate origins and
        # out-of-range edges still fail. The original rejection remains archived in v1.0.0.
        before = tuple(self.baseline.points)
        r,z = replay(self.baseline,Policy("B",100,100.5,200,reduce_fraction=.1,direction="down"))
        active = [t for t,row in r.pairs() if row.cap_kW is not None]
        self.assertEqual((active[0].left,active[-1].right),(100500000,200000000))
        self.assertAlmostEqual(math.fsum(t.sec for t in active),99.5)
        self.assertTrue(z["feasible"])
        self.assertEqual(tuple(self.baseline.points),before)
        self.assertNotIn(100500000,self.baseline.grid.edges)
        with self.assertRaises(ValueError):
            replay(self.baseline,Policy("B",100,100.5,1200.5,reduce_fraction=.1,direction="down"))

    def test_thermal_failure_in_preparation(self):
        policy=Policy("C",0,900,960,pre_target_C=20.2,reduce_fraction=.05,direction="down")
        r,z=replay(self.baseline,policy)
        self.assertEqual(z["duration_bound_s"],0)
        self.assertEqual(z["first_limit"],"temperature_band")
        self.assertLess(z["release_s"],900)
        self.assertFalse(z["feasible"])
        self.assertTrue(all(p.cap_kW is None for p in r.points))

    def test_portable_batch(self):
        with tempfile.TemporaryDirectory() as folder:
            dst=Path(folder)/"独立 复算"
            for name in ("cooling","configs","examples","data"):
                shutil.copytree(ROOT/name,dst/name,ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copyfile(ROOT/"run.py",dst/"run.py")
            cmd=[sys.executable,"-B","-X","utf8",str(dst/"run.py"),"--template","demo",
                 "--baseline","--out","isolated"]
            result=subprocess.run(cmd,cwd=folder,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            actual=load_json(Path(folder)/"isolated/state.json")
            self.assertTrue(actual["A"]["complete"])
            self.assertGreater(actual["A"]["E_cool_kWh"],0)
            again=subprocess.run(cmd,cwd=folder,capture_output=True)
            self.assertNotEqual(again.returncode,0)
            self.assertEqual(load_json(Path(folder)/"isolated/state.json"),actual)
