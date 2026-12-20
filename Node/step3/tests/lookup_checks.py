"""Independent offline checks for the public lookup. No fixture is written into the database.

Run from any directory with Python -B -X utf8 tests/lookup_checks.py.
Outputs are validation/lookup_tests.{csv,json} only.
"""
from collections import defaultdict
import csv
import json
import math
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
import lookup as api
import accounting as ledger

PACK = json.loads((ROOT / 'examples/acceptance.json').read_text('utf-8-sig'))
EPS = PACK['tolerance_W']
TESTS = {t['id']: t for t in PACK['tests']}
CHECKS = []
REF = 'SYNTHETIC_LOOKUP_MOCK_4'
REQ = dict(target='N_b', state='reported_idle', boundary='AC_input',
           unit='node', accelerator='A100 40GB', board='PCIe', cards_per_node=4)


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',', ':'))


def equal(got, want):
    if type(want) in (float, int):
        return type(got) in (float, int) and math.isclose(got, want, rel_tol=0., abs_tol=EPS)
    if type(want) is not type(got):
        return False
    if isinstance(want, list):
        return len(got) == len(want) and all(equal(i, j) for i, j in zip(got, want))
    if isinstance(want, dict):
        return got.keys() == want.keys() and all(equal(got[k], v) for k, v in want.items())
    return want == got


def check(test_id, label, want, call):
    try:
        got = call()
    except api.Invalid as exc:
        got = 'Invalid' if want == 'Invalid' else {'Invalid': str(exc)}
    except Exception as exc:
        got = {'exception': type(exc).__name__, 'reason': str(exc)}
    CHECKS.append(dict(test_id=test_id, check=label, actual=got, expected=want,
                       tolerance_abs_numeric=EPS, status='PASS' if equal(got, want) else 'FAIL'))


def power(result, column='mid_W'):
    x = result.get(column)
    return None if x in (None, '') else float(x)


def blank(rows):
    """An unfilled reference has no numeric shortcut, explains what is missing and how to fill it."""
    return bool(rows) and all(r['value_kind'] == 'missing' and r['grade'] == 'D'
                              and not r['can_use_N0'] and not r['can_connect_gpu']
                              and r['missing'] and r['next'] and r['limits']
                              and all(power(r, k) is None for k in
                                      ('mid_W', 'low_W', 'high_W', 'lower_exclusive_W', 'upper_exclusive_W',
                                       'subtotal_kW', 'planning_W')) for r in rows)


def fixture(test):
    """Map the package's synthetic inventory to the public query schema in memory only.

    Accounting decides whether the given inventory supports T2. The expected results
    below are fixed independently, from the acceptance design and manual arithmetic.
    """
    sample = dict(PACK['common'], **TESTS[test]['inputs'])
    s0 = sample['all_S0_evidence'] is True
    sample.update(powered_on=True, installed_confirmed=True, background_known=True,
                  window_known=True, direct_measured=True, G_b_source='same_equipment')
    sample.setdefault('confirmed_state', 'S0' if s0 else 'unknown')
    calculation = ledger.ledger(sample)
    g = calculation['G_b_total_W']
    b = calculation['B_b_W']
    return dict(sample, reference_id=REF, source_id='SYNTHETIC_ONLY', synthetic=True,
                url='local:examples/acceptance.json', locator=test, model='Temporary fixture',
                physical_config='test-only', accelerator='Fixture4', board='FixtureBoard', cards='4',
                unit='node', state='S1' if test == 'T02' else 'reported_idle',
                statistic='mean' if test != 'T07' else 'P85', evidence_type='合成测试',
                grade='A', value_kind='point', limitations='仅程序测试', estimate=False,
                G_cards=sum(v is not None for v in sample.get('G_b_W', {}).values()),
                G_state='S1' if test=='T02' else 'reported_idle',
                B_method=calculation['B_method'], G_b_W='' if g is None else str(g),
                B_b_W='' if b is None else str(b), B_summary_W=calculation['arithmetic_difference_W'],
                can_derive_B=str(b is not None), can_connect_gpu=str(b is not None))


