"""In-memory interval and action controls. Run as a script for before/after JSON."""
import datetime
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(ROOT / 'tests')]
from test_ledger import fixture_log
from interval5 import align, segments
from measurement_plan.analyze import evaluate


def when(t):
    return datetime.datetime.fromtimestamp(1700000000+t, datetime.timezone.utc).isoformat()


def interval_cases():
    # B=N-G follows the specified sequence. The C meter is zero in this section.
    for label, values, seconds in (
        ('zero_to_negative', [0,-1], 1), ('negative_to_zero', [-1,0], 1),
        ('zero_to_positive', [0,1], 0), ('positive_to_zero', [1,0], 0),
        ('zero', [0,0], 0), ('negative', [-3,-1], 1),
        ('down', [1,-3], .75), ('up', [-1,3], .25),
        ('multiple', [1,-3,1,-1], 2),
        ('gap', [-1,3,None,1,-3], 1)):
        n = len(values)-1
        g = segments([(i, 10-v if v is not None else None, 'ok') for i,v in enumerate(values)],
                     'instant_W', 1)
        stats, _, _ = align(dict(N=[[(0,n,10,10)]], G=[g], C=[[(0,n,0,0)]]), 0, n)
        expected = dict(negative_s_NG=seconds, negative_s_NGC=seconds,
                        valid_NG_s=2 if None in values else n)
        yield label, expected, {k:stats[k] for k in expected}
    # Clip a ramp across an end-anchored mean N and an energy-counter C.
    n = segments([(0,99,'ok'),(2,10,'ok')], 'mean_end_W', 2)
    c = segments([(0,17,'ok'),(2,19,'ok')], 'counter_J', 2)
    g = segments([(0,6,'ok'),(2,14,'ok')], 'instant_W', 2)
    stats, _, _ = align(dict(N=[n], G=[g], C=[c]), .5, 1.5)
    expected = dict(N_NGC_W=10,G_NGC_W=10,C_NGC_W=1,B_NG_Wh=0,R_NGC_Wh=-1/3600,
                    negative_s_NG=.5,negative_s_NGC=.75)
    yield 'mixed_clipped', expected, {k:stats[k] for k in expected}
    stats, _, _ = align(dict(N=[[(0,2,10,14)]], G=[[(0,2,11,11)]], C=[[(1,2,2,2)]]), 0, 2)
    expected = dict(valid_NG_s=2,valid_NGC_s=1,negative_s_NG=.5,negative_s_NGC=.5)
    yield 'partial_C', expected, {k:stats[k] for k in expected}


EMPTY = ('delay_s','last_completion_s','recovery_s','transition_Wh','B_transition_Wh',
         'R_transition_Wh','guaranteed_cut_W')


def action_cases():
    for label, g_start, neg_b, neg_r, cut_b, both in (
        ('stop', None, 0, 0, 20, True),
        ('F07', 1200, 4/19, 8/19, 70, False),
        ('F08', 1200, 4/19, 8/19, 70, False),
        ('R_only', 900, 0, 2/13, 145, False),
        ('touch_R', 800, 0, 0, 170, True),
        ('gap_C', None, 0, 0, 20, False),
        ('gap_N', None, 0, 0, 20, False),
        ('gap_G', None, 0, 0, 20, False)):
        data = fixture_log()
        if g_start is not None:
            for spec in data['channels']:
                if spec['quantity']=='G':
                    spec['meter_kind']='instant_W'
        for r in list(data['readings']):
            if g_start is not None and r['channel_id'].startswith('G-') and r['utc_time']==when(6):
                r['native_value']=str(g_start/2)
            if label=='F08' and r['channel_id']=='C-a' and r['utc_time']==when(7):
                data['readings'].append(dict(r,utc_time=when(6.2)))
            if label=='gap_'+r['channel_id'][0] and r['channel_id'].endswith('-a') and r['utc_time']==when(7):
                r['quality_flag']='missing'
        result=evaluate(data)
        drain, = [r for r in result['windows'] if r['window_id']=='drain']
        pairs={p['component']:p for p in result['pairs']}
        expected=dict(b_s=neg_b,r_s=neg_r,cut_b=cut_b,cut_r=cut_b-11,rows=2)
        actual=dict(b_s=drain['negative_s_NG'],r_s=drain['negative_s_NGC'],
                    cut_b=pairs['B']['cutB_W'],cut_r=pairs['R']['cutR_W'],rows=len(result['pairs']))
        for k in 'BR':
            p=pairs[k]
            expected[k]=both or (k=='B' and label in ('gap_C','R_only'))
            actual[k]=p['observed_event']
            expected[k+'_endpoint']=True
            actual[k+'_endpoint']=p['endpoint_comparable']
            expected[k+'_safe']=True
            actual[k+'_safe']=p['approved'] is False and p['guaranteed_cut_W'] is None
            if expected[k]:
                expected[k+'_delay']=1
                expected[k+'_Wh']=1000/3600
                actual[k+'_delay']=p['delay_s']
                actual[k+'_Wh']=p['transition_Wh']
            else:
                expected[k+'_clear']=True
                actual[k+'_clear']=all(p[f] is None for f in EMPTY)
                expected[k+'_reason']=True
                actual[k+'_reason']=('过渡段 '+('NG' if k=='B' else 'NGC')+' 掩码') in p['reason']
        yield label,expected,actual


