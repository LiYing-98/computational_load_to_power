"""Check the 18 C damage and 5 option CLI negative cases, without candidate imports.

python -I -S -B -X utf8 cli23.py STAGE [--baseline] [--self-test]
The input is an unpacked 1.1.1 stage, or 1.1 with --baseline. Read-only.
Use real runner logs in the original ROOT/... format. Extra tests may have
distinct IDs. This checks archived evidence, not the candidate judge itself.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import sys


FILES = (
    'training.json', 'inference.csv.gz', 'training.csv.gz', 'deployments.json.gz',
    'weather.csv.gz', 'binding.json', 'summary.json', 'segments.csv.gz',
    'binding_ledger.csv', 'input.json', 'selection.json.gz', 'effective.json',
    'blocks/259200.json.gz', 'checkpoints/259200.json', 'static.json', 'seal.json',
    'quarter.csv', 'complete.json',
)
START = '2027-01-01T00:00:00+08:00'
PYTHON = ['python', '-B', '-X', 'utf8']
TEMP = '{core}'


def require(cond, message):
    if not cond:
        raise ValueError(message)


def unique(items):
    out = {}
    for k, v in items:
        require(k not in out, 'duplicate JSON key ' + k)
        out[k] = v
    return out


def parse(data):
    return json.loads(data, object_pairs_hook=unique)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def plan(prefix):
    # Independent of all candidate-side declarations, logs, and acceptance tables.
    def query(out):
        return ['query', '--config', 'C', '--out', out, '--start', START]
    result = {}
    for n, name in enumerate(FILES):
        why = 'integrity ' + name
        if name == 'input.json':
            why = 'missing or foreign input.json'
        if name == 'complete.json':
            why = 'no final receipt'
        result['query_cli_' + str(n)] = ('R5.03', query(TEMP + '/bad' + str(n)), 1, why)
    good = query(prefix + '/results/C/compat750')
    sim = ['simulate', '--config', 'C', '--out', TEMP + '/err', '--hours']
    opts = [
        (good + ['--seconds', '0'], 1, 'seconds: positive integer'),
        (good + ['--run', 'high'], 1, 'requested run mismatch'),
        (['resolve', '--config', 'C', '--hours', '1'], 2, 'unrecognized arguments'),
        (sim + ['0'], 1, 'hours: positive integer'),
        (sim + ['1', '--hours', '2'], 2, 'duplicate flag'),
    ]
    for n, spec in enumerate(opts):
        result['option_cli_' + str(n)] = ('R3.03', *spec)
    return result


def read_stage(stage, cases):
    def read(rel):
        path = stage / rel
        require(path.resolve().is_relative_to(stage), rel + ' outside stage')
        return parse(path.read_bytes())
    logs = {key: read('logs/' + key + '.json') for key in ['damage', *cases]}
    hashes = {s: digest(stage / s) for s in ['run.py', 'tests/damage.py']}
    for name in FILES:
        if name not in ('input.json', 'complete.json'):
            hashes[name] = digest(stage / 'results/C/compat750' / name)
    return dict(logs=logs, rows=read('audit/core/trace_cases.json'), hashes=hashes)


def check_error(key, msg, subcmd, rc, why, hashes):
    if rc == 2:
        lines = msg.strip().splitlines()
        expected = why + (': --hours 1' if key == 'option_cli_2' else '')
        require(lines and lines[-1] == 'run.py: error: ' + expected and
                lines[0].startswith('usage: run.py ') and 'Traceback' not in msg,
                key + ' wrong argument parser error')
        return
    parsed = parse(msg)
    require(isinstance(parsed, dict) and parsed.get('status') == 'FAIL' and
            parsed.get('command') == subcmd and parsed.get('config') == 'C' and
            parsed.get('error') == 'ValueError', key + ' wrong error context')
    reason = parsed.get('reason')
    if why.startswith('integrity '):
        name = why.removeprefix('integrity ')
        e = hashes[name]
        match = re.fullmatch(re.escape(why + ' expected ' + e + ' found ') + '([0-9a-f]{64})', reason)
        require(match and match[1] != e, key + ' wrong file or digest diagnostic')
    else:
        valid = [why, why + ' or omitted'] if key == 'option_cli_3' else [why]
        require(reason in valid, key + ' wrong error reason')


def check(prefix, cases, data):
    logs, hashes = data['logs'], data['hashes']
    rows = {}
    for row in data['rows']:
        key = row['id']
        require(isinstance(key, str) and key and key not in rows, 'missing/duplicate case ID ' + str(key))
        rows[key] = row
    require(not cases.keys() - rows.keys(), 'missing IDs ' + str(sorted(cases.keys() - rows.keys())))

    def process(key, script, rc):
        d = logs[key]
        require(d['script_sha256'] == hashes[script] and d['cwd'] == prefix, key + ' script digest/cwd')
        require(type(d['exit']) is int and d['exit'] == rc and type(d['pid']) is int and d['pid'] > 0,
                key + ' PID or exit')
        a = d['command']
        require(isinstance(a, list) and all(type(v) is str for v in a) and
                a[:5] == PYTHON + [prefix + '/' + script], key + ' command or script')
        require(type(d['start_ns']) is int and type(d['end_ns']) is int and
                0 < d['start_ns'] < d['end_ns'], key + ' process times')
        return d, a[5:]

    parent, pargs = process('damage', 'tests/damage.py', 0)
    require(pargs == ['resume', 'trace'], 'damage parent args')
    # Allow a generated timestamp only, bound to the parent invocation and shared
    # across all affected commands. No other path or flag is inferred from logs.
    stamps = set()
    for key, (criterion, expected, code, why) in cases.items():
        row = rows[key]
        d, argv = process(key, 'run.py', code)
        require(parent['start_ns'] <= d['start_ns'] < d['end_ns'] <= parent['end_ns'] and
                d['pid'] != parent['pid'] and d['version'] == parent['version'], key + ' parent identity')
        require(len(argv) == len(expected), key + ' argument count')
        for ix, (got, want) in enumerate(zip(argv, expected, strict=True)):
            where = f'{key} argv[{ix}] expected {want!r}, found {got!r}'
            if want.startswith(TEMP):
                pattern = re.escape(prefix + '/local/core_') + '([1-9][0-9]*)' + re.escape(want[len(TEMP):])
                found = re.fullmatch(pattern, got)
                require(found and parent['start_ns'] <= int(found[1]) <= d['start_ns'], where)
                stamps.add(found[1])
                require(len(stamps) == 1, key + ' mixed temporary run directories')
            else:
                require(got == want, where)
        require(row['criterion'] == criterion and row['status'] == 'PASS' and row['negative'] is True and
                row['expected'] == why and type(row['exit']) is int and row['exit'] == code,
                key + ' criterion, expected, status or exit')
        require(row['actual'] == d['stderr'] and d['stdout'] == '', key + ' streams or linked receipt')
        check_error(key, d['stderr'], expected[0], code, why, hashes)


def self_test(prefix, cases, data):
    rejected = []
    for test in ['legal_seconds', 'wrong_config', 'swap_args', 'drop_duplicate', 'wrong_cwd',
                 'wrong_script', 'other_version', 'wrong_out', 'temp_suffix', 'cross_run',
                 'bool_exit', 'other_reason', 'missing_case', 'duplicate_case']:
        x = copy.deepcopy(data)
        logs, rows = x['logs'], x['rows']
        log = logs['option_cli_0']
        a = log['command']
        if test == 'legal_seconds': a[-1] = '1'
        if test == 'wrong_config': a[7] = 'D'
        if test == 'swap_args': a[6:10] = a[8:10] + a[6:8]
        if test == 'drop_duplicate': del logs['option_cli_4']['command'][-2:]
        if test == 'wrong_cwd': log['cwd'] += '/other'
        if test == 'wrong_script': a[4] = prefix + '/other.py'
        if test == 'other_version': log['script_sha256'] = 'invalid'
        if test == 'wrong_out': a[9] = prefix + '/results/C/rated'
        if test == 'temp_suffix': logs['query_cli_1']['command'][9] = logs['query_cli_0']['command'][9]
        if test == 'cross_run':
            t = logs['query_cli_8']['command']
            t[9] = re.sub('core_([0-9]+)', lambda m: 'core_' + str(int(m[1]) + 1), t[9])
        if test == 'bool_exit': log['exit'] = True
        if test == 'other_reason':
            log['stderr'] = logs['option_cli_1']['stderr']
            next(r for r in rows if r['id'] == 'option_cli_0')['actual'] = log['stderr']
        if test == 'missing_case': x['rows'] = [v for v in rows if v['id'] != 'query_cli_17']
        if test == 'duplicate_case': rows.append(next(v for v in rows if v['id'] == 'option_cli_4'))
        try:
            check(prefix, cases, x)
        except ValueError:
            rejected.append(test)
        else:
            raise ValueError('unexpected acceptance of ' + test)
    return rejected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', type=Path)
    p.add_argument('--baseline', action='store_true', help='check legacy 1.1 evidence')
    p.add_argument('--self-test', action='store_true', help='add read-only in-memory reader mutations')
    opt = p.parse_args()
    tag = 'revision_1_1' if opt.baseline else 'revision_1_1_1'
    prefix = 'ROOT/JointPower/step2/' + tag
    cases = plan(prefix)
    data = read_stage(opt.stage.resolve(), cases)
    check(prefix, cases, data)
    result = dict(status='PASS', version=tag, scope='archived CLI observations only',
                  cases=len(cases), run_py=data['hashes']['run.py'], id_list=list(cases))
    if opt.self_test:
        result['reader_self_test_only'] = self_test(prefix, cases, data)
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, IndexError) as e:
        print(json.dumps(dict(status='FAIL', reason=str(e))), file=sys.stderr)
        sys.exit(1)
