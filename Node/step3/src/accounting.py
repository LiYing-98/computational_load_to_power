"""Node_step3 static ledger. Pure functions. Units W, J, s unless explicit.

No fixture or lookup data are imported. A strict idle classification concerns
conditions at the system input. All-board coverage is a separate criterion.
"""
from datetime import datetime
from math import isclose, isfinite, fsum
from re import sub
from statistics import median


class Invalid(ValueError):
    """A measurement boundary is inconsistent or an input is illegal."""


def require(ok, reason):
    if not ok:
        raise Invalid(reason)


def number(x, *, signed=False):
    require(not isinstance(x, bool), 'boolean used as a number')
    try:
        v = float(x)
    except (TypeError, ValueError, OverflowError) as exc:
        raise Invalid('missing or nonnumeric value') from exc
    require(isfinite(v) and (signed or v >= 0), 'out of range or negative value')
    return v


def count(x, *, allow_zero=False):
    x = number(x)
    require(x.is_integer() and (allow_zero or x > 0), 'count must be an integer in range')
    return int(x)


def yes(x):
    return x is True or (isinstance(x, str) and x.strip().casefold() == 'yes')


STRICT_FACTS = ('powered_on', 'host_idle_confirmed', 'installed_confirmed',
                'all_S0_evidence', 'background_known', 'power_policy_known',
                'window_known', 'complete_feeds', 'direct_measured')


def strict_gaps(record):
    """Return absent requirements, never infer model unload or missing feed coverage."""
    gaps = [f for f in STRICT_FACTS if not yes(record.get(f))]
    if record.get('scope') != 'one_server':
        gaps.append('scope')
    if record.get('confirmed_state') != 'S0':
        gaps.append('confirmed_state')
    port = str(record.get('N_port') or '').strip().casefold()
    if port in {'', 'unknown', 'unspecified', 'bmc', 'ipmi', '未明', '未知', '未说明', 'as_reported'}:
        gaps.append('N_port')
    try:
        if number(record.get('N_b_W')) <= 0:
            gaps.append('N_b_W')
    except Invalid:
        gaps.append('N_b_W')
    return gaps


def strict(record):
    return not strict_gaps(record)


def watts(value, unit):
    factor = {'W': 1, 'kW': 1000, 'MW': 1e6}
    require(unit in factor, 'power unit required')
    return number(value) * factor[unit]


def from_energy(value, unit, seconds):
    factor = {'J': 1, 'Wh': 3600, 'kWh': 3600000, 'mJ': .001}
    require(unit in factor and number(seconds) > 0, 'invalid energy unit or duration')
    return number(value) * factor[unit] / number(seconds)


def qualified(value, unit, qualifier):
    cols = {'=': 'mid_W', '>': 'lower_exclusive_W', '<': 'upper_exclusive_W',
            '>=': 'lower_inclusive_W', '<=': 'upper_inclusive_W'}
    require(qualifier in cols, 'do not infer a point or its qualifier')
    out = dict.fromkeys(cols.values())
    out[cols[qualifier]] = watts(value, unit)
    return out


def energy_difference(n_Wh, all_j, seconds, aligned):
    require(yes(aligned), 'time or physical coverage mismatch')
    n = from_energy(n_Wh, 'Wh', seconds)
    g = from_energy(all_j, 'J', seconds)
    require(0 < g <= n, 'check missing or excessive board sum')
    return dict(N_W=n, G_W=g, B_W=n - g)


def unique_ids(keys):
    require(isinstance(keys, (tuple, list)) and keys, 'inventory missing')
    require(all(isinstance(x, str) and x.strip() for x in keys), 'missing device ID')
    require(len({x.strip().casefold() for x in keys}) == len(keys), 'duplicate physical ID')
    return frozenset(keys)


def physical_sum(inventory, groups):
    """Each group (physical IDs, group total) occupies disjoint physical hardware."""
    want = unique_ids(inventory)
    seen = set()
    values = []
    for ids, value in groups:
        ids = unique_ids(ids)
        require(ids <= want and not seen.intersection(ids), 'overlap or cross-node group')
        seen.update(ids)
        values.append(number(value))
    require(want == seen, 'partial inventory')
    return fsum(values)


def add_dynamic(delta_cpu=None, delta_r=None, delta_non_gpu=None):
    if delta_non_gpu is not None:
        require(delta_cpu is None and delta_r is None, 'duplicate non-GPU components')
        return number(delta_non_gpu, signed=True)
    if delta_cpu is None or delta_r is None:
        return None
    return number(delta_cpu, signed=True) + number(delta_r, signed=True)


