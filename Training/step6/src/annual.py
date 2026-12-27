"""T07. Reproduce the original CPU failure, then test the isolated patch offline.
Run with Python 3.12 -B. Uses Step 6's base paths and writes only below O.
"""
from base import A, B, K, O, FIX, load, rows, save, sha, table
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
import difflib
import gzip
import inspect
import json
import math
import os
import subprocess
import sys
import traceback

P = O / 'cpu_patch'
D = O / 'tests/annual'
LEGACY = K / 'annual/legacy'
INTERFACE = A / 'tests/interface'
FILES = ('src/planner.py', 'src/common.py', 'registry/candidates.csv',
         'tests/contracts.py', 'tests/legacy_score.py', 'src/groups.py')
PATCH_SHA = '1b85a6417860137840cfd2fbdf50ef17fe0564db6dd25581fe81839049d893e9'
SUITES = dict(scope=27, plan=19, transition=4, extra=45, parameter=15,
              boundary=39, synthetic=11, order=320)
CLEARED = ('STEP5_OUT', 'REV_OUT', 'REV_BASE', 'STEP5_KIT', 'PYTHONPATH')
LOG = []


def verify_inputs():
    manifest = A / 'PUBLIC_MANIFEST.csv'
    assert sha(manifest.read_bytes().replace(b'\r\n', b'\n')) == (
        'ff57cfb21445f20c149d551911de46345b8d3d7bd9ae1e6e3b993c402dd84d39')
    pins = {r['path']: r['sha256'] for r in rows(manifest)}
    assert all(sha(A / rel) == value for rel, value in pins.items())
    assert sha(K / 'SHA256SUMS') == '59f2cc8b9c914e5c2487f1417169a7e6f8ac18d54b2db143ce217ffbbced3e4b'
    kit = {}
    for line in (K / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        value, rel = line.split('  ', 1)
        if rel.startswith('annual/'):
            assert sha(K / rel) == value
            kit[rel] = value
    return dict(commit=FIX, manifest_sha256=sha(manifest), checked_manifest_rows=len(pins),
                annual_kit=kit, files={rel: pins[rel] for rel in pins
                if rel in FILES or rel.startswith('tests/interface/') or
                rel in ('registry/applicability.csv', 'tests/regression.csv', 'tests/actual.json')})


def prepare_patch():
    # Never import source or copy receipts from an earlier run into the test tree.
    records = []
    for rel in FILES:
        dest = P / rel
        source = B / 'cpu_patch' / rel
        assert sha(source) == (PATCH_SHA if rel == 'src/planner.py' else sha(A / rel))
        if O != B:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                dest.write_bytes(source.read_bytes())
        assert sha(dest) == sha(source)
        records.append(dict(path=rel, original_sha256=sha(A / rel), patch_sha256=sha(dest),
                            changed=sha(dest) != sha(A / rel)))
    diff = difflib.diff_bytes(difflib.unified_diff,
                              (A / FILES[0]).read_bytes().splitlines(True),
                              (P / FILES[0]).read_bytes().splitlines(True),
                              b'a/src/planner.py', b'b/src/planner.py')
    (P / 'planner.diff').write_bytes(b''.join(diff))
    table(D / 'patch.csv', records)
    return records


def logical(s):
    # Retain invocation arguments but make output paths relocatable.
    s = str(s)
    for token, path in (('$PY', sys.executable), ('$K', K), ('$A', A), ('$O', O)):
        s = s.replace(str(path), token)
    return s


def run(label, args, *, codes=(0,), stdin=None, legacy=False, raw=False):
    env = dict(os.environ, PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
    if legacy:
        env['STEP5_KIT'] = str(LEGACY)
    cmd = [sys.executable, '-B', *map(str, args)]
    z = subprocess.run(cmd, cwd=K, input=stdin, env=env, capture_output=True, timeout=240)
    item = dict(label=label, cwd='$K', command=list(map(logical, cmd)), exit=z.returncode,
                stderr=logical(z.stderr.decode('utf8')), stdout_bytes=len(z.stdout),
                stdout_sha256=sha(z.stdout), STEP5_KIT='$K/annual/legacy' if legacy else None)
    if stdin is not None:
        item.update(stdin_sha256=sha(stdin), stdin='tests/annual/cli_request.json')
    if raw:
        if z.stdout:
            name = label + '.json.gz'
            # Retain exact stdout, including Windows line endings. No wall-clock gzip header.
            with (D / name).open('wb') as f, gzip.GzipFile(filename='', mode='wb', fileobj=f, mtime=0) as gz:
                gz.write(z.stdout)
            item['stdout_file'] = 'tests/annual/' + name
    elif z.stdout.lstrip()[:1] in (b'{', b'['):
        name = label + '.json'
        (D / name).write_bytes(z.stdout)
        item['stdout_file'] = 'tests/annual/' + name
    else:
        item['stdout'] = z.stdout.decode('utf8')
    LOG.append(item)
    save(D / 'commands.json', dict(variables={'$PY': 'sys.executable', '$K': 'STEP6_KIT',
         '$A': 'Training/step5/revision/.runtime/publish/readback/Training/step5/revision',
         '$O': 'STEP6_OUT or Training/step6'}, cleared=CLEARED,
         env=dict(PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1'), calls=LOG))
    print(label, z.returncode, len(z.stdout), flush=True)
    assert z.returncode in codes, item
    return item


def baseline():
    run('self_test', ['annual/compare.py', '--self-test'])
    run('inspect', ['annual/replay.py', A, '--inspect'])
    run('before', ['annual/check_annual.py', A], codes=(0, 1))
    run('partial_before', ['annual/check_partial.py', A])
    b = load(D / 'before.json')
    assert b['checks'] == 8
    request = next(r['reproduction_request'] for r in load(K / 'annual/baseline.json')['results']
                   if 'reproduction_request' in r)
    actual = next(r for r in b['results'] if r['case'] == 'two_pools_large' and r['step_s'] == 3600)
    if not actual['passed']:
        assert request == actual['reproduction_request']
    stdin = json.dumps(request).encode()
    (D / 'cli_request.json').write_bytes(stdin)
    pre = run('cli_before', ['-X', 'utf8', A / 'src/planner.py', '-'],
              codes=(0, 1), stdin=stdin, raw=True)
    if not actual['passed']:
        assert pre['exit'] == actual['cli_exit'] == 1 and pre['stdout_bytes'] == actual['stdout_bytes'] == 0
        assert pre['stderr'].splitlines()[-1] == actual['cli_last_error']
    return stdin, pre


def same(value, ref, max_ulp=8):
    # Synthetic checks only. Distinct from the local planner conservation check.
    assert type(value) in (float, int) and math.isfinite(value)
    expected = float(ref)
    assert abs(value - expected) <= max_ulp * math.ulp(expected), (value, ref)


def annual_recheck(app):
    watt = {x['business']: Decimal(x['value']) for x in app.values() if x['model'] == 'C1'}
    assert set(watt) == {'LoRA', 'SD'}
    results = []
    for r in load(D / 'after.json')['results']:
        # Use applicability, independent of candidates.csv and the checker's static constants.
        hour = sum(watt[b] * n for b, n in r['pools']) / 1000
        expected = hour * 8760
        assert r['passed'] and Decimal(r['reference_kWh']) == expected
        same(r['total_kWh'], expected)
        results.append(dict(case=r['case'], step_s=r['step_s'], reference_kWh=str(expected),
                            actual_kWh=r['total_kWh'], difference_ulp=(
                                r['total_kWh'] - float(expected)) / math.ulp(float(expected))))
    assert len({(x['case'], x['step_s']) for x in results}) == 8
    table(D / 'decimal.csv', results)


def cli_and_negative(planner, app, stdin, pre):
    post = run('cli_after', ['-X', 'utf8', P / 'src/planner.py', '-'], stdin=stdin, raw=True)
    assert post['stdout_bytes'] > 0 and not post['stderr']
    full = gzip.decompress((D / 'cli_after.json.gz').read_bytes())
    assert sha(full) == post['stdout_sha256']
    r = json.loads(full)
    windows, parts = r['windows'], r['balance']
    assert r['complete'] is True and r['status'] == 'ok' and r['unknown_node_h'] == 0
    assert len(windows) == 8760 and len(parts) == 17520 and r['known_node_h'] == 5000 * 8760
    assert r['step_s'] == 3600 and r['seconds'] == 8760 * 3600
    request = json.loads(stdin)['plan']
    start = datetime.fromisoformat(request['start'])
    pools = [('LoRA', 3000), ('SD', 2000)]
    amounts = {b: Decimal(app[f'candidate.C1.{b}.all/full_W']['value']) for b, n in pools}
    hour = sum(amounts[b] * n for b, n in pools) / 1000
    assert r['start'] == request['start'] and r['end'] == request['end']
    same(r['total_kWh'], hour * 8760)
    same(r['known_kWh'], hour * 8760)
    same(r['power_kW'], hour)
    for i, win in enumerate(windows):
        s, t = ((start + timedelta(hours=h)).isoformat() for h in (i, i + 1))
        assert win['status'] == 'ok' and win['complete'] is True and win['unknown_node_h'] == 0
        assert win['seconds'] == 3600 and win['known_node_h'] == 5000
        same(win['total_kWh'], hour)
        same(win['known_kWh'], hour)
        same(win['power_kW'], hour)
        for row in (win, parts[2*i], parts[2*i+1]):
            assert (row['start'], row['end'], row['grid_index']) == (s, t, i)
        for j, (b, n) in enumerate(pools):
            row = parts[2*i + j]
            assert row['node_or_pool'] == f'P{j}' and row['nodes'] == n and row['method'] == 'C1'
            assert row['params_id'] == f'candidate.C1.{b}.all/full_W' and row['complete'] is True
            same(row['per_node_W'], amounts[b])
            same(row['known_kWh'], amounts[b] * n / 1000)
            same(row['total_kWh'], amounts[b] * n / 1000)
    segment = math.fsum(x['known_kWh'] for x in parts)
    assert segment == r['known_kWh'] == r['total_kWh']
    grid = math.fsum(x['known_kWh'] for x in windows)
    planner.check_grid_energy(windows, segment)
    save(D / 'cli.json', dict(passed=True, before=pre, command=post['command'], exit=post['exit'],
         stdout_bytes=len(full), after=post, status=r['status'], windows_checked=len(windows),
         balances_checked=len(parts), total_kWh=r['total_kWh'], unknown_node_h=r['unknown_node_h'],
         decimal_kWh=str(hour * 8760), known_node_h=r['known_node_h'], first=windows[0], last=windows[-1]))
    index = len(windows) // 2
    missing = windows[index]
    incomplete = windows[:index] + windows[index+1:]
    assert missing['known_kWh'] > 0 and len(incomplete) == 8759
    faulty = math.fsum(x['known_kWh'] for x in incomplete)
    try:
        planner.check_grid_energy(incomplete, segment)
    except AssertionError as error:
        x, y, tol = error.args[0]
        assert (x, y) == (faulty, segment) and abs(x-y) > tol
        assert tol == max(1e-9, 2 * math.ulp(max(x, y)))
        trace = [f'{Path(t.filename).name}:{t.lineno} {t.name}' for t in
                 traceback.extract_tb(error.__traceback__) if Path(t.filename).name in ('planner.py', 'common.py')]
        assert trace and 'check_grid_energy' in trace[0]
        save(D / 'negative.json', dict(detected=True, omitted=missing, removed_windows=1,
             preserved_balance_rows=len(parts), intact_grid_kWh=grid, faulty_grid_kWh=x,
             intact_segment_kWh=y, difference_kWh=abs(x-y), tolerance_kWh=tol,
             function='cpu_patch/src/planner.py:check_grid_energy',
             definition_line=inspect.getsourcelines(planner.check_grid_energy)[1],
             trace=trace, output=repr(error), source='tests/annual/cli_after.json.gz'))
    else:
        raise AssertionError('Planner missed an omitted nonzero grid window')



def partial_recheck(planner, app):
    archived = load(K / 'annual/baseline_partial.json')
    assert archived == load(D / 'partial_before.json') == load(D / 'partial_after.json')
    h = Decimal(app['candidate.C3B300.LoRA.all/start300_W']['value'])
    b = Decimal(app['candidate.C3B300.LoRA.all/body300_W']['value'])
    d = Decimal(app['candidate.C1.SD.all/full_W']['value'])
    origin = datetime.fromisoformat('2026-01-01T23:56:00+08:00')
    def iso(t):
        return (origin + timedelta(seconds=t)).isoformat()
    def period(i, start, end, job):
        row = dict(entity=str(i), state='running', task=job, start=iso(start), end=iso(end),
                   cards=list(range(4)), business='LoRA' if job == 'A' else 'SD')
        if job == 'A':
            row['start_at'] = iso(-30)
        return row
    # Independent reconstruction without the duplicate and without reversing aliases.
    periods = [period(i, 0, 3750, 'A') for i in range(16)]
    periods.extend([period(16, 0, 853.5, 'D1'), period(16, 853.5, 905, 'A'),
                    period(16, 905, 3750, 'D2')])
    details = []
    raw = []
    for receipt in archived:
        step = receipt['step_s']
        q = dict(plan=dict(platform='Kestrel_EPYC9554x2_H100x4', model='C3B300',
                 start=iso(0), end=iso(3750), step_s=step, periods=periods,
                 servers=[dict(id=str(i)) for i in range(17)]))
        r = planner.call(q)
        raw.append(dict(request=q, response=r))
        assert r['status'] == 'partial' and r['power_kW'] is None and r['total_kWh'] is None
        same(r['unknown_node_h'], Decimal(17) * Decimal('51.5') / 3600)
        assert [w['status'] for w in r['windows']] == receipt['windows']
        assert r['windows'][-1]['seconds'] == 150 and r['windows'][-1]['end'] == iso(3750)
        assert receipt['order_invariant'] and receipt['partial_total_null']
        assert r['known_kWh'] == receipt['actual_known_kWh']
        unavailable = [v for v in r['balance'] if not v['complete']]
        assert {v['node_or_pool'] for v in unavailable} == {str(i) for i in range(17)}
        assert all(v['reason'] == 'job_size_lower_bound_above_16' for v in unavailable)
        total = Decimal()
        for i, w in enumerate(r['windows']):
            start, end = i * step, min(3750, (i+1) * step)
            assert (w['grid_index'], w['start'], w['end']) == (i, iso(start), iso(end))
            def overlap(x, y):
                return Decimal(str(max(0, min(end, y) - max(start, x))))
            head_s = overlap(0, 270)
            body_s = overlap(270, 853.5) + overlap(905, 3750)
            unsupported = overlap(853.5, 905)
            active = head_s + body_s
            assert active + unsupported == end-start == w['seconds']
            expected = (16*(head_s*h + body_s*b) + active*d) / 3600000
            total += expected
            same(w['known_kWh'], expected)
            same(w['known_node_h'], 17*active/3600)
            same(w['unknown_node_h'], 17*unsupported/3600)
            if unsupported:
                assert w['power_kW'] is None and w['total_kWh'] is None
            else:
                same(w['total_kWh'], expected)
            details.append(dict(step_s=step, grid_index=i, start=w['start'], end=w['end'],
                           seconds=w['seconds'], head_s=head_s, body_s=body_s, unsupported_s=unsupported,
                           expected_kWh=expected, known_kWh=w['known_kWh'], total_kWh=w['total_kWh'],
                           unknown_node_h=w['unknown_node_h'], status=w['status']))
        same(r['known_kWh'], total)
    save(D / 'partial_details.json', raw)
    table(D / 'partial_windows.csv', details)


def serialized(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False)


def recheck_interface(planner, app):
    cli = load(D / 'replay.json')
    assert cli['status'] == 'PASS' and cli['actual_count'] == 480 and not cli['failed']
    replay = {(x['suite'], x['key']): x for x in cli['results']}
    frozen = {(x['suite'], x['case_id']): x for x in rows(A / 'tests/regression.csv')}
    orders = {x['original'] + '/' + x['permutation']: x for x in rows(INTERFACE / 'order.csv')}
    assert (len(replay), len(frozen), len(orders)) == (480, 173, 320)
    actuals, summary = {}, []
    for suite, count in SUITES.items():
        req = load(INTERFACE / (suite + '_requests.json'))
        src = suite + ('_responses.json' if suite == 'order' else '_target.json')
        targets = load(INTERFACE / src)
        assert len(req) == count and req.keys() == targets.keys()
        for case, q in req.items():
            key = (suite, case)
            result = planner.call(q)
            actuals[key] = result
            check = replay[key]
            ref = targets[case]
            if suite == 'order':
                original = ref['original']
                assert original == orders[case]['original']
                ref = ref['target']
                assert orders[case]['new_equal'] == 'True'
                assert serialized(result) == serialized(actuals[tuple(original.split('/', 1))])
            else:
                assert frozen[key]['revised'] == frozen[key]['expected'] == result['status']
                original = ''
            expected = ref['response']
            assert not check['first_difference'] and check['status'] == result['status']
            assert sha(serialized(result).encode()) == check['sha256']
            # Full equality here is deliberately stronger than replay.py's numeric tolerance.
            assert serialized(result) == serialized(expected), key
            summary.append(dict(suite=suite, case=case, source='A/tests/interface/' + src,
                           actual=result['status'], expected=expected['status'], difference='none',
                           status='PASS', evidence='tests/annual/replay.json', original=original,
                           response_sha256=check['sha256'], expected_sha256=sha(serialized(expected).encode())))
    answers = load(P / 'tests/actual.json')
    original_answers = load(A / 'tests/actual.json')
    assert answers.keys() == original_answers.keys() and len(answers) == 13
    for case, result in answers.items():
        ref = original_answers[case]
        assert serialized(result) == serialized(ref) == serialized(json.loads(frozen['legacy', case]['revised']))
        summary.append(dict(suite='legacy', case=case, source='A/tests/actual.json',
                       actual=serialized(result), expected=serialized(ref), difference='none',
                       status='PASS', evidence='cpu_patch/tests/actual.json', original='',
                       response_sha256=sha(serialized(result).encode()), expected_sha256=sha(serialized(ref).encode())))
    assert len(summary) == len({(r['suite'], r['case']) for r in summary}) == 493
    assert {(r['suite'], r['case']) for r in summary if r['suite'] != 'order'} == set(frozen)
    table(D / 'regression.csv', summary)
    # Three of the fifteen parameter queries have two distinct temporal segments each.
    hits = [(case, row) for (suite, case), r in actuals.items() if suite == 'parameter'
            for row in r['balance']]
    called = {row['params_id']: (case, row) for case, row in hits}
    archived = {r['ref']: r for r in rows(INTERFACE / 'parameters.csv')}
    assert len(hits) == len(called) == len(archived) == 18 and called.keys() == archived.keys()
    candidates = rows(P / 'registry/candidates.csv')
    assert len(candidates) == len(app) == 30
    assert {r['params_id'] + '/' + r['parameter'] for r in candidates} == set(app)
    checks = []
    for row in candidates:
        ref = row['params_id'] + '/' + row['parameter']
        a = app[ref]
        assert all(row[k] == a[k] for k in row.keys() & a.keys())
        assert row['jobs'] == a['support_jobs'] and a['identical_parameter'] == '1'
        assert a['source'] == 'registry/candidates.csv'
        case, value = '', None
        if ref in called:
            case, observed = called[ref]
            value = observed['per_node_W']
            fixed = archived[ref]
            assert fixed['case'] == case and fixed['method'] == observed['method'] == row['model']
            assert observed['support_jobs'] == int(row['jobs']) == int(fixed['jobs'])
            assert observed['params_id'] == ref and fixed['actual_W'] == fixed['expected_W'] == row['value']
            assert Decimal(str(value)) == Decimal(row['value'])
        else:
            assert row['split_s'] in ('60', '900') and '接口未开放' in a['application']
            # Probe explicit unsupported method identifiers. The registry alone grants no permission.
            q = load(INTERFACE / 'parameter_requests.json')['param_C1_LoRA_all']
            q['plan']['model'] = row['model']
            assert planner.call(q) == dict(status='reject', error='unknown plan or model')
        checks.append(dict(ref=ref, candidate_W=row['value'], applicability_W=a['value'],
                      called=ref in called, case=case, actual_W=value, application=a['application'],
                      limits=a['limits'], reference_jobs=a['support_jobs'],
                      result='identical' if ref in called else 'archived_only_model_rejected'))
    table(D / 'parameters.csv', checks)
    return dict(regression=173, order=320, counts=Counter(r['suite'] for r in summary),
                changed_responses=sum(x['response_sha256'] != x['expected_sha256'] for x in summary),
                candidates=len(candidates), called=len(called), archived_only=len(app)-len(called))


def legacy_tests():
    run('old_self_test', ['annual/legacy/examples/check.py'])
    run('contracts', ['-X', 'utf8', P / 'tests/contracts.py'], legacy=True)
    run('old_check', ['-X', 'utf8', 'annual/legacy/examples/check.py', P / 'tests/actual.json'], legacy=True)
    for n in (11, 39):
        path = P / f'tests/interface/contracts_{n}.json'
        log = load(path)
        assert log['requests'] == n and log['returncode'] == 0 and not log['stderr']
        assert Path(log['cwd']).resolve() == P and Path(log['command'][-2]).resolve() == P / 'src/planner.py'
        # Only the absolute launch paths vary across output roots. Preserve all observed results.
        log['command'] = list(map(logical, log['command']))
        log['cwd'] = logical(log['cwd'])
        save(path, log)


def main():
    if not (__debug__ and sys.dont_write_bytecode and sys.version_info[:2] == (3, 12)):
        raise RuntimeError('Python 3.12 -B with assertions is required')
    for key in CLEARED:
        os.environ.pop(key, None)
    for path in (P, D):
        assert path.resolve().is_relative_to(O)
        path.mkdir(parents=True, exist_ok=True)
    origins = verify_inputs()
    save(D / 'origins.json', origins)
    stdin, pre = baseline()
    patches = prepare_patch()
    run('after', ['annual/check_annual.py', P])
    run('partial_after', ['annual/check_partial.py', P])
    run('compare', ['annual/compare.py', D / 'before.json', D / 'after.json'])
    comparison = load(D / 'compare.json')
    assert comparison['status'] == 'PASS' and comparison['before_matches_history']
    assert comparison['after_passed'] == 8 and len(comparison['comparisons']) == 6
    assert all(x['passed'] for x in comparison['comparisons'])
    run('replay', ['annual/replay.py', A, '--patch', P])
    legacy_tests()
    sys.path.insert(0, str(P / 'src'))
    import planner
    assert Path(planner.__file__).resolve() == P / 'src/planner.py'
    assert planner.PARAMETERS == P / 'registry/candidates.csv'
    app = {r['params_id'] + '/' + r['parameter']: r for r in rows(A / 'registry/applicability.csv')}
    annual_recheck(app)
    partial_recheck(planner, app)
    cli_and_negative(planner, app, stdin, pre)
    stats = recheck_interface(planner, app)
    assert verify_inputs() == origins and all(sha(P / r['path']) == r['patch_sha256'] for r in patches)
    result = dict(status='PASS', before=comparison['before_passed'], after=comparison['after_passed'],
                  comparisons=len(comparison['comparisons']), partial_matches_history=True,
                  cli_passed=load(D / 'cli.json')['passed'], omission_detected=load(D / 'negative.json')['detected'],
                  unchanged_original=True, **stats)
    save(D / 'summary.json', result)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
