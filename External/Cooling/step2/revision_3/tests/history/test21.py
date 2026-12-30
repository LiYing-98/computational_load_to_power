"""Migrated Step2 unit checks for v2.1.2. See test_input_guards for domain change."""
import unittest
import sys
from datetime import timedelta
from math import nextafter, inf
from copy import deepcopy
import json
from pathlib import Path

import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"src"))
import cooling21,settings21,hashlib
assert Path(cooling21.__file__).resolve().parent==Path(__file__).resolve().parents[2]/"src"
print(settings21.VERSION, "src/cooling21.py", hashlib.sha256(Path(cooling21.__file__).read_bytes()).hexdigest())

from years21 import read
DATA=Path(__file__).resolve().parents[3]/"revision/examples"
from bridge21 import batch
from cooling21 import step, Config, choose, heat, initial, simulate
from settings21 import FreeCooling


class Checks(unittest.TestCase):
    def setUp(self):
        self.cfg = read(DATA/"manual.json")
        self.c = Config(self.cfg)
        self.site = dict(thermal_id=self.c.case,site_id=self.c.site, timezone=self.c.offset, formal=False)

    def x(self, t=0, dt=5, to=35, it=500, **kwargs):
        return dict(start=(self.c.t0+timedelta(seconds=t)).isoformat(), duration_s=dt, it_kW=it,
                    site_id=self.c.site, boundary="site_IT_AC_input", source="test",
                    T_out_C=to, solar_W_m2=0, **kwargs)

    def run1(self, data, state=None, action=None, c=None):
        return step(state,data,action or {},data["duration_s"],c or self.c)

    def start(self, temp=24, q=300, mode="DX", t=0):
        return initial(self.c,self.x(t)["start"],temp,q,mode,True)

    def test_fixed_and_zero_margin(self):
        for h in (1,0):
            self.cfg["strategies"]["fixed"]["half_band_K"]=h
            c = Config(self.cfg)
            for last,edge in (("DX",17-h),("FC",17+h)):
                modes = [choose(c,last,24,v,290,800)["selected"]
                         for v in (nextafter(edge,-inf),edge,nextafter(edge,inf))]
                self.assertEqual(modes,["FC","DX" if h and last=="FC" else "FC","DX"])

    def test_capacity_equalities(self):
        c = Config(self.cfg,"capacity")
        for last,t in (("DX",15),("FC",17)):
            self.assertEqual([choose(c,last,24,to,c.K*7,800)["selected"]
                for to in (nextafter(t,-inf),t,nextafter(t,inf))], ["FC","FC","DX"])
        c.H=0
        self.assertEqual(choose(c,"DX",24,17,c.K*7,800)["selected"],"FC")

    def test_edges_zero_and_clip(self):
        for t in (15,45):
            self.assertTrue(choose(self.c,"DX",24,t,400,800)["DX_valid"])
        self.assertEqual(choose(self.c,"FC",24,24,10,800)["Q_FC_max_kW"],0)
        self.assertEqual(choose(self.c,"DX",24,-10,500,780)["Q_FC_max_kW"],780)
        self.assertEqual(choose(self.c,"DX",24,-10,500,900)["Q_FC_max_kW"],800)
        self.assertEqual(choose(self.c,"DX",24,-10.01,500,800)["reason"],"no_valid_mode")
        self.assertIsNone(self.run1(self.x(to=45.001))["P_cool_kW"])

    def test_disabled(self):
        self.cfg["fc"]={"enabled":False}
        c=Config(self.cfg,"capacity")
        self.assertFalse(self.run1(self.x(to=14),c=c)["complete"])
        self.assertEqual(self.run1(self.x(to=15),c=c)["mode_end"],"DX")

    def test_deficit_and_off(self):
        y=self.run1(self.x(it=1000))
        self.assertTrue(y["T1_C"]>24 and y["shortfall_kWh"]>0)
        z=self.run1(self.x(to=-11,available_kW=0),self.start())
        self.assertTrue(z["complete"] and z["T1_C"]>24 and z["P_cool_kW"]==0)
        self.assertIsNone(z["segments"][0]["COP"])
        self.assertEqual(z["segments"][0]["event"],"off")
        self.assertEqual(self.run1(self.x(5),z["next_state"])["segments"][0]["event"],"resume")

    def test_only_fc_once(self):
        self.cfg["dx"]["available_cooling_kW"]=300
        y=self.run1(self.x(dt=25,to=18,it=400),c=Config(self.cfg))
        self.assertEqual((y["protections"],y["switches"],y["FC_s"]),(1,0,25))

    def test_no_reset_of_ramp(self):
        y=self.run1(self.x(to=-10),self.start(q=50))
        self.assertEqual(y["segments"][0]["Q_act_kW"],200)
        y=self.run1(self.x(to=-10,it=0),self.start(q=450,mode="FC"))
        self.assertAlmostEqual(y["Q_cool_kW"],300)
        self.assertGreater(y["P_cool_kW"],0)
        self.assertEqual(y["segments"][0]["Q_req_kW"],0)

    def test_zero_request_passive(self):
        y=self.run1(self.x(to=-10,it=15.26),self.start(q=0,mode="FC"))
        self.assertAlmostEqual(y["T1_C"],23.99651244)
        self.assertEqual((y["mode_end"],y["switches"],y["P_cool_kW"]),("FC",0,0))

    def test_power_limit_and_ramp(self):
        state=self.start(q=500)
        y=self.run1(self.x(),state,{"cap_kW":0})
        self.assertTrue(y["segments"][0]["cap_missed"])
        self.assertAlmostEqual(y["Q_cool_kW"],350)
        z=self.run1(self.x(available_kW=100),state,{"cap_kW":0})
        self.assertTrue(z["segments"][0]["forced_jump"])
        self.assertAlmostEqual(z["Q_cool_kW"],100)

    def test_no_early_effect_and_budget(self):
        st=self.start(q=0)
        cut=self.run1(self.x(dt=2),st)
        ref=self.run1(self.x(),st)
        self.assertEqual(cut["P_cool_kW"],ref["P_cool_kW"])
        self.assertEqual(cut["next_state"]["remaining_kW"],0)
        tail=self.run1(self.x(2,3),cut["next_state"],{"cap_kW":0})
        self.assertEqual(tail["P_cool_kW"],ref["P_cool_kW"])
        self.assertEqual(tail["T1_C"],ref["T1_C"])

    def test_midstep_release(self):
        st=self.start(q=500)
        a=self.run1(self.x(dt=2),st,{"cap_kW":110})
        self.assertTrue(a["segments"][0]["cap_active"])
        self.assertAlmostEqual(a["next_state"]["remaining_kW"],90)
        b=self.run1(self.x(2,3),a["next_state"])
        self.assertGreater(b["Q_cool_kW"],440)
        self.assertLessEqual(b["Q_cool_kW"],530)

    def test_zero_reduction(self):
        st=self.start(q=0)
        a=self.run1(self.x(dt=1),st)
        b=self.run1(self.x(1,4),a["next_state"],{"control_mode":"B","cap_kW":a["P_cool_kW"]})
        self.assertFalse(b["segments"][0]["cap_active"])
        self.assertEqual(b["P_cool_kW"],a["P_cool_kW"])

    def test_report_cut_equality(self):
        for temp,it in ((29.996,164.19026000000804),(23.994,550)):
            state=self.start(temp,0)
            y=self.run1(self.x(it=it),state)
            for i in range(5):
                state=self.run1(self.x(i,1,it=it),json.loads(json.dumps(state)))["next_state"]
            self.assertEqual(y["next_state"],state)
            self.assertIsNotNone(state)

    def test_domain_stop_invariant(self):
        for dt in (1,2,5):
            y=self.run1(self.x(dt=dt),self.start(29.99,0))
            self.assertFalse(y["complete"])
            self.assertEqual(y["T1_C"],30)
            self.assertAlmostEqual(y["valid_s"],.01*self.c.C/(500+4+1.185*5.01-150))
            self.assertIsNone(y["P_cool_kW"])
            self.assertGreater(y["known_cool_kWh"],0)

    def test_two_failure_times(self):
        y=self.run1(self.x(dt=900,available_kW=0),self.start(q=0))
        self.assertTrue(y["first_out_s"] < y["stop_s"] < 900)
        self.assertAlmostEqual(y["out_band_s"],y["stop_s"]-y["first_out_s"])
        self.assertIsNone(y["next_state"])

    def test_mode_memory_at_midnight(self):
        t=86400-5
        a=self.run1(self.x(t,to=16,it=400),self.start(t=t))
        b=self.run1(self.x(86400,to=17),a["next_state"])
        self.assertEqual((a["mode_end"],b["mode_end"]),("FC","FC"))
        self.assertEqual(self.run1(self.x(86400,to=17),self.start(t=86400))["mode_end"],"DX")

    def test_restart_conflicts(self):
        st=self.start()
        for data,config in ((self.x(5),self.c),(self.x(),Config(self.cfg,"capacity")),
                            (dict(self.x(),site_id="wrong"),self.c),(dict(self.x(),boundary="GPU"),self.c)):
            with self.assertRaises(ValueError):
                self.run1(data,st,c=config)
        with self.assertRaises(ValueError):
            self.run1(self.x(),dict(st,T_C=25))
        with self.assertRaises(ValueError):
            self.run1(self.x(5))

    def test_gap_and_independent_restart(self):
        weather=[self.x(0),self.x(10)]
        it=[dict(self.x(0,15),evidence="test")]
        data=list(batch(self.site,weather,it,self.c,self.x(15)["start"]))
        self.assertEqual([a["reason"] for a,s in data],[None,"missing_input","no_restart_state"])
        self.assertEqual(data[-1][0]["it_kW"],500)
        self.assertIsNone(data[-1][0]["cooling_kWh"])
        self.assertTrue(self.run1(self.x(10),self.start(t=10))["complete"])

    def test_duplicate_overlap_zone(self):
        for weather in ([self.x(),self.x()],[self.x(),self.x(4)],
                         [dict(self.x(),start="2026-01-01T00:00:00+00:00")],
                         [dict(self.x(),source="")]):
            with self.assertRaises(ValueError):
                list(batch(self.site,weather,[],self.c,self.x(15)["start"]))
        with self.assertRaises(ValueError):
            list(simulate([(self.x(to=None),{}),(self.x(),{})],self.c))

    def test_input_guards(self):
        for data in (self.x(to=None,it=-20),self.x(it=True),self.x(it=float("nan")),self.x(to=inf)):
            with self.assertRaises(ValueError):
                self.run1(data)
        for item,key,value in (("fc","K_scenario",0),("fc","a_scenario",False),("dx","outside_domain_C",[45,-10]),
                              ("dx","outside_domain_C",[-10,-10]), ("dx","outside_domain_C",[-10,inf]),
                              ("dx","evap_gap_K",0),("room","solar_in_boundary",True)):
            cfg=deepcopy(self.cfg)
            cfg[item][key]=value
            with self.assertRaises(ValueError):
                Config(cfg)

        # Original test required rejection of [-10,45]. That domain is now legal.
        cfg=deepcopy(self.cfg)
        cfg["dx"]["outside_domain_C"]=[-10,45]
        cfg["fc"]["enabled"]=False
        extended=Config(cfg)
        for t in (-10,45):
            y=self.run1(self.x(to=t),c=extended)
            self.assertTrue(y["complete"])
            self.assertEqual(y["mode_end"],"DX")
            self.assertEqual(y["segments"][0]["T_out_C"],t)
            self.assertEqual(y["segments"][0]["T_out_eff_C"],max(t,15))
        for t in (nextafter(-10.,-inf),nextafter(45.,inf)):
            y=self.run1(self.x(to=t),c=extended)
            self.assertEqual(y["reason"],"no_valid_mode")
            self.assertIsNone(y["P_cool_kW"])
        cfg["dx"]["cop_min_outdoor_C"]=8
        with self.assertRaises(ValueError):
            Config(cfg)

    def test_physical_units(self):
        f=self.cfg["fc"]
        base=FreeCooling(f)
        f["cp_kJ_kgK"]=f.pop("cp_J_kgK")/1000
        f["Vmax_m3_h"]=f.pop("Vmax_m3_s")*3600
        equiv=FreeCooling(f)
        self.assertAlmostEqual(base.K,equiv.K)
        self.assertAlmostEqual(base.a,equiv.a)
        with self.assertRaises(ValueError):
            FreeCooling(dict(f,cp_J_kgK=1.005))

    def test_mass_and_adjacent(self):
        self.cfg["room"].update(wall_exposed_m2=0,roof_exposed_m2=0,
             adjacent=[dict(id="north",area_m2=1000,U_W_m2K=.4,T_C=18)])
        self.cfg["mass"]=dict(mode="C0")
        c=Config(self.cfg)
        self.assertAlmostEqual(c.C,6030)
        self.assertAlmostEqual(heat(c,24,500,-10,0,24)["Q_env_kW"],-2.4)
        self.cfg["mass"]=dict(mode="C2",components=[dict(id="rack",mass_kg=1000,alpha=.5,cp_kJ_kgK=.4)])
        self.assertAlmostEqual(Config(self.cfg).C,6230)

    def test_no_expected_input(self):
        for k in ["expected_K_kW_per_K","expected_a_per_K","K_scenario","a_scenario","design_point_unclipped"]:
            with self.assertRaises(ValueError):
                Config(dict(self.cfg,fc=dict(self.cfg["fc"],**{k:99})))

if __name__=="__main__":
    unittest.main(verbosity=2)
