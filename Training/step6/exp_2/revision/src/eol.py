"""T04. Recompute two JSON objects twice before consulting the original JSON.
Use the fixed/ tree extracted by baseline.py and a new destination.
Python 3.12 standard library. Do not run on a writable copy of historical outputs.
"""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from decimal import Decimal, localcontext
from pathlib import Path
import subprocess
import sys

OUTPUTS = ('audit/old_requests.json', 'tests/stability.json')
TABLES = ('audit/old_paths.csv', 'tests/independent_limits.csv',
          'audit/module_points.csv', 'results/stability.csv',
          'results/grid_summary.csv', 'results/pathways.csv')


def require(condition, key):
    if not condition:
        raise ValueError(key)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_file(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(data)


def save_table(root, name, records):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, list(records[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(records)
    write_file(root, name, stream.getvalue().encode('utf-8-sig'))


def legacy(fixed, paths):
    result = {}
    for row in paths:
        src = (fixed / 'history' / row['path']).resolve()
        require(src.is_relative_to(fixed / 'history'), row['path'])
        raw = src.read_bytes()
        require(sha(raw) == row['sha256'], row['path'])
        require(row['name'] not in result, row['name'])
        result[row['name']] = json.loads(raw)
    require(len(result) == len({r['path'] for r in paths}) == 10, 'history inventory')
    return result


def cents(value):
    scaled = Decimal(value) * 100
    require(scaled == int(scaled), value)
    return int(scaled)


def stability(tables):
    # Intersect intervals one option at a time, using exact units of 0.01 W.
    dimensions = ('scale', 'hosts', 'reserve_W', 'count12')
    cuts = {}
    for row in tables['tests/independent_limits.csv']:
        key = tuple(row[k] for k in dimensions) + (row['family'],)
        require(key not in cuts, key)
        if row['status'] == 'OK':
            cuts[key] = (cents(row['cent_low']), cents(row['cent_high']))
            require(cuts[key][0] <= cuts[key][1], key)
        else:
            require(row['status'] in {'EMPTY_INTERSECTION', 'WINDOW_NO_POINT'}, key)
            cuts[key] = None
    require(len(cuts) == 144, 'limits count')
    spec = {r['key']: r for r in tables['audit/module_points.csv']}
    drives = {('K384', 'S38'): 1, ('K768', 'S38'): 1,
              ('K1536', 'S38'): 4, ('K1536', 'S76'): 2,
              ('K1536', 'S15a'): 1, ('K1536', 'S15b'): 1}
    disk = ['idle', 'seq_read', 'seq_write', 'random_read', 'random_write']
    states = {'idle_typical': (disk[:1], ['typical']),
              'disk_typical': (disk, ['typical']),
              'disk_and_nic_stress': (disk, ['typical', 'max'])}
    families = {'HPE': ['HPE'], 'Delta': ['Delta'], 'both': ['HPE', 'Delta']}
    counts = Counter()
    seen, checks = set(), 0
    for row in tables['results/stability.csv']:
        common = tuple(row[k] for k in dimensions)
        key = common + tuple(row[k] for k in ('hardware', 'storage', 'family', 'states'))
        require(key not in seen and int(row['count54']) == 2*int(row['count12']), key)
        seen.add(key)
        hw, unit, family, state = key[4:]
        disk_states, nic_states = states[state]
        intervals = []
        unsupported = 0
        for f in families[family]:
            cut = cuts[common + (f,)]
            for s in disk_states:
                for n in nic_states:
                    demand = drives[hw, unit]*cents(spec[unit][s]) + 2*cents(spec['NIC'][n])
                    if cut is None:
                        unsupported += 1
                    else:
                        intervals.append((cut[0] - demand, cut[1] - demand))
        require(unsupported == int(row['unsupported']), key)
        require(len(intervals) + unsupported == int(row['alternatives']), key)
        expected = [None] * 4
        if unsupported:
            mode = 'UNSUPPORTED_OPTION'
        else:
            low = max(a for a, _ in intervals)
            high = min(b for _, b in intervals)
            mode = 'COMMON' if low <= high else 'NO_COMMON_CENT'
            if mode == 'COMMON':
                expected[:2] = [low, high]
                if high >= 0:
                    expected[2:] = [max(low, 0), high]
                for value, good in ((low - 1, False), (low, True), (high, True), (high + 1, False)):
                    require(all(a <= value <= b for a, b in intervals) == good, (key, value))
                    checks += 1
        columns = ('Y_low_W', 'Y_high_W', 'X_low_bridge0_W', 'X_high_bridge0_W')
        actual = [cents(row[k]) if row[k] else None for k in columns]
        require(expected == actual and row['result'] == mode, key)
        counts[mode] += 1
    require(len(seen) == 3888, 'stability coverage')
    verified = grid_check(tables, cuts)
    return dict(groups=len(seen), independent_grid=verified, statuses=dict(counts),
                adjacent_tests=checks, status='PASS')


def grid_check(tables, cuts):
    scenarios = defaultdict(dict)
    for row in tables['results/pathways.csv']:
        sc = (row['scale'], row['reserve_W'])
        key = row['family'], cents(row['U_W'])
        require(key not in scenarios[sc] and int(row['skipped']) == 0, (sc, key))
        scenarios[sc][key] = Decimal(row['peak_W']) + Decimal(row['reserve_W'])
    seen = set()
    for row in tables['results/grid_summary.csv']:
        scale, hosts, reserve = [row[x] for x in ('scale', 'hosts', 'reserve_W')]
        key = scale, hosts, reserve
        require(key not in seen, key)
        seen.add(key)
        points = scenarios[scale, reserve]
        require(len(points) == int(row['scenarios']) == 18, key)
        count = 0
        for (family, u), peak in points.items():
            cut = cuts[key + ('1', family)]
            allowed = cut is not None and cut[0] <= u <= cut[1]
            require(allowed == (peak * int(hosts) <= 30000), (key, family, u))
            count += int(allowed)
        require(count == int(row['permitted']), key)
        for flag, value in [('min', max(points.values())), ('max', min(points.values()))]:
            margin = 30000 - int(hosts)*value
            require(abs(Decimal(row[flag+'_batch_margin_W']) - margin) < Decimal('1e-19'), key)
            require(int(30000 // value) == int(row[flag+'_jobs']), key)
    require(len(seen) == 36 and len(scenarios) == 12, 'grid coverage')
    return len(seen)


def build(fixed, root):
    # No historical output JSON is opened in the two generation processes.
    tables, sources = {}, []

    def log_source(path):
        raw = (fixed / path).read_bytes()
        sources.append(dict(path=path, bytes=len(raw), sha256=sha(raw)))
        return raw

    for path in TABLES:
        raw = log_source('exp_2/' + path)
        tables[path] = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline='')))
    history = legacy(fixed, tables['audit/old_paths.csv'])
    for row in tables['audit/old_paths.csv']:
        require(sha(log_source('history/' + row['path'])) == row['sha256'], row['path'])
    with localcontext() as ctx:
        ctx.prec = 50
        summary = stability(tables)
    # json.dumps emits LF. Encoding explicitly avoids platform text translation.
    for name, obj in zip(OUTPUTS, (history, summary), strict=True):
        encoded = json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2).encode('utf-8')
        write_file(root, name, encoded)
    save_table(root, 'tests/eol_sources.csv', sources)


def compare(fixed, dest):
    first, second = dest / 'run1', dest / 'run2'
    for folder in (first, second):
        subprocess.run([sys.executable, '-I', '-B', str(Path(__file__).resolve()),
                        '--fixed', str(fixed), '--out', str(folder), '--one'], check=True)
    source_list = 'tests/eol_sources.csv'
    require((first/source_list).read_bytes() == (second/source_list).read_bytes(), 'input changed')
    results = []
    for name in OUTPUTS:
        original = (fixed/'exp_2'/name).read_bytes()
        normalized = original.replace(b'\r\n', b'\n')
        a, b = (p.joinpath(name).read_bytes() for p in (first, second))
        same_json = json.loads(original) == json.loads(a) == json.loads(b)
        require(same_json and normalized == a == b, name)
        require(not a.startswith(b'\xef\xbb\xbf') and b'\r' not in a and not a.endswith(b'\n'), name)
        results.append(dict(path=name, source_sha256=sha(original),
                            normalized_source_sha256=sha(normalized), run1_sha256=sha(a),
                            run2_sha256=sha(b), json_equal=same_json, byte_equal_runs=a == b,
                            byte_equal_raw=a == original, byte_equal_lf=a == normalized,
                            source_bytes=len(original), run_bytes=len(a),
                            source_crlf=original.count(b'\r\n'), run_crlf=a.count(b'\r\n'),
                            run_lf=a.count(b'\n'), final_newline=a.endswith(b'\n'),
                            bom=a.startswith(b'\xef\xbb\xbf')))
    save_table(dest, 'audit/eol.csv', results)
    for name in (*OUTPUTS, source_list):
        write_file(dest, name, (first / name).read_bytes())
    print('EOL_OK 2 fresh processes; 2 rebuilt files; LF bytes, semantics and repeat bytes equal')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixed', required=True, type=Path, help='extracted input with exp_2/ and history/')
    ap.add_argument('--out', required=True, type=Path, help='fresh directory outside inputs and results')
    ap.add_argument('--one', action='store_true', help=argparse.SUPPRESS)
    args = ap.parse_args()
    src, dest = args.fixed.resolve(), args.out.resolve()
    require((src/'history').is_dir() and (src/'exp_2').is_dir(), 'invalid fixed root')
    require(not dest.is_relative_to(src), 'output must be separate from fixed')
    require(not dest.is_relative_to(Path(__file__).resolve().parents[1]), 'choose external output')
    dest.mkdir(exist_ok=False, parents=True)
    (build if args.one else compare)(src, dest)


if __name__ == '__main__':
    main()