def partition(b, cpu, dram=None, *, cpu_excludes_dram=False):
    """R includes DRAM by default. Additional R-ex-DRAM only for proven disjoint domains."""
    residual = number(b) - number(cpu)
    require(residual >= 0, 'negative R, check attribution')
    if dram is None:
        return dict(R_W=residual, R_ex_DRAM_W=None)
    require(yes(cpu_excludes_dram), 'unresolved DRAM domain')
    remaining = residual - number(dram)
    require(remaining >= 0, 'negative remainder, check attribution')
    return dict(R_W=residual, R_ex_DRAM_W=remaining)


def ledger(record):
    """Audit one server. Explicitly retain unknowns, arithmetic-only offsets and anomalies.

    The caller certifies that physical IDs refer to physical board energy domains.
    'mean_same_weights' means a common window and weighting already established.
    """
    r = record
    expected = unique_ids(r['physical_ids'])
    require(r.get('scope') == 'one_server', 'single server only')
    require(r.get('unit', 'W') == 'W', 'ledger uses W')
    n = None if r.get('N_b_W') is None else number(r['N_b_W'])
    if n is not None:
        require(n > 0, 'zero is not an idle observation')
    base, now = r.get('G_b_W'), r.get('G_t_W')
    for mapping in [base, now]:
        if mapping is not None:
            require(isinstance(mapping, dict) and mapping.keys() <= expected, 'unmatched physical ID')
            for v in mapping.values():
                if v is not None:
                    number(v)
    def total(mapping):
        if not mapping or mapping.keys() != expected or any(x is None for x in mapping.values()):
            return None
        return physical_sum(r['physical_ids'], [([k], v) for k, v in mapping.items()])
    g, t = total(base), total(now)
    if r.get('G_t_group_total_W') is not None:
        require(now is None, 'group and individuals cannot be added together')
        t = physical_sum(r['physical_ids'], [(r.get('group_physical_ids'), r['G_t_group_total_W'])])
    strict_missing = strict_gaps(r)
    out = dict(N_b_W=n, N0_W=None if strict_missing else n, gaps_N0=strict_missing,
               G_b_total_W=g, G_t_total_W=t, B_method='T5', B_b_W=None, measured_B_W=None,
               arithmetic_difference_W=None, B_estimate_W=None, raw_signed_difference_W=None,
               B_reason='', N_t_W=None, via_N_W=None, via_B_W=None, closure_W=None,
               missing_changes=[], delta_non_GPU_W=None)
    if n is None:
        out['B_reason'] = '缺整机读数'
    elif not yes(r.get('complete_feeds')):
        out['B_reason'] = '整机输入未核全路'
    elif g is None:
        out['B_reason'] = '部分物理卡或缺卡侧功率'
    elif r.get('G_port') not in ('board', 'module'):
        out['B_reason'] = '板级功率域未确认'
    elif r.get('G_b_source') != 'same_equipment':
        out['B_reason'] = '同机未确认，异源数字只可做显式估算'
        if yes(r.get('allow_external')) and r.get('donor_id') and yes(r.get('external_match')):
            out['raw_signed_difference_W'] = n - g
            if 0 < g <= n and all(v > 0 for v in map(number, base.values())):
                out.update(B_method='T4', B_estimate_W=n - g)
    elif r.get('window') not in ('mean_same_weights', 'separate_P85', 'reported_aggregate'):
        out['B_reason'] = '缺少有效共同时间窗'
    elif min(map(number, base.values())) == 0 or n < g:
        out.update(raw_signed_difference_W=n-g, B_reason='零卡读数或负差额，保留原差并调查')
    elif r['window'] in ('separate_P85', 'reported_aggregate'):
        out.update(B_method='T3', arithmetic_difference_W=n - g, raw_signed_difference_W=n - g,
                   B_reason='仅可解释原汇总量之差，不推导差额分布')
    else:
        out.update(B_method='T2', B_b_W=n - g, measured_B_W=n - g,
                   raw_signed_difference_W=n - g, B_reason='同窗均值差，未单独实测非卡部分')
    delta = add_dynamic(r.get('delta_CPU_W'), r.get('delta_R_W'), r.get('delta_non_GPU_W'))
    out['delta_non_GPU_W'] = delta
    missing = out['missing_changes']
    if delta is None:
        missing.extend(key for key in ('delta_CPU_W', 'delta_R_W') if r.get(key) is None)
    if t is None:
        missing.append('G_t_total_W')
    if out['B_b_W'] is None:
        missing.append('B_b_W')
    if not missing:
        via_n = n + (t - g) + delta
        via_b = out['B_b_W'] + t + delta
        require(isclose(via_n, via_b, abs_tol=1e-8) and via_b >= 0, 'ledger closure failed')
        out.update(via_N_W=via_n, via_B_W=via_b, N_t_W=via_b, closure_W=via_n - via_b)
    return out


