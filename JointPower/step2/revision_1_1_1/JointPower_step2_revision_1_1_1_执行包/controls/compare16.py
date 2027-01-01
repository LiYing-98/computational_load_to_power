"""Read-only regression on the fixed 9282fc5 16-track export (CPython 3.12).
python -I -S -B -X utf8 compare16.py --base OLD --candidate NEW [--one C/compat750]
python -I -S -B -X utf8 compare16.py --base OLD --self-test
OLD and NEW are stage directories containing results/, not results/ themselves.
Checks public physical readings, not prediction calls, checkpoint internals, or provenance.
"""
import argparse, csv, gzip, hashlib, json, math, sys, tempfile, shutil
from decimal import Decimal
from itertools import zip_longest
from pathlib import Path

BASE_SHA = 'ebb00daebd29ebd8e1ff056b89b221b8f5b4bbfb1c70a96589d55fb47ac51e3e'
TRACKS = [f'{c}/{r}' for c in 'ABCD' for r in (
    ['compat750', 'compat750_resume', 'stress_low750', 'stress_high750', 'rated', 'rated_resume']
    if c in 'AB' else ['compat750', 'rated'])]
RATIOS = {'pue', 'load_factor', 'entry_fraction'}
TEXT = {'start', 'end', 'reason', 'missing'}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def unique(pairs):
    vals = dict(pairs)
    need(len(vals) == len(pairs), 'duplicate JSON field')
    return vals


def bad_number(x):
    raise ValueError('nonfinite JSON number ' + str(x))


def real(x):
    y = float(x)
    return y if math.isfinite(y) else bad_number(x)


def load(p):
    return json.loads(p.read_bytes(), object_pairs_hook=unique, parse_constant=bad_number, parse_float=real)


def checked_rows(p):
    with p.open('r', encoding='utf-8-sig', newline='') as f:
        it = csv.reader(f)
        header = next(it, [])
        need(header and all(header) and len(header) == len(set(header)), f'bad header {p}')
        yield header
        for row in it:
            need(len(row) == len(header), f'row width {p} line {it.line_num}')
            yield row


def compare(a, b, name, fields, nrows):
    # Resolve fields by header, independently for each file. Source determines types.
    need(not a.samefile(b), f'same input {b}')
    summary = name == 'summary.json'
    if summary:
        left, right = load(a), load(b)
        need(type(left) is dict and type(right) is dict, 'summary JSON object required')
        keys = sorted(fields)
        need(fields <= left.keys() and fields <= right.keys(), 'missing summary field(s): ' +
             str(sorted(fields - (left.keys() & right.keys()))))
        source, target = [[x[k] for k in keys] for x in (left, right)]
        rows = [(source, target)]
        columns = list(enumerate(keys))
    else:
        aa, bb = checked_rows(a), checked_rows(b)
        ha, hb = next(aa), next(bb)
        need(fields <= set(ha) and fields <= set(hb), 'missing CSV field(s): ' +
             str(sorted(fields - (set(ha) & set(hb)))))
        rows = zip_longest(aa, bb)
        columns = [(ha.index(k), k) for k in sorted(fields)]
        pos = {k: hb.index(k) for k in fields}

    n = 0
    largest = {}
    for x, y in rows:
        n += 1
        need(x is not None and y is not None, f'row count differs at record {n}')
        if not summary and ha == hb and x == y:
            continue  # Already identical to the pinned, validated baseline row.
        for idx, k in columns:
            raw, got = x[idx], y[idx if summary else pos[k]]
            try:
                if (summary and type(raw) not in (int, float)) or k in TEXT:
                    if type(got) is type(raw) and raw == got:
                        continue
                    raise ValueError('exact value required')
                if summary and type(got) not in (int, float):
                    raise ValueError('JSON number required')
                u, v = float(raw), float(got)
                if not (math.isfinite(u) and math.isfinite(v)):
                    raise ValueError('nonfinite')
                if k.endswith('_s') or k in ('switches', 'hours', 'quarters', 'limit_W') or k.endswith('_ties'):
                    # In these complete baselines all second counters are integral.
                    if not u.is_integer() or u != v or (raw != got and Decimal(str(raw)) != Decimal(str(got))):
                        raise ValueError('exact count or limit required')
                    continue
                if u == v:
                    continue
                category = 'ratio' if k in RATIOS else ('kWh' if k.endswith('_kWh') else 'kW')
                rel, abs_ = (1e-10, 1e-10) if k in RATIOS else (1e-9, 1e-6)
                if not math.isclose(u, v, rel_tol=rel, abs_tol=abs_):
                    raise ValueError('out of tolerance')
                if abs(u-v) > largest.get(category, {}).get('abs', 0):
                    largest[category] = dict(abs=abs(u-v), field=k, record=n, expected=u, actual=v)
            except (TypeError, ValueError, OverflowError) as ex:
                start = left['start'] if summary else x[ha.index('start')]
                raise ValueError(f'record={n} time={start} field={k} expected={raw!r} actual={got!r}: {ex}') from ex
    need(n == nrows, f'rows={n}, expected {nrows}')
    return dict(rows=n, fields=len(fields), max_nonzero_abs=largest)


NAMES = ('summary.json', 'quarter.csv', 'hour.csv', 'day.csv', 'month.csv', 'segments.csv.gz')


