"""R01. Direct omission probes and paired CPU schedules. Run in a fresh interpreter."""
import csv
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import runpy
import subprocess
import sys
import traceback

B = Path(__file__).resolve().parents[1]
O = Path(os.environ.get('REVR_OUT', B)).resolve()
K = Path(os.environ.get('REVR_KIT', B/'.runtime/input/Training_step6_revision')).resolve()
F = B/'.runtime/fixed'
P = B/'cpu_patch'
BASE = F/'Training/step6/cpu_patch'
H = 3_600_000_000
US = timedelta(microseconds=1)
PLATFORM = 'Kestrel_EPYC9554x2_H100x4'
if not __debug__:
    raise RuntimeError('Run with assertions on')
for v in ('REV_OUT', 'STEP5_OUT', 'REV_BASE'):
    os.environ.pop(v, None)
sys.path.insert(0, str(P/'src'))
import planner


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def store(name, obj):
    data = json.dumps(obj, allow_nan=False, ensure_ascii=False, indent=2)
    (O/'tests'/name).write_bytes((data+'\n').encode())


def origin(exc, fn):
    tb = traceback.extract_tb(exc.__traceback__)
    assert tb[-1].name == fn and Path(tb[-1].filename).resolve() == P/'src/planner.py'
    return f'cpu_patch/src/planner.py#{fn}:L{tb[-1].lineno}'


def check_time():
    # Each omitted segment is only one microsecond long. The two-node loss
    # would fit inside the old 1e-8 h tolerance even if no rounding occurred.
    a = datetime.fromisoformat('2026-04-30T23:59:59.999999+08:00')
    stamps = [(a+t*US).isoformat() for t in (0, 1, 2, 900_000_000)]
    run = dict(entity='A', state='running', cards=[0, 1, 2, 3], task='SD_jobs', business='SD')
    q = dict(plan=dict(platform=PLATFORM, step_s=900, start=stamps[0], end=stamps[-1],
             servers=[dict(id='A', independent=True, pool_size=2)],
             periods=[dict(run, start=stamps[0], end=stamps[1]),
                      dict(entity='A', state='unknown', start=stamps[1], end=stamps[2]),
                      dict(run, start=stamps[2], end=stamps[3])]))
    calls = []
    def trace(frame, event, arg):
        if event == 'call' and frame.f_code is planner.check_node_time.__code__:
            frames = traceback.extract_stack(frame)
            calls.append([f'{x.name}:L{x.lineno}' for x in frames
                          if Path(x.filename).resolve() == P/'src/planner.py'])
    previous = sys.getprofile()
    try:
        sys.setprofile(trace)
        result = planner.call(q)
    finally:
        sys.setprofile(previous)
    assert calls and result['status'] == 'partial' and result['total_kWh'] is None
    rows = result['balance']
    assert len(rows) == 3 and [r['complete'] for r in rows] == [True, False, True]
    ref = a, a+timedelta(seconds=900), {'A': 2}
    expected = 1_800_000_000
    known, unknown = planner.check_node_time(rows, *ref)
    assert (known, unknown) == (1_799_999_998, 2)
    assert result['known_node_h'] == known/H and result['unknown_node_h'] == unknown/H
    doc = dict(scope='synthetic CPU proxy only', request=q, production_calls=calls,
               function='cpu_patch/src/planner.py#check_node_time',
               reference=dict(start=stamps[0], end=stamps[-1], counts=ref[2],
                              expected_node_us=expected),
               intact_passed=True, intact=dict(input_rows=rows, known_node_us=known,
                                               unknown_node_us=unknown, delta_node_us=0),
               delta_convention='expected minus accounted', omissions=[])
    for i, label in enumerate(('known', 'unknown')):
        removed = rows[i]
        subset = rows[:i]+rows[i+1:]
        assert removed['start'] == stamps[i] and removed['end'] == stamps[i+1]
        try:
            planner.check_node_time(subset, *ref)
        except AssertionError as e:
            where = origin(e, 'check_node_time')
            tag, k, u, total = e.args[0]
            assert tag == 'node_us' and total == expected
            assert (k, u) == ((known-2, unknown) if i == 0 else (known, unknown-2))
            assert total-k-u == 2
        else:
            raise AssertionError('unreported missing '+label+' time')
        lost_kwh = result['known_kWh']-math.fsum(r['known_kWh'] for r in subset)
        assert (lost_kwh > 0 if i == 0 else lost_kwh == 0)
        doc['lost_'+label+'_detected'] = True
        doc['omissions'].append(dict(side=label, input_rows=subset, removed_balance_index=i,
            removed=removed, nodes=2, duration_us=1, expected_delta_node_us=2,
            actual_delta_node_us=total-k-u, actual_known_node_us=k, actual_unknown_node_us=u,
            delta_known_kWh=lost_kwh, origin=where, exception='AssertionError', detected=True))
    # Replace the unknown interval with an equal overlapping duplicate.
    shifted = [rows[0], rows[0], rows[2]]
    try:
        planner.check_node_time(shifted, *ref)
    except AssertionError as e:
        assert e.args == ('discontinuous node coverage',)
        doc['offsetting_gap_overlap'] = dict(source_indices=[0, 0, 2], delta_node_us=0,
            origin=origin(e, 'check_node_time'), reason=e.args[0], detected=True)
    else:
        raise AssertionError('gap canceled by an equal overlap')
    return doc


