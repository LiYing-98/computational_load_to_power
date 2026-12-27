"""Offline planning scenarios. A count-only pool, signed sensitivity or explicit assumptions.

Named schedules use the revised physical-host planner. Its frozen S01 path receives
the caller's original request and cannot accept extra assumptions or measured power.
"""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import sys

SRC = Path(__file__).resolve().parent / 'src'
sys.path.insert(0, str(SRC))
import planner
from meter import ZERO, number, require


TOTALS = ('full_kW', 'full_kWh', 'known_kW', 'known_kWh', 'subtotal_kW', 'subtotal_kWh',
          'scenario_kW', 'scenario_kWh', 'scenario_known_kW', 'scenario_known_kWh',
          'scenario_subtotal_kW', 'scenario_subtotal_kWh', 'unknown_hosts', 'unknown_node_h',
          'sensitivity_kW', 'sensitivity_kWh')


def _named(data):
    """Separate synthetic columns from the physical component columns at every level."""
    out = planner.plan(data)
    if out['status'] == 'reject':
        return dict(dict.fromkeys(TOTALS), kind='reject', evidence='rejected',
                    reasons=out['reasons'], ledger=[], grid=[])
    synthetic = out['mode'] == 'synthetic'
    out['kind'] = 'scenario' if synthetic and out['status'] == 'ok' else out['status']
    out['evidence'] = 'synthetic_only' if synthetic else 'frozen_component_scenario'
    for row in [out, *out['ledger'], *out['grid']]:
        for unit in ('kW', 'kWh'):
            for old, real, assumed in (
                    ('total', 'full', 'scenario'),
                    ('known_component', 'known', 'scenario_known'),
                    ('subtotal', 'subtotal', 'scenario_subtotal')):
                value = row.pop(f'{old}_{unit}', None)
                row[f'{real}_{unit}'] = None if synthetic else value
                row[f'{assumed}_{unit}'] = value if synthetic else None
        if row.get('start_s') is not None and 'parts_W' in row:
            # Detail records cover one constant atom, so time weighting is exact.
            dt = (Decimal(row['end_exact_s']) - Decimal(row['start_exact_s'])
                  if 'end_exact_s' in row else number(row['end_s']) - number(row['start_s']))
            for field in ('known', 'scenario_known', 'subtotal', 'scenario_subtotal'):
                kw = row[f'{field}_kW']
                if kw is not None:
                    row[f'{field}_kWh'] = float(number(kw) * dt / 3600)
    out['reasons'] = sorted({reason for d in out['ledger'] for reason in d['reasons']})
    return out


def _pool(data):
    """Single non-overlapping homogeneous pool. All supplied watts are per physical host."""
    n = data.get('hosts')
    require(type(n) is int and n > 0, 'hosts must be a positive integer')
    dt = data.get('duration_s')
    hours = number(dt) / 3600 if dt is not None else None
    require(hours is None or hours > 0, 'duration_s must be positive or null')
    base = {'hosts', 'duration_s'}
    result = dict.fromkeys(TOTALS)
    result.update(hosts=n, duration_s=dt, reasons=[], parts_W={}, missing=[],
                  scope='single disjoint homogeneous pool, W per physical host')

    def scaled(w):
        return float(w * n / 1000), None if hours is None else float(w * n * hours / 1000)

    if 'delta_W' in data:
        require(set(data) <= base | {'delta_W'}, 'sensitivity takes no component estimates')
        p, e = scaled(number(data['delta_W']))
        return dict(result, kind='sensitivity', evidence='unit_conversion', route='delta',
                    delta_W=data['delta_W'], sensitivity_kW=p, sensitivity_kWh=e)

    if data.get('mode') == 'minimal':
        require(set(data) <= base | {'mode', 'platform'}, 'minimal takes only machine type and occupancy')
        require(type(data.get('platform')) is str and data['platform'].strip(), 'missing platform')
        return dict(result, kind='unknown', evidence='occupancy_only', platform=data['platform'],
                    route='inventory', unknown_hosts=n,
                    subtotal_kW=0, subtotal_kWh=None if hours is None else 0,
                    unknown_node_h=None if hours is None else float(hours*n),
                    missing=['state', 'deployment', 'business', 'installed slots', 'node power'],
                    reasons=['platform and occupied count alone cannot select components'])

    # Compact synthetic schema. No connection to the S01 registry or any defaults.
    fields = {'installed_GPU_W': 'all_gpu_W', 'CPU_W': 'C_W', 'CPU_proxy_W': 'C_proxy_W',
              'CPU_domain': 'C_domain', 'B_W': 'B_W', 'R_W': 'R_W',
              'R_proxy_W': 'R_proxy_W', 'R_domain': 'R_domain'}
    split = {'working_GPU_W', 'other_GPU_W'}
    require(set(data) <= base | fields.keys() | split, 'unexpected field in synthetic pool')
    require(bool(set(data) & split) != ('installed_GPU_W' in data),
            'supply one GPU scope, installed total or working and other')
    parts, meta = planner._hypothesis({dest: data[src] for src, dest in fields.items() if src in data})
    if split & data.keys():
        del parts['G']
        for key, field in (('G_working', 'working_GPU_W'), ('G_other', 'other_GPU_W')):
            value = data.get(field)
            require(value is None or number(value) >= 0, 'invalid GPU subtotal')
            parts[key] = value
        meta['gpu_scope'] = 'working and all other installed cards, separate totals'
    known = [number(w) for w in parts.values() if w is not None]
    missing = [k for k, w in parts.items() if w is None]
    result.update(meta, parts_W=parts, missing=missing, kind='unknown' if missing else 'scenario',
                  unknown_hosts=n if missing else 0,
                  unknown_node_h=None if hours is None else float(hours*n) if missing else 0)
    if known:
        w = sum(known, ZERO)
        result['scenario_known_kW'], result['scenario_known_kWh'] = scaled(w)
    if missing:
        result['reasons'].append('unknown ' + ', '.join(missing))
    else:
        result['scenario_kW'], result['scenario_kWh'] = scaled(w)
    result['scenario_subtotal_kW'] = 0 if missing else result['scenario_kW']
    if hours is not None:
        result['scenario_subtotal_kWh'] = 0 if missing else result['scenario_kWh']
    return result


def calculate(request):
    """One request at a time. No case IDs, expected values, or cross-request state."""
    if isinstance(request, dict) and ('rows' in request or request.get('mode') == 'S01'):
        return _named(request)
    try:
        require(type(request) is dict, 'object required')
        return _pool(request)
    except (ValueError, OverflowError) as exc:
        return dict(dict.fromkeys(TOTALS), kind='reject', evidence='rejected', reasons=[str(exc)])


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('python -B prototype/scenario.py <request.json or ->')
    raw = sys.stdin.buffer.read() if sys.argv[1] == '-' else Path(sys.argv[1]).read_bytes()
    response = calculate(json.loads(raw))
    print(json.dumps(response, ensure_ascii=True, allow_nan=False, indent=2))
    sys.exit(int(response['kind'] == 'reject'))
