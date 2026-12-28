"""Public API regression for real commands (no reference data or solver-derived targets)."""
from copy import deepcopy
from dataclasses import replace
from math import fsum
import unittest

from cooling import (Policy, declared_total, paired, simulate, replay, metrics, observations,
                     evaluate_flex, summarize, windows)
from cooling.batch import load_case
from cooling.engine import trace


def series(*steps):
    t, rows = 0, []
    for dt, power in steps:
        rows.append(dict(start_s=t, duration_s=dt, it_kW=power, T_out_C=35, solar_W_m2=0,
                         available_kW=800, evidence="synthetic_scenario"))
        t += dt
    return declared_total(rows, site="test", series="switch", start="2026-01-01T00:00:00+08:00",
                          duration_s=t, boundary="site_IT_AC_input", complete=True,
                          evidence="synthetic_scenario")


def b(start, length, request=.1):
    return Policy("B", start, start, start+length, reduce_fraction=request, direction="down")


class Boundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo, cls.cfg, _, _ = load_case(template="demo")
        cls.step = series((60, 500), (3600, 700))
        cls.base = simulate(cls.step, cls.cfg)

    def same(self, left, right, until):
        # Independent merge on integer microseconds, not the model comparison helpers.
        limit = round(until*1e6)
        i = j = end = 0
        tot = [0., 0., 0., 0.]
        while end < limit:
            a, x = left.grid.ticks[i], left.points[i]
            b, y = right.grid.ticks[j], right.points[j]
            self.assertEqual(max(a.left,b.left), end)
            stop = min(a.right,b.right,limit)
            self.assertGreater(stop, end)
            for key in ("Q_cool_kW","P_cool_kW","Q_load_kW"):
                self.assertAlmostEqual(getattr(x,key), getattr(y,key),delta=1e-6)
            for at in (end,stop):
                def temp(t,p):
                    return p.T0_C+(p.T1_C-p.T0_C)*(at-t.left)/(t.right-t.left)
                self.assertAlmostEqual(temp(a,x),temp(b,y),delta=1e-6)
            for k, row in enumerate((x, y)):
                tot[k] += row.Q_cool_kW*(stop-end)/3.6e9
                tot[2+k] += row.P_cool_kW*(stop-end)/3.6e9
            self.assertAlmostEqual(tot[0],tot[1],delta=1e-6)
            self.assertAlmostEqual(tot[2],tot[3],delta=1e-6)
            end = stop
            i += end == a.right
            j += end == b.right

    def onsets(self, source, when):
        for at in when:
            with self.subTest(start=at):
                p = b(at,900)
                runs = paired(source,self.cfg,[p])
                a, x = runs["A"],runs["B"]
                self.same(a,x,at)
                m = metrics(a,x,p)
                self.assertAlmostEqual(m["closure_kWh"],0,delta=1e-6)
                z = evaluate_flex(a,[p])[0]
                self.assertEqual(z["feasible"],m["feasible"])
                self.assertEqual(z["first_limit"],m["first_limit"])
                self.assertEqual(z["failure_s"],m["failure_s"])
                if at % 5 == 0:
                    self.assertTrue(z["feasible"])

    def test_demo_start(self):
        self.onsets(self.demo,(50400,50400.1,50401))

    def test_step_onset(self):
        self.onsets(self.step,(60,61,65))

    def test_different_ends_and_active_control(self):
        x, short = replay(self.base,b(60,3,.05))
        y, long = replay(self.base,b(60,5,.05))
        self.same(x,y,63)
        for row in (short,long):
            self.assertTrue(row["feasible"])
            # (500 + 1.185*11 + 4 + 30*5) / 4, times 5 percent.
            self.assertAlmostEqual(row["qualified_min_kW"],8.3379375,delta=1e-6)
        self.assertEqual(short["release_s"],63)

    def test_zero(self):
        for dt in (3,5,7.25):
            with self.subTest(seconds=dt):
                run, z = replay(self.base,b(60,dt,0))
                self.same(self.base,run,3660)
                self.assertEqual(z["first_limit"],"no_sustained_shed")
                self.assertIsNone(z["qualified_min_kW"])
                self.assertEqual(z["duration_bound_s"],0)

    def test_identical_pre(self):
        for dt in (3,60):
            with self.subTest(seconds=dt):
                p = Policy("PRE",61,61,61+dt,event_target_C=24,direction="up")
                run,z = replay(self.base,p)
                self.same(self.base,run,3660)
                self.assertEqual(z["first_limit"],"no_sustained_uplift")
                self.assertEqual(z["failure_s"],61)
                self.assertEqual(z["release_s"],min(61+dt,65))
                self.assertEqual(z["duration_bound_s"],0)
                self.assertIsNone(z["qualified_min_kW"])
                self.assertEqual(z["actual_event_delta_kWh"],0)

    def test_nonbinding_cap(self):
        for start,dt in ((60,3),(61.2,2.5),(66.01,16.333333)):
            with self.subTest(start=start):
                p = Policy("high",start,start,start+dt,cap_kW=1e3)
                main = simulate(self.step,self.cfg,p)
                self.same(self.base,main,3660)
                self.assertFalse(any(x.cap_active or x.cap_missed for x in main.points))
                self.assertAlmostEqual(fsum(t.sec for t,x in main.pairs() if x.cap_kW is not None),dt,places=6)

    def test_one_window(self):
        for start in (61.2,121.2):
            with self.subTest(start=start):
                p = b(start,2.5)
                x = paired(self.step,self.cfg,[p])["B"]
                y = paired(self.step,self.cfg,[b(start,12.5)])["B"]
                self.same(self.base,x,start)
                self.same(x,y,start+2.5)
                self.assertEqual([(t.left,t.right) for t,z in x.pairs() if z.cap_kW is not None],
                                 [(round(start*1e6),round((start+2.5)*1e6))])
                for v,w in zip(x.points,x.points[1:]):
                    self.assertAlmostEqual(v.T1_C,w.T0_C,delta=1e-9)
                self.assertLess(max(abs(q.C_kJ_K*(q.T1_C-q.T0_C)-(q.Q_load_kW-q.Q_cool_kW)*t.sec)
                                    for t,q in x.pairs()),1e-6)

    def test_budget_and_ramp_diagnostic(self):
        for start,ratio in ((61.2,.1),(121.2,1),(121.2,.1)):
            with self.subTest(start=start,ratio=ratio):
                x = paired(self.step,self.cfg,[b(start,2.5,ratio)])["B"]
                prev, spent = 517.035, {}
                for t,q in x.pairs():
                    n = t.left//5000000
                    spent[n] = spent.get(n,0)+abs(q.Q_cool_kW-prev)
                    prev = q.Q_cool_kW
                self.assertLessEqual(max(spent.values()),150+1e-6)
                self.assertLessEqual(max(abs(t["actual_ramp_kWth_s"]) for t in trace(x)),30+1e-6)
                z = next(q for t,q in x.pairs() if q.cap_kW is not None)
                if start == 61.2:
                    self.assertTrue(z.cap_missed)
                    self.assertAlmostEqual(z.Q_cool_kW,667.035,delta=1e-6)
                elif ratio == .1:
                    self.assertTrue(z.cap_active)
                    self.assertFalse(z.cap_missed)

    def test_precooled_common_history(self):
        p = Policy("C",30.5,61.2,63.7,pre_target_C=22.5,reduce_fraction=.05,direction="down")
        x = paired(self.step,self.cfg,[p])["C"]
        y = paired(self.step,self.cfg,[replace(p,event_start_s=68,event_end_s=75)])["C"]
        self.same(x,y,61.2)
        self.assertNotAlmostEqual(next(observations(x,[61.2]))["T_C"],
                                  next(observations(self.base,[61.2]))["T_C"],delta=1e-6)

    def test_batch_key_order(self):
        pool = [b(60,3,0),b(60,5,.05),b(61.2,2.5),
                Policy("PRE",61,61,64,event_target_C=24,direction="up"),
                Policy("high",61.2,61.2,63.7,cap_kW=1000,direction="down")]
        one = {p:replay(self.base,p)[1] for p in pool}
        for order in (pool,pool[::-1],pool[2:]+pool[:2]):
            rows = evaluate_flex(self.base,order)
            self.assertEqual(dict(zip(order,rows,strict=True)),one)
        self.assertEqual([k["feasible"] for k in one.values()],[False,True,False,False,False])
        with self.assertRaises(ValueError):
            evaluate_flex(self.base,[replace(pool[0],reduce_fraction=-.01)])

    def test_failure_history(self):
        cfg = deepcopy(self.cfg)
        cfg["control"]["ramp_kWth_s"] = None
        p = b(500,500,1)
        runs = paired(series((3940,500)),cfg,[p])
        a, x = runs["A"],runs["B"]
        first = next(t for t,q in x.pairs() if q.T1_C>26+1e-6)
        self.assertEqual((first.left,first.right),(615000000,620000000))
        m = metrics(a,x,p)
        self.assertEqual((m["first_limit"],m["failure_s"]),("temperature_band",615))
        self.assertEqual(m["stop_s"],855)
        self.assertIn("COP",m["stop_reason"])
        self.assertIsNone(m["qualified_shed_kW"])
        self.assertIsNone(m["day_delta_kWh"])
        y,z = replay(a,p)
        self.assertEqual((z["first_limit"],z["failure_s"]),("temperature_band",615))
        self.assertEqual((z["duration_bound_s"],z["release_s"]),(115,620))
        self.assertFalse(z["feasible"])
        self.assertIsNone(z["qualified_min_kW"])
        self.assertTrue(y.complete)
        self.assertEqual(summarize(y)["first_stop_s"],None)

    def test_same_step_priority(self):
        cfg = deepcopy(self.cfg)
        cfg["control"]["scenario_band_C"] = [22,24.001]
        p = b(100,10,1)
        runs = paired(series((500,500)),cfg,[p])
        a,x = runs["A"],runs["B"]
        q = x.points[20]
        self.assertTrue(q.cap_missed and not q.in_band)
        for z in (metrics(a,x,p),replay(a,p)[1]):
            self.assertEqual((z["first_limit"],z["failure_s"]),("temperature_band",100))

    def test_invalid_reference_precedes_signal(self):
        cfg = deepcopy(self.cfg)
        cfg["control"]["initial_C"] = 26.1
        p = b(0,5,.1)
        runs = paired(series((900,500)),cfg,[p])
        for z in (metrics(runs["A"],runs["B"],p),replay(runs["A"],p)[1]):
            self.assertFalse(z["baseline_valid"])
            self.assertFalse(z["feasible"])
            self.assertEqual((z["first_limit"],z["failure_s"]),("baseline_invalid",0))

    def test_observations_do_not_issue_commands(self):
        p = b(61.2,2.5)
        x = paired(self.step,self.cfg,[p])["B"]
        y = paired(self.step,self.cfg,[p],extra_cuts_s=[60.4,61.25,62,63.2,63.8])["B"]
        self.assertEqual(x.points,y.points)
        self.assertAlmostEqual(fsum(w["E_cool_kWh"] for w in windows(y,11.3,include_cuts=True)),
                               summarize(y)["E_cool_kWh"],delta=1e-6)

    def test_small_cap_cannot_manufacture_shed(self):
        # 60-65 s: IT step used all 150 kWth; no ramp credit is left.
        for ratio in (1e-5,1e-9):
            with self.subTest(ratio=ratio):
                x,z = replay(self.base,b(61.2,2.5,ratio))
                self.same(self.base,x,3660)
                self.assertFalse(z["feasible"])
                self.assertIsNone(z["qualified_min_kW"])
                self.assertEqual(z["duration_bound_s"],0)
                self.assertEqual(z["first_limit"],"ramp_cap_conflict" if ratio==1e-5 else "no_sustained_shed")

    def test_cap_changes_only_the_commanded_flow(self):
        # 65-70 s: credit is available. A binding cap alone cannot refresh feedback or COP.
        x,z = replay(self.base,b(66.2,2.5,1e-6))
        a = self.base.points[13]
        q = next(q for t,q in x.pairs() if t.left==66200000)
        self.assertEqual((q.cop,q.Q_load_kW,q.Q_req_kW),(a.cop,a.Q_load_kW,a.Q_req_kW))
        self.assertTrue(q.cap_active and not q.cap_missed)
        self.assertAlmostEqual(z["qualified_min_kW"],a.P_cool_kW*1e-6,delta=1e-9)

    def test_baseline_native_time(self):
        cfg = deepcopy(self.cfg)
        cfg["control"]["scenario_band_C"] = [22,24.005]
        p = b(61.2,2.5)
        a,x = paired(self.step,cfg,[p]).values()
        for z in (metrics(a,x,p),replay(a,p)[1]):
            self.assertEqual((z["first_limit"],z["failure_s"]),("baseline_invalid",60))
            self.assertFalse(z["feasible"])

    def test_baseline_before_request(self):
        cfg = deepcopy(self.cfg)
        cfg["control"]["initial_C"] = 26.1
        a = simulate(series((1200,500)),cfg)
        _, z = replay(a,b(600,10,.05))
        self.assertIsNone(z["qualified_min_kW"])
        self.assertEqual((z["first_limit"],z["failure_s"]),("baseline_invalid",0))
        self.assertEqual((z["duration_bound_s"],z["bound_type"]),(0,"constraint"))

    def test_unconfirmed_without_prior_failure(self):
        p = b(60,5,.05)
        a,x = paired(series((65,500)),self.cfg,[p]).values()
        for z in (metrics(a,x,p),replay(a,p)[1]):
            self.assertEqual((z["first_limit"],z["failure_s"]),("unrecovered",65))
            self.assertFalse(z["feasible"] or z["recovered"])
            self.assertIsNone(z["stop_s"])
