"""O5N physical support. Sample times in seconds from 2026-03-02 00:00 UTC.
The diagnostic Sum has its own integral. It cannot split main interpolation cells.
"""
import numpy as np
import pandas as pd


class Alignment(tuple):
    """Preserve the legacy (grid, middle, lengths, good, columns) interface."""
    check = None


def _integrate(tr, stop, shift, gap, split, scheduled):
    signals = {}
    for key, (t, x) in tr.items():
        t, x = np.asarray(t, dtype=float), np.asarray(x, dtype=float)
        if (t.ndim != 1 or t.shape != x.shape or not np.isfinite(t).all()
                or not (np.diff(t) > 0).all()):
            raise ValueError('invalid or duplicate timestamps: ' + key)
        # Take the UTC day first. Shifts are clock stress tests, not new readings.
        take = (t >= 0) & (t < 86400)
        t, x = t[take] + shift.get(key, 0), x[take]
        signals[key] = (t, x)
    grid = np.unique(np.concatenate([np.arange(stop+1)] + [v[0] for v in signals.values()]))
    grid = grid[(grid >= 0) & (grid <= stop)]
    if scheduled:
        # The sparse CPU schedule never uses cells outside the eight blocks.
        # Preserve block/day edges so that the inactive gaps stay fully excluded.
        grid = grid[(grid % 10800 <= 900) | (grid >= stop-1)]
    dt = np.diff(grid)
    mid = grid[:-1] + dt/2
    ok = (mid % 10800 < 900) if scheduled else np.ones(len(dt), bool)
    cols = {}
    for k, (t, x) in signals.items():
        if len(t) < 2:
            ok[:] = False
            cols[k] = np.full(len(ok), np.nan)
            continue
        cap = gap.get(k, 2.) if isinstance(gap, dict) else gap
        if not np.isfinite(cap) or cap <= 0:
            raise ValueError('gap must be positive: ' + k)
        idx = np.searchsorted(t, mid)
        right = idx.clip(max=len(t)-1)
        left = (idx-1).clip(min=0)
        ok &= (idx > 0) & (idx < len(t)) & (t[right] - t[left] <= cap + 1e-8)
        ok &= np.isfinite(x[left]) & np.isfinite(x[right])
        if split is not None:
            # Enforce independent raw partitions BEFORE interpolation:
            # t == split belongs solely to the test side. No crossing segment.
            ok &= np.where(mid < split, t[right] < split, t[left] >= split)
            i = np.searchsorted(t, split)
            first = mid < split
            y = np.zeros(len(mid))
            if i:
                y[first] = np.interp(mid[first], t[:i], x[:i])
            if i < len(t):
                y[~first] = np.interp(mid[~first], t[i:], x[i:])
            cols[k] = y
        else:
            cols[k] = np.interp(mid, t, x)
    if 'C0' in cols:
        cols['C'] = cols['C0'] + cols['C1']
        cols['R'] = cols['N'] - cols['G'] - cols['C']
    cols['B'] = cols['N'] - cols['G']
    return Alignment((grid, mid, dt, ok, cols))


def align(tr, stop=86400, shift=None, gap=2, split=None, scheduled=False, check=True):
    """NG or NGC, plus any explicitly requested common sensors (P0, RPM...)."""
    if not isinstance(stop, int) or stop <= 0 or stop > 86400:
        raise ValueError('window must stay within one UTC day')
    primary = {k: v for k, v in tr.items() if k != 'Sum'}
    if 'N' not in primary or 'G' not in primary:
        raise ValueError('N and G required')
    if 'C0' in tr or 'C1' in tr:
        for key in ('C0', 'C1'):
            primary.setdefault(key, ([], []))
    args = (stop, shift or {}, gap, split, scheduled)
    main = _integrate(primary, *args)
    if check and 'C0' in primary and 'Sum' in tr:
        try:
            candidate = _integrate({**primary, 'Sum':tr['Sum']}, *args)
            # Empty support cannot replay the historical five-way intersection.
            if candidate[3].any():
                main.check = candidate
        except (ValueError, TypeError):
            # An unusable diagnostic cannot invalidate a well-formed NGC integral.
            main.check = None
    return main


def _roll(t, w, trim):
    grid, mid, dt, ok, cols = t
    if trim:
        ok = ok & ((mid % w) >= trim) & ((mid % w) < w-trim)
    group = mid.astype(int)//w
    sec = np.bincount(group, weights=ok*dt)
    # No effect of omitted cells outside the scheduled masks.
    if not ok.all():
        group,dt = group[ok],dt[ok]
    den = np.where(sec > 0, sec, np.nan)
    # NaN * 0 is NaN. Mask values before accumulation.
    return pd.DataFrame(dict(sec=sec, **{
        k: np.bincount(group, weights=(v[ok] if len(group)!=len(v) else v)*dt, minlength=len(den))/den
        for k, v in cols.items()
    }))


def roll(t, w=60, trim=0):
    """Integrate all supported seconds, retaining negative differences and partials."""
    if not isinstance(w, int) or w <= 0 or not isinstance(trim, int) or trim < 0 or 2*trim >= w:
        raise ValueError('invalid width or trim')
    d = _roll(t, w, trim)
    if 'C' in d:
        if t.check is not None:
            q = _roll(t.check, w, trim)
            d['check_sum_s'] = q.sec
            d['C_check_W'], d['Sum_check_W'] = q.C, q.Sum
            d['closure_W'] = q.C - q.Sum
        else:
            d['check_sum_s'] = 0.
            d['C_check_W'] = d['Sum_check_W'] = d['closure_W'] = np.nan
        assert (d.check_sum_s <= d.sec + 1e-7).all()
    return d


def gate(seconds, nominal, threshold=.95):
    return seconds / nominal + 1e-12 >= threshold


def intervals(t):
    grid, _, _, ok, _ = t
    edge = np.flatnonzero(np.diff(np.r_[False, ok, False].astype(int)))
    return zip(grid[edge[::2]], grid[edge[1::2]])


def periods(tr):
    # Observed cadence is distinct from the 2 s interpolation cap. No imputation.
    p = {}
    for key, (times, values) in tr.items():
        t, x = np.asarray(times), np.asarray(values)
        d = np.diff(t)
        good = (t >= 0) & (t < 86400) & np.isfinite(x)
        short = d[(d > 0) & (d < 5) & good[1:] & good[:-1]]
        if len(short):
            p[key] = float(np.median(short))
    return p