def fixture_query(target, row, **changes):
    q = dict(reference_id=REF, target=target, boundary=PACK['common']['N_port'],
             state='S0' if target == 'N0' else row['state'], units_on=100)
    result, = api.query({**q, **changes}, db=[row])
    if result['value_kind'] == 'missing':
        return None if blank([result]) else 'invalid missing response'
    return [power(result), power(result, 'subtotal_kW'), result['can_use_N0'], result['can_connect_gpu']]


def strict_checks():
    row = fixture('T01')
    q0 = dict(reference_id=REF, target='N0', state='S0', boundary=row['N_port'])
    check('S01', '空库不产生严格值', True, lambda: blank(api.query(q0, db=[])))
    check('S02', '合成四卡完整证据新增后可查严格基准与百台小计', [900, 90, True, True],
          lambda: fixture_query('N0', row))
    check('S03', '合成同窗四卡扣除后可查差额', [620, 62, True, True], lambda: fixture_query('B_b', row))
    # Intentionally retain old cached affirmative flags. Query must evaluate the current evidence.
    revoked = dict(row, can_use_N0='True', strict_N0='True', N0_W=900, all_S0_evidence='unknown')
    check('S04', '撤销全卡状态证据且保留旧缓存时取消严格命中', None, lambda: fixture_query('N0', revoked))
    check('S05', '撤销全卡状态证据不撤销原报整机', [900, 90, False, True],
          lambda: fixture_query('N_b', fixture('T04')))
    check('S06', '撤销全卡状态证据不撤销同窗差额', [620, 62, False, True],
          lambda: fixture_query('B_b', fixture('T04')))
    check('S07', '实装四卡仅三卡有瓦数仍可查严格基准，不能直连运行卡', [900, 90, True, False],
          lambda: fixture_query('N0', fixture('T05')))
    check('S08', '三卡读数不得冒充四卡同窗差额', None, lambda: fixture_query('B_b', fixture('T05')))
    check('S09', '非重叠窗口不得返回差额', None, lambda: fixture_query('B_b', fixture('T06')))
    check('S10', '独立 P85 仅作说明，不进入功率与小计', None, lambda: fixture_query('B_b', fixture('T07')))
    check('S11', '已就绪无请求的基准独立于裸空闲', [1100, 110, False, True],
          lambda: fixture_query('N_b', fixture('T02')))
    check('S12', '已就绪同窗扣卡', [620, 62, False, True], lambda: fixture_query('B_b', fixture('T02')))
    check('S13', '禁止以待机作为裸空闲', None, lambda: fixture_query('N0', fixture('T02')))
    check('S14', '严格测试样本不能跨测点返回', None,
          lambda: fixture_query('N0', row, boundary='BMC'))
    # Check every required individual fact even if the retained flags falsely claim strict readiness.
    for i, fact in enumerate(('powered_on', 'host_idle_confirmed', 'installed_confirmed', 'background_known',
                              'power_policy_known', 'window_known', 'complete_feeds', 'direct_measured',
                              'confirmed_state', 'scope'), 15):
        check(f'S{i}', f'独立撤销 {fact}', None,
              lambda: fixture_query('N0', dict(row, can_use_N0='True', strict_N0='True', **{fact: 'unknown'})))
    check('I01', '生产查询不能命中合成记录', True, lambda: blank(api.query(q0)))
    check('I02', '生产数据集中无合成 ID 或其来源', True, lambda: all(
        REF != r['reference_id'] and r['source_id'] != row['source_id'] for r in api.database()))

    def contaminated(name, marker):
        # Use an existing key to ensure that denial is due to the fixture guard, not a missing join.
        read = api.read

        def inject(path):
            rows = read(path)
            if str(path) == 'evidence/observations.csv':
                rows[0].update(synthetic=marker)
                if name:
                    rows[0].update(reference_id=name)
            return rows

        with patch.object(api, 'read', inject):
            return len(api.database())

    for i, (name, marker) in enumerate(((REF, ''), ('', True), ('', 'yes'), ('', 'True')), 3):
        check(f'I{i:02}', '生产入口拒绝内存模拟混入的测试标记 ' + repr(name or marker),
              'Invalid', lambda: contaminated(name, marker))
    check('I07', '混入模拟结束后生产入口仍不含测试记录', True, lambda: blank(api.query(q0)))


