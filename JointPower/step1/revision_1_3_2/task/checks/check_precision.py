"""Standalone resolver probes. Inputs stay pinned to JointPower 1.3.1 for both runs.
Tests only static feature eligibility, never infers weight readiness or prediction accuracy.
"""
import argparse
from copy import deepcopy
import hashlib
import importlib
import json
from pathlib import Path
import re
import sys

PREC = 'x_model_benchmark_weight_precision'
BITS = 'x_p5_precision_bits'
SIZE = 'x_model_benchmark_total_params_billions'
BYTES = 'x_p5_weight_bytes_total'
PEAK = 'x_hardware_precision_matched_peak_compute_tflops'
P90 = 'x_workload_benchmark_input_tokens_p90'
LOW = ['L0+B0', 'L0+B1']


def probes(sources):
    def read(name, l='L0', b='B1'):
        value = json.loads((sources / (name + '.json')).read_bytes())
        return dict(value, L=l, B=b)

    def base(p, bits=None, **updates):
        value = read('base_L0')
        value['features'].update({PREC: p, SIZE: 125, **updates})
        if bits is not None:
            value['features'][BITS] = bits
        return value

    def accept(bits, peak):
        return dict(available=True, pairs=LOW, prompts=[], bits=bits,
                    total_bytes=125_000_000_000 * bits // 8, peak=peak)

    for n in (16, 8, 4):
        yield 'fp32_wrong_' + str(n), base('fp32', n), {'reject': 'precision_bits'}
    yield 'fp32_missing_peak', base('fp32', 32), dict(
        available=False, pairs=[], prompts=[PEAK], missing=[PEAK],
        units=['TFLOP/s/GPU'], bits=32, total_bytes=500_000_000_000, absent_peak=True)
    # 77.5 is the synthetic positive control in the base suite, not a B200 specification.
    for label, peak in [('null', None), ('value', 77.5), ('zero', 0), ('bool', True)]:
        expect = {'reject': 'peak'} if label in ('zero', 'bool') else accept(32, peak)
        yield 'fp32_peak_' + label, base('fp32', 32, **{PEAK: peak}), expect
    for p, bits, wrong, peak in [('bfloat16', 16, 8, 2250), ('fp8', 8, 16, 4500),
                                 ('mxfp4', 4, 8, 9000)]:
        yield p + '_derived', base(p), accept(bits, peak)
        yield p + '_wrong', base(p, wrong), {'reject': 'precision_bits'}
    yield 'H100_mxfp4', read('unsupported_peak', 'L3', 'B5'), dict(
        available=True, pair_count=30, prompts=[], peak=None, bits=4)
    for name, l, b, count, prompts in [
            ('missing_p90', 'L1', 'B5', 20, [P90]),
            ('explicit_null_p90', 'L1', 'B5', 24, []),
            ('no_KV', 'L3', 'B1', 30, []),
            ('no_expert_basis', 'L3', 'B5', 30, []),
            ('strip_six', 'L4', 'B5', 36, [])]:
        yield name, read(name, l, b), dict(available=not prompts, pair_count=count, prompts=prompts)
    for l, b in [('L0', 'B1'), ('L4', 'B5')]:
        value = read('base_L4', l, b)
        del value['context']['model_type']
        yield 'pending_' + l, value, dict(available=l == 'L0', pair_count=30,
                                          prompts=[] if l == 'L0' else ['context.model_type'])


def diagnosis(message, row):
    """Require a targeted conflict. The term 'precision' inside F8 alone is insufficient."""
    text = message.lower()
    if row['reject'] == 'peak':
        return any(s in text for s in (PEAK, '峰值', 'peak', 'f14'))
    bits = bool(re.search(r'x_p5_precision_bits|\bbits?\b|位数|位宽|\d+\s*位|\bf0?8\b', text))
    precision = bool(re.search(
        r'precision|精度|\bf0?3\b|fp32|bfloat16|fp8|mxfp4', text.replace(BITS, '')))
    return bits and precision


def snapshot(result):
    values = result['values']
    pairs = sorted(result['available_pairs'])
    prompts = result['missing_inputs']
    out = dict(available=result['available'], pairs=pairs, pair_count=len(pairs),
               prompts=sorted(p['key'] for p in prompts), units=[p.get('unit') for p in prompts],
               missing=sorted(result['missing']), absent_peak=PEAK not in values)
    for field, key in [(BITS, 'bits'), (BYTES, 'total_bytes'), (PEAK, 'peak')]:
        if field in values:
            out[key] = values[field]
    return out


def run(resolve, name, source, expected, repo):
    row = dict(id=name, request_sha256=hashlib.sha256(json.dumps(
        source, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
        allow_nan=False).encode('utf-8')).hexdigest(), expected=expected)
    try:
        result = resolve(deepcopy(source))
    except ValueError as exc:
        message = str(exc)
        if str(repo) in message or repo.as_posix() in message:
            raise RuntimeError('Resolver error references a local file. Check dependencies.') from exc
        ok = 'reject' in expected and diagnosis(message, expected)
        row.update(status='rejected', reason=message, met=ok)
    else:
        actual = snapshot(result)
        diff = [k for k, v in expected.items() if k not in actual or actual[k] != v
                or (isinstance(actual[k], bool) != isinstance(v, bool))]
        row.update(status='returned', actual=actual, different=diff, met=not diff)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, required=True)
    p.add_argument('--revision', choices=('1.3.1', '1.3.2'), required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    repo = a.repo.resolve(strict=True)
    sys.path.insert(0, str(repo))
    target = 'JointPower.step1.revision_' + a.revision.replace('.', '_') + '.src.gpu'
    gpu = importlib.import_module(target)
    filepath = Path(*target.split('.')).with_suffix('.py')
    if Path(gpu.__file__).resolve() != (repo / filepath).resolve():
        raise RuntimeError('Unexpected GPU module origin')
    sources = repo / 'JointPower/step1/revision_1_3_1/configs/sources'
    rows = [run(gpu.resolve, name, src, exp, repo) for name, src, exp in probes(sources)]
    failures = [r['id'] for r in rows if not r['met']]
    if len(rows) != 22 or len({r['id'] for r in rows}) != len(rows):
        raise RuntimeError('Incomplete or duplicate probe IDs')
    summary = dict(revision=a.revision, scope='static_precision_and_eligibility',
                   module=filepath.as_posix(), tested=len(rows), passed=len(rows)-len(failures),
                   failed_ids=failures, expected_rejections=sum('reject' in r['expected'] for r in rows),
                   pass_all=not failures)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open('x', encoding='utf-8') as f:
        json.dump(dict(summary, rows=rows), f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write('\n')
    print(json.dumps(summary, ensure_ascii=True))
    return int(a.revision == '1.3.2' and bool(failures))


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    raise SystemExit(main())
