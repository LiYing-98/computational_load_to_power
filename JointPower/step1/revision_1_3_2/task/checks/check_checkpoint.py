"""D02 checkpoint acceptance. Supply --repo, --revision 1.3.1 or 1.3.2, --out NEW.json.

Run once per interpreter. Use the repository's trusted Python 3.12 environment.
No reference outputs or target internals are read. A baseline gap is diagnostic
only. Structural errors, unrelated exceptions and wrong rejections are failures.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timedelta
from hashlib import sha256
from importlib import import_module
import json
import math
from pathlib import Path
import re
import sys

SEED = 'JointPower/step1/revision_1_3_1/boundary/inputs/D02_full.json'
CANONICAL = '7bf3cbabf1418affaff0d710a4cc7d109828c67a1730e9d36b8d1ede6771eef9'
POINTS = (1, 100, 316, 317, 318, 899)
DIRECT = dict(cpu_policy='direct', Cp_W=500, basis='second assignment change')
KEYS = ('summary', 'hour', 'quarter', 'training_stats', 'checkpoint')


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def canonical(data):
    return json.dumps(data, allow_nan=False, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def digest(data):
    return sha256(canonical(data).encode('utf-8')).hexdigest()


def energy(result):
    v = result['summary']['center_kWh']
    require(type(v) in (int, float) and math.isfinite(v) and v > 0, 'Missing or invalid center_kWh')
    return v


def edit(z, row, **changes):
    y = deepcopy(z)
    y['schedule']['jobs'][row].update(changes)
    return y


def rejection(message, kind):
    s = message.casefold()
    checks = {'checkpoint': any(p in s for p in ('checkpoint', '断点', '续算', '恢复'))}
    if kind == 'weather':
        checks.update(weather=any(p in s for p in ('weather', '天气', '气象', '温度')),
                      begin='10:02:30' in s, end='10:02:31' in s)
    else:
        checks.update(job='moving' in s)
        if kind == 'promise':
            checks.update(promise=any(p in s for p in (
                'commit', 'promis', 'policy', 'policies', 'cp_w', '承诺', '已约定', '策略', '承约')),
                effective='10:05:17' in s or bool(re.search(r'(?<!\d)317(?!\d)', s)))
        else:
            checks.update(identity=any(p in s for p in (
                'identity', 'jobs/', 'policy', 'cp_w', 'commit', 'history', '作业', '策略', '承诺', '历史')),
                effective=('10:00:00' if kind == 'past' else '10:05:17') in s)
    return checks


def suite(api, seed):
    rows = []
    start = datetime.fromisoformat(seed['schedule']['start'])

    def at(sec):
        return (start + timedelta(seconds=sec)).isoformat(timespec='seconds')

    def request(*cuts):
        x = deepcopy(seed)
        x['schedule']['cuts'] = sorted({at(317), *(at(k) for k in cuts)})
        return x

    def window(x, a, b):
        y = deepcopy(x)
        y['schedule'].update(start=at(a), end=at(b))
        return y

    def full(x, expected):
        r = api.simulate_period(**deepcopy(x))
        require(math.isclose(energy(r), expected, abs_tol=1e-6, rel_tol=1e-9), 'D02 full energy mismatch')
        require(r['summary']['duration_s'] == 900 and r['summary']['coverage'] == 1, 'Incomplete D02')
        require(r['checkpoint'] is not None and r['segments'] and r['quarter'] and r['hour'], 'Missing result')
        return r

    def prefix(x, sec):
        head = api.simulate_period(**window(x, 0, sec))
        require(head['summary']['duration_s'] == sec and head['segments'], 'Bad prefix')
        require(head['checkpoint']['time'] == at(sec), 'Bad checkpoint time')
        return head

    def resume(head, tail):
        state = json.loads(canonical(head['checkpoint']))
        return api.resume_simulation(state, **deepcopy(tail))

    def positive(key, sec, head, tail, ref):
        got = resume(head, tail)
        tests = {k: canonical(got[k]) == canonical(ref[k]) for k in KEYS}
        tests.update(previous=got['previous_segments'] == len(head['segments']),
                     segments=canonical(head['segments'] + got['segments']) == canonical(ref['segments']))
        rows.append(dict(id=key, cut_s=sec, expected='resume', observed='resume',
                         request=digest(tail), checkpoint=digest(head['checkpoint']),
                         full_kWh=energy(ref), resumed_kWh=energy(got), checks=tests, met=all(tests.values())))

    def negative(key, sec, head, altered, kind, expected):
        # First show that the changed request is valid when calculated from scratch.
        ref = full(altered, expected)
        tail = window(altered, sec, 900)
        row = dict(id=key, cut_s=sec, expected='reject_' + kind, request=digest(tail),
                   checkpoint=digest(head['checkpoint']), revised_full_kWh=energy(ref))
        try:
            got = resume(head, tail)
        except ValueError as exc:
            tests = rejection(str(exc), kind)
            row.update(observed='reject', reason=str(exc), checks=tests, met=all(tests.values()))
        else:
            row.update(observed='resume', resumed_kWh=energy(got), met=False,
                       same_energy_as_revised_full=math.isclose(energy(got), energy(ref), abs_tol=1e-6))
        rows.append(row)

    # The initial request always contains BOTH assignment rows of job moving.
    for sec in POINTS:
        x = request(sec)
        head = prefix(x, sec)
        positive(f'normal_{sec}', sec, head, window(x, sec, 900), full(x, 1.396544680))
        negative(f'change_second_{sec}', sec, head, edit(x, 1, **DIRECT),
                 'promise' if sec < 317 else 'active_or_history', 1.448688463)
        if sec == 317:
            negative('change_first_317', sec, head, edit(x, 0, **DIRECT), 'past', 1.424897303)
            future = deepcopy(x)
            w, = future['weather']
            future['weather'] = [dict(w, end=at(sec)), dict(w, start=at(sec), T_out_C=32)]
            positive('weather_after_317', sec, head, window(future, sec, 900), full(future, 1.427643535))
            past = deepcopy(x)
            past['weather'] = [dict(w, end=at(150)), dict(w, start=at(150), end=at(151), T_out_C=32),
                               dict(w, start=at(151))]
            negative('weather_150_151', sec, head, past, 'weather', energy(api.simulate_period(**deepcopy(past))))

    # A future, already committed direct policy must retain its value and evidence.
    x = edit(request(100), 1, **DIRECT)
    head = prefix(x, 100)
    tail = window(x, 100, 900)
    tail['schedule']['jobs'].reverse()
    positive('reverse_rows_100', 100, head, tail, full(x, 1.448688463))
    negative('change_source_only_100', 100, head, edit(x, 1, basis='different basis'), 'promise', 1.448688463)
    changed = edit(x, 1, Cp_W=450)
    control = energy(api.simulate_period(**deepcopy(changed)))
    require(control < 1.44868, 'Direct 450 W failed to change energy')
    negative('change_watts_only_100', 100, head, changed, 'promise', control)

    cuts = [7, 54, 55, 175, 315, 316, 317, 318, 400, 746, 891, 892, 893]
    x = request(*cuts)
    ref = full(x, 1.396544680)
    all_segments, previous, prior = [], [], None
    for a, b in zip([0]+cuts, cuts+[900], strict=True):
        part = window(x, a, b)
        prior = api.simulate_period(**part) if prior is None else resume(prior, part)
        previous.append(prior['previous_segments'] == len(all_segments))
        all_segments.extend(prior['segments'])
    checks = {k: canonical(prior[k]) == canonical(ref[k]) for k in KEYS}
    checks.update(segments=canonical(all_segments) == canonical(ref['segments']), previous=all(previous))
    rows.append(dict(id='chain_14', cuts_s=cuts, expected='resume', observed='resume', request=digest(x),
                     full_kWh=energy(ref), resumed_kWh=energy(prior), checks=checks, met=all(checks.values())))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', required=True, type=Path)
    p.add_argument('--revision', required=True, choices=['1.3.1', '1.3.2'])
    p.add_argument('--out', required=True, type=Path)
    args = p.parse_args()
    repo = args.repo.resolve(strict=True)
    if args.out.exists():
        p.error('Choose a new output path')
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(repo))
    module = 'JointPower.step1.revision_' + args.revision.replace('.', '_') + '.src.backend'
    target = repo.joinpath(*module.split('.')).with_suffix('.py')
    seed = json.loads((repo/SEED).read_text(encoding='utf-8-sig'))
    require(digest(seed) == CANONICAL, 'D02 original input mismatch')
    api = import_module(module)
    require(Path(api.__file__).resolve() == target.resolve(strict=True), 'Unexpected backend')
    rows = suite(api, seed)
    failed = [row['id'] for row in rows if not row['met']]
    report = dict(revision=args.revision, module=module, input=SEED, canonical_sha256=CANONICAL,
                  backend_sha256=sha256(target.read_bytes()).hexdigest(), tested=len(rows),
                  passed=len(rows)-len(failed), failed_ids=failed, rows=rows)
    report['pass'] = len(rows) == 19 and len({r['id'] for r in rows}) == 19 and not failed
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write('\n')
    print(json.dumps({k: v for k,v in report.items() if k != 'rows'}))
    return 0 if report['pass'] or args.revision == '1.3.1' else 1


if __name__ == '__main__':
    raise SystemExit(main())