def check_energy(result, step):
    windows, direct = result['windows'], result['known_kWh']
    planner.check_grid_energy(windows, direct)
    trials = []
    for i in (0, len(windows)//2, len(windows)-1):
        assert windows[i]['known_kWh'] > 0
        kept = windows[:i]+windows[i+1:]
        try:
            planner.check_grid_energy(kept, direct)
        except AssertionError as e:
            left, right, eps = e.args[0]
            assert left == math.fsum(r['known_kWh'] for r in kept) and right == direct
            assert direct-left > eps == max(1e-9, 2*math.ulp(direct))
            route = [f'{x.name}:L{x.lineno}' for x in traceback.extract_tb(e.__traceback__)
                     if Path(x.filename).parent == P/'src']
            assert any(s.startswith('check_grid_energy:') for s in route)
            trials.append(dict(step_s=step, removed=windows[i], direct_kWh=direct,
                               remaining_kWh=left, lost_kWh=direct-left, tolerance_kWh=eps,
                               detected=True, origin=route, exception='AssertionError'))
        else:
            raise AssertionError('missed kWh omission')
    return trials


def day_pairs():
    # Reuse the kit's request builder only. Independent fixed inputs for the
    # time and energy reference are the SD registry and the H4/H5 specification.
    request = runpy.run_path(str(K/'qa/hours/check.py'))['request']
    with (BASE/'registry/candidates.csv').open(encoding='utf-8-sig', newline='') as f:
        [watts] = [Decimal(r['value']) for r in csv.DictReader(f)
                   if (r['model'], r['business'], r['parameter']) == ('C1', 'SD', 'full_W')]
    base = datetime.fromisoformat('2026-04-30T23:59:30.250000+08:00')
    prefix = 86_250_001
    cols = ['known_node_h', 'unknown_node_h', 'known_kWh']
    paired, energy, summary = [], [], []
    for step in (900, 3600):
        plans = [request(24*H, sizes, 0, prefix, step) for sizes in ([8192], [3000, 5192])]
        h4, h5 = [planner.call(q) for q in plans]
        width = step*1_000_000
        n = 24*H//width
        assert len(h4['windows']) == len(h5['windows']) == n
        for i, (single, split) in enumerate(zip(h4['windows'], h5['windows'], strict=True)):
            unknown = 8192*prefix if i in (0, n//2) else 0
            known = 8192*width-unknown
            ref = [known/H, unknown/H, float(watts*known/(1000*H))]
            left, right = base+width*i*US, base+width*(i+1)*US
            d = dict(step_s=step, grid_index=i, start=left.isoformat(), end=right.isoformat(),
                     known_node_us=known, unknown_node_us=unknown)
            for name, row in [('H4', single), ('H5', split)]:
                assert (row['grid_index'], row['start'], row['end']) == (i, d['start'], d['end'])
                assert row['status'] == ('partial' if unknown else 'ok')
                assert row['complete'] is (not unknown)
                assert row['total_kWh'] == (None if unknown else row['known_kWh'])
                for key, value in zip(cols, ref, strict=True):
                    assert abs(row[key]-value) <= max(1e-11, 4*math.ulp(value))
                    d['reference_'+key], d[name+'_'+key] = value, row[key]
            for key, value in zip(cols, ref, strict=True):
                diff = split[key]-single[key]
                assert abs(diff) <= max(1e-11, 4*math.ulp(value))
                d['H5_minus_H4_'+key] = diff
            paired.append(d)
        energy.extend(check_energy(h4, step))
        summary.append(dict(step_s=step, requests=plans, pairs=n,
            max_abs_H5_minus_H4={key:max(abs(r['H5_minus_H4_'+key]) for r in paired
                                        if r['step_s']==step) for key in cols}))
    return paired, energy, summary


def replay_precision():
    """Independently compare both CPU CLIs, including changes inside test tolerances."""
    cases = []
    for suite in ('scope','plan','transition','extra','parameter','boundary','synthetic','order'):
        source = F/'Training/step5/revision/tests/interface'/f'{suite}_requests.json'
        cases.extend((suite, k, q) for k, q in json.loads(source.read_bytes()).items())
    assert len(cases) == 480
    raw = json.dumps([q for _, _, q in cases], allow_nan=False).encode()
    exits = []
    def call(root):
        p = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(root/'src/planner.py'), '-'],
                           input=raw, capture_output=True, check=True)
        assert not p.stderr
        exits.append(p.returncode)
        return json.loads(p.stdout)

    def differences(a, b, path):
        assert type(a) is type(b)
        if isinstance(a, list):
            for i, (x, y) in enumerate(zip(a, b, strict=True)):
                yield from differences(x, y, f'{path}[{i}]')
        elif isinstance(a, dict):
            assert a.keys() == b.keys()
            for key in a:
                yield from differences(a[key], b[key], f'{path}.{key}')
        elif a != b:
            yield path, a, b

    changes = []
    for (suite, key, _), a, b in zip(cases, call(BASE), call(P), strict=True):
        for path, old, new in differences(a, b, '$'):
            field = path.split('.')[-1]
            assert field in ('known_node_h', 'unknown_node_h')
            assert abs(old-new) <= math.ulp(new)
            ref = 0
            for r in b['balance']:
                if path.startswith('$.windows[') and not path.startswith(f"$.windows[{r['grid_index']}]"):
                    continue
                if r['complete'] == (field == 'known_node_h'):
                    delta = datetime.fromisoformat(r['end'])-datetime.fromisoformat(r['start'])
                    ref += (delta.days*86_400_000_000 + delta.seconds*1_000_000 + delta.microseconds)*r['nodes']
            assert new == float(Decimal(ref)/Decimal(H))
            changes.append(dict(suite=suite, key=key, path=path, before=old, after=new,
                                reference_node_us=ref, difference_ulp=abs(old-new)/math.ulp(new)))
    return dict(cases=len(cases), cli_exit_codes=exits, before_planner_sha256=digest(BASE/'src/planner.py'),
                changed_cases=len({(r['suite'], r['key']) for r in changes}),
                changed_values=len(changes), changes=changes)


def main():
    assert Path(planner.__file__).resolve() == P/'src/planner.py'
    assert all(digest(BASE/f)==digest(P/f) for f in ('src/common.py', 'registry/candidates.csv'))
    timing = check_time()
    rows, energy, pairs = day_pairs()
    replay = replay_precision()
    assert len(rows)==120 and len(energy)==6
    (O/'tests').mkdir(parents=True, exist_ok=True)
    store('omissions.json', timing)
    with (O/'tests/hour_extra_windows.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    store('hour_extra.json', dict(status='PASS', scope='synthetic CPU proxy only',
        python=sys.version.split()[0], files={p.relative_to(B).as_posix():digest(p)
             for p in (P/'src/planner.py', P/'src/common.py', P/'registry/candidates.csv',
                       Path(__file__).resolve())}, kit_request_builder_sha256=digest(K/'qa/hours/check.py'),
        h4_energy_intact=True, h4_missing_windows=energy, day_pairs=pairs, replay=replay))
    print('R01 PASS: 2 time losses, 1 compensating overlap, 6 energy losses, 120 paired windows')


if __name__ == '__main__':
    main()
