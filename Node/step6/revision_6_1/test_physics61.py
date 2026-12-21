"""Second-pass physical consistency tests. All inputs are synthetic and in memory."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from engine6 import parse_and_solve, solve


def node():
    ident = dict(host_id='N', deployment_id='D')
    gpu = dict(ident, source='predicted', regime='backlogged_reference', rho=1,
               reference_kW=.600, scope='all', gpu_ids=['b','a'])
    return dict(ident, op='node', installed_ids=['a','b'], active_gpu_ids=['a'],
                state='S2', B_lo_W=100, B_hi_W=200, gpu=gpu)


def calibration(**overrides):
    ident = dict(host_id='N', deployment_id='D', version='v2', boundary='AC_input',
                 policy='fixed', time_scale_s=80, N_ref_W=860, G_ref_W=680)
    c = dict(ident, start_s=10, end_s=90, parent_ids=['archive'], reading_ids=['r1'])
    c.update(overrides)
    return dict(ident, op='interval', info_mode='K', target_start_s=90,
                target_parent='later', target_reading='r2', k_all=.75,
                dB_lo_W=-12, dB_hi_W=35, calibration=c)


class PhysicalConsistency(unittest.TestCase):
    def check(self, q, status):
        q = dict(q, synthetic=True)
        original = deepcopy(q)
        z = solve(q)
        self.assertEqual(original,q)
        self.assertEqual(parse_and_solve(json.dumps(q)),z)
        self.assertEqual(z['status'],status,(q,z))
        for name in ('formal','observed_event','independently_validated'):
            self.assertIs(z[name],False)
        for name in ('guaranteed_cut_W','delay_s','recovery_s','transition_Wh'):
            self.assertIsNone(z[name])
        if status == 'rejected':
            self.assertTrue(z['reason'])
            for name,value in z.items():
                if name.endswith(('_W','_kW','_Wh','_MWh')) or name in ('count','k','rho'):
                    self.assertIsNone(value,(name,value))
        return z

    def test_ratio_requires_possible_positive_reference(self):
        q = dict(op='interval',N_ref_W=100,k_all=.4,dB_lo_W=-99,dB_hi_W=2)
        for valid,invalid in [(q,dict(q,dB_lo_W=-100)),
                              (dict(q,B_ref_W=99,dB_lo_W=0),dict(q,B_ref_W=100,dB_lo_W=0))]:
            with self.subTest(case=invalid):
                self.assertIsNone(self.check(valid,'partial').get('dG_W'))
                self.check(invalid,'rejected')
        # A directly supplied increment allows a zero baseline.
        self.check(dict(q,k_all=None,dG_W=1,dG_source='declared',dB_lo_W=-100),'scenario')

    def test_partial_decomposition(self):
        q = dict(op='decompose',N0_W=200,C0_W=30,dC_W=10,dR_W=0,G_W=100)
        self.check(dict(q,N_W=140,C_W=40),'partial')
        self.check(dict(q,G_W=None,B0_W=200,N_W=210),'partial')
        for x in [dict(q,N_W=139),dict(q,C_W=50),dict(q,B_W=211),
                  dict(q,G_W=None,B0_W=200,N_W=209)]:
            with self.subTest(case=x):
                self.check(x,'rejected')

    def test_active_model_requires_full_participation_for_all_scope(self):
        q = node()
        s = dict(op='scale',installed_ids=['a','b'],active_gpu_ids=['a'],
                 groups=[dict(ids=['b','a'],scope='all',W=700)],n_all=2,n_on=1,B_W=100)
        self.check(s,'scenario')
        self.check(q,'scenario')
        for decl in [dict(model_scope='active'),dict(active_only=True)]:
            for x in [dict(s,**decl),dict(q,**decl),dict(q,gpu=dict(q['gpu'],**decl))]:
                with self.subTest(case=x):
                    self.check(dict(x,active_gpu_ids=['b','a']),'scenario')
                    self.check(x,'rejected')

    def test_missing_B_does_not_disable_known_group_checks(self):
        s = dict(op='scale',installed_ids=['a','b'],active_gpu_ids=['a'],
                 groups=[dict(ids=['b','a'],scope='all',W=700)],n_all=2,n_on=1)
        self.assertEqual(self.check(dict(s,G_W=700),'partial')['G_W'],700)
        self.check(dict(s,G_W=699),'rejected')

    def test_missing_idle_bound(self):
        q = node()
        q['gpu'].update(scope='active',gpu_ids=['a'])
        self.assertIsNone(self.check(dict(q,N_W=700),'partial')['N_W'])
        for fields in [dict(N_W=699),dict(summary=dict(G_W=599)),dict(G_lo_W=500,G_hi_W=599)]:
            with self.subTest(fields=fields):
                self.check(dict(q,**fields),'rejected')

    def test_unsupported_nested_gpu_claim(self):
        q = node()
        self.check(dict(q,summary={'N_W':800}),'scenario')
        for field,payload in [('summary',{'N_W':2000}),('service',{'revoked':True})]:
            with self.subTest(field=field):
                self.check(dict(q,gpu=dict(q['gpu'],**{field:payload})),'rejected')

    def test_cross_mask_support(self):
        for outer,inner,good,bad in [('valid_NG_s','coverage_NGC',.95,1),
                                     ('valid_NGC_s','coverage_NG',.95,1)]:
            for route in ('interval','node'):
                with self.subTest(outer=outer,route=route):
                    fields = dict(mask_NG='one',summary=dict(C_NGC_W=90,mask_NGC='one',**{inner:good}),
                                  **{outer:76})
                    q = calibration(**fields) if route=='interval' else dict(node(),duration_s=80,**fields)
                    self.check(q,'scenario')
                    (q.get('calibration',q))['summary'][inner] = bad
                    self.check(q,'rejected')

    def test_calibration_cards(self):
        q = calibration(installed_ids=['a','b'],summary=dict(active_gpu_ids=['a']))
        self.check(q,'scenario')
        for where in ['calibration','outer']:
            with self.subTest(where=where):
                x = deepcopy(q)
                if where=='outer':
                    x['installed_ids'] = x['calibration'].pop('installed_ids')
                x['calibration']['summary']['active_gpu_ids']=['c']
                self.check(x,'rejected')

    def test_calibration_claims(self):
        direct = dict(valid_NG_s=76,mask_NG='past',eligible_R=False,verified_C=False,valid_NGC_s=0)
        self.check(calibration(**direct),'scenario')
        self.check(calibration(**dict(direct,summary=dict(mask_id='past'))),'scenario')
        for changes in [dict(valid_NGC_s=81),dict(coverage_NGC=1.1),
                        dict(summary=dict(mask_id='other')),dict(eligible_R=True,valid_NGC_s=76)]:
            with self.subTest(changes=changes):
                self.check(calibration(**dict(direct,**changes)),'rejected')


if __name__ == '__main__':
    unittest.main()