def input_checks():
    invalid = [
        ('负开机台数', dict(units_on=-1)), ('负卡数', dict(cards_per_node=-2)),
        ('负内存容量', dict(dram_GB=-1)), ('小数台数', dict(units_on=1.5)),
        ('非整数装卡', dict(cards_per_node=3.2)), ('布尔冒充台数', dict(units_on=True)),
        ('非有限数', dict(psu_W='Infinity')), ('非法设备计数单位', dict(unit='gpu')),
        ('非法功率单位', dict(power_unit='J')), ('同卡重复', dict(card_ids=['a', 'b', 'c', 'a'])),
        ('同卡大小写', dict(card_ids=['A', 'b', 'c', 'a'])),
        ('同卡首尾空格', dict(card_ids=[' a', 'b', 'c', 'a'])),
        ('非文本卡标识', dict(card_ids=[1, 'b', 'c', 'a'])),
        ('空卡标识', dict(card_ids=['', 'b', 'c', 'a'])),
        ('卡清单不全', dict(card_ids=['b', 'c', 'a'])),
        ('不允许查询中手工复加板卡组与单卡', dict(G_t_group_total_W=40, G_t_W={'a': 40})),
        ('不允许同时复加非卡与CPU增量', dict(delta_CPU_W=1, delta_non_GPU_W=2)),
        ('否决矛盾开机布置', dict(units_on=2, total_cards=9)),
        ('不可整除的布局', dict(total_cards=9, unit='layout')),
        ('未知估量', dict(target='peak')), ('非法信息等级', dict(level='L0')),
        ('仅有品牌不得匹配所有加速器', dict(accelerator='NVIDIA')),
        ('无有效加速器标识不得匹配所有设备', dict(accelerator='---')),
        ('无有效板型标识不得跳过板型过滤', dict(board='?'))]
    for i, (label, delta) in enumerate(invalid, 1):
        check(f'V{i:02}', label, 'Invalid', lambda: api.query({**REQ, **delta}))
    for i, delta in enumerate((dict(state=''), dict(boundary=''), dict(model='未见机型'),
                               dict(state='S1'), dict(board='p'), dict(boundary='BMC'),
                               dict(cpu='未见处理器'), dict(total_cards=800)), 1):
        check(f'Q{i:02}', '缺参或条件不符不静默放宽 ' + dumps(delta), True,
              lambda: blank(api.query({**REQ, **delta})))
    check('Q09', '无配置时不返回总体均值', True,
          lambda: blank(api.query(dict(target='N_b', state='reported_idle', boundary='AC_input'))))
    check('Q10', '显式同卡类比显示供体及降级', ['C', 'F11', 440, False, False, True], lambda: [
        [x['grade'], x['donor_id'], power(x), x['can_use_N0'], x['can_connect_gpu'], '类比' in x['method']]
        for x in api.query(dict(REQ, model='未见机型'), analogy=True)][0])
    check('Q11', '显式类比仍禁止跨测点', True,
          lambda: blank(api.query(dict(REQ, model='未见机型', boundary='BMC'), analogy=True)))
    check('Q12', '显式类比仍禁止跨状态', True,
          lambda: blank(api.query(dict(REQ, model='未见机型', state='S1'), analogy=True)))
    check('Q13', '禁止把声明为估算的厂商参数当实测类比供体', True, lambda: blank(api.query(
        dict(REQ, model='未见机型'), db=[dict(r, estimate='True') for r in api.database()], analogy=True)))
    check('Q14', '允许零台开机，已知参数小计为零', 0,
          lambda: power(api.query(dict(REQ, units_on=0))[0], 'subtotal_kW'))
    check('Q15', '具名引用查询返回原有精度和原测点', [314.693, 'AC_input', 'KosDOI.pdf'],
          lambda: [[power(x), x['reported_boundary'], x['source_id']] for x in api.query(
              dict(target='N_b', reference_id='N03', boundary='as_reported', state='reported_idle'))][0])


