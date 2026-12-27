"""Regression tests for the public interfaces. No external review kit or saved answers."""
import copy
import csv
from dataclasses import replace
from math import fsum, isclose
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cooling import (Model, Policy, align, candidate, fixed_pair, fixed_run, integrate, load_csv,
                     metrics, observations, paired, prepare, replay, response_metrics, simulate,
                     step, summarize, windows)
from cooling.batch import ROOT, load_case
from cooling.continuous import ramp_area
from cooling.engine import trace
from cooling.flex import primary_policies, scan_policies
from experiments import vary
from failures import total
from supplement import synthetic


class Revision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _,cls.cfg,cls.plan,cls.info = load_case(template="demo")
        cls.it = load_csv(ROOT/"data/it_day.csv")[:2]
        cls.met = load_csv(ROOT/"data/weather.csv")[:2]
        cls.clock = dict(cls.info["clock"],duration_s=1800)

    def test_long_window_full_state(self):
        cfg = vary(self.cfg,control=dict(initial_C=24.25))
        f = dict(it_kW=500,T_out_C=35,solar_W_m2=0)
        a = step(None,f,{},900,cfg)
        b = step(a["next_state"],f,{},900,cfg)
        run = simulate(synthetic([(900,800),(900,800)]),cfg)
        self.assertAlmostEqual(a["T1_C"],24.0015694152,9)
        self.assertAlmostEqual(b["T1_C"],24.0000098523,9)
        for k,x in enumerate([a,b]):
            w = list(windows(run))[k]
            self.assertTrue(x["complete"])
            self.assertEqual(x["substeps"],180)
            self.assertEqual(x["next_state"]["Q_prev_kW"], run.points[(k+1)*180-1].Q_cool_kW)
            for field in ("P_cool_kW","E_pair_kWh","E_cool_kWh","T_min_C","T_max_C"):
                self.assertAlmostEqual(x[field],w[field],9)
            self.assertGreater(x["peak_step_cool_kW"],x["P_cool_kW"])

    def test_long_window_remainder_crossing_and_violations(self):
        cfg = vary(self.cfg,control=dict(initial_C=26.25,dt_s=7))
        f = dict(it_kW=500,T_out_C=35,solar_W_m2=0)
        a = step(None,f,{},900.25,cfg)
        self.assertEqual(a["substeps"],129)
        self.assertLess(a["T1_C"],26)
        self.assertEqual(a["first_out_of_band_s"],0)
        self.assertFalse(a["in_band"])
        q = step(None,dict(f,available_kW=0),{},900,self.cfg)
        self.assertGreater(q["T1_C"],30)
        self.assertLess(q["valid_s"],900)
        self.assertEqual(q["first_domain_exit_s"],q["valid_s"])
        self.assertIsNone(q["E_cool_kWh"])
        self.assertEqual(q["known_cool_kWh"],0)
        with self.assertRaises(ValueError):
            step(q["next_state"],f,{},5,self.cfg)

    def test_config_guards(self):
        for k in ("dt_s","refine_dt_s"):
            for x in (0,False,1e-8,900,359,360,61,float("inf"),float("nan")):
                with self.subTest(k=k,x=x),self.assertRaises(ValueError):
                    Model(vary(self.cfg,control={k:x}))
        for kw in [dict(restore_tau_s=2),dict(restore_tau_s=True),dict(hold_s=0),
                   dict(recovery_tol_K=-.1),dict(ramp_kWth_s=float("nan"))]:
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                Model(vary(self.cfg,control=kw))
        self.assertEqual(Model(vary(self.cfg,control=dict(dt_s=7))).dt,7)

    def test_cuts_read_and_undeclared_windows(self):
        s = synthetic([(65.3,800),(.25,0),(120,800)])
        r = simulate(s,self.cfg,extra_cuts_s=(0,65.4,65.55,101.125,185.55))
        normal = simulate(s,self.cfg)
        self.assertEqual(r.points,normal.points)
        obs = list(observations(r))
        self.assertTrue(all(row["available"] for row in obs))
        partial = next(p for t,p in normal.pairs() if t.left==65300000)
        self.assertAlmostEqual(obs[1]["T_C"],partial.T0_C+.4*(partial.T1_C-partial.T0_C))
        out = list(windows(r,13.7,include_cuts=True))
        self.assertAlmostEqual(fsum(x["E_pair_kWh"] for x in out),summarize(normal)["E_pair_kWh"],10)
        self.assertAlmostEqual(fsum(x["duration_s"] for x in out),185.55)
        times = [round(fsum(w["duration_s"] for w in out[:j+1]),6) for j in range(len(out))]
        self.assertIn(101.125,times)
        self.assertNotIn(101125000,r.grid.edges)

    def test_foreign_action_and_fractional_comparisons(self):
        s = synthetic([(1000,800)])
        b = Policy("B",0,65.3,95.8,reduce_fraction=.1,direction="down")
        p = Policy("alien",0,65.2,99.8,cap_kW=90)
        x = paired(s,self.cfg,[b])
        y = paired(s,self.cfg,[p,b],extra_cuts_s=(65.4,),output_periods_s=(11,))
        self.assertEqual(x["A"].points,y["A"].points)
        self.assertEqual(x["B"].points,y["B"].points)
        z = metrics(y["A"],y["B"],b)
        self.assertAlmostEqual(z["closure_kWh"],0,9)
        self.assertEqual(z["event_start_C"],next(observations(y["B"],[65.3]))["T_C"])
        self.assertNotIn(65200000,y["B"].grid.edges)
        self.assertNotIn(65300000,y["A"].grid.edges)
        self.assertAlmostEqual(fsum(t.sec for t,r in y["B"].pairs() if r.cap_kW is not None),30.5)

    def test_csv_missing_and_prefix(self):
        for target in (0,1):
            met = [dict(x,available_kW=530) for x in self.met]
            met[target]["available_kW"] = " "
            with TemporaryDirectory() as d:
                f = Path(d)/"capacity.csv"
                with f.open("w",encoding="utf8",newline="") as h:
                    w = csv.DictWriter(h,fieldnames=met[0])
                    w.writeheader()
                    w.writerows(met)
                s = align(self.it,load_csv(f),**self.clock)
                self.assertEqual(s.end_us,900000000*target)
                self.assertEqual(s.status,"incomplete")
                self.assertIn("available_kW",s.reason)
                r = simulate(s,self.cfg,extra_cuts_s=[1200])
                self.assertFalse(next(observations(r))["available"])
                self.assertIsNone(summarize(r)["E_pair_kWh"])
                self.assertEqual(summarize(r)["first_stop_s"],900*target)

    def test_missing_key_and_zero(self):
        met = [dict(self.met[0],available_kW=530),dict(self.met[1])]
        s = align(self.it,met,**self.clock)
        self.assertEqual(s.end_us,900000000)
        s = align(self.it,list(reversed(met)),**self.clock)
        self.assertEqual(s.end_us,900000000)
        f = dict(it_kW=500,T_out_C=35,solar_W_m2=0,evidence="synthetic_scenario",duration_s=5)
        for x in (None,False,"",float("inf"),-1):
            with self.assertRaises(ValueError):
                total([dict(f,start_s=0,available_kW=530),dict(f,start_s=5,available_kW=x)],10)
        with self.assertRaises(ValueError):
            total(iter([dict(f,start_s=0),dict(f,start_s=5,available_kW=0)]),10)
        r = simulate(synthetic([(5,530),(5,0)]),self.cfg)
        last = list(trace(r))[-1]
        self.assertTrue(last["at_capacity"] and last["capacity_limited"] and last["forced_jump"])
        self.assertEqual(last["P_cool_kW"],0)
        self.assertGreater(last["T1_C"],last["T0_C"])

    def test_policies_primary_scan_and_candidate(self):
        for mode in "BCD":
            sc = copy.deepcopy(self.plan)
            sc["modes"][mode] = {}
            with self.assertRaises(ValueError):
                primary_policies(sc)
        for key,val in [("kind",[]),("pre_target_grid_C",[None]),("reduce_fractions",[False]),
                        ("duration_min",[0]),("kind",["C","other"]),("reduce_fractions",[1.1])]:
            sc = copy.deepcopy(self.plan)
            sc["scan"][key] = val
            with self.subTest(key=key,val=val),self.assertRaises(ValueError):
                scan_policies(sc)
        for mode in ("B","C","PRE"):
            with self.assertRaises(ValueError):
                candidate(self.plan,mode,None,15)
            with self.assertRaises(ValueError):
                prepare(synthetic([(120,800)]),self.cfg,[Policy(mode,0,50,90)])
        self.assertEqual(len(scan_policies(self.plan)),91)

    def test_counterfactual(self):
        p = Policy("C",0,1800,1940,pre_target_C=22.5,reduce_fraction=.1,direction="down")
        for middle in (800,50):
            s = synthetic([(1800,800),(140,middle),(2000,800)])
            x = paired(s,vary(self.cfg,control=dict(ramp_kWth_s=None)),[p])
            st = metrics(x["A"],x["C"],p)
            _,z = replay(x["A"],p)
            self.assertTrue(st["data_complete"] and st["temperature_ok"])
            self.assertEqual(st["baseline_valid"],middle==800)
            self.assertEqual(st["status"]=="ok",middle==800)
            self.assertEqual(z["feasible"],middle==800)
            if middle==50:
                self.assertIsNone(z["qualified_min_kW"])
                self.assertIsNone(st["qualified_shed_kW"])
                self.assertIn("baseline",st["first_limit"])
                self.assertIsNotNone(st["failure_s"])

    def test_no_endpoint_as_energy(self):
        self.assertEqual(ramp_area(600,510,30,5),2685)
        self.assertEqual(ramp_area(600,510,30,5)-510*5,135)
        self.assertEqual(ramp_area(600,510,30,2),1140)
        self.assertEqual(ramp_area(510,600,30,5),2865)
        self.assertEqual(ramp_area(600,510,0,5),3000)

    def test_fixed_other_control_period_and_unrelated_policy(self):
        s = synthetic([(1800,800)])
        p = Policy("B",0,300,600,reduce_fraction=.1)
        q = Policy("other",0,301,582,cap_kW=70)
        left = fixed_pair(s,self.cfg,[p],dt_s=2.5,control_s=10)
        right = fixed_pair(s,self.cfg,[q,p],dt_s=2.5,control_s=10,extra_cuts_s=(301,302,306.3))
        r = right["B"]
        self.assertEqual(len(r.cycles),180)
        self.assertEqual(len(r.parts),720)
        self.assertEqual(left["A"].parts,right["A"].parts)
        self.assertEqual(left["B"].parts,r.parts)
        self.assertEqual(response_metrics(left["B"]),response_metrics(r))
        self.assertEqual(r.cycles[30]["q1_kWth"],r.cycles[31]["q0_kWth"])
        self.assertAlmostEqual(r.cycles[30]["cap_kW"],.9*right["A"].cycles[30]["P_mean_kW"])
        z = list(r.observe())
        q0 = r.cycles[30]["q0_kWth"]
        self.assertAlmostEqual(z[0]["q_kWth"],q0-30)
        w = list(r.windows(11,include_cuts=True))
        self.assertTrue(any(x["t_s"]==301 for x in w))
        self.assertAlmostEqual(fsum(x["E_cool_kWh"] for x in w),r.energy(0,r.end_us),10)
        self.assertAlmostEqual(r.energy(300000000,301000000)*3600*r.cycles[30]["cop_start"],q0-15)
        self.assertTrue(all(abs(x["heat_residual_kJ"])<1e-6 for x in w))
        self.assertEqual(len(fixed_run(s,self.cfg,dt_s=5,control_s=5).cycles),360)

    def test_fixed_missing_recovery_or_baseline(self):
        p = Policy("B",0,30,90,reduce_fraction=.1)
        late = synthetic([(100,800)])
        z = response_metrics(fixed_run(late,self.cfg,p))
        self.assertTrue(z["event_complete"] and z["complete"])
        self.assertFalse(z["ok_10s"] or z["mean_ok"] or z["recovered"])
        self.assertIsNone(z["recovery_s"])
        gap = replace(late,period_us=1800*1000000,status="incomplete",reason="gap")
        z = response_metrics(fixed_run(gap,self.cfg,p))
        self.assertFalse(z["base_valid"] or z["gate_ok"])
        self.assertIsNone(z["day_delta_kWh"])
        self.assertIsNotNone(z["raw_mean_ok"])
        p = Policy("B",0,130,190,reduce_fraction=.1)
        z = response_metrics(fixed_run(gap,self.cfg,p))
        self.assertIsNone(z["raw_mean_ok"])
        self.assertIsNone(z["max_excess_2s_kW"])
        self.assertIsNone(z["rebound5_kW"])

    def test_fixed_domain_and_power_guards(self):
        hot = fixed_run(synthetic([(900,0)]),self.cfg)
        self.assertFalse(hot.complete)
        self.assertGreater(hot.parts[-1].T1,30)
        self.assertLess(hot.end_us,900000000)
        self.assertIsNotNone(hot.first_band_us)
        for opts in [dict(control_s=True),dict(dt_s=10,control_s=5),dict(control_s=900),
                     dict(dt_s=float("nan")),dict(extra_cuts_s=[600])]:
            with self.assertRaises(ValueError):
                fixed_run(synthetic([(30,800)]),self.cfg,**opts)

    def test_fixed_first_second_day(self):
        s,cfg,plan,_ = load_case(template="demo")
        policies = primary_policies(plan)[:2]
        x = fixed_pair(s,cfg,policies,dt_s=5,extra_cuts_s=[50401])
        y = fixed_pair(s,cfg,[Policy("idle",0,50401,50500,event_target_C=24),*reversed(policies)])
        for mode in "ABC":
            r = x[mode]
            self.assertEqual(r.parts,y[mode].parts)
            self.assertEqual(len(r.parts),17280)
            self.assertAlmostEqual(fsum(w["E_cool_kWh"] for w in r.windows(11,include_cuts=True)),
                                   r.energy(0,r.end_us),9)
            if mode!="A":
                u = response_metrics(r)
                self.assertEqual(response_metrics(y[mode]),u)
                self.assertFalse(u["ok_0s"])
                self.assertTrue(u["gate_ok"])
                self.assertGreater(u["onset_excess_kW"],u["max_excess_2s_kW"])
                self.assertEqual(u["recovery_confirmed_s"],u["recovery_s"]+300)
                self.assertEqual(sum(x["cap_kW"] is not None for x in r.cycles),180)


if __name__=="__main__":
    unittest.main()
