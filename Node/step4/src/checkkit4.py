"""Run the external, fingerprinted review kit and compare C1–C4 independently."""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from common4 import R, out, save


SECTIONS = ('C1', 'C2', 'C3', 'C4')
TOLERANCE = Decimal('0.000001')
MISSING = object()


def unique(items):
    result = dict(items)
    if len(items) != len(result):
        raise ValueError('JSON 含重复键')
    return result


def reject_nonfinite(_):
    raise ValueError('JSON 含非有限数值')


def parse(raw):
    return json.loads(raw, parse_float=Decimal, object_pairs_hook=unique,
                      parse_constant=reject_nonfinite)


def leaves(obj, key=()):
    if isinstance(obj, dict) and obj:
        for k, v in obj.items():
            yield from leaves(v, key + (k,))
    elif isinstance(obj, list) and obj:
        for i, v in enumerate(obj):
            yield from leaves(v, key + (i,))
    else:
        yield key, obj


def show(value):
    return '<missing>' if value is MISSING else str(value)


def compare(local, external):
    """Keep array positions and object keys distinct. Counts must be exact."""
    if not isinstance(local, dict) or not isinstance(external, dict):
        raise ValueError('输入须为 JSON 对象')
    a = dict(leaves(local))
    b = dict(leaves({k: external[k] for k in SECTIONS if k in external}))
    for path in sorted(set(a) | set(b), key=str):
        v, w = a.get(path, MISSING), b.get(path, MISSING)
        field = ''.join(f'[{k}]' if type(k) is int else '/' + k for k in path)
        ok = v is not MISSING and w is not MISSING and type(v) is type(w) and v == w
        rule, threshold, delta, unit = 'exact', 0, '', ''
        if type(w) in (int, Decimal):
            exact = path[-1] in ('n', 'rate') or 'over_W' in path
            if exact:
                unit = 'req/s' if path[-1] == 'rate' else 'windows'
            else:
                unit = 's' if path[-1] in ('covered_s', 'elapsed_s') else 'W'
                rule, threshold = 'abs', TOLERANCE
            if type(v) in (int, Decimal):
                delta = abs(Decimal(v)-Decimal(w))
                if not exact:
                    ok = delta <= threshold
        yield dict(section=path[0] if path else '', field=field, local_value=show(v),
                   kit_value=show(w), unit=unit, rule=rule, abs_diff=delta,
                   tolerance=threshold, passed=ok)


def main():
    if not __debug__ or sys.flags.optimize:
        raise ValueError('禁止使用 -O、-OO 或 PYTHONOPTIMIZE')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', type=Path, required=True, help='执行包解压目录，位于仓库外')
    kit = parser.parse_args().kit.resolve()
    verifier = kit / 'verify_step4.py'
    version = parse((R / 'revision/baseline/version.json').read_bytes())
    digest = hashlib.sha256(verifier.read_bytes()).hexdigest()
    if digest != version['kit'][verifier.name]:
        raise ValueError('外部核验程序指纹与取证版本不符，未执行')
    # Isolate imports and ignore Python environment flags. Never store machine
    # paths, subprocess arguments, or raw tracebacks in the public receipts.
    proc = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', verifier.name,
                           '--step4', str(R), '--strict'], cwd=kit, capture_output=True,
                          check=False, timeout=180)
    if proc.returncode not in (0, 1) or not proc.stdout:
        raise ValueError(f'外部核验执行异常，退出码 {proc.returncode}')
    raw = proc.stdout.decode('utf-8-sig').replace('\r\n', '\n')
    external = parse(raw)
    save('revision/kit_strict.json', raw)
    local = parse((R / 'revision/supplement.json').read_bytes())
    checks = list(compare(local, external))
    out('revision/crosscheck.csv', checks)
    counts = Counter(row['section'] for row in checks)
    failed = [r for r in checks if not r['passed']]
    maximum = max((r['abs_diff'] for r in checks if r['abs_diff'] != ''), default=0)
    print(json.dumps(dict(kit_exit=proc.returncode, kit_status=external.get('status'),
                          sections=counts, checked=len(checks), failed=len(failed),
                          max_abs_diff=float(maximum), verifier_sha256=digest), ensure_ascii=False))
    if (proc.returncode or external.get('status') != 'CHECKED_SUBSET_OK'
            or external.get('discrepancies') != [] or set(local) != set(SECTIONS)
            or set(counts) != set(SECTIONS) or failed):
        return 1
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, TypeError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
        msg = str(exc) if type(exc) is ValueError else type(exc).__name__
        print('外部核验未完成，请复核执行包、基线指纹与输入。' + msg, file=sys.stderr)
        sys.exit(2)