def cli(*arguments):
    cmd = [sys.executable, '-B', '-X', 'utf8', str(ROOT / 'lookup.py'), *arguments]
    return json.loads(subprocess.run(cmd, cwd=ROOT, check=True, encoding='utf8', capture_output=True).stdout)


def planning_checks():
    # Use the actual CSV CLI, streamed via stdout to avoid touching the production result table.
    batch = cli('--input', 'examples/planning_cases.csv')
    rows = defaultdict(list)
    for x in batch:
        rows[x['case_id']].append(x)
    check('CLI01', '批量18例均能回连', [f'P{i:02}' for i in range(1, 19)], lambda: sorted(rows))
    check('CLI02', '单条 JSON 与批量下界相同', [2900], lambda: [
        power(x, 'lower_exclusive_W') for x in cli('--json', dumps(
            dict(target='N_b', reference_id='N06', state='reported_idle', boundary='as_reported')))])
    must = set('case_id target level unit boundary state method grade value_kind low_W mid_W high_W '
               'lower_exclusive_W power_unit source_id donor_id can_use_N0 can_connect_gpu limits missing next'.split())
    check('CLI03', '批量结构不缺必要字段', [], lambda: sorted(must - set.intersection(*(set(x) for x in batch))))
    check('CLI04', '批量结果无合成记录和默认类比', True, lambda: all(
        not r['donor_id'] and 'synthetic' not in r['reference_id'].lower() for r in batch))
    for cid, label in (
        ('P01', 'H100 缺严格证据'), ('P02', 'H100 缺同窗全卡'),
        ('P03', '假想 CPU 配置与 PDU 不能当原机 AC'), ('P04', 'DGX 不借异厂牌'),
        ('P06', 'B200 裸空闲无整机'), ('P07', 'B200 待机不借持模'),
        ('P08', '单 L4 不用 iLO 冒充严格 AC'), ('P09', '双 L40S 不放大选件'),
        ('P12', '国产实装不足不跨架构'), ('P14', '整柜不按卡分摊'), ('P16', '运行不代空闲'),
        ('P17', 'MI300X 不借 MI300A'), ('P18', '外置机箱不借主机')):
        check(cid, label, True, lambda: blank(rows[cid]))
    check('P05', 'N06 严格下界与千台小计，无中心', [['N06', 2900, 2900, None, None, False]],
          lambda: [[r['reference_id'], power(r, 'lower_exclusive_W'), power(r, 'lower_exclusive_kW'),
                    power(r), power(r, 'subtotal_kW'), r['can_connect_gpu']] for r in rows['P05']])
    check('P06b', 'B200 裸空闲三条参数 ID 分列且不当 S1 整机', True,
          lambda: all(all(pid in r.get('S0_card_context_only', '') for pid in
                          ('A1_b200_dose_response_bare_idle', 'A1_b200_dose_response_flag_bare_idle', 'E18'))
                      for cid in ('P06', 'P07') for r in rows[cid]))
    check('P10', 'Perlmutter 两台分列，T3 仅说明差额，无可靠 B', {
        'N01': ['Cray_PM', 171.3, None, False], 'N02': ['Cray_PM', 139.73, None, False]},
        lambda: {r['reference_id']: [r['reported_boundary'], power(r, 'summary_only_W'), power(r),
                                     r['can_connect_gpu']] for r in rows['P10']})
    # Huawei FTPA local extraction CN02, CN02b through CN02e. Equal W does not imply equal configuration.
    check('P11', '五档厂商估算互斥，不能当作严格值或直接接模型', True,
          lambda: len(rows['P11']) == 5 and len({r['resolved_config'] for r in rows['P11']}) == 5 and
          all(not r['can_use_N0'] and not r['can_connect_gpu'] and r['next'] and r['limits']
              and r['source_id'] == 'Huawei_FTPA' and r['evidence_type'] == '厂商估算'
              and r['reported_boundary'] == 'AC_input' for r in rows['P11']))
    for rid, w, kw, accelerator, cpu, ram in (
            ('HW06', 1431.91, 143.191, '910_4', '5250', 1536),
            ('HW07', 1463.83, 146.383, '910_4', '5250', 2048),
            ('HW08', 1431.91, 143.191, '910_4', '7265', 1536),
            ('HW09', 1431.91, 143.191, '910_4_1', '5250', 1536),
            ('HW10', 1400.00, 140.000, '910_4', '5250', 1024)):
        check('P11_' + rid, 'Atlas 800I A2 单台估计 W、百台 kW 及配置',
              [[w, kw, f'Ascend {accelerator}', '8', f'Kunpeng 920 {cpu}', '4', str(ram)]],
              lambda: [[power(r), power(r, 'subtotal_kW'), r['resolved_config'].split(' / ')[1],
                        *r['resolved_config'].split(' / ')[3:7]] for r in rows['P11'] if r['reference_id'] == rid])
    check('P11_no_transfer', '五档工具估算均不能返回严格基准或非卡差额', [True] * 10,
          lambda: [blank(api.query(dict(target=t, reference_id=r['reference_id'], boundary='AC_input',
                                        state='S0' if t == 'N0' else 'reported_idle')))
                   for r in rows['P11'] for t in ('N0', 'B_b')])
    check('P13', 'MI300A 仅整机试验档位，不扣板卡', [[985.5, False], [1039.5, False], [1149.8, False]],
          lambda: sorted([[power(r), r['can_connect_gpu']] for r in rows['P13']]))
    check('P15', '800 卡按 4 与 8 卡分配，保留不匹配分支', [[4, 200, 440, 88], [8, 100, None, None]],
          lambda: sorted([[int(r['cards_per_node']), int(r['units_on']), power(r),
                           power(r, 'subtotal_kW')] for r in rows['P15']]))
    check('P18b', '整柜与外置机箱单位保持独立', ['W/rack', 'W/enclosure'],
          lambda: [rows[cid][0]['power_unit'] for cid in ('P14', 'P18')])


def main():
    strict_checks()
    input_checks()
    planning_checks()
    ids = [t['test_id'] for t in CHECKS]
    if len(ids) != len(set(ids)):
        raise RuntimeError('duplicate check id')
    failures = [t for t in CHECKS if t['status'] != 'PASS']
    dest = ROOT / 'validation'
    dest.mkdir(exist_ok=True)
    summary = dict(status='FAIL' if failures else 'PASS', tests=len(CHECKS),
                   passed=len(CHECKS) - len(failures), failed=len(failures),
                   tolerance_abs_numeric=EPS, exact_non_numeric=True, planning_cases=18)
    with (dest / 'lookup_tests.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(CHECKS[0]), lineterminator='\n')
        w.writeheader()
        for r in CHECKS:
            w.writerow(dict(r, actual=dumps(r['actual']), expected=dumps(r['expected'])))
    (dest / 'lookup_tests.json').write_text(json.dumps(dict(summary, details=CHECKS), ensure_ascii=False,
                                                      indent=2, allow_nan=False) + '\n', encoding='utf8', newline='\n')
    print(dumps(summary))
    for r in failures:
        print(dumps(r))
    return int(bool(failures))


if __name__ == '__main__':
    sys.exit(main())