def host_domain(processor):
    name = sub('[^A-Z0-9]', '', str(processor).upper())
    return 'integrated' if 'MI300A' in name else 'requires_review'


def transfer(h, *, g=None, u=None, integrated=False, comparable=False, apa=None, stress=False):
    """M3. A single APA system difference and the component route are alternatives."""
    require(not integrated, 'inseparable CPU/GPU/HBM system')
    h = number(h)
    require(h > 0, 'host baseline absent')
    if apa is not None:
        require(g is None and u is None, 'APA already includes system installation difference')
        require(yes(comparable) or stress, 'APA host and test configuration unknown')
        return dict(N_W=h + number(apa, signed=True), B_W=None, path='APA', hypothetical=stress)
    if not yes(comparable) and not stress:
        raise Invalid('host and installed domains not comparable')
    if u is None and not stress:
        return dict(N_W=None, B_W=None, path='unknown U', hypothetical=False)
    b = h + (0. if u is None else number(u, signed=True))
    require(b >= 0, 'negative host path')
    return dict(N_W=None if g is None else b + number(g), B_W=b,
                path='U=0 stress' if u is None else 'H+U', hypothetical=stress)


def apa_alternatives(host, alternatives, match):
    require(match in ('confirmed', 'assumed'), 'APA requires a matching base or explicit hypothesis')
    return [transfer(host, apa=v, comparable=match == 'confirmed', stress=match == 'assumed')['N_W']
            for v in alternatives]


def aggregate_rack(rack_input, node_list, *, includes):
    parts = fsum(number(x) for x in node_list)
    require(includes is True or includes is False, 'rack boundary unknown')
    return number(rack_input) if includes else number(rack_input) + parts


def scale(units_on, per_unit_W=None, hours=None, common_error_W=None):
    """Coherent error for the same model and reference. No energy without hours."""
    n = count(units_on, allow_zero=True)
    h = None if hours is None else number(hours)
    kw = None if per_unit_W is None else number(per_unit_W) * n / 1000
    err = None if common_error_W is None else number(common_error_W, signed=True) * n / 1000
    return dict(units_on=n, hours=h, unit_hours=None if h is None else n*h,
                power_kW=kw, energy_MWh=None if h is None or kw is None else kw*h/1000,
                error_kW=err, error_MWh=None if h is None or err is None else err*h/1000)


def platform_key(label):
    """Minimal alias guard for already grouped metadata. Use the platform map for modeling."""
    require(isinstance(label, str) and label.strip(), 'missing platform')
    key = sub('[^A-Z0-9一-鿿]', '', label.upper())
    require(bool(key), 'missing platform key')
    return key.replace('DELLEMC', 'DELL')


def guard_holdout(train_platforms, test_platforms, *, train_sources=(), test_sources=(),
                  upstream_targets=(), held_targets=()):
    for a, b, normalizer, reason in [
        (train_platforms, test_platforms, platform_key, 'platform leakage'),
        (train_sources, test_sources, str, 'experiment-family leakage'),
        (upstream_targets, held_targets, str, 'target or derived-label leakage')]:
        require(not set(map(normalizer, a)).intersection(map(normalizer, b)), reason)
    return True


def direct_pair(comparable, grade, source):
    return yes(comparable) and grade in ('A', 'B') and source in ('measurement', 'controlled', 'same_equipment')


def epoch(timestamp):
    """Seconds relative to a declared common axis, or timezone-aware ISO 8601."""
    if isinstance(timestamp, str):
        try:
            stamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
        except ValueError as exc:
            raise Invalid('ISO 8601 with timezone required') from exc
        require(stamp.tzinfo is not None, 'timezone missing')
        return stamp.timestamp()
    return number(timestamp, signed=True)