def compare_segments(a, b, nrows):
    """Fixed event lines, including thermal receipts. Ignore compression, BOM and CRLF vs LF."""
    need(not a.samefile(b), f'same input {b}')
    n = 0
    with gzip.open(a, 'rb') as left, gzip.open(b, 'rb') as right:
        for n, (x, y) in enumerate(zip_longest(left, right)):
            need(x is not None and y is not None, f'event line count differs at record {n}')
            if n == 0:
                x, y = (t.removeprefix(b'\xef\xbb\xbf') for t in (x, y))
            if x == y or x.removesuffix(b'\n').removesuffix(b'\r') == y.removesuffix(b'\n').removesuffix(b'\r'):
                continue
            col = next((i for i, (c, d) in enumerate(zip(x, y)) if c != d), min(len(x), len(y)))
            raise ValueError(f'event changed record={n} first_byte={col+1} start={x[:25]!r}')
    need(n == nrows, f'events={n}, expected {nrows}')
    return dict(rows=n, comparison='exact uncompressed event lines except BOM and LF/CRLF')


def base_info(old):
    mf = old/'manifest.json'
    need(digest(mf) == BASE_SHA, 'expected unmodified revision_1_1 manifest.json from 9282fc5')
    refs = load(mf)['files']
    key = 'reports/tracks.csv'
    need(digest(old/key) == refs[key]['sha256'], 'base track index changed')
    with (old/key).open(encoding='utf-8-sig', newline='') as f:
        size = {r['track']: int(r['events']) for r in csv.DictReader(f)}
    need(set(size) == set(TRACKS) and sum(size.values()) == 777246, 'base event index')
    return refs, size


def check(old, new, info, one=None):
    need(not old.samefile(new), 'base and candidate must be different directories')
    refs, size = info
    report = []
    for track in [one] if one else TRACKS:
        ref = old/'results'/track
        current = new/'results'/track
        paired = new/'results'/track.removesuffix('_resume') if track.endswith('_resume') else None
        result = dict(track=track, baseline={}, recovery={})
        for name in NAMES:
            try:
                reffile = ref/name
                need(digest(reffile) == refs[f'results/{track}/{name}']['sha256'], 'base file digest differs')
                if name == 'summary.json':
                    summary = load(reffile)
                    fields = set(summary) - {'run_id', 'run'}
                    nrows = 1
                elif name.endswith('.csv'):
                    fields = set(next(checked_rows(reffile)))
                    nrows = {'quarter.csv':summary['quarters'], 'hour.csv':summary['hours'],
                             'day.csv':summary['hours']//24, 'month.csv':12 if track[0] in 'AB' else 1}[name]
                for label, folder in [('baseline', ref), ('recovery', paired)]:
                    if folder is None:
                        continue
                    x, y = folder/name, current/name
                    if name == 'segments.csv.gz':
                        result[label][name] = compare_segments(x, y, size[track])
                    else:
                        result[label][name] = compare(x, y, name, fields, nrows)
            except Exception as ex:
                raise ValueError(f'{track}/{name}: {ex}') from ex
        report.append(result)
    totals = {name:sum(t['baseline'][name]['rows'] for t in report) for name in NAMES}
    return dict(status='PASS', mode='single' if one else 'full', scope='physical export only',
                base_manifest_sha256=BASE_SHA, tracks=len(report), restart_pairs=sum(bool(t['recovery']) for t in report),
                totals=totals, comparisons=report)


def selftest(old, info):
    """Exercise a genuine C export in a temporary directory. No writes to either stage."""
    one = 'C/compat750'
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        folder = root/'results'/one
        folder.mkdir(parents=True)
        for name in NAMES:
            shutil.copyfile(old/'results'/one/name, folder/name)
        def run():
            return check(old, root, info, one)
        run()
        seg = folder/'segments.csv.gz'
        raw = gzip.decompress(seg.read_bytes())
        seg.write_bytes(gzip.compress(raw.replace(b'\r\n', b'\n'), compresslevel=1, mtime=1))
        run()
        rejected = []
        def fault(key, path, content, reason):
            p = folder/path
            backup = p.read_bytes()
            try:
                if content is None:
                    p.unlink()
                else:
                    p.write_bytes(content)
                run()
            except ValueError as ex:
                need(path in str(ex) and reason in str(ex), f'unexpected rejection of {key}: {ex}')
                rejected.append(key)
            else:
                raise ValueError('accepted invalid ' + key)
            finally:
                p.write_bytes(backup)
        for k, v in [('energy_complete', 1), ('limit_origin', 'omitted'), ('center_kWh', 0), ('pue', 1.9)]:
            z = load(folder/'summary.json')
            z[k] = v
            fault(k, 'summary.json', json.dumps(z).encode(), 'field='+k)
        fault('event', 'segments.csv.gz', gzip.compress(raw.replace(b'2027-', b'2028-', 1)), 'event changed')
        for name in ('quarter.csv','day.csv','month.csv'):
            data = (folder/name).read_bytes().splitlines(keepends=True)
            fault('omit_row_'+name, name, b''.join(data[:-1]), 'row count differs')
        fault('missing_hour', 'hour.csv', None, 'hour.csv')
        run()
    return dict(status='PASS', mode='selftest_only', control=one, rejected=rejected,
                note='Temporary C comparisons only. No candidate assessed.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', type=Path, required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--candidate', type=Path)
    g.add_argument('--self-test', action='store_true')
    p.add_argument('--one', choices=TRACKS)
    args = p.parse_args()
    if args.self_test and args.one:
        p.error('--one is for --candidate only')
    old = args.base.resolve()
    info = base_info(old)
    result = selftest(old, info) if args.self_test else check(old, args.candidate.resolve(), info, args.one)
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    try:
        main()
    except Exception as err:
        print(json.dumps(dict(status='FAIL', reason=str(err)), ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
