"""Synthetic B2 tests. --evidence writes a CSV table to stdout only."""
from copy import deepcopy
import csv
import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'src'), str(ROOT/'tests')]
from test_account5r import account, api_result, fixture_ratio, request
from test_admission5 import ask, as_csv, batch


def gpu_cases():
    for scope, low, high in [('all', 760, 1360), ('active', 830, 1430)]:
        yield f'{scope} 算术 0.8', fixture_ratio(scope), low, ''
        yield f'{scope} 算术 2', fixture_ratio(scope, 2), high, ''
        frozen = api_result(scope)
        yield f'{scope} 冻结接口', frozen, low, ''
        high_k = deepcopy(frozen)
        high_k.update(ratio=2)
        high_k['api'].update(predicted_power_ratio=2, predicted_power_W=1000)
        yield f'{scope} ρ=0.6 k=2', high_k, high, ''
        reverse = deepcopy(frozen)
        reverse['api']['gpu_ids'] = reverse['numerator']['gpu_ids'][::-1]
        yield f'{scope} 同组乱序', reverse, low, ''
    bad = api_result()
    bad['api'].update(host_id='other', gpu_ids=['g2', 'g3'], ratio_scope='all')
    yield 'F05 三冲突', bad, None, 'GPU'
    mapped = api_result()
    mapped['prediction_key'] = mapped['api']['prediction_key']
    mapped['api'].update(
        host_id='synthetic', deployment_id='test', gpu_ids=['g1', 'g0'], ratio_scope='active',
        ratio_contract='step8_exp_1_2', ratio_definition='G_target_W/G_reference_W',
        window_id='point', target_window_id='point', reference_window_id='anchor',
        reference_reading_key='synthetic/anchor', reference_W=500, measured_reference_power_W=500,
        duration_s=60, reference_duration_s=60, unit='W', statistic='steady_mean',
        transfer_validation_status='not_yet_validated', warnings=['合成接口示例'])
    yield '显式定位一致', mapped, 830, ''
    for key, wrong in [
        ('host_id', 'other'), ('deployment_id', 'other'), ('gpu_ids', ['g2', 'g3']),
        ('ratio_scope', 'all'), ('ratio_contract', 'arithmetic_v1'), ('ratio_definition', 'inverse'),
        ('window_id', 'other'), ('target_window_id', 'other'), ('reference_window_id', 'other'),
        ('reference_reading_key', 'other'), ('reference_W', 501), ('measured_reference_power_W', 501),
        ('duration_s', 61), ('reference_duration_s', 61), ('unit', 'kW'), ('statistic', 'peak'),
        ('transfer_validation_status', 'validated')]:
        # Change one field from a valid control.
        d = api_result()
        d['api'][key] = wrong
        yield f'仅 api.{key} 冲突', d, None, key
    for key, wrong, why in [
        ('prediction_key', '', '回查键'), ('candidate_id', 'other', '候选'),
        ('gpu_count', 4, '卡数'), ('predicted_power_W', 401, '功率'),
        ('predicted_power_ratio', .81, '比值'), ('relative_request_load', 1, '变负荷'),
        ('support_status', 'unsupported', '支持'), ('regime', 'other', '工况'),
        ('gpu_ids', ['g1', 'g1'], '重复')]:
        d = api_result()
        d['api'][key] = wrong
        yield f'仅 api.{key} 异常', d, None, why
    d = deepcopy(mapped)
    d['api']['prediction_key'] = 'other'
    yield '仅 api.prediction_key 冲突', d, None, 'prediction_key'
    d = api_result()
    d['api']['predicted_power_W'] = None
    yield '冻结输出只有 k', d, 830, ''
    d = api_result()
    d.update(ratio=1, reference_window_id='point')
    d['denominator']['window_id'] = 'point'
    d['api'].update(predicted_power_ratio=1, predicted_power_W=500)
    yield '同窗 k=1 仍声称 ρ=0.6', d, None, '同一时段'
    ref = deepcopy(d)
    ref['api'].update(regime='backlogged_reference', support_status='defined_reference_anchor',
                      relative_request_load=1)
    yield '同窗参考点 ρ=k=1', ref, 930, ''
    del ref['api']['relative_request_load']
    yield '同窗参考点省略 ρ', ref, 930, ''
    for key, val, why in [('inactive_W', [30], '未参与卡'),
                          ('inactive_gpu_ids', ['g0', 'g3'], '未参与卡')]:
        d = api_result()
        d[key] = val
        yield f'参与组仅 {key} 异常', d, None, why
    yield '全卡重复闲卡', dict(api_result('all'), inactive_W=[30, 40]), None, '全卡'


