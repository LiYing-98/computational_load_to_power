"""Read-only regression on the fixed ff4f08b 16-track export (CPython 3.12).
python -I -S -B -X utf8 compare_physical.py --base OLD --candidate NEW [--one C/compat750]
OLD and NEW are stage directories containing results/, not results/ themselves.
Checks public physical readings, not prediction calls, checkpoint internals, or provenance.
"""
import argparse, csv, hashlib, json, math, sys
from decimal import Decimal
from itertools import zip_longest
from pathlib import Path

BASE_SHA = '8053c2ef047776bc61c1c461de5cdc40bccb8c359606bd28d7a2d225d4a39b2b'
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


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--candidate', type=Path, required=True)
    p.add_argument('--one', choices=TRACKS)
    args = p.parse_args()
    old, new = args.base.resolve(), args.candidate.resolve()
    need(not old.samefile(new), 'base and candidate must be different directories')
    mf = old/'manifest.json'
    need(digest(mf) == BASE_SHA, 'base manifest must be the original ff4f08b manifest.json')
    refs = load(mf)['files']
    report = []
    for track in [args.one] if args.one else TRACKS:
        ref = old/'results'/track
        current = new/'results'/track
        paired = new/'results'/track.removesuffix('_resume') if track.endswith('_resume') else None
        result = dict(track=track, baseline={}, recovery={})
        for name in ('summary.json', 'quarter.csv', 'hour.csv'):
            try:
                reffile = ref/name
                if digest(reffile) != refs[f'results/{track}/{name}']['sha256']:
                    raise ValueError('base file digest differs')
                if name == 'summary.json':
                    summary = load(reffile)
                    fields = set(summary) - {'run_id', 'run'}
                    nrows = 1
                else:
                    fields = set(next(checked_rows(reffile)))
                    nrows = summary['quarters' if name == 'quarter.csv' else 'hours']
                result['baseline'][name] = compare(reffile, current/name, name, fields, nrows)
                if paired:
                    result['recovery'][name] = compare(paired/name, current/name, name, fields, nrows)
            except Exception as ex:
                raise ValueError(f'{track}/{name}: {ex}') from ex
        report.append(result)
    print(json.dumps(dict(status='PASS', mode='single' if args.one else 'full',
                          scope='physical export only', comparisons=report), allow_nan=False))


if __name__ == '__main__':
    try:
        main()
    except Exception as err:
        print(json.dumps(dict(status='FAIL', reason=str(err)), ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