def log_inputs():
    for label, edit, reason in (
        ('balanced', {}, ''),
        ('S03', dict(new_accepts='999',rejection_count='999'), '接纳'),
        ('new_accepts', dict(new_accepts='3'), '接纳'),
        ('rejection_count', dict(rejection_count='1'), '接纳'),
        ('request_count', dict(request_count='3'), '接纳'),
        ('completion_count', dict(completion_count='3'), '结转'),
        ('failed', dict(failed='1'), '结转'),
        ('one_rejected', dict(new_accepts='1',rejection_count='1',completion_count='1'), ''),
        ('one_failed', dict(completion_count='1',failed='1'), ''),
        ('boolean', dict(failed=False), '整数'),
        ('fractional', dict(rejection_count=.1), '整数'),
        ('peak_as_carry', dict(in_flight='2',completion_count='3'), '结转'),
        ('state', dict(state='S1'), '证据冲突'),
        ('host', dict(host_id='another'), '证据冲突'),
        ('carry_out', dict(completion_count='1',in_flight='1',in_flight_end='1'), ''),
        ('carry_out_wrong', dict(completion_count='1',in_flight='1',in_flight_end='0'), '结转'),
        ('carry_beyond_peak', dict(completion_count='1',in_flight_end='1'), '峰值'),
        ('unknown_count_mode', dict(count_mode='instant'), '口径'),
        ('no_counter_origin', dict(count_mode='cumulative'), '起值')):
        d=fixture_log()
        d['measurement_log'][2].update(edit)
        yield label,d,reason
    for label, reason in (('split_log',''),('split_overdraw','结转'),('split_mismatch','结转'),
                          ('cumulative',''),('counter_reset','回退'),('counter_jump','起值')):
        d=fixture_log()
        first=d['measurement_log'][2]
        first.update(end_utc=when(5),in_flight='1',completion_count='1')
        second=dict(first,utc_time=when(5),end_utc=when(6),request_count='0',new_accepts='0')
        d['measurement_log'].append(second)
        if label=='split_overdraw':
            first['completion_count']='3'
        elif label=='split_mismatch':
            second['in_flight_start']='0'
        elif label in ('cumulative','counter_reset','counter_jump'):
            for field in ('request_count','new_accepts','rejection_count','completion_count','failed'):
                first[field+'_start']='10'
                first[field]=str(10+int(first[field]))
                second[field]=str(int(first[field])+int(second[field]))
            first['count_mode']=second['count_mode']='cumulative'
            if label=='counter_reset':
                second['failed']='9'
            if label=='counter_jump':
                second['completion_count_start']='10'
        yield label,d,reason
    for label, reason in (('previous_window',''),('window_mismatch','结转'),('isolated_window','')):
        d=fixture_log()
        log=d['measurement_log'][2]
        log.update(in_flight_start='1',in_flight_end='0',in_flight='1',completion_count='3')
        if label=='isolated_window':
            d['measurement_log'].pop(1)
            d['windows'].pop(1)
        else:
            prior=d['measurement_log'][1]
            d['windows'][1].update(expected_state='S2',plan_req_s='1')
            prior.update(request_count='2',new_accepts='2',completion_count='1',in_flight='1',
                         overlaps_call='True',in_flight_end='1')
            if label=='window_mismatch':
                log.update(in_flight_start='0',completion_count='2')
        yield label,d,reason


def count_cases():
    for label,d,reason in log_inputs():
        y=evaluate(d)
        run,=[w for w in y['windows'] if w['window_id']=='run']
        expected=dict(state='unconfirmed' if reason else 'S2',observed=[not reason]*2,
                      safe=True,reason=True)
        actual=dict(state=run['state'],observed=[p['observed_event'] for p in y['pairs']],
                    safe=all(p['approved'] is False and p['guaranteed_cut_W'] is None and
                             (not reason or all(p[f] is None for f in EMPTY)) for p in y['pairs']),
                    reason=reason in run['exclusion'])
        yield label,expected,dict(actual,exclusion=run['exclusion'])


def results(cases):
    for name, expected, actual in cases():
        mismatches=[k for k, v in expected.items() if not (
            math.isclose(v,actual[k],rel_tol=0,abs_tol=1e-9)
            if type(v) in (int,float) and type(actual[k]) in (int,float)
            else v==actual[k] and type(v)==type(actual[k]))]
        yield dict(case=name,expected=expected,actual=actual,mismatches=mismatches)


class Events52(unittest.TestCase):
    def check(self,cases):
        for row in results(cases):
            with self.subTest(case=row['case']):
                self.assertEqual([],row['mismatches'],row)

    def test_interval(self):
        self.check(interval_cases)

    def test_actions(self):
        self.check(action_cases)

    def test_counts(self):
        self.check(count_cases)


if __name__=='__main__':
    checks=[row for cases in (interval_cases,action_cases,count_cases) for row in results(cases)]
    print(json.dumps(checks,ensure_ascii=False,allow_nan=False,indent=2))
    sys.exit(int(any(row['mismatches'] for row in checks)))
