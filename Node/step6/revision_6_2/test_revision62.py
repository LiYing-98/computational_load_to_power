"""Self-contained synthetic v6.2 checks. No research tables, model files or kit."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from engine6 import solve, parse_and_solve


def service(**extra):
    return dict(opening=2,requests=9,accepted=8,rejected=1,failed=1,completed=6,closing=3,**extra)


def node(**extra):
    return dict(op='node',host_id='host-x',deployment_id='d9',boundary='AC_input',
                state='S2',G_W=385,B_W=96,installed_ids=['card-z'],active_gpu_ids=['card-z'],
                synthetic=True,**extra)


def calibration():
    base=dict(host_id='rack-09',deployment_id='shard',policy='locked',version='v13',
              time_scale_s=125,boundary='AC_input',G_ref_W=370,N_ref_W=557)
    old=dict(base,start_s=-25,end_s=100,parent_ids=['file-A'],reading_ids=['past'],
             mask_NG='old',valid_NG_s=120,summary=dict(mask_NGC='old',coverage_NGC=.96))
    return dict(base,op='interval',info_mode='K',target_start_s=100,target_end_s=300,
                target_parent='file-B',target_reading='future',k_all=.9,dB_lo_W=-7,dB_hi_W=13,
                mask_NG='later',coverage_NG=.95,service=service(mask_NGC='alt',valid_NGC_s=154),
                synthetic=True,calibration=old)


def scale(**extra):
    return dict(op='scale',installed_ids=['red','blue'],active_gpu_ids=['red'],synthetic=True,
                groups=[dict(scope='all',ids=['blue','red'],kW=.425)],n_on=7,n_all=11,
                hours=5,**extra)


class Check(unittest.TestCase):
    def expect(self, request, status, **expected):
        result=solve(request)
        self.assertEqual(result,parse_and_solve(json.dumps(request,ensure_ascii=False)))
        self.assertEqual(result['status'],status,result)
        for key in ('formal','observed_event','independently_validated'):
            self.assertIs(result[key],False)
        for key in ('delay_s','recovery_s','guaranteed_cut_W','transition_Wh'):
            self.assertIsNone(result[key])
        if status=='rejected':
            self.assertTrue(result['reason'].strip())
            for key,v in result.items():
                if key.endswith(('_W','_kW','_Wh','_MWh')):
                    self.assertIsNone(v,key)
        for k,v in expected.items():
            self.assertEqual(result[k],v,k)
        return result


class Windows(Check):
    def test_direct_and_zero_support(self):
        base=node(duration_s=140,valid_NG_s=133,verified_C=False,eligible_R=False)
        for extra in [{},{'valid_NGC_s':0},{'mask_NG':'big','mask_NGC':'small','coverage_NGC':.6}]:
            with self.subTest(extra=extra):
                self.expect(dict(base,**extra),'scenario',N_W=481,info_mode='P')
        self.expect(dict(base,valid_NGC_s=134),'rejected')

    def test_single_mask_id_is_not_identity(self):
        q=node(mask_id='one',duration_s=150,valid_NG_s=149,valid_NGC_s=112)
        for fields in [{},{'mask_NG':'one'},{'mask_NGC':'one'}]:
            with self.subTest(fields=fields):
                self.expect(dict(q,**fields),'scenario',N_W=481)
        self.expect(dict(q,mask_NG='one',mask_NGC='one'),'rejected')

    def test_seconds_compared_exactly(self):
        q=node(duration_s=87,mask_NG='a',valid_NG_s=85,mask_NGC='a')
        for v in [84.99999999999,85.00000000001]:
            with self.subTest(seconds=v):
                self.expect(dict(q,valid_NGC_s=v),'rejected')
        self.expect(dict(q,valid_NGC_s=85),'scenario',N_W=481)

    def test_coverage_only_without_duration(self):
        q=node(coverage_NG=.97)
        self.expect(dict(q,coverage_NGC=.969),'scenario')
        self.expect(dict(q,summary=dict(coverage_NGC=.971)),'rejected')
        self.expect(dict(q,mask_NG='xy',mask_NGC='xy',coverage_NGC=.969),'rejected')
        self.expect(dict(q,mask_NG='xy',mask_NGC='xy',coverage_NGC=.97),'scenario')
        self.expect(dict(q,valid_NGC_s=17),'scenario')  # unknown duration is not zero
        self.expect(dict(q,valid_NG_s=31),'rejected')  # retain NG qualification

    def test_time_from_summary_and_service(self):
        q=node(start_s=91,summary=dict(end_s=211,valid_NG_s=115),service=service(coverage_NGC=.96))
        self.expect(q,'rejected')
        self.expect(dict(q,service=service(coverage_NGC=.95)),'scenario')
        self.expect(dict(q,service=service(coverage_NGC=.95,duration_s=119)),'rejected')
        self.expect(dict(q,service=service(coverage_NGC=.95,valid_NG_s=114)),'rejected')

    def test_mixed_and_precision(self):
        q=node(duration_s=155,mask_NG='same',mask_NGC='same',coverage_NG=.96)
        self.expect(dict(q,valid_NGC_s=148.8),'scenario')
        self.expect(dict(q,valid_NGC_s=148.8000001),'scenario')
        self.expect(dict(q,valid_NGC_s=148.800001),'rejected')
        self.expect(dict(q,valid_NGC_s=148.799999),'rejected')
        self.expect(node(duration_s=155,valid_NG_s=148.8,coverage_NGC=.960000002),'rejected')

    def test_duration_from_identity_record(self):
        record=dict(evidence_id='E-23',status='scenario',duration_s=250)
        q=node(evidence=[record],coverage_NG=.96,valid_NGC_s=241)
        self.expect(q,'rejected')
        self.expect(dict(q,valid_NGC_s=239),'scenario',N_W=481)

    def test_segment_or_qualified_R_remains_strict(self):
        q=node(duration_s=220,valid_NG_s=219,valid_NGC_s=218)
        self.expect(q,'scenario')
        for fields in [dict(eligible_R=True),dict(route='split',C_W=35,R_W=61)]:
            with self.subTest(fields=fields):
                self.expect(dict(q,**fields),'rejected')
                self.expect(dict(q,valid_NGC_s=219,**fields),'scenario')
        self.expect(dict(q,eligible_R=True,verified_C=False,valid_NGC_s=219),'rejected')

    def test_calibration_window_independent_of_target(self):
        q=calibration()
        self.expect(q,'scenario',info_mode='K',N_lo_W=513,N_hi_W=533)
        for bad in [dict(valid_NG_s=121),dict(service=service(valid_NGC_s=123)),
                    dict(summary=dict(mask_NGC='old',coverage_NGC=.51)),
                    dict(summary=dict(mask_NGC='smaller',coverage_NGC=.97))]:
            with self.subTest(change=bad):
                self.expect(dict(q,calibration=dict(q['calibration'],**bad)),'rejected')

    def test_target_claims_and_provenance(self):
        q=calibration()
        self.expect(dict(q,service=service(mask_NGC='later',valid_NGC_s=190)),'scenario')
        for bad in [dict(service=service(valid_NGC_s=191)),dict(service=service(mask_NGC='later',valid_NGC_s=189)),
                    dict(target_start_s=99),dict(target_reading='past'),dict(target_parent='file-A')]:
            with self.subTest(change=bad):
                self.expect(dict(q,**bad),'rejected')

    def test_scale_time_from_group(self):
        q=scale(B_W=110,valid_NG_s=191,coverage_NGC=.90)
        q['groups'][0]['duration_s']=200
        self.expect(q,'scenario',N_W=535)
        self.expect(dict(q,coverage_NGC=.96),'rejected')


class Fleet(Check):
    def test_idle_type_and_zero_card(self):
        q=scale(B_W=115)
        for extra in [{},{'idle_W':{}},{'idle_kW':{}}]:
            with self.subTest(extra=extra):
                self.expect(dict(q,**extra),'scenario',N_W=540)
        for value in [None,False,[],0,'',{'blue':0},{'blue':1},{'red':420}]:
            with self.subTest(value=value):
                self.expect(dict(q,idle_W=value),'rejected')
        self.expect(dict(q,idle_kW={'blue':.017}),'rejected')
        self.expect(dict(q,idle_W={},idle_kW={}),'rejected')

    def test_missing_coverage_not_filled_by_idle(self):
        q=scale(idle_W={'blue':25},B_W=115)
        q['groups']=[dict(ids=['red'],W=400)]
        self.expect(q,'rejected')
        self.expect(dict(q,idle_W={}),'rejected')
        self.expect(dict(q,idle_W={},groups=q['groups']+[dict(ids=['red','blue'],W=32)]),'rejected')

    def test_active_node_can_still_add_idle(self):
        gpu=dict(host_id='a3',deployment_id='b5',gpu_ids=['on'],scope='active',source='predicted',
                 reference_W=358,regime='backlogged_reference',rho=1)
        q=dict(op='node',host_id='a3',deployment_id='b5',state='S2',installed_ids=['on','off'],
               active_gpu_ids=['on'],gpu=gpu,idle_kW={'off':.027},B_W=96)
        self.expect(q,'scenario',N_W=481,G_W=385)

    def test_both_ends_and_singleton(self):
        for a,b in [(115,115),(0,115),(115,300)]:
            with self.subTest(bounds=(a,b)):
                self.expect(scale(B_kW=.115,B_lo_W=a,B_hi_kW=b/1000),'scenario',N_W=540)
        self.expect(scale(B_W=0,B_lo_W=0,B_hi_kW=0),'scenario',N_W=425)
        self.expect(scale(B_W=115,B_lo_W=115.000001,B_hi_W=116),'rejected')

    def test_invalid_bounds_even_when_B_missing(self):
        for fields in [dict(B_lo_W=2),dict(B_hi_kW=.1),dict(B_lo_W=86,B_hi_W=85),
                       dict(B_lo_W=-1,B_hi_W=20),dict(B_lo_W=True,B_hi_W=20),
                       dict(B_lo_W='0',B_hi_W=73),dict(B_lo_W=None,B_hi_W=None),
                       dict(B_lo_W=0,B_lo_kW=0,B_hi_W=160),dict(B_lo_W=75,B_hi_W=91,B_hi_kW=.091)]:
            with self.subTest(fields=fields):
                self.expect(scale(**fields),'rejected')
        for v in [float('nan'),float('inf')]:
            self.expect(scale(B_lo_W=0,B_hi_W=v),'rejected')

    def test_split_route(self):
        q=scale(route='split',C_kW=.063,R_W=52,B_hi_kW=.115,B_lo_W=91)
        self.expect(q,'scenario',B_W=115,N_W=540,route='split')
        self.expect(dict(q,B_hi_kW=.114),'rejected')
        self.expect(dict(q,B_W=113),'rejected')

    def test_auxiliary_fields_cannot_supply_B(self):
        q=scale(B_lo_kW=.092,B_hi_W=150)
        for fields in [{},{'C_W':117},{'N_W':567},{'B_NG_W':101},{'N_NG_kW':.561}]:
            with self.subTest(fields=fields):
                self.expect(dict(q,**fields),'partial',G_W=425,N_W=None)
        for fields in [dict(C_W=151),dict(R_NGC_W=152),dict(N_W=516),dict(N_NG_W=576),
                       dict(G_NG_W=420),dict(B_NG_W=91),dict(N_W=555,R_W=131)]:
            with self.subTest(fields=fields):
                self.expect(dict(q,**fields),'rejected')

    def test_other_nodes_and_energy(self):
        q=scale(B_W=115)
        self.expect(q,'scenario',on_kW=3.78,on_MWh=.0189,fleet_kW=None,energy_MWh=None)
        self.expect(dict(q,other_W=15),'scenario',on_kW=3.78,fleet_kW=3.84,energy_MWh=.0192)
        all_on=self.expect(dict(q,n_on=11),'scenario',fleet_kW=5.94)
        # The legacy all-on energy path rounds twice in binary floating point.
        self.assertAlmostEqual(all_on['energy_MWh'],.0297,delta=1e-16)
        self.expect(dict(q,n_on=0),'scenario',on_kW=0,fleet_kW=None)
        self.expect(dict(q,n_on=12),'rejected')


if __name__=='__main__':
    unittest.main()
