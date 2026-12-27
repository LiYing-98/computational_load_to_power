import math
import unittest

from cooling import (advance, aggregate, capacity, cop, heat, load_json, Model,
                     plant, steady, step, zone_shares)
from cooling.batch import ROOT
from experiments import vary


class Thermal(unittest.TestCase):
    def setUp(self):
        self.cfg=load_json(ROOT/"examples/day.json")
        self.init=dict(it_kW=400,T_out_C=32,solar_W_m2=250)
        self.point=dict(self.init,T_C=24)
        self.model=Model(self.cfg)
        self.rating=dict(Tin_r_C=22,Tout_r_C=33,Qr_kW=90,Pr_kW=30,dTe_K=10,dTc_K=8)

    def test_recalibrated_point_and_off_design(self):
        eff=cop(22,33,**self.rating)
        self.assertAlmostEqual(eff["cop"],3)
        self.assertAlmostEqual(eff["eta"],87/285.15)
        self.assertAlmostEqual(cop(22,40,**self.rating)["cop"],87/36)
        self.assertLess(cop(21,33,**self.rating)["cop"],3)
        self.assertGreater(cop(23,33,**self.rating)["cop"],3)

    def test_invalid_lifts_and_domains(self):
        for changes in [dict(Pr_kW=0),dict(dTe_K=0),dict(Qr_kW=-2),dict(Pr_kW=1),
                        dict(Tin_r_C=31),dict(Tout_r_C=46),dict(dTe_K=300),
                        dict(dTe_K=2,dTc_K=2,Tin_r_C=30,Tout_r_C=20)]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                cop(23,35,**dict(self.rating,**changes))
        for pair in [(31,40),(23,14),(29,15),(float("nan"),21)]:
            with self.subTest(pair=pair),self.assertRaises(ValueError):
                cop(*pair,**dict(self.rating,dTe_K=5,dTc_K=5))

    def test_static_heat_flux_and_no_double_count(self):
        r=steady(self.point,self.model)
        self.assertEqual(r["Q_it_kW"],400)
        self.assertAlmostEqual(r["Q_env_kW"],6.8)
        self.assertAlmostEqual(r["Q_air_kW"],2.68)
        self.assertAlmostEqual(r["Q_load_kW"],400+6.8+2.68+5+3+1)
        self.assertAlmostEqual(r["P_pair_kW"],400+r["P_cool_kW"])
        self.assertTrue(r["maintainable"])
        with self.assertRaises(ValueError):
            steady(dict(self.point,server_kW=390),self.model)

    def test_negative_load_and_shortage(self):
        cool=steady(dict(self.point,T_out_C=15,it_kW=0,solar_W_m2=0),self.model)
        self.assertAlmostEqual(cool["heating_need_kW"],6.665)
        self.assertFalse(cool["maintainable"])
        self.assertEqual(cool["P_cool_kW"],0)
        r=steady(dict(self.point,it_kW=1000),self.cfg)
        self.assertGreater(r["unmet_kW"],200)
        self.assertEqual(r["Q_cool_kW"],800)
        self.assertFalse(r["maintainable"])

    def test_reference_wattage_is_not_a_cap(self):
        hot=steady(dict(self.point,T_out_C=45,it_kW=755),self.model)
        self.assertTrue(hot["maintainable"])
        self.assertGreater(hot["P_cool_kW"],200)

    def test_zone_allocations(self):
        self.assertAlmostEqual(zone_shares({"X":.25,"Y":.75}),1)
        with self.assertRaises(ValueError):
            zone_shares({"X":.55,"Y":.65})
        c=vary(self.cfg,room=dict(zone_id="X",zone_shares={"X":.25,"Y":.75},it_heat_fraction=.25))
        r=steady(self.point,c)
        self.assertEqual(r["Q_it_kW"],100)
        self.assertEqual(r["P_pair_kW"],400+r["P_cool_kW"])
        with self.assertRaises(ValueError):
            Model(vary(c,room=dict(it_heat_fraction=.75)))

    def test_geometry_and_units(self):
        self.assertEqual(self.model.geometry["floor_m2"],1000)
        self.assertEqual(self.model.geometry["wall_gross_m2"],700)
        self.assertEqual(self.model.geometry["geometric_m3"],5000)
        for values in (dict(air_volume_m3=0),dict(ach_per_h=-1),dict(solar_in_boundary=True),
                       dict(wall_exposed_m2=300),dict(air_volume_m3=3000),dict(light_W_m2=True),
                       dict(other_sensible_kW=float("inf")),dict(wall_U_W_m2K=-.1)):
            with self.subTest(inputs=values), self.assertRaises(ValueError):
                Model(vary(self.cfg,room=values))

    def test_adjacent_cold_zone(self):
        room=dict(geometry_note="interior floor",wall_exposed_m2=0,roof_exposed_m2=0,
                  solar_effective_fraction=0,adjacent=[dict(id="N",U_W_m2K=2,area_m2=125,T_C=20)])
        self.assertAlmostEqual(steady(self.point,vary(self.cfg,room=room))["Q_env_kW"],-1)

    def test_no_implicit_extra_power(self):
        for values in (dict(auxiliary_included=False),dict(extra_fan_kW=3),dict(n_enabled=0),
                       dict(available_cooling_kW=801),dict(part_load_factor=1.2)):
            with self.subTest(inputs=values),self.assertRaises(ValueError):
                Model(vary(self.cfg,plant=values))

    def test_mass_exclusivity(self):
        parts=[dict(m_kg=125,cp=.55,alpha=.4)]
        for mode,kw in [("C0",dict(kC=1)),("C1",dict(kC=2,parts=parts)),
                        ("C1",dict(kC=.5)),("C2",dict(kC=1,parts=parts)),("C2",dict(parts=[])),
                        ("C2",dict(parts=[dict(m_kg=-1,cp=.4,alpha=1)]))]:
            with self.subTest(mode=mode,kw=kw),self.assertRaises(ValueError):
                capacity(mode,100,1.1,1,**kw)
        self.assertAlmostEqual(capacity("C2",100,1.1,1,parts=parts)["C_kJ_K"],137.5)

    def test_volume_decoupling(self):
        base=vary(self.cfg,room=dict(ach_per_h=0,wall_U_W_m2K=0,roof_U_W_m2K=0))
        small=vary(base,room=dict(air_volume_m3=2500,geometry_note="partial"))
        self.assertEqual(steady(self.point,base)["required_kW"],steady(self.point,small)["required_kW"])
        q=dict(self.init,available_kW=0)
        large=step(None,q,{},5,base)
        reduced=step(None,q,{},5,small)
        self.assertAlmostEqual(reduced["T1_C"]-24,2*(large["T1_C"]-24))

    def test_capacity_jump_and_power_miss(self):
        v=step(dict(T_C=24,Q_prev_kW=620),dict(self.init,available_kW=200),dict(cap_kW=0),3,self.cfg)
        self.assertTrue(v["forced_jump"] and v["cap_missed"])
        self.assertEqual(v["Q_cool_kW"],200)
        self.assertEqual(v["next_state"]["Q_prev_kW"],200)

    def test_no_temperature_clamping(self):
        t=advance(25.5,22,26,2000,500,200,20)
        self.assertEqual(t["Tnext_C"],28.5)
        self.assertTrue(t["violated"])
        y=step(None,dict(self.init,available_kW=0),{},900,self.cfg)
        self.assertGreater(y["T1_C"],30)
        self.assertFalse(y["end_in_domain"])
        with self.assertRaises(ValueError):
            step(y["next_state"],self.init,{},1,self.cfg)

    def test_integration_weights(self):
        a=aggregate([[5,60.3],[20,3.7],[0,36]])
        self.assertAlmostEqual(a["mean_kW"],3.755)
        self.assertAlmostEqual(a["energy_kWh"],375.5/3600)
        for item in ([],[[True,1]],[[None,2]],[[1,-1]]):
            with self.assertRaises(ValueError):
                aggregate(item)

    def test_ramp_obeys_real_step(self):
        for duration in (.3,1.125,4):
            z=step(dict(T_C=24,Q_prev_kW=650),self.init,dict(cap_kW=0),duration,self.cfg)
            self.assertAlmostEqual(z["Q_cool_kW"],650-30*duration)
            self.assertTrue(z["cap_missed"])

    def test_actual_temperature_changes_cop(self):
        st=dict(T_C=23,Q_prev_kW=350)
        z=step(st,self.init,dict(set_C=25),5,self.cfg)
        self.assertAlmostEqual(z["cop"],steady(dict(self.point,T_C=23),self.cfg)["cop"])
        self.assertNotAlmostEqual(z["cop"],steady(dict(self.point,T_C=25),self.cfg)["cop"])