def delta_cases():
    group = fixture_ratio('active')
    del group['Bt']
    for route, baseline in [('B', dict(Bb=100)), ('N-G', dict(Nb=590, Gb=490))]:
        for label, dc, dr, watts in [
            ('F06', -300, 300, None), ('反向', 300, -300, None),
            ('P06', -100, 100, 570), ('反向等号', 100, -100, 570),
            ('仅 C 刚越界', -100.0000000001, 100, None),
            ('仅 R 刚越界', 100, -100.0000000001, None),
            ('双降等号', -40, -60, 470), ('双降可行', -40, -59, 471),
            ('双降仅 R 刚越界', -40, -60.0000000001, None),
            ('双升', 50, 20, 640), ('零增量', 0, 0, 570)]:
            d = dict(group, **baseline, dC=dc, dR=dr)
            yield f'{route} {label}', d, watts, '无非负分解' if watts is None else ''
        for label, known, dc, dr, watts in [
            ('已知 C 等号', dict(Cb=40), -40, 40, 570),
            ('已知 C 仅 C 越界', dict(Cb=40), -41, 40, None),
            ('已知 R 等号', dict(Rb=60), 60, -60, 570),
            ('已知 R 仅 R 越界', dict(Rb=60), 60, -61, None),
            ('双已知等号', dict(Cb=40, Rb=60), -40, -60, 470),
            ('双已知仅 R 越界', dict(Cb=40, Rb=60), 60, -61, None),
            ('双已知仅 C 越界', dict(Cb=40, Rb=60), -41, 40, None)]:
            d = dict(group, **baseline, **known, dC=dc, dR=dr)
            yield f'{route} {label}', d, watts, '分项为负' if watts is None else ''
    for baseline in [dict(Bb=.3), dict(Nb=1, Gb=.7)]:
        yield f'{baseline} 十进制双降等号', dict(group, **baseline, dC=-.1, dR=-.2), 470, ''


def evaluate(case):
    label, d, expected, diagnostic = case
    q = request(d)
    raw = account(d)
    one, = ask(q)
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(q))
    writer.writeheader()
    writer.writerow(as_csv(q))
    stream.seek(0)
    bulk, = batch(csv.DictReader(stream))
    ok = expected is not None
    valid = (raw['accepted'] is ok and raw['invalid_input'] is (not ok)
             and raw['Nt'] == one['value_W'] == bulk['value_W'] == expected and one == bulk
             and not any(one[k] for k in ('formal','can_plan','can_integrate','can_use_calibration')))
    if ok:
        valid &= one['status'] == '条件情景'
        if 'dC' in d:
            valid &= raw['Bt'] == expected-470
            if 'Cb' in d or 'Rb' in d:
                cb = d['Cb'] if 'Cb' in d else 100-d['Rb']
                valid &= raw['Ct'] == cb+d['dC'] and raw['Rt'] == 100-cb+d['dR']
            else:
                valid &= raw['Ct'] is raw['Rt'] is raw['Rb'] is None
    else:
        valid &= (one['status'] == '非法输入' and one['total_kW'] is one['energy_MWh'] is None
                  and diagnostic in raw['reason'] and one['reason'] == raw['reason'])
    return dict(case=label, synthetic=True, expected_W=expected, expected_reason_contains=diagnostic,
                direct_W=raw['Nt'], single_W=one['value_W'], batch_W=bulk['value_W'],
                direct_reason=raw['reason'], single_reason=one['reason'], batch_reason=bulk['reason'],
                status=one['status'], formal=one['formal'], Bt=raw['Bt'], Ct=raw['Ct'], Rt=raw['Rt'],
                passed=valid, inputs=json.dumps(q, ensure_ascii=False, sort_keys=True, separators=(',', ':')))


class Arithmetic52(unittest.TestCase):
    def check(self, generator):
        for case in generator():
            with self.subTest(case=case[0]):
                result = evaluate(case)
                self.assertTrue(result['passed'], {k:v for k,v in result.items() if k!='inputs'})

    def test_gpu_contract(self):
        self.check(gpu_cases)

    def test_delta_feasibility(self):
        self.check(delta_cases)


if __name__ == '__main__':
    if sys.argv[1:] == ['--evidence']:
        rows = [evaluate(case) for gen in (gpu_cases, delta_cases) for case in gen()]
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
        sys.exit(0 if all(r['passed'] for r in rows) else 1)
    unittest.main()
