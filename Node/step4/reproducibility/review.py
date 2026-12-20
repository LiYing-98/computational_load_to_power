"""Offline review of published Node step 4 tables with Python 3.12. No writes."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from statistics import mean, median_low, quantiles
import csv
import hashlib
import json
import math

root = Path(__file__).resolve().parents[1]
modes = ('rate', 'finite', 'offline')


def read(f):
    with (root / f).open(encoding='utf-8-sig', newline='') as fp:
        return list(csv.DictReader(fp))


def document(f):
    return json.loads((root / f).read_bytes())


def index(rows, *fields):
    result = {}
    for row in rows:
        key = tuple(row[f] for f in fields)
        key = key[0] if len(fields) == 1 else key
        assert key and key not in result, (fields, key)
        result[key] = row
    return result


def digest(f):
    with (root / f).open('rb') as fp:
        return hashlib.file_digest(fp, 'sha256').hexdigest()


def close(actual, expected):
    assert math.isclose(float(actual), float(expected), abs_tol=1e-7, rel_tol=0), (actual, expected)


def check_files(check_manifest):
    replay = index(read('reproducibility/replay_files.csv'), 'path')
    info = document('reproducibility/replay.json')
    assert replay and info['passed'] is True and not info['changed'] and info['checked'] == len(replay)

    def local(name):
        file = (root / name).resolve()
        assert file.is_relative_to(root) and file.is_file() and file.relative_to(root).as_posix() == name, name
        return file

    for name, row in replay.items():
        assert row['identical'] == 'True', name
        assert row['first_sha256'] == row['second_sha256'] == digest(local(name)), name
    if check_manifest:
        manifest = index(read('reproducibility/public_manifest.csv'), 'path')
        assert set(replay) <= set(manifest)
        for name, row in manifest.items():
            file = local(name)
            assert file.stat().st_size == int(row['bytes']) and digest(file) == row['sha256'], name
    subset = index(read('reproducibility/public_replay.csv'), 'path')
    assert len(subset) == 19 and set(subset) <= set(replay)
    for name, row in subset.items():
        assert row['identical'] == 'True'
        assert row['first_sha256'] == row['second_sha256'] == row['delivered_sha256'] == digest(local(name))
    for row in read('revision/standalone.csv'):
        script = row['command'].split()[4]
        assert row['exit_code'] == '0' and row['script_sha256'] == digest(local(script)), script
    kit = document('revision/kit_strict.json')
    assert kit['status'] == 'CHECKED_SUBSET_OK' and not kit['discrepancies']
    results = index(read('revision/crosscheck.csv'), 'section', 'field')
    assert len(results) == 221 and all(x['passed'] == 'True' for x in results.values())
    return len(replay)


def original():
    q = index(read('parameters/coverage.csv'), 'target_id')
    assert len(q) == 728 and len({r['group_id'] for r in q.values()}) == 104
    assert sum(r['applicable'] == 'True' for r in q.values()) == 659
    assert not any(r['formal_available'] == 'True' for r in q.values())
    w = index(read('evidence/windows.csv'), 'window_id')
    p = index(read('evidence/pairs.csv'), 'pair_id')
    assert len(w) == 4379 and len(p) == 3755
    assert [k for k, v in w.items() if v['CPU_mean_W']] == ['IJAVA_0']
    assert float(w['IJAVA_0']['CPU_mean_W']) == 20.85
    for x in p.values():
        before, after = [w[x[k + '_window_id']] for k in ('from', 'to')]
        assert x['host_id'] == before['host_id'] == after['host_id'] != ''
        assert all(x['can_dC' + j] == 'False' and x['dC' + j + '_W'] == '' for j in ('01', '02', '12', '22'))
        columns = [('proxy_delta_W', 'cpu_proxy_W'),
                   ('estimated_delta_W', 'cpu_raw_value' if x['source_id'] == 'IPOLICY' else 'cpu_est_W'),
                   ('reported_delta_W', 'cpu_raw_value')]
        (delta, value), = [(a, b) for a, b in columns if x[a]]
        close(x[delta], float(after[value]) - float(before[value]))
    assert sum(int(x['contrasts']) for x in read('analysis_pairs.csv')) == len(p)
    sheet = index(read('results/step5_interface.csv'), 'row_id')
    assert len(sheet) == 8197 and len({x['reference_id'] for x in sheet.values() if x['reference_id']}) == 67
    assert not any(x[k] == 'True' for k in ('eligible_node', 'eligible_residual') for x in sheet.values())
    approved, = [x for x in sheet.values() if x['eligible_cpu'] == 'True']
    assert (approved['cpu_record_id'], approved['unit'], approved['CPU_after_W']) == ('IJAVA_0', 'W/台', '20.85')
    assert {x['unit'] for x in sheet.values() if x['source_id'] == 'Kpaper'} == {'W/颗'}
    return w, p, sheet


def channels(w, p, sheet):
    def j4(rows):
        return [x for x in rows if x.get('source_id', x.get('source')) == 'J4']

    u = 'W/通道'
    windows, pairs = j4(w.values()), j4(p.values())
    assert len(windows) == 10 and len(pairs) == 5
    assert all(x['raw_unit'] == 'W' and x['display_unit'] == u and x['meter_scope_key'] == 'one_channel'
               for x in windows)
    assert all(x['unit'] == x['from_unit'] == x['to_unit'] == u for x in pairs)
    states = j4(read('parameters/states.csv'))
    contrasts = j4(read('parameters/contrasts.csv'))
    assert set(index(states, 'cpu_record_id')) == {x['window_id'] for x in windows}
    assert set(index(contrasts, 'pair_id')) == {x['pair_id'] for x in pairs}
    assert set(index(states + contrasts, 'row_id')) == {x['row_id'] for x in j4(sheet.values())}
    for x in states + contrasts + j4(sheet.values()):
        assert x['unit'] == x['to_unit'] == u and x['raw_unit'] == 'W' and x['meter_scope_key'] == 'one_channel'
        assert all(x['eligible_' + key] == 'False' for key in ('cpu', 'node', 'residual'))
        if x.get('pair_id'):
            assert x['from_unit'] == u
            close(x['proxy_delta_W'], p[x['pair_id']]['proxy_delta_W'])
        else:
            close(x['proxy_W'], w[x['cpu_record_id']]['cpu_proxy_W'])
    changes = [float(x['proxy_delta_W']) for x in pairs]
    summary, = j4(read('parameters/pair_summary.csv'))
    analysis, = j4(read('analysis_pairs.csv'))
    raw = j4(read('newpairs/contrasts.csv'))
    assert summary['n'] == analysis['contrasts'] == '5' and len(raw) == 5
    assert all(x['unit'] == u for x in raw + [summary, analysis])
    details = index(read('newpairs/counter_sensitivity.csv'), 'window_id')
    assert set(details) == {r['window_id'] for r in windows}
    descriptions = j4(read('newpairs/greenlab_descriptive.csv'))
    assert len(descriptions) == 18 and sum(int(r['n']) for r in descriptions) == 360
    assert all(r['unit'] == u for r in descriptions + list(details.values()))
    close(summary['mean'], mean(changes))
    close(analysis['min_W'], min(changes))
    close(analysis['max_W'], max(changes))
    for actual, expected in zip(sorted(float(x['change_W']) for x in raw), sorted(changes), strict=True):
        close(actual, expected)
    return len(states) + len(contrasts)


def paired(windows):
    summaries = index(read('analysis_models.csv'), 'mode')
    metrics = index(read('kestrel/joint_metrics.csv'), 'mode', 'method')
    assert set(summaries) == set(modes) and sum(int(x['pairs']) for x in summaries.values()) == 247
    groups = defaultdict(lambda: defaultdict(list))
    for x in read('kestrel/joint_errors.csv'):
        groups[x['mode'], x['model_id']][x['pair']].append(x)
    assert set(groups) == set(metrics) == {(m, a) for m in modes for a in ('M0', 'M1', 'M2', 'M2+', 'M3')}
    covered = set()
    for (mode, model), pairs in groups.items():
        out = metrics[mode, model]
        assert len(pairs) == int(out['pairs']) == int(summaries[mode]['pairs'])
        assert pairs.keys() == groups[mode, 'M0'].keys()
        absolute, delta, ids = [], [], set()
        for key, endpoints in pairs.items():
            a, b = endpoints
            i, j = key.split('__')
            assert {a['window_id'], b['window_id']} == {i, j} and i != j and not ids.intersection((i, j))
            ids.update((i, j))
            assert a['scan'] == b['scan'] == windows[i]['scan'] == windows[j]['scan']
            assert windows[i]['mode'] == windows[j]['mode'] == mode
            assert windows[i]['assignment'] == windows[j]['assignment'] == 'holdout'
            for col in ('dC22_truth_W', 'dC22_pred_W', 'dC22_abs_err_W'):
                assert a[col] == b[col], (key, col)
            truth = float(windows[j]['cpu_proxy_W']) - float(windows[i]['cpu_proxy_W'])
            close(a['dC22_truth_W'], truth)
            close(a['dC22_abs_err_W'], abs(truth - float(a['dC22_pred_W'])))
            absolute.extend(float(x['C2_abs_err_W']) for x in endpoints)
            delta.append(float(a['dC22_abs_err_W']))
        assert len(absolute) == int(out['windows']) == int(summaries[mode]['windows']) == 2 * len(delta)
        values = dict(C2_MAE_W=mean(absolute), dC22_MAE_W=mean(delta),
                      dC22_P90_W=quantiles(delta, n=10, method='inclusive')[8])
        for metric, value in values.items():
            close(out[metric], value)
            if model in ('M0', 'M3'):
                close(summaries[mode][model + '_' + metric], value)
        covered.update(ids)
    holdout = {k for k, v in windows.items() if v['assignment'] == 'holdout'}
    assert len(covered) == 494 and holdout - covered == {'K_finite_000692'}
    return len(metrics)


def calibration(windows, supplement):
    running = [x for x in windows.values() if x['state'] == 'S2']
    assert len(running) == 2424 and {r['mode'] for r in running} == set(modes)
    assert len({r['host_id'] for r in running}) == len({(r['mode'], r['host_id'], r['session_id']) for r in running}) == 3
    by_mode = {m: [x for x in running if x['mode'] == m] for m in modes}
    dev = {m: sorted((v for v in g if v['assignment'] == 'development'), key=lambda r: float(r['from_ts']))
           for m, g in by_mode.items()}
    hold = {m: [v for v in g if v['assignment'] == 'holdout'] for m, g in by_mode.items()}
    power = lambda x: float(x['cpu_proxy_W'])
    local = {m: median_low(list(map(power, g))) for m, g in dev.items()}
    all_rows = {m: median_low(list(map(power, g))) for m, g in by_mode.items()}
    cases1, cases2 = [index(read(f'revision/c{i}_cases.csv'), 'window_id') for i in (1, 2)]
    assert len(cases1) == 495 and cases1.keys() == cases2.keys() == {r['window_id'] for g in hold.values() for r in g}
    early = index(read('revision/c1_summary.csv'), 'mode')
    risk = index(read('revision/c2_summary.csv'), 'mode', 'method')
    old = index(read('revision/c2_historical.csv'), 'mode')
    predicted = index([r for r in read('kestrel/predictions.csv') if r['evaluation_id'] == 'K_host_out'
                       and r['model_id'] == 'M0' and r['mode'] == 'P'], 'case_id')
    assert (len(early), len(risk), len(old), len(predicted)) == (3, 8, 5, 2424)
    excluded, pooled, historical = set(), defaultdict(list), {}
    for m in modes:
        start = dev[m][:5]
        keys = [x['window_id'] for x in start]
        threshold = max(float(x['to_ts']) for x in start)
        score = [x for x in hold[m] if float(x['from_ts']) >= threshold]
        calibrated = median_low(list(map(power, start)))
        row = early[m]
        data = supplement['C1'][m]
        assert row['early_windows'].split() == data['early_windows'] == keys
        assert len(score) == int(row['n']) and len(dev[m]) == int(row['full_n'])
        for key, value in [('covered_s', sum(float(x['covered_s']) for x in start)),
                           ('elapsed_s', threshold - float(start[0]['from_ts']))]:
            close(row[key], value)
            close(data[key], value)
        for method, estimate in [('early', calibrated), ('full', local[m])]:
            errors = [abs(estimate - power(x)) for x in score]
            close(row[method + '_constant_W'], estimate)
            for label, stat in [('MAE_W', mean(errors)), ('max_W', max(errors))]:
                close(row[method + '_' + label], stat)
                close(data[method][label], stat)
        for x in hold[m]:
            key = x['window_id']
            accepted = float(x['from_ts']) >= threshold
            assert cases1[key]['accepted'] == str(accepted)
            if accepted:
                close(cases1[key]['early_error_W'], calibrated - power(x))
                close(cases1[key]['full_error_W'], local[m] - power(x))
            else:
                excluded.add(key)
                assert not cases1[key]['early_W'] and not cases1[key]['full_W']
        borrowed = mean(v for k, v in local.items() if k != m)
        for method, estimate in [('own', local[m]), ('borrowed', borrowed)]:
            close(risk[m, method]['constant_W'], estimate)
            for x in hold[m]:
                err = estimate - power(x)
                close(cases2[x['window_id']][method + '_error_W'], err)
                pooled[m, method].append(abs(err))
                pooled['pooled', method].append(abs(err))
        historical_const = mean(v for k, v in all_rows.items() if k != m)
        close(old[m]['prediction_W'], historical_const)
        historical[m] = []
        for x in by_mode[m]:
            prediction = predicted[x['window_id']]
            close(prediction['prediction_W'], historical_const)
            close(prediction['truth_W'], power(x))
            historical[m].append(abs(historical_const - power(x)))
        close(old[m]['MAE_W'], mean(historical[m]))
    assert excluded == {'K_rate_000003', 'K_finite_000003'}
    for (m, method), values in pooled.items():
        out = risk[m, method]
        js = supplement['C2'][m][method]
        assert len(values) == int(out['n']) == js['n']
        close(out['P90_W'], quantiles(values, n=10, method='inclusive')[8])
        for key, v in [('MAE_W', mean(values)), ('max_W', max(values))]:
            close(out[key], v)
            close(js[key], v)
        for k in (5, 10, 15):
            assert sum(e > k for e in values) == int(out[f'over_{k}W']) == js['over_W'][str(k)]
    host_average = mean(map(mean, historical.values()))
    close(old['host_equal']['MAE_W'], host_average)
    close(supplement['C2']['original_host_equal_MAE_W'], host_average)
    close(old['window_equal']['MAE_W'], mean(v for g in historical.values() for v in g))
    counts = [sum(e > 10 for e in pooled['pooled', k]) for k in ('own', 'borrowed')]
    assert counts == [1, 277]
    return dict(C1_scored=len(cases1) - len(excluded), C2_holdout=len(cases2), C2_own_borrowed_over_10W=counts)


def deployments(js):
    data = index(read('audit/blackwell.csv'), 'model', 'req_s')
    rates = ['1', '2', '4', '8', '16']
    models = sorted({m for m, _ in data})
    assert len(models) == 2 and len(data) == 10 and all(r['version'] == 'v2' for r in data.values())
    cpu = {k: int(x['C_W']) for k, x in data.items()}
    means = {m: mean(cpu[m, r] for r in rates) for m in models}
    assert sorted((means[m], cpu[m, '8'] - cpu[m, '4']) for m in models) == [(313.6, 28), (355.4, 0)]
    assert means == js['means_W']
    folds = index(read('revision/c3_calibrations.csv'), 'rate')
    changes = index(read('revision/c3_changes.csv'), 'model', 'start', 'end')
    summary, = read('revision/c3_summary.csv')
    assert len(folds) == 5 and len(changes) == 8
    close(summary['first_minus_second_W'], means[summary['first']] - means[summary['second']])
    for rate in rates:
        common = mean(cpu[m, rate] for m in models)
        test = [(m, r) for m, r in data if r != rate]
        shared = mean(abs(common - cpu[m, r]) for m, r in test)
        separate = mean(abs(cpu[m, rate] - cpu[m, r]) for m, r in test)
        assert int(folds[rate]['n']) == len(test) == 8
        for item in (folds[rate], index(js['calibrations'], 'rate')[int(rate)]):
            close(item['shared_MAE_W'], shared)
            close(item['separate_MAE_W'], separate)
        close(folds[rate]['reduction_W'], shared - separate)
    differences = []
    for m in models:
        for a, b in zip(rates, rates[1:]):
            diff = [int(data[m, b][k]) - int(data[m, a][k]) for k in ('N_W', 'G_W', 'C_W')]
            n, g, c = diff
            residual = n - g - c
            for row in (changes[m, a, b], index(js['changes_W'], 'model', 'start', 'end')[m, a, b]):
                assert [float(row[f]) for f in 'NGCR'] == diff + [residual]
            differences.append((abs(n - g), abs(residual), abs(c)))
    stats = list(map(mean, zip(*differences)))
    assert stats == [15.25, 10.625, 7.625]
    for key, value in zip(('mean_abs_N_G', 'mean_abs_R', 'mean_abs_C'), stats):
        close(summary[key + '_W'], value)
        if key != 'mean_abs_C':
            close(js[key], value)
    return stats


def rounding(js):
    raw = index(read('parameters/orfeo_serving.csv'), 'id')
    intervals = index(read('revision/c4_intervals.csv'), 'id')
    summary, = read('revision/c4_summary.csv')
    table = index(js['rows'], 'id')
    assert len(raw) == 8 and raw.keys() == intervals.keys() == table.keys()
    bounds = []
    scale, half = Decimal('3.6'), Decimal('0.005')
    for key, row in raw.items():
        energy, rate = Decimal(row['CPU_Wh']), Decimal(row['output_tok_s'])
        low, middle, high = [scale * (energy + d) * (rate + d) for d in (-half, 0, half)]
        bounds.append((low, high))
        assert Decimal(row['CPU_est_W']) == middle
        assert Decimal(row['CPU_lo_W']) == low and Decimal(row['CPU_hi_W']) == high
        assert (Decimal(474) / (scale * rate)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP) == energy
        assert low <= 474 <= high and intervals[key]['matches_474'] == 'True' and table[key]['matches_474'] is True
        for x in (intervals[key], table[key]):
            close(x['lo'], low)
            close(x['hi'], high)
    overlap = [float(max(x[0] for x in bounds)), float(min(x[1] for x in bounds))]
    assert overlap == [473.23521, 475.04259] == js['intersection_W']
    assert [float(summary[f]) for f in ('common_lo_W', 'common_hi_W')] == overlap
    assert summary['matching_474'] == '8' and summary['admitted'] == 'False'
    return overlap


def receipts():
    previous = [index(read(f'tests/{kind}_results.csv'), 'id') for kind in ('ledger', 'lookup')]
    assert list(map(len, previous)) == [98, 85]
    assert all(x['passed'] == 'True' for g in previous for x in g.values())
    baseline = index(read('revision/baseline/ab_regression.csv'), 'id')
    revised = index(read('revision/a_regression.csv'), 'id')
    assert baseline.keys() <= revised.keys() and len(revised) == 86
    failed = {k for k, r in baseline.items() if r['passed'] == 'False'}
    assert len(failed) == 10 and sum(k.startswith('A1_') for k in failed) == 5
    assert {f'A2_finite{k}' for k in ('M0', 'M1', 'M2', 'M2+', 'M3')} <= failed
    for k, x in revised.items():
        assert x['passed'] == 'True', k
        if float(x['tolerance']):
            assert math.isclose(float(x['actual']), float(x['expected']), rel_tol=0, abs_tol=float(x['tolerance'])), k
        else:
            assert x['actual'] == x['expected'], k

    assert sum(r['problem'] == 'True' for r in read('revision/b1_before.csv')) == 4
    b1 = index(read('revision/b1_regression.csv'), 'test')
    assert len(b1) == 62
    for k, r in b1.items():
        assert r['passed'] == 'True' and json.loads(r['actual']) == json.loads(r['expected']), k
    for k, expected in [('B1_10', False), ('B1_14', 110), ('B1_16', False), ('B1_20', [1, 1, 1]),
                        ('B1_31', [1, 1, 1]), ('B1_33', [0, 0, 1]), ('B1_41', [False, False, 0])]:
        assert json.loads(b1[k]['actual']) == expected, k
    effective, = [r for r in read('revision/b1_outcomes.csv') if r['effective'] == 'True']
    assert (effective['record_id'], effective['scope'], effective['state']) == ('IJAVA_0', 'original', 'approved')
    approval = index(read('approval/reviews.csv'), 'review_id')[effective['review_id']]
    assert all(approval[k] == effective[k] for k in ('record_id', 'scope', 'state', 'source_version', 'evidence_sha256'))

    old = index(read('revision/b2_baseline.csv'), 'id')
    b2 = index(read('revision/b2_results.csv'), 'id')
    assert len(b2) == 102 and b2.keys() == old.keys()
    assert sum(r['passed'] == 'False' for r in old.values()) == 66
    ledger_hash = digest('src/ledger4.py')
    for k, r in b2.items():
        assert r['passed'] == 'True' and r['ledger_sha256'] == ledger_hash, k
        assert json.loads(r['actual']) == json.loads(r['expected']), k
        assert all(old[k][field] == r[field] for field in ('inputs', 'expected', 'tolerance')), k
    for path in ('energy_W', 'series_W'):
        key = 'B2_same_socket_alias_' + path
        assert json.loads(old[key]['actual']) == 110 and json.loads(b2[key]['actual']) is None
        assert json.loads(b2['B2_proven_distinct_similar_names_' + path]['actual']) == 110
        assert json.loads(b2['B2_unknown_mapping_' + path]['actual']) is None
    return dict(test_receipts=sum(map(len, previous)), revision_tests={'A': len(revised), 'B1': len(b1), 'B2': len(b2)})


def verify(check_manifest=True):
    if not __debug__:
        raise RuntimeError('Do not disable assertions')
    replay_count = check_files(check_manifest)
    w, p, sheet = original()
    windows = index(read('kestrel/windows.csv'), 'window_id')
    supplement = document('revision/supplement.json')
    return dict(status='PASS', scope='公开派生表交叉复算及原研究与修订测试回执核对，不代表跨机或三态参数通过',
                windows=len(w), pairs=len(p), formal_pairs=0, interface_rows=len(sheet), held_pairs=247,
                public_rebuilt=len(read('reproducibility/public_replay.csv')),
                kit_fields=len(read('revision/crosscheck.csv')),
                identical_replay_files=replay_count, J4_interface_rows=channels(w, p, sheet),
                P90_pair_groups=paired(windows), **calibration(windows, supplement),
                C3_mean_abs_N_minus_G_R_C_W=deployments(supplement['C3']),
                C4_intersection_W=rounding(supplement['C4']), **receipts())


if __name__ == '__main__':
    summary = verify()
    saved = document('reproducibility/public_check.json')
    assert json.dumps(saved, sort_keys=True) == json.dumps(summary, sort_keys=True), 'public_check.json mismatch'
    print(json.dumps(summary, ensure_ascii=False))