def counter_blocks(records, *, unit='J'):
    """Convert monotone cumulative energy to [start,stop) mean-W blocks."""
    values = [(epoch(t), number(y)) for t, y in records]
    require(len(values) > 1, 'short counter trace')
    rows = []
    for (a, left), (b, right) in zip(values, values[1:]):
        require(right >= left, 'counter rollover or reset')
        require(b > a, 'repeated or reversed counter timestamp')
        rows.append((a, b, from_energy(right - left, unit, b - a)))
    return rows


def align(inventory, feeds, channels, max_interval, *, synchronized, trim_start_s=0, trim_end_s=0):
    """Common valid intervals of physical energy domains. Never resample instantaneous W.

    channels[key] contains (start, stop, interval mean W). The caller verifies
    that all clocks, instruments and physical scope match. Aggregate to the
    coarsest common boundaries without splitting a block or interpolating
    across a gap. Reject overlapping, backward and duplicate observations.
    max_interval is a predeclared limit in s for each native channel.
    """
    board_ids, feed_ids = unique_ids(inventory), unique_ids(feeds)
    unique_ids([*board_ids, *feed_ids])
    require(yes(synchronized), 'no independent clock synchronization')
    require(set(channels) == set(max_interval) == (board_ids | feed_ids), 'missing or extra channels')
    ordered = tuple(feeds) + tuple(inventory)
    tracks, summary = {}, {}
    boundary = None
    for k in ordered:
        limit = number(max_interval[k])
        require(limit > 0, 'invalid gap threshold')
        data = [(epoch(a), epoch(b), number(w)) for a, b, w in channels[k]]
        require(data, 'empty channel')
        require(all(b > a for a, b, w in data), 'zero or reversed interval')
        require(all(u[1] <= v[0] for u,v in zip(data, data[1:])), 'duplicate, reversed or overlapping intervals')
        points = {t for a, b, w in data for t in (a, b)}
        boundary = points if boundary is None else boundary & points
        durations = [b - a for a, b, w in data]
        summary[k] = dict(original_s=fsum(durations), intervals=len(data), period_median_s=median(durations),
                          raw_mean_W=fsum((b-a)*w for a,b,w in data) / fsum(durations),
                          interval_cap_s=limit, long_intervals=sum(d > limit for d in durations))
        tracks[k] = {a:(b,w) for a,b,w in data if b-a <= limit}
    total_start = min(epoch(channels[k][0][0]) for k in ordered)
    total_end = max(epoch(channels[k][-1][1]) for k in ordered)
    start = max(epoch(channels[k][0][0]) for k in ordered) + number(trim_start_s)
    end = min(epoch(channels[k][-1][1]) for k in ordered) - number(trim_end_s)
    require(start < end, 'no overlapping window')
    edges = sorted(t for t in boundary if start <= t <= end)
    require(len(edges) >= 2, 'no common complete interval boundaries')
    valid, rejected = [], []
    for left, right in zip(edges, edges[1:]):
        energies = {}
        for k in ordered:
            t, joules = left, []
            while t in tracks[k] and t < right:
                stop, watts_now = tracks[k][t]
                require(stop <= right, 'interval cannot be split')
                joules.append((stop-t)*watts_now)
                t = stop
            if t == right:
                energies[k] = fsum(joules)
        duration = right-left
        if len(energies) != len(ordered):
            rejected.append(dict(start=left, end=right, reason='missing/long intervals',
                                 channels=sorted(set(ordered)-set(energies))))
            continue
        n = fsum(energies[k] for k in feeds)
        g = fsum(energies[k] for k in inventory)
        row = dict(start=left, end=right, seconds=duration, N_J=n, G_J=g, B_J=n-g,
                   N_W=n/duration, G_W=g/duration, B_W=(n-g)/duration)
        zero = [k for k in inventory if energies[k] <= 0]
        if n < g or zero:
            rejected.append(dict(**row, reason='negative difference or missing board signal', channels=zero))
        else:
            valid.append(row)
    last, biggest = start, 0.
    for block in valid:
        biggest = max(biggest, block['start'] - last)
        last = block['end']
    biggest = max(biggest, end - last)
    duration = fsum(x['seconds'] for x in valid)
    clean = {key+'_W': (fsum(x[key+'_J'] for x in valid)/duration if duration else None)
             for key in ('N','G','B')}
    return dict(span_s=total_end-total_start, trimmed_overlap_s=end-start,
                overlap_s=end-start+number(trim_end_s)+number(trim_start_s), valid_s=duration,
                effective_share=duration/(end-start), longest_gap_s=biggest, channels=summary,
                retained=valid, rejected=rejected, **clean)
